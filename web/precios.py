"""Tratamientos y precios de la clínica, y armado del presupuesto (personal de la clínica)."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from clinico.models import Paciente
from core.models import Membresia
from presupuestos import servicios as sp
from presupuestos.models import Presupuesto, TipoPrecio, Tratamiento

from .acceso import clinica_requerida, exigir_rol

ROL = Membresia.Rol
EDITAN_PRECIOS = (ROL.ADMIN, ROL.DENTISTA)


def _monto(valor):
    valor = (valor or '').strip().replace(',', '')
    if not valor:
        return None
    try:
        return Decimal(valor).quantize(Decimal('0.01'))
    except InvalidOperation:
        raise ValidationError('Escribe los montos solo con números, por ejemplo 150 o 150.50.')


def _error(request, e):
    messages.error(request, ' '.join(e.messages) if hasattr(e, 'messages') else str(e))


# ------------------------------------------------------------------ catálogo
@clinica_requerida
def tratamientos(request):
    orden = {v: i for i, v in enumerate(Tratamiento.Categoria.values)}
    lista = sorted(Tratamiento.objects.filter(clinica=request.clinica), key=lambda t: (orden.get(t.categoria, 99), t.nombre))
    grupos = {}
    for t in lista:
        grupos.setdefault(t.get_categoria_display(), []).append(t)
    sin_precio = sum(1 for t in lista if t.tipo_precio == TipoPrecio.SIN_PRECIO and t.activo)
    return render(request, 'web/tratamientos.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'seccion': 'tratamientos',
        'grupos': grupos.items(), 'sin_precio': sin_precio,
        'puede_editar': request.membresia.rol in EDITAN_PRECIOS})


@clinica_requerida
def tratamiento_editar(request, pk=None):
    exigir_rol(request, *EDITAN_PRECIOS)
    t = get_object_or_404(Tratamiento, pk=pk, clinica=request.clinica) if pk else Tratamiento(clinica=request.clinica)
    if request.method == 'POST':
        try:
            tipo = request.POST.get('tipo_precio', '')
            if tipo not in TipoPrecio.values:
                raise ValidationError('Elige cómo se cobra.')
            precio = _monto(request.POST.get('precio'))
            precio_max = _monto(request.POST.get('precio_max')) if tipo == TipoPrecio.RANGO else None
            if tipo in (TipoPrecio.A_EVALUAR, TipoPrecio.SIN_PRECIO):
                precio = None
            otros = {'nombre': request.POST.get('nombre', '').strip()[:120],
                     'categoria': request.POST.get('categoria', t.categoria),
                     'unidad': request.POST.get('unidad', t.unidad),
                     'incluye_igv': request.POST.get('incluye_igv') == 'on',
                     'activo': request.POST.get('activo') == 'on'}
            if not otros['nombre']:
                raise ValidationError('Escribe el nombre del tratamiento.')
            if Tratamiento.objects.filter(clinica=request.clinica, nombre__iexact=otros['nombre']).exclude(pk=t.pk).exists():
                raise ValidationError('Ya existe un tratamiento con ese nombre.')
            sp.actualizar_precio(t, request.user, tipo, precio, precio_max, **otros)
        except ValidationError as e:
            _error(request, e)
        else:
            messages.success(request, f'Guardado: {t.nombre} · {t.texto_precio}.')
            return redirect('web:tratamientos')
    return render(request, 'web/tratamiento_form.html', {
        'clinica': request.clinica, 'membresia': request.membresia, 'seccion': 'tratamientos', 't': t,
        'tipos': TipoPrecio.choices, 'categorias': Tratamiento.Categoria.choices, 'unidades': Tratamiento.Unidad.choices,
        'cambios': t.cambios.select_related('usuario')[:20] if t.pk else []})


# ------------------------------------------------------------------ presupuesto
def _presupuesto(request, pk):
    return get_object_or_404(Presupuesto, pk=pk, clinica=request.clinica)


@clinica_requerida
@require_POST
def presupuesto_nuevo(request, paciente_id):
    exigir_rol(request, *EDITAN_PRECIOS)
    p = get_object_or_404(Paciente, pk=paciente_id, clinica=request.clinica)
    pr = Presupuesto.objects.create(clinica=request.clinica, paciente=p, creado_por=request.user)
    return redirect('web:presupuesto', pk=pr.pk)


@clinica_requerida
@require_POST
def presupuesto_item_agregar(request, pk):
    exigir_rol(request, *EDITAN_PRECIOS)
    pr = _presupuesto(request, pk)
    try:
        t = Tratamiento.objects.filter(clinica=request.clinica, pk=request.POST.get('tratamiento') or 0).first()
        if t is None:
            raise ValidationError('Elige un tratamiento del catálogo.')
        pieza = request.POST.get('pieza_fdi', '').strip()
        cantidad = int(request.POST.get('cantidad') or 1)
        if not 1 <= cantidad <= 99:
            raise ValidationError('La cantidad debe estar entre 1 y 99.')
        precio, precio_max = _monto(request.POST.get('precio')), _monto(request.POST.get('precio_max'))
        if precio is None and precio_max is not None:
            raise ValidationError('Para un rango propio indica también el mínimo.')
        sp.agregar_item(pr, t, cantidad, int(pieza) if pieza.isdigit() else None, precio, precio_max)
    except (ValidationError, ValueError) as e:
        _error(request, e if isinstance(e, ValidationError) else ValidationError('Revisa la pieza y la cantidad.'))
    return redirect('web:presupuesto', pk=pr.pk)


@clinica_requerida
@require_POST
def presupuesto_item_quitar(request, pk, item_id):
    exigir_rol(request, *EDITAN_PRECIOS)
    pr = _presupuesto(request, pk)
    try:
        sp.quitar_item(pr, item_id)
    except ValidationError as e:
        _error(request, e)
    return redirect('web:presupuesto', pk=pr.pk)


@clinica_requerida
@require_POST
def presupuesto_enviar(request, pk):
    exigir_rol(request, *EDITAN_PRECIOS)
    pr = _presupuesto(request, pk)
    try:
        dias = int(request.POST.get('dias') or sp.VIGENCIA_DIAS)
        if not 1 <= dias <= 180:
            raise ValidationError('La vigencia debe estar entre 1 y 180 días.')
        sp.enviar(pr, request.user, dias)
    except (ValidationError, ValueError) as e:
        _error(request, e if isinstance(e, ValidationError) else ValidationError('Vigencia no válida.'))
    else:
        if pr.paciente.usuario_id:
            messages.success(request, 'Listo: el paciente ya lo ve en su web y puede aceptarlo.')
        else:
            messages.success(request, 'Presupuesto listo. El paciente aún no tiene acceso a la web: invítalo desde su ficha '
                                      'o registra su firma en consulta.')
    return redirect('web:presupuesto', pk=pr.pk)


@clinica_requerida
@require_POST
def presupuesto_firma_consulta(request, pk):
    """El paciente aceptó en persona (firma en papel o en la tablet de la clínica)."""
    pr = _presupuesto(request, pk)
    try:
        sp.responder(pr, request.user, request.POST.get('acepta') == '1', Presupuesto.Aceptacion.CONSULTA)
    except ValidationError as e:
        _error(request, e)
    else:
        messages.success(request, 'Respuesta del paciente registrada.')
    return redirect('web:presupuesto', pk=pr.pk)


@clinica_requerida
@require_POST
def presupuesto_nueva_version(request, pk):
    exigir_rol(request, *EDITAN_PRECIOS)
    pr = _presupuesto(request, pk)
    try:
        sp.nueva_version(pr, request.user, request.POST.get('motivo'))
    except ValidationError as e:
        _error(request, e)
    else:
        messages.success(request, f'Versión {pr.version} en borrador. Ajusta y vuelve a enviarla: el paciente '
                                  'tendrá que aceptarla de nuevo.')
    return redirect('web:presupuesto', pk=pr.pk)
