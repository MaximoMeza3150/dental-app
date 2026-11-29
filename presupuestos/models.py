from django.core.exceptions import ValidationError
from django.db import models

from clinico.models import Paciente, _pieza_fdi_valida
from core.models import Clinica, Usuario


class TipoPrecio(models.TextChoices):
    SIN_PRECIO = 'sin_precio', 'Sin precio aún'
    FIJO = 'fijo', 'Precio fijo'
    DESDE = 'desde', 'Desde'
    RANGO = 'rango', 'Rango (mínimo – máximo)'
    A_EVALUAR = 'a_evaluar', 'A evaluar'


def validar_precio(tipo, precio, precio_max):
    """Reglas comunes al catálogo y a cada ítem del presupuesto."""
    if tipo in (TipoPrecio.FIJO, TipoPrecio.DESDE):
        if precio is None or precio <= 0:
            raise ValidationError('Indica un precio mayor que cero.')
        if precio_max is not None:
            raise ValidationError('El precio máximo solo se usa en un rango.')
    elif tipo == TipoPrecio.RANGO:
        if precio is None or precio_max is None or precio <= 0:
            raise ValidationError('Un rango necesita precio mínimo y máximo.')
        if precio_max <= precio:
            raise ValidationError('El máximo debe ser mayor que el mínimo.')
    elif precio is not None or precio_max is not None:
        raise ValidationError('Este tipo de precio no lleva monto.')


def texto_precio(tipo, precio, precio_max):
    def s(x):
        return f'S/ {x:,.2f}'.replace('.00', '')
    return {TipoPrecio.FIJO: lambda: s(precio), TipoPrecio.DESDE: lambda: f'desde {s(precio)}',
            TipoPrecio.RANGO: lambda: f'{s(precio)} – {s(precio_max)}', TipoPrecio.A_EVALUAR: lambda: 'A evaluar',
            }.get(tipo, lambda: 'Sin precio aún')()


class Tratamiento(models.Model):
    """Catálogo de la clínica. La app no sugiere precios: los pone la clínica (administrador u odontólogo)."""

    class Categoria(models.TextChoices):
        DIAGNOSTICO = 'diagnostico', 'Diagnóstico'
        PREVENCION = 'prevencion', 'Prevención'
        OPERATORIA = 'operatoria', 'Operatoria'
        ENDODONCIA = 'endodoncia', 'Endodoncia'
        CIRUGIA = 'cirugia', 'Cirugía'
        ORTODONCIA = 'ortodoncia', 'Ortodoncia'
        PROTESIS = 'protesis', 'Prótesis fija'
        IMPLANTES = 'implantes', 'Implantes'
        ESTETICA = 'estetica', 'Estética'
        OTROS = 'otros', 'Otros'

    class Unidad(models.TextChoices):
        PIEZA = 'pieza', 'por pieza'
        CARA = 'cara', 'por cara'
        ARCADA = 'arcada', 'por arcada'
        SESION = 'sesion', 'por sesión'
        CONSULTA = 'consulta', 'por consulta'
        MES = 'mes', 'por mes'
        TRATAMIENTO = 'tratamiento', 'por tratamiento'

    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    nombre = models.CharField(max_length=120)
    categoria = models.CharField(max_length=12, choices=Categoria.choices, default=Categoria.OTROS)
    unidad = models.CharField(max_length=12, choices=Unidad.choices, default=Unidad.TRATAMIENTO)
    tipo_precio = models.CharField(max_length=10, choices=TipoPrecio.choices, default=TipoPrecio.SIN_PRECIO)
    precio = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                 help_text='Precio fijo, precio "desde" o mínimo del rango.')
    precio_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    incluye_igv = models.BooleanField(default=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['clinica', 'nombre'], name='uq_tratamiento')]
        ordering = ['categoria', 'nombre']

    def __str__(self):
        return self.nombre

    def clean(self):
        validar_precio(self.tipo_precio, self.precio, self.precio_max)

    @property
    def texto_precio(self):
        return texto_precio(self.tipo_precio, self.precio, self.precio_max)

    @property
    def cotizable(self):
        """Solo se puede poner en un presupuesto si la clínica ya le definió cómo cobra."""
        return self.activo and self.tipo_precio != TipoPrecio.SIN_PRECIO


class CambioPrecio(models.Model):
    """Bitácora: quién cambió qué precio y cuándo."""
    tratamiento = models.ForeignKey(Tratamiento, on_delete=models.CASCADE, related_name='cambios')
    usuario = models.ForeignKey(Usuario, null=True, on_delete=models.SET_NULL)
    fecha = models.DateTimeField(auto_now_add=True)
    antes = models.CharField(max_length=80)
    despues = models.CharField(max_length=80)

    class Meta:
        ordering = ['-fecha', '-pk']


class Presupuesto(models.Model):
    """Cotización para el paciente. Los montos son estimados: si algo cambia se crea una nueva versión
    y el paciente vuelve a aceptarla antes de seguir."""

    class Estado(models.TextChoices):
        BORRADOR = 'borrador', 'Borrador'
        ENVIADO = 'enviado', 'Esperando respuesta del paciente'
        APROBADO = 'aprobado', 'Aceptado por el paciente'
        RECHAZADO = 'rechazado', 'Rechazado por el paciente'

    class Aceptacion(models.TextChoices):
        PORTAL = 'portal', 'En la web del paciente'
        CONSULTA = 'consulta', 'Firmado en consulta'

    AVISO = ('Precios estimados. El monto final puede cambiar según el diagnóstico y el tratamiento que se '
             'realice; cualquier cambio se le informará antes de hacerlo.')

    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    paciente = models.ForeignKey(Paciente, on_delete=models.PROTECT)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    version = models.PositiveSmallIntegerField(default=1)
    vigencia_hasta = models.DateField(null=True, blank=True)
    enviado_en = models.DateTimeField(null=True, blank=True)
    respondido_en = models.DateTimeField(null=True, blank=True)
    respondido_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    aceptado_como = models.CharField(max_length=10, choices=Aceptacion.choices, blank=True)

    @property
    def total(self):
        """Total mínimo estimado (los ítems "a evaluar" no suman)."""
        return sum((i.subtotal for i in self.items.all()), 0)

    @property
    def total_max(self):
        return sum((i.subtotal_max for i in self.items.all()), 0)

    @property
    def es_rango(self):
        return self.total_max > self.total

    @property
    def tiene_a_evaluar(self):
        return any(i.tipo_precio == TipoPrecio.A_EVALUAR for i in self.items.all())

    @property
    def tiene_desde(self):
        return any(i.tipo_precio == TipoPrecio.DESDE for i in self.items.all())

    @property
    def precio_cerrado(self):
        """Todos los ítems con precio fijo: requisito para armar un plan de pago."""
        items = list(self.items.all())
        return bool(items) and all(i.tipo_precio == TipoPrecio.FIJO for i in items)

    @property
    def pagado(self):
        return sum((p.monto for p in self.pagos.all()), 0)

    @property
    def saldo(self):
        return self.total - self.pagado

    def vencido(self, hoy=None):
        from django.utils import timezone
        hoy = hoy or timezone.localdate()
        return self.estado == self.Estado.ENVIADO and self.vigencia_hasta is not None and self.vigencia_hasta < hoy

    def clean(self):
        if self.paciente_id and self.paciente.clinica_id != self.clinica_id:
            raise ValidationError('El paciente es de otra clínica.')


class PresupuestoItem(models.Model):
    presupuesto = models.ForeignKey(Presupuesto, on_delete=models.CASCADE, related_name='items')
    tratamiento = models.ForeignKey(Tratamiento, on_delete=models.PROTECT)
    pieza_fdi = models.PositiveSmallIntegerField(null=True, blank=True, validators=[_pieza_fdi_valida])
    cantidad = models.PositiveSmallIntegerField(default=1)
    tipo_precio = models.CharField(max_length=10, choices=TipoPrecio.choices, default=TipoPrecio.FIJO)
    precio = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                 help_text='Precio congelado al momento del presupuesto (mínimo si es rango).')
    precio_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    @property
    def subtotal(self):
        return (self.precio or 0) * self.cantidad

    @property
    def subtotal_max(self):
        return (self.precio_max or self.precio or 0) * self.cantidad

    @property
    def texto_precio(self):
        return texto_precio(self.tipo_precio, self.precio, self.precio_max)

    def clean(self):
        if self.tratamiento.clinica_id != self.presupuesto.clinica_id:
            raise ValidationError('El tratamiento es de otra clínica.')
        if self.tipo_precio == TipoPrecio.SIN_PRECIO:
            raise ValidationError('El tratamiento todavía no tiene precio en el catálogo.')
        validar_precio(self.tipo_precio, self.precio, self.precio_max)


class PresupuestoVersion(models.Model):
    """Foto de una versión anterior del presupuesto: qué se cotizó, qué respondió el paciente y por qué cambió."""
    presupuesto = models.ForeignKey(Presupuesto, on_delete=models.CASCADE, related_name='versiones')
    version = models.PositiveSmallIntegerField()
    cerrada_en = models.DateTimeField(auto_now_add=True)
    cerrada_por = models.ForeignKey(Usuario, null=True, on_delete=models.SET_NULL, related_name='+')
    motivo = models.CharField(max_length=300)
    detalle = models.JSONField()

    class Meta:
        ordering = ['-version']
        constraints = [models.UniqueConstraint(fields=['presupuesto', 'version'], name='uq_presupuesto_version')]


class Pago(models.Model):
    class Metodo(models.TextChoices):
        EFECTIVO = 'efectivo', 'Efectivo'
        TARJETA = 'tarjeta', 'Tarjeta'
        TRANSFERENCIA = 'transferencia', 'Transferencia'
        YAPE_PLIN = 'yape_plin', 'Yape o Plin'

    presupuesto = models.ForeignKey(Presupuesto, on_delete=models.PROTECT, related_name='pagos')
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    fecha = models.DateField()
    metodo = models.CharField(max_length=14, choices=Metodo.choices)


class PlanPago(models.Model):
    """Plan de pago de un presupuesto aprobado: prima + cuotas con fecha de vencimiento."""

    class Frecuencia(models.TextChoices):
        SEMANAL = 'semanal', 'Semanal'
        QUINCENAL = 'quincenal', 'Quincenal'
        MENSUAL = 'mensual', 'Mensual'

    presupuesto = models.OneToOneField(Presupuesto, on_delete=models.CASCADE, related_name='plan_pago')
    prima = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    frecuencia = models.CharField(max_length=10, choices=Frecuencia.choices, default=Frecuencia.MENSUAL)
    creado_en = models.DateTimeField(auto_now_add=True)

    def clean(self):
        if self.prima < 0 or self.prima > self.presupuesto.total:
            raise ValidationError('La prima debe estar entre 0 y el total del presupuesto.')

    @property
    def total_cuotas(self):
        return sum((c.monto for c in self.cuotas.all()), 0)

    @classmethod
    def generar(cls, presupuesto, prima, n_cuotas, primer_vencimiento, frecuencia='mensual'):
        """Crea el plan repartiendo (total - prima) en n cuotas; la última absorbe el redondeo."""
        from datetime import timedelta
        from decimal import Decimal, ROUND_DOWN

        if n_cuotas < 1:
            raise ValidationError('Debe haber al menos una cuota.')
        prima = Decimal(prima)
        saldo = presupuesto.total - prima
        if prima < 0 or saldo < 0:
            raise ValidationError('La prima debe estar entre 0 y el total del presupuesto.')
        plan = cls.objects.create(presupuesto=presupuesto, prima=prima, frecuencia=frecuencia)
        base = (saldo / n_cuotas).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
        paso = {'semanal': 7, 'quincenal': 15}.get(frecuencia)
        for i in range(1, n_cuotas + 1):
            monto = base if i < n_cuotas else saldo - base * (n_cuotas - 1)
            if paso:
                vence = primer_vencimiento + timedelta(days=paso * (i - 1))
            else:
                m = primer_vencimiento.month - 1 + (i - 1)
                y, mes = primer_vencimiento.year + m // 12, m % 12 + 1
                dia = min(primer_vencimiento.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28,
                                                  31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mes - 1])
                vence = primer_vencimiento.replace(year=y, month=mes, day=dia)
            Cuota.objects.create(plan=plan, numero=i, vence_el=vence, monto=monto)
        return plan


class Cuota(models.Model):
    plan = models.ForeignKey(PlanPago, on_delete=models.CASCADE, related_name='cuotas')
    numero = models.PositiveSmallIntegerField()
    vence_el = models.DateField()
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    pago = models.OneToOneField('Pago', null=True, blank=True, on_delete=models.SET_NULL, related_name='cuota')

    class Meta:
        ordering = ['numero']
        constraints = [models.UniqueConstraint(fields=['plan', 'numero'], name='uq_cuota_numero')]

    @property
    def pagada(self):
        return self.pago_id is not None
