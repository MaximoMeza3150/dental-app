"""Portal del paciente (web; luego app). El paciente entra con el código de su clínica y su correo invitado."""
from django.contrib import messages
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_POST

from clinico.models import Cita, Paciente
from core.models import Membresia, Usuario
from perfiles import servicios as ps
from perfiles.models import MODULO, Resena
from presupuestos import servicios as sp
from presupuestos.models import Presupuesto

from .acceso import clinica_requerida, exigir_rol, paciente_requerido

ROL = Membresia.Rol


def _error(request, e):
    messages.error(request, ' '.join(e.messages))


# ------------------------------------------------------------------ invitación (personal de la clínica)
def enlace_activacion(request, usuario):
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    return request.build_absolute_uri(reverse('web:activar', args=[uid, default_token_generator.make_token(usuario)]))


@clinica_requerida
@require_POST
def invitar_paciente(request, pk):
    """Acceso solo por invitación: la clínica registra el correo del paciente y le da acceso a su web."""
    exigir_rol(request, ROL.ADMIN, ROL.RECEPCION)
    p = get_object_or_404(Paciente, pk=pk, clinica=request.clinica)
    email = request.POST.get('email', '').strip().lower()
    try:
        validate_email(email)
        with transaction.atomic():
            u, nuevo = Usuario.objects.get_or_create(email=email)
            if nuevo or not u.password:       # sin contraseña todavía: la crea con el enlace
                u.set_unusable_password(); u.save()
            m = Membresia.objects.filter(clinica=request.clinica, usuario=u).first()
            if m and m.rol != ROL.PACIENTE:
                raise ValidationError('Ese correo es del personal de la clínica. Usa otro correo para el paciente.')
            otro = Paciente.objects.filter(clinica=request.clinica, usuario=u).exclude(pk=p.pk).first()
            if otro:
                raise ValidationError(f'Ese correo ya está enlazado al paciente {otro}.')
            if m is None:
                m = Membresia(clinica=request.clinica, usuario=u, rol=ROL.PACIENTE)
            m.estado, m.habilitado_por, m.habilitado_en = Membresia.Estado.ACTIVO, request.user, timezone.now()
            m.save()
            p.usuario, p.email = u, email
            p.save(update_fields=['usuario', 'email'])
    except ValidationError as e:
        _error(request, e)
        return redirect('web:paciente', pk=p.pk)
    if u.has_usable_password():
        messages.success(request, f'{email} ya tiene contraseña: puede entrar con el código de la clínica.')
    else:
        request.session[f'enlace_{p.pk}'] = enlace_activacion(request, u)
        messages.success(request, 'Acceso creado. Envía al paciente el enlace para crear su contraseña.')
    return redirect('web:paciente', pk=p.pk)


@clinica_requerida
@require_POST
def quitar_acceso_paciente(request, pk):
    exigir_rol(request, ROL.ADMIN, ROL.RECEPCION)
    p = get_object_or_404(Paciente, pk=pk, clinica=request.clinica)
    if p.usuario_id:
        Membresia.objects.filter(clinica=request.clinica, usuario_id=p.usuario_id, rol=ROL.PACIENTE).update(
            estado=Membresia.Estado.SUSPENDIDO)
        messages.success(request, 'El paciente ya no puede entrar a la web de la clínica.')
    return redirect('web:paciente', pk=p.pk)


def activar(request, uidb64, token):
    """El invitado crea su contraseña. El enlace deja de servir en cuanto se usa."""
    try:
        u = Usuario.objects.get(pk=urlsafe_base64_decode(uidb64).decode())
    except (Usuario.DoesNotExist, ValueError, TypeError, OverflowError):
        u = None
    if u is None or not default_token_generator.check_token(u, token):
        return render(request, 'web/activar.html', {'invalido': True}, status=400)
    error = None
    if request.method == 'POST':
        c1, c2 = request.POST.get('password1', ''), request.POST.get('password2', '')
        try:
            if c1 != c2:
                raise ValidationError('Las dos contraseñas no coinciden.')
            validate_password(c1, u)
        except ValidationError as e:
            error = ' '.join(e.messages)
        else:
            u.set_password(c1); u.save()
            messages.success(request, 'Contraseña creada. Ingresa con el código de tu clínica y tu correo.')
            return redirect('web:inicio')
    return render(request, 'web/activar.html', {'email': u.email, 'error': error})


# ------------------------------------------------------------------ portal
def _ctx(request, **extra):
    return {'clinica': request.clinica, 'membresia': request.membresia, 'p': request.paciente, **extra}


@paciente_requerido
def portal(request):
    p, ahora = request.paciente, timezone.now()
    resenas_activas = request.clinica.tiene_modulo(MODULO)
    return render(request, 'web/portal.html', _ctx(
        request, seccion='portal',
        proximas=Cita.objects.filter(clinica=request.clinica, paciente=p, inicio__gte=ahora)
        .exclude(estado=Cita.Estado.CANCELADA).select_related('profesional__membresia__usuario').order_by('inicio')[:10],
        presupuestos=Presupuesto.objects.filter(clinica=request.clinica, paciente=p)
        .exclude(estado=Presupuesto.Estado.BORRADOR).order_by('-creado_en'),
        por_calificar=ps.citas_por_calificar(p) if resenas_activas else [],
        mis_resenas=Resena.objects.filter(paciente=p).exclude(estado=Resena.Estado.RETIRADA)
        .select_related('profesional__membresia__usuario') if resenas_activas else []))


def _mi_presupuesto(request, pk):
    return get_object_or_404(Presupuesto.objects.exclude(estado=Presupuesto.Estado.BORRADOR),
                             pk=pk, clinica=request.clinica, paciente=request.paciente)


@paciente_requerido
def portal_presupuesto(request, pk):
    pr = _mi_presupuesto(request, pk)
    return render(request, 'web/portal_presupuesto.html', _ctx(
        request, seccion='portal', pr=pr, items=pr.items.select_related('tratamiento'), aviso=Presupuesto.AVISO,
        cambio=pr.versiones.first(), vencido=pr.vencido()))


@paciente_requerido
@require_POST
def portal_responder(request, pk):
    pr = _mi_presupuesto(request, pk)
    try:
        sp.responder(pr, request.user, request.POST.get('acepta') == '1')
    except ValidationError as e:
        _error(request, e)
    else:
        messages.success(request, 'Gracias. La clínica ya recibió tu respuesta.')
    return redirect('web:portal_presupuesto', pk=pr.pk)


# ------------------------------------------------------------------ reseñas del paciente (solo desde la web o la app)
CAMPOS = ('puntaje', 'puntualidad', 'explicacion', 'trato', 'limpieza')


def _leer_resena(post):
    datos = {}
    for c in CAMPOS:
        v = post.get(c, '')
        datos[c] = int(v) if v.isdigit() and 1 <= int(v) <= 5 else None
    if datos['puntaje'] is None:
        raise ValidationError('Elige de 1 a 5 estrellas.')
    datos['comentario'] = post.get('comentario', '')[:600]
    datos['firma'] = post.get('firma') if post.get('firma') in Resena.Firma.values else Resena.Firma.INICIALES
    datos['autoriza_publicar'] = post.get('autoriza_publicar') == 'on'
    return datos


def _form_resena(request, cita, resena=None, error=None):
    return render(request, 'web/portal_resena.html', _ctx(
        request, seccion='portal', cita=cita, r=resena, error=error, firmas=Resena.Firma.choices,
        aspectos=[(c, n, getattr(resena, c, None)) for c, n in (
            ('puntualidad', 'Puntualidad'), ('explicacion', 'Explicación del tratamiento'), ('trato', 'Trato'),
            ('limpieza', 'Limpieza del consultorio'))], estrellas=range(1, 6)))


@paciente_requerido
def portal_calificar(request, cita_id):
    if not request.clinica.tiene_modulo(MODULO):
        return redirect('web:portal')
    cita = get_object_or_404(Cita, pk=cita_id, clinica=request.clinica, paciente=request.paciente)
    if not ps.puede_calificar(request.paciente, cita):
        messages.error(request, 'Esta atención ya fue calificada o pasó el plazo de 30 días.')
        return redirect('web:portal')
    if request.method == 'POST':
        try:
            r = ps.guardar_resena(request.paciente, cita, _leer_resena(request.POST))
        except ValidationError as e:
            return _form_resena(request, cita, error=' '.join(e.messages))
        messages.success(request, _mensaje_estado(r))
        return redirect('web:portal')
    return _form_resena(request, cita)


def _mensaje_estado(r):
    return {Resena.Estado.PUBLICADA: '¡Gracias! Tu reseña ya está publicada.',
            Resena.Estado.POR_REVISAR: 'Gracias. Tu reseña se publicará cuando la clínica la revise: '
                                       f'{r.motivo_filtro}. Puedes editarla para quitar esos datos.',
            Resena.Estado.PRIVADA: 'Gracias. Como no autorizaste publicarla, solo la verá la clínica.'}.get(r.estado, 'Guardado.')


@paciente_requerido
def portal_resena_editar(request, pk):
    r = get_object_or_404(Resena, pk=pk, paciente=request.paciente, clinica=request.clinica)
    if r.estado in (Resena.Estado.RETIRADA, Resena.Estado.OCULTA):
        messages.error(request, 'Esta reseña ya no se puede editar.')
        return redirect('web:portal')
    if request.method == 'POST':
        try:
            ps.guardar_resena(request.paciente, r.cita, _leer_resena(request.POST), resena=r)
        except ValidationError as e:
            return _form_resena(request, r.cita, r, error=' '.join(e.messages))
        messages.success(request, _mensaje_estado(r))
        return redirect('web:portal')
    return _form_resena(request, r.cita, r)


@paciente_requerido
@require_POST
def portal_resena_retirar(request, pk):
    r = get_object_or_404(Resena, pk=pk, paciente=request.paciente, clinica=request.clinica)
    ps.retirar_resena(request.paciente, r)
    messages.success(request, 'Retiraste tu reseña. Ya no se muestra.')
    return redirect('web:portal')
