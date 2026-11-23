from django.core.exceptions import ValidationError
from django.db import models

from clinico.models import Paciente, _pieza_fdi_valida
from core.models import Clinica


class Tratamiento(models.Model):
    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    nombre = models.CharField(max_length=120)
    precio = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['clinica', 'nombre'], name='uq_tratamiento')]

    def __str__(self):
        return self.nombre


class Presupuesto(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = 'borrador', 'Borrador'
        ENVIADO = 'enviado', 'Enviado'
        APROBADO = 'aprobado', 'Aprobado'
        RECHAZADO = 'rechazado', 'Rechazado'

    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    paciente = models.ForeignKey(Paciente, on_delete=models.PROTECT)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    creado_en = models.DateTimeField(auto_now_add=True)

    @property
    def total(self):
        return sum((i.subtotal for i in self.items.all()), 0)

    @property
    def pagado(self):
        return sum((p.monto for p in self.pagos.all()), 0)

    @property
    def saldo(self):
        return self.total - self.pagado

    def clean(self):
        if self.paciente_id and self.paciente.clinica_id != self.clinica_id:
            raise ValidationError('El paciente es de otra clínica.')


class PresupuestoItem(models.Model):
    presupuesto = models.ForeignKey(Presupuesto, on_delete=models.CASCADE, related_name='items')
    tratamiento = models.ForeignKey(Tratamiento, on_delete=models.PROTECT)
    pieza_fdi = models.PositiveSmallIntegerField(null=True, blank=True, validators=[_pieza_fdi_valida])
    cantidad = models.PositiveSmallIntegerField(default=1)
    precio = models.DecimalField(max_digits=10, decimal_places=2,
                                 help_text='Precio congelado al momento del presupuesto.')

    @property
    def subtotal(self):
        return self.precio * self.cantidad

    def clean(self):
        if self.tratamiento.clinica_id != self.presupuesto.clinica_id:
            raise ValidationError('El tratamiento es de otra clínica.')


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
