"""Reglas de negocio de precios y presupuestos. Las vistas solo llaman a estas funciones."""
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import CambioPrecio, Presupuesto, PresupuestoItem, PresupuestoVersion, TipoPrecio, Tratamiento

VIGENCIA_DIAS = 30
E = Presupuesto.Estado


# ------------------------------------------------------------------ catálogo
def actualizar_precio(tratamiento, usuario, tipo, precio=None, precio_max=None, **otros):
    """Cambia cómo cobra la clínica un tratamiento y deja el cambio en la bitácora."""
    antes = tratamiento.texto_precio
    tratamiento.tipo_precio, tratamiento.precio, tratamiento.precio_max = tipo, precio, precio_max
    for campo, valor in otros.items():
        setattr(tratamiento, campo, valor)
    tratamiento.full_clean()
    with transaction.atomic():
        tratamiento.save()
        if tratamiento.texto_precio != antes:
            CambioPrecio.objects.create(tratamiento=tratamiento, usuario=usuario, antes=antes,
                                        despues=tratamiento.texto_precio)
    return tratamiento


# ------------------------------------------------------------------ presupuesto
def _solo_borrador(pr):
    if pr.estado != E.BORRADOR:
        raise ValidationError('Solo se edita un presupuesto en borrador. Crea una nueva versión para cambiarlo.')


def agregar_item(pr, tratamiento, cantidad=1, pieza_fdi=None, precio=None, precio_max=None):
    """Copia el precio del catálogo. El odontólogo puede poner un precio propio para este paciente:
    solo mínimo = precio fijo; mínimo y máximo = rango."""
    _solo_borrador(pr)
    if tratamiento.clinica_id != pr.clinica_id or not tratamiento.cotizable:
        raise ValidationError('Ese tratamiento no tiene precio en el catálogo de la clínica.')
    if precio is not None:
        tipo = TipoPrecio.RANGO if precio_max is not None else TipoPrecio.FIJO
    else:
        tipo, precio, precio_max = tratamiento.tipo_precio, tratamiento.precio, tratamiento.precio_max
    item = PresupuestoItem(presupuesto=pr, tratamiento=tratamiento, cantidad=cantidad, pieza_fdi=pieza_fdi,
                           tipo_precio=tipo, precio=precio, precio_max=precio_max)
    item.full_clean()
    item.save()
    return item


def quitar_item(pr, item_id):
    _solo_borrador(pr)
    pr.items.filter(pk=item_id).delete()


def enviar(pr, usuario, dias=VIGENCIA_DIAS):
    _solo_borrador(pr)
    if not pr.items.exists():
        raise ValidationError('Agrega al menos un tratamiento antes de enviarlo.')
    pr.estado, pr.enviado_en = E.ENVIADO, timezone.now()
    pr.vigencia_hasta = timezone.localdate() + timedelta(days=dias)
    pr.respondido_en = pr.respondido_por = None
    pr.aceptado_como = ''
    pr.save()


def responder(pr, usuario, acepta, como=Presupuesto.Aceptacion.PORTAL):
    """El paciente acepta o rechaza (en su web), o el personal registra que firmó en consulta."""
    if pr.estado != E.ENVIADO:
        raise ValidationError('Este presupuesto no está esperando respuesta.')
    if pr.vencido():
        raise ValidationError('El presupuesto venció. Pide a la clínica uno actualizado.')
    pr.estado = E.APROBADO if acepta else E.RECHAZADO
    pr.respondido_en, pr.respondido_por = timezone.now(), usuario
    pr.aceptado_como = como if acepta else ''
    pr.save()


def _foto(pr):
    return {'estado': pr.estado, 'total': str(pr.total), 'total_max': str(pr.total_max),
            'vigencia_hasta': pr.vigencia_hasta.isoformat() if pr.vigencia_hasta else None,
            'respondido_en': pr.respondido_en.isoformat() if pr.respondido_en else None,
            'aceptado_como': pr.aceptado_como,
            'items': [{'tratamiento': i.tratamiento.nombre, 'pieza': i.pieza_fdi, 'cantidad': i.cantidad,
                       'tipo': i.tipo_precio, 'precio': str(i.precio) if i.precio is not None else None,
                       'precio_max': str(i.precio_max) if i.precio_max is not None else None}
                      for i in pr.items.select_related('tratamiento')]}


def nueva_version(pr, usuario, motivo):
    """Para cambiar un presupuesto ya enviado o aceptado: se guarda la versión anterior con el motivo,
    vuelve a borrador y el paciente tendrá que aceptarlo de nuevo."""
    motivo = (motivo or '').strip()
    if not motivo:
        raise ValidationError('Escribe el motivo del cambio; el paciente lo verá.')
    if pr.estado == E.BORRADOR:
        raise ValidationError('El presupuesto aún está en borrador: edítalo directamente.')
    if hasattr(pr, 'plan_pago'):
        raise ValidationError('Este presupuesto ya tiene plan de pago. Ajusta los cobros antes de cambiarlo.')
    with transaction.atomic():
        PresupuestoVersion.objects.create(presupuesto=pr, version=pr.version, cerrada_por=usuario,
                                          motivo=motivo[:300], detalle=_foto(pr))
        pr.version += 1
        pr.estado = E.BORRADOR
        pr.vigencia_hasta = pr.enviado_en = pr.respondido_en = pr.respondido_por = None
        pr.aceptado_como = ''
        pr.save()


def puede_plan_de_pago(pr):
    """Un plan de pago reparte un monto cerrado: el paciente aceptó y todos los precios son fijos."""
    return pr.estado == E.APROBADO and pr.precio_cerrado and pr.total > Decimal('0')
