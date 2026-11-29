from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from clinico.models import Cita, Condicion, Hallazgo, Odontograma, Paciente
from core.models import Clinica, Membresia, Pais
from presupuestos.models import Cuota, Pago, PlanPago, Presupuesto
from presupuestos import servicios as sp

from .acceso import clinica_requerida

MAX_INTENTOS = 10          # intentos de código por minuto y por IP
MSG_CODIGO = 'No encontramos una clínica con ese código. Revisa el país y los 6 dígitos.'
MSG_CORREO = 'Tu correo aún no está habilitado en esta clínica. Pide al administrador que lo registre.'
MSG_CLAVE = 'Correo o contraseña incorrectos.'


def _ip(request):
    return request.META.get('REMOTE_ADDR', '?')


def _limitar(request, clave):
    """Frena la enumeración de clínicas: máximo MAX_INTENTOS por minuto y por IP."""
    k = f'{clave}:{_ip(request)}'
    n = cache.get(k, 0) + 1
    cache.set(k, n, 60)
    return n > MAX_INTENTOS


# ------------------------------------------------------------------ ingreso
def inicio(request):
    """Pantalla 1: país + código de 6 dígitos."""
    paises = Pais.objects.order_by('nombre')
    if request.method == 'POST':
        if _limitar(request, 'codigo'):
            return render(request, 'web/inicio.html', {'paises': paises, 'error': 'Demasiados intentos. Espera un minuto.'}, status=429)
        codigo = request.POST.get('codigo', '').strip()
        clinica = Clinica.objects.filter(pais__iso=request.POST.get('pais', ''), codigo=codigo).first()
        if clinica is None or not clinica.puede_ingresar():
            # mismo mensaje para "no existe" y "suspendida": no revelamos nada
            return render(request, 'web/inicio.html', {'paises': paises, 'error': MSG_CODIGO, 'codigo': codigo}, status=200)
        request.session['clinica_pre'] = clinica.pk
        return redirect('web:ingresar')
    return render(request, 'web/inicio.html', {'paises': paises})


def ingresar(request):
    """Pantalla 2: muestra la marca de la clínica y pide correo y contraseña."""
    clinica = Clinica.objects.filter(pk=request.session.get('clinica_pre')).first()
    if clinica is None:
        return redirect('web:inicio')
    error = None
    if request.method == 'POST':
        if _limitar(request, 'login'):
            error = 'Demasiados intentos. Espera un minuto.'
        else:
            email = request.POST.get('email', '').strip().lower()
            user = authenticate(request, username=email, password=request.POST.get('password', ''))
            if user is None:
                error = MSG_CLAVE
            elif Membresia.acceso(clinica, email) is None:
                error = MSG_CORREO
            else:
                login(request, user)
                request.session['clinica_id'] = clinica.pk
                request.session.pop('clinica_pre', None)
                es_paciente = Membresia.acceso(clinica, email).rol == Membresia.Rol.PACIENTE
                return redirect('web:portal' if es_paciente else 'web:agenda')
    return render(request, 'web/ingresar.html', {'clinica': clinica, 'error': error})


def salir(request):
    logout(request)
    return redirect('web:inicio')


# ------------------------------------------------------------------ agenda semanal
COLORES = ['#BFE3E0', '#F6E3B4', '#DCD1F1', '#F4C7C0', '#CFE0F5']


@clinica_requerida
def agenda(request):
    hoy = timezone.localdate()
    try:
        ref = date.fromisoformat(request.GET.get('semana', ''))
    except ValueError:
        ref = hoy
    if ref.weekday() >= 5 and not request.GET.get('semana'):
        ref += timedelta(days=7 - ref.weekday())     # fin de semana: mostrar la semana que viene
    lunes = ref - timedelta(days=ref.weekday())
    dias = [lunes + timedelta(days=i) for i in range(5)]
    tz = timezone.get_current_timezone()
    ini = timezone.make_aware(datetime.combine(lunes, time.min), tz)
    fin = timezone.make_aware(datetime.combine(lunes + timedelta(days=7), time.min), tz)
    citas = Cita.objects.filter(clinica=request.clinica, inicio__gte=ini, inicio__lt=fin).exclude(
        estado=Cita.Estado.CANCELADA).select_related('paciente', 'profesional__membresia__usuario').order_by('inicio')
    # Un dentista ve su propia agenda; recepción y administración ven todas y pueden filtrar.
    profesionales = []
    if request.membresia.rol == Membresia.Rol.DENTISTA:
        citas = citas.filter(profesional__membresia=request.membresia)
    else:
        from core.models import Profesional
        profesionales = Profesional.objects.filter(membresia__clinica=request.clinica).select_related('membresia__usuario')
        if request.GET.get('dentista', '').isdigit():
            citas = citas.filter(profesional_id=int(request.GET['dentista']))
    horas = list(range(8, 20))
    celdas = {d: [] for d in dias}
    for c in citas:
        ini_local = timezone.localtime(c.inicio)
        d = ini_local.date()
        if d in celdas:
            top = (ini_local.hour - 8) * 60 + ini_local.minute
            dur = max(30, int((c.fin - c.inicio).total_seconds() // 60))
            celdas[d].append({'cita': c, 'top': top * 56 // 60, 'alto': dur * 56 // 60,
                              'color': COLORES[c.profesional_id % len(COLORES)], 'hora': ini_local.strftime('%H:%M')})
    return render(request, 'web/agenda.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'dias': dias, 'hoy': hoy, 'horas': horas,
        'columnas': [(d, celdas[d]) for d in dias], 'profesionales': profesionales,
        'ant': lunes - timedelta(days=7), 'sig': lunes + timedelta(days=7),
        'dentista': request.GET.get('dentista', ''), 'seccion': 'agenda'})


# ------------------------------------------------------------------ pacientes
@clinica_requerida
def pacientes(request):
    q = request.GET.get('q', '').strip()
    lista = Paciente.objects.filter(clinica=request.clinica)
    if q:
        lista = lista.filter(Q(apellidos__icontains=q) | Q(nombres__icontains=q) | Q(dni__startswith=q))
    return render(request, 'web/pacientes.html', {'clinica': request.clinica, 'membresia': request.membresia,
                                                  'lista': lista.order_by('apellidos', 'nombres')[:100], 'q': q, 'seccion': 'pacientes'})


def _paciente(request, pk):
    return get_object_or_404(Paciente, pk=pk, clinica=request.clinica)


@clinica_requerida
def paciente(request, pk):
    p = _paciente(request, pk)
    return render(request, 'web/paciente.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'p': p, 'seccion': 'pacientes',
        'crea_presupuesto': request.membresia.rol in (Membresia.Rol.ADMIN, Membresia.Rol.DENTISTA),
        'invita': request.membresia.rol in (Membresia.Rol.ADMIN, Membresia.Rol.RECEPCION),
        'enlace_activacion': request.session.pop(f'enlace_{p.pk}', None),
        'citas': Cita.objects.filter(clinica=request.clinica, paciente=p).order_by('-inicio')[:8],
        'presupuestos': Presupuesto.objects.filter(clinica=request.clinica, paciente=p).order_by('-creado_en')})


# ------------------------------------------------------------------ odontograma
def _odontograma_actual(p):
    return Odontograma.objects.filter(paciente=p).order_by('-fecha', '-pk').first()


@clinica_requerida
def odontograma(request, pk):
    from . import odontograma_svg as ods
    if not request.clinica.tiene_modulo('odontograma'):
        return render(request, 'web/modulo_no_incluido.html', {'clinica': request.clinica, 'membresia': request.membresia,
                                                               'modulo': 'Odontograma', 'seccion': 'pacientes'}, status=403)
    p = _paciente(request, pk)
    od = _odontograma_actual(p)
    hall = list(Hallazgo.objects.filter(odontograma=od).select_related('condicion')) if od else []
    estados = ods.estados_desde_hallazgos((h.pieza_fdi, h.condicion.codigo, h.superficie) for h in hall)
    try:
        sel = int(request.GET.get('pieza', ''))
        if not (11 <= sel <= 48 and 1 <= sel % 10 <= 8 and sel // 10 in (1, 2, 3, 4)):
            raise ValueError
    except ValueError:
        sel = 16
    svg, links = ods.grafico(estados, sel, lambda n: f'?pieza={n}')
    de_pieza = [h for h in hall if h.pieza_fdi == sel]
    return render(request, 'web/odontograma.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'p': p, 'seccion': 'pacientes',
        'svg': svg, 'links': links, 'sel': sel, 'nombre_pieza': ods.nombre_pieza(sel),
        'pieza_svg': ods.pieza_grande(sel, estados), 'hallazgos': de_pieza,
        'condiciones': sorted(Condicion.objects.filter(codigo__in=list(ods.COND) + ['ausente']),
                              key=lambda c: (list(ods.COND) + ['ausente']).index(c.codigo)),
        'superficies': Hallazgo.Superficie.choices, 'leyenda': ods.COND})


@clinica_requerida
@require_POST
def odontograma_marcar(request, pk):
    p = _paciente(request, pk)
    if not request.membresia.rol in (Membresia.Rol.DENTISTA, Membresia.Rol.ADMIN):
        raise Http404
    from core.models import Profesional
    prof = Profesional.objects.filter(membresia=request.membresia).first()
    if prof is None:
        messages.error(request, 'Solo un dentista puede registrar hallazgos.')
        return redirect('web:odontograma', pk=p.pk)
    try:
        pieza = int(request.POST.get('pieza', ''))
        cond = Condicion.objects.get(codigo=request.POST.get('condicion', ''))
        sup = request.POST.get('superficie', 'completa')
        if sup not in dict(Hallazgo.Superficie.choices):
            raise ValueError
        h = Hallazgo(pieza_fdi=pieza, condicion=cond, superficie=sup)
        h.full_clean(exclude=['odontograma'])
    except Exception:
        messages.error(request, 'Datos inválidos para el hallazgo.')
        return redirect('web:odontograma', pk=p.pk)
    od = _odontograma_actual(p) or Odontograma.objects.create(paciente=p, profesional=prof, fecha=timezone.now())
    h.odontograma = od
    h.save()
    messages.success(request, f'Hallazgo registrado en la pieza {pieza}.')
    return redirect(reverse('web:odontograma', args=[p.pk]) + f'?pieza={pieza}')


# ------------------------------------------------------------------ presupuestos y plan de pago
@clinica_requerida
def presupuesto(request, pk):
    from presupuestos.models import Tratamiento
    pr = get_object_or_404(Presupuesto, pk=pk, clinica=request.clinica)
    plan = getattr(pr, 'plan_pago', None)
    edita = request.membresia.rol in (Membresia.Rol.ADMIN, Membresia.Rol.DENTISTA)
    return render(request, 'web/presupuesto.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'pr': pr, 'plan': plan,
        'cuotas': plan.cuotas.select_related('pago') if plan else [], 'items': pr.items.select_related('tratamiento'),
        'seccion': 'pacientes', 'hoy': timezone.localdate(), 'edita': edita,
        'catalogo': [t for t in Tratamiento.objects.filter(clinica=request.clinica) if t.cotizable] if edita else [],
        'versiones': pr.versiones.select_related('cerrada_por'), 'aviso': Presupuesto.AVISO,
        'puede_cobrar': request.clinica.tiene_modulo('cobros'), 'puede_plan': sp.puede_plan_de_pago(pr),
        'vigencia_dias': sp.VIGENCIA_DIAS})


@clinica_requerida
@require_POST
def plan_pago_crear(request, pk):
    pr = get_object_or_404(Presupuesto, pk=pk, clinica=request.clinica)
    if not request.clinica.tiene_modulo('cobros'):
        raise Http404
    if not sp.puede_plan_de_pago(pr):
        messages.error(request, 'El plan de pago se arma cuando el paciente aceptó el presupuesto y todos los '
                                'precios son fijos (sin rangos, "desde" ni "a evaluar").')
        return redirect('web:presupuesto', pk=pr.pk)
    try:
        prima = Decimal(request.POST.get('prima') or '0')
        n = int(request.POST.get('cuotas', '1'))
        vence = date.fromisoformat(request.POST.get('primer_vencimiento', ''))
        frec = request.POST.get('frecuencia', 'mensual')
        if frec not in dict(PlanPago.Frecuencia.choices) or not (1 <= n <= 60) or hasattr(pr, 'plan_pago'):
            raise ValueError
        with transaction.atomic():
            PlanPago.generar(pr, prima, n, vence, frec)
            if prima > 0:
                Pago.objects.create(presupuesto=pr, monto=prima, fecha=timezone.localdate(),
                                    metodo=request.POST.get('metodo_prima', 'efectivo')
                                    if request.POST.get('metodo_prima') in dict(Pago.Metodo.choices) else 'efectivo')
    except (ValueError, InvalidOperation, ValidationError):  # datos mal formados o prima fuera de rango
        messages.error(request, 'No se pudo crear el plan de pago. Revisa la prima, las cuotas y la fecha.')
    else:
        messages.success(request, 'Plan de pago creado.')
    return redirect('web:presupuesto', pk=pr.pk)


@clinica_requerida
@require_POST
def cuota_pagar(request, pk, cuota_id):
    pr = get_object_or_404(Presupuesto, pk=pk, clinica=request.clinica)
    if not request.clinica.tiene_modulo('cobros'):
        raise Http404
    cuota = get_object_or_404(Cuota, pk=cuota_id, plan__presupuesto=pr)
    metodo = request.POST.get('metodo', 'efectivo')
    if cuota.pagada or metodo not in dict(Pago.Metodo.choices):
        messages.error(request, 'Esa cuota ya está pagada o el medio de pago no es válido.')
    else:
        cuota.pago = Pago.objects.create(presupuesto=pr, monto=cuota.monto, fecha=timezone.localdate(), metodo=metodo)
        cuota.save(update_fields=['pago'])
        messages.success(request, f'Cuota {cuota.numero} registrada.')
    return redirect('web:presupuesto', pk=pr.pk)
