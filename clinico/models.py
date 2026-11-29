from django.core.exceptions import ValidationError
from django.db import models

from core.models import Clinica, Profesional, Usuario


class Paciente(models.Model):
    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    dni = models.CharField(max_length=15)
    nombres = models.CharField(max_length=80)
    apellidos = models.CharField(max_length=80)
    nacimiento = models.DateField(null=True, blank=True)
    telefono = models.CharField(max_length=20, blank=True)
    alergias = models.TextField(blank=True)
    email = models.EmailField(blank=True)
    usuario = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='pacientes',
                                help_text='Cuenta con la que el paciente entra al portal de esta clínica.')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['clinica', 'dni'], name='uq_paciente_dni'),
                       models.UniqueConstraint(fields=['clinica', 'usuario'], name='uq_paciente_usuario',
                                               condition=models.Q(usuario__isnull=False))]

    def __str__(self):
        return f'{self.apellidos}, {self.nombres}'


def _misma_clinica(clinica_id, *objetos):
    for o in objetos:
        if o is not None and o.clinica.pk != clinica_id:
            raise ValidationError('Los datos deben pertenecer a la misma clínica.')


class Cita(models.Model):
    class Estado(models.TextChoices):
        POR_CONFIRMAR = 'por_confirmar', 'Por confirmar'
        CONFIRMADA = 'confirmada', 'Confirmada'
        ATENDIDA = 'atendida', 'Atendida'
        CANCELADA = 'cancelada', 'Cancelada'
        NO_ASISTIO = 'no_asistio', 'No asistió'

    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    paciente = models.ForeignKey(Paciente, on_delete=models.PROTECT)
    profesional = models.ForeignKey(Profesional, on_delete=models.PROTECT)
    inicio = models.DateTimeField()
    fin = models.DateTimeField()
    estado = models.CharField(max_length=14, choices=Estado.choices, default=Estado.POR_CONFIRMAR)
    motivo = models.CharField(max_length=160, blank=True)

    class Meta:
        indexes = [models.Index(fields=['clinica', 'profesional', 'inicio'])]

    def clean(self):
        if self.fin and self.inicio and self.fin <= self.inicio:
            raise ValidationError('La cita debe terminar después de empezar.')
        if self.clinica_id and self.paciente_id and self.profesional_id:
            _misma_clinica(self.clinica_id, self.paciente, self.profesional)


class Evolucion(models.Model):
    """Nota de la historia clínica: una por atención."""
    paciente = models.ForeignKey(Paciente, on_delete=models.CASCADE)
    cita = models.ForeignKey(Cita, null=True, blank=True, on_delete=models.SET_NULL)
    profesional = models.ForeignKey(Profesional, on_delete=models.PROTECT)
    fecha = models.DateTimeField()
    nota = models.TextField()

    class Meta:
        verbose_name_plural = 'evoluciones'

    def clean(self):
        _misma_clinica(self.paciente.clinica_id, self.profesional, self.cita)


class Condicion(models.Model):
    """Catálogo de condiciones del odontograma (caries, obturado, ausente...)."""
    codigo = models.SlugField(max_length=30, unique=True)
    nombre = models.CharField(max_length=60)

    class Meta:
        verbose_name_plural = 'condiciones'

    def __str__(self):
        return self.nombre


class Odontograma(models.Model):
    paciente = models.ForeignKey(Paciente, on_delete=models.CASCADE)
    profesional = models.ForeignKey(Profesional, on_delete=models.PROTECT)
    fecha = models.DateTimeField()

    def clean(self):
        _misma_clinica(self.paciente.clinica_id, self.profesional)


def _pieza_fdi_valida(valor):
    cuadrante, diente = divmod(valor, 10)
    permanente = cuadrante in (1, 2, 3, 4) and 1 <= diente <= 8
    temporal = cuadrante in (5, 6, 7, 8) and 1 <= diente <= 5
    if not (permanente or temporal):
        raise ValidationError('Pieza dental inválida (notación FDI).')


class Hallazgo(models.Model):
    class Superficie(models.TextChoices):
        COMPLETA = 'completa', 'Pieza completa'
        MESIAL = 'mesial', 'Mesial'
        DISTAL = 'distal', 'Distal'
        VESTIBULAR = 'vestibular', 'Vestibular'
        LINGUAL = 'lingual', 'Lingual o palatina'
        OCLUSAL = 'oclusal', 'Oclusal o incisal'

    odontograma = models.ForeignKey(Odontograma, on_delete=models.CASCADE)
    condicion = models.ForeignKey(Condicion, on_delete=models.PROTECT)
    pieza_fdi = models.PositiveSmallIntegerField(validators=[_pieza_fdi_valida])
    superficie = models.CharField(max_length=10, choices=Superficie.choices, default=Superficie.COMPLETA)
