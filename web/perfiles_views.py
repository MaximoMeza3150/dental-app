"""Perfil profesional (CV), publicación y moderación de reseñas, desde el lado de la clínica."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from core.models import Clinica, Membresia, Profesional
from perfiles import servicios as ps
from perfiles.models import MODULO, ConfigPublicacion, Formacion, PerfilProfesional, Resena, ResenaModeracion

from .acceso import clinica_requerida, exigir_modulo, exigir_rol

ROL = Membresia.Rol


def _error(request, e):
    messages.error(request, ' '.join(e.messages))


def _profesionales(clinica):
    return (Profesional.objects.filter(membresia__clinica=clinica, membresia__estado=Membresia.Estado.ACTIVO)
            .select_related('membresia__usuario'))


# ------------------------------------------------------------------ CV
@clinica_requerida
def perfil_editar(request, prof_id=None):
    """El odontólogo edita su CV. El administrador también puede llenarlo por él,
    pero solo el odontólogo acepta (o retira) que se publique."""
    exigir_modulo(request, MODULO)
    if request.membresia.rol == ROL.DENTISTA and prof_id is None:
        prof = Profesional.objects.filter(membresia=request.membresia).first()
    elif request.membresia.rol == ROL.ADMIN and prof_id is not None:
        prof = _profesionales(request.clinica).filter(pk=prof_id).first()
    else:
        prof = None
    if prof is None:
        raise Http404
    perfil = PerfilProfesional.de(prof)
    es_propio = prof.membresia_id == request.membresia.pk
    if request.method == 'POST':
        accion = request.POST.get('accion', 'guardar')
        try:
            if accion == 'guardar':
                perfil.foto_url = request.POST.get('foto_url', '').strip()
                perfil.presentacion = request.POST.get('presentacion', '').strip()[:500]
                perfil.rne = request.POST.get('rne', '').strip()[:20]
                anios = request.POST.get('anios_experiencia', '').strip()
                perfil.anios_experiencia = int(anios) if anios.isdigit() and int(anios) <= 70 else None
                perfil.idiomas = request.POST.get('idiomas', '').strip()[:120]
                nueva_col = request.POST.get('colegiatura', '').strip()[:20]
                if nueva_col != prof.colegiatura:      # otro número: la verificación anterior ya no vale
                    perfil.colegiatura_verificada_el = perfil.colegiatura_verificada_por = None
                prof.colegiatura = nueva_col
                prof.especialidad = request.POST.get('especialidad', '').strip()[:80]
                perfil.full_clean(); prof.save(); perfil.save()
                messages.success(request, 'Perfil guardado.')
            elif accion == 'agregar_formacion':
                f = Formacion(perfil=perfil, tipo=request.POST.get('tipo', ''),
                              titulo=request.POST.get('titulo', '').strip()[:160],
                              institucion=request.POST.get('institucion', '').strip()[:160])
                anio = request.POST.get('anio', '').strip()
                f.anio = int(anio) if anio.isdigit() and 1950 <= int(anio) <= timezone.localdate().year else None
                f.full_clean(); f.save()
                messages.success(request, 'Formación agregada.')
            elif accion == 'quitar_formacion':
                perfil.formacion.filter(pk=request.POST.get('formacion_id') or 0).delete()
            elif accion in ('aceptar', 'retirar'):
                if not es_propio:
                    raise ValidationError('Solo el propio odontólogo puede aceptar o retirar la publicación de su CV.')
                if accion == 'aceptar':
                    perfil.consentimiento_en, perfil.consentimiento_retirado_en = timezone.now(), None
                    messages.success(request, 'Aceptaste que la clínica publique tu perfil profesional.')
                else:
                    perfil.consentimiento_en, perfil.consentimiento_retirado_en = None, timezone.now()
                    messages.success(request, 'Retiraste tu aceptación: tu perfil ya no se publica.')
                perfil.save()
        except ValidationError as e:
            _error(request, e)
        return redirect(request.path)
    return render(request, 'web/perfil_form.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'seccion': 'perfil', 'prof': prof,
        'perfil': perfil, 'es_propio': es_propio, 'tipos': Formacion.Tipo.choices,
        'formacion': perfil.formacion.all(), 'visible': ps.cv_visible(perfil),
        'config': ConfigPublicacion.de(request.clinica)})


# ------------------------------------------------------------------ publicación (administrador)
@clinica_requerida
def publicacion(request):
    exigir_modulo(request, MODULO)
    exigir_rol(request, ROL.ADMIN)
    cfg = ConfigPublicacion.de(request.clinica)
    if request.method == 'POST':
        accion = request.POST.get('accion', '')
        if accion == 'clinica':
            cfg.mostrar_cv = request.POST.get('mostrar_cv') == 'on'
            cfg.mostrar_resenas = request.POST.get('mostrar_resenas') == 'on'
            cfg.save()
            slug = slugify(request.POST.get('slug_publico', ''))[:60] or None
            if slug and Clinica.objects.filter(slug_publico=slug).exclude(pk=request.clinica.pk).exists():
                messages.error(request, 'Esa dirección ya la usa otra clínica. Prueba con otra.')
            else:
                Clinica.objects.filter(pk=request.clinica.pk).update(slug_publico=slug)
                messages.success(request, 'Publicación actualizada.')
        elif accion in ('odontologo', 'verificar'):
            prof = get_object_or_404(_profesionales(request.clinica), pk=request.POST.get('prof_id') or 0)
            perfil = PerfilProfesional.de(prof)
            if accion == 'odontologo':
                perfil.mostrar_cv = request.POST.get('mostrar_cv') == 'on'
                perfil.mostrar_resenas = request.POST.get('mostrar_resenas') == 'on'
                messages.success(request, f'Actualizado: {prof}.')
            elif not prof.colegiatura:
                messages.error(request, 'Primero registra el número de colegiatura en su perfil.')
            else:
                perfil.colegiatura_verificada_el, perfil.colegiatura_verificada_por = timezone.localdate(), request.user
                messages.success(request, f'Colegiatura de {prof} marcada como verificada hoy.')
            perfil.save()
        return redirect('web:publicacion')
    request.clinica.refresh_from_db()
    filas = []
    for prof in _profesionales(request.clinica):
        perfil = PerfilProfesional.de(prof)
        filas.append({'prof': prof, 'perfil': perfil, 'cv': ps.cv_visible(perfil),
                      'resenas': ps.resenas_visibles(perfil), 'resumen': ps.resumen(prof)})
    return render(request, 'web/publicacion.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'seccion': 'publicacion', 'cfg': cfg,
        'filas': filas})


# ------------------------------------------------------------------ reseñas (moderación de la clínica)
@clinica_requerida
def resenas(request):
    """El administrador modera todas; cada odontólogo ve y responde las suyas."""
    exigir_modulo(request, MODULO)
    exigir_rol(request, ROL.ADMIN, ROL.DENTISTA)
    qs = Resena.objects.filter(clinica=request.clinica).select_related(
        'paciente', 'profesional__membresia__usuario').prefetch_related('moderaciones')
    if request.membresia.rol == ROL.DENTISTA:
        qs = qs.filter(profesional__membresia=request.membresia)
    estado = request.GET.get('estado', '')
    conteo = dict(qs.values_list('estado').annotate(n=Count('id')))
    if estado in Resena.Estado.values:
        qs = qs.filter(estado=estado)
    return render(request, 'web/resenas.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'seccion': 'resenas',
        'lista': qs[:200], 'estado': estado, 'estados': [(v, l, conteo.get(v, 0)) for v, l in Resena.Estado.choices],
        'motivos': ResenaModeracion.Motivo.choices, 'es_admin': request.membresia.rol == ROL.ADMIN})


@clinica_requerida
@require_POST
def resena_accion(request, pk):
    exigir_modulo(request, MODULO)
    r = get_object_or_404(Resena, pk=pk, clinica=request.clinica)
    accion = request.POST.get('accion', '')
    es_admin = request.membresia.rol == ROL.ADMIN
    es_su_dentista = r.profesional.membresia_id == request.membresia.pk
    try:
        if accion == 'responder':
            if not (es_admin or es_su_dentista):
                raise Http404
            ps.responder(r, request.user, request.POST.get('respuesta'))
            messages.success(request, 'Respuesta publicada.')
        elif accion in ResenaModeracion.Accion.values:
            if not es_admin:
                raise Http404
            ps.moderar(r, request.user, accion, ResenaModeracion.Nivel.CLINICA, request.POST.get('motivo', ''),
                       request.POST.get('nota', ''))
            messages.success(request, 'Moderación registrada.')
        else:
            raise Http404
    except ValidationError as e:
        _error(request, e)
    estado = request.POST.get('estado', '')
    destino = reverse('web:resenas')
    return redirect(destino + (f'?estado={estado}' if estado in Resena.Estado.values else ''))
