from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from clinico.models import Cita, Paciente
from core.models import Clinica, Profesional, Usuario

MODULO = 'perfil_resenas'


class ConfigPublicacion(models.Model):
    """Lo que el administrador de la clínica decide mostrar. Todo empieza apagado."""
    clinica = models.OneToOneField(Clinica, on_delete=models.CASCADE, related_name='publicacion')
    mostrar_cv = models.BooleanField('Mostrar el perfil profesional (CV) de los odontólogos', default=False)
    mostrar_resenas = models.BooleanField('Mostrar las reseñas de los pacientes', default=False)

    @classmethod
    def de(cls, clinica):
        return cls.objects.get_or_create(clinica=clinica)[0]


class PerfilProfesional(models.Model):
    profesional = models.OneToOneField(Profesional, on_delete=models.CASCADE, related_name='perfil')
    foto_url = models.URLField(blank=True)
    presentacion = models.TextField(max_length=500, blank=True)
    rne = models.CharField('N.° de Registro Nacional de Especialista', max_length=20, blank=True)
    anios_experiencia = models.PositiveSmallIntegerField(null=True, blank=True)
    idiomas = models.CharField(max_length=120, blank=True)
    # Consentimiento del odontólogo (Ley 29733): sin él, el CV no se publica aunque la clínica lo active.
    consentimiento_en = models.DateTimeField(null=True, blank=True)
    consentimiento_retirado_en = models.DateTimeField(null=True, blank=True)
    # Decisión del administrador para este odontólogo.
    mostrar_cv = models.BooleanField(default=True)
    mostrar_resenas = models.BooleanField(default=True)
    colegiatura_verificada_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL,
                                                   related_name='+')
    colegiatura_verificada_el = models.DateField(null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'perfiles profesionales'

    def __str__(self):
        return str(self.profesional)

    @classmethod
    def de(cls, profesional):
        return cls.objects.get_or_create(profesional=profesional)[0]

    @property
    def acepta_publicar(self):
        return self.consentimiento_en is not None

    def colegiatura_vigente(self, hoy=None):
        """La verificación se pide cada año."""
        hoy = hoy or timezone.localdate()
        return (self.colegiatura_verificada_el is not None and bool(self.profesional.colegiatura)
                and self.colegiatura_verificada_el >= hoy - timedelta(days=365))

    @property
    def titulo_especialidad(self):
        """'Especialista en …' solo con RNE; si no, la especialidad no se presenta como tal."""
        esp = self.profesional.especialidad
        if esp and self.rne:
            return f'Especialista en {esp}'
        return ''


class Formacion(models.Model):
    class Tipo(models.TextChoices):
        TITULO = 'titulo', 'Título profesional'
        ESPECIALIDAD = 'especialidad', 'Especialidad'
        MAESTRIA = 'maestria', 'Maestría'
        DOCTORADO = 'doctorado', 'Doctorado'
        DIPLOMADO = 'diplomado', 'Diplomado'
        CURSO = 'curso', 'Curso'

    perfil = models.ForeignKey(PerfilProfesional, on_delete=models.CASCADE, related_name='formacion')
    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    titulo = models.CharField(max_length=160)
    institucion = models.CharField(max_length=160)
    anio = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['-anio', 'pk']
        verbose_name_plural = 'formación'


ESTRELLAS = [MinValueValidator(1), MaxValueValidator(5)]


class Resena(models.Model):
    class Estado(models.TextChoices):
        PUBLICADA = 'publicada', 'Publicada'
        POR_REVISAR = 'por_revisar', 'Por revisar (filtro automático)'
        PRIVADA = 'privada', 'Solo para la clínica (sin autorización)'
        OCULTA = 'oculta', 'Oculta por moderación'
        RETIRADA = 'retirada', 'Retirada por el paciente'

    class Firma(models.TextChoices):
        INICIALES = 'iniciales', 'Con mis iniciales'
        ANONIMO = 'anonimo', 'Como "Paciente verificado"'

    DIAS_PARA_OPINAR = 30

    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    profesional = models.ForeignKey(Profesional, on_delete=models.CASCADE, related_name='resenas')
    paciente = models.ForeignKey(Paciente, on_delete=models.CASCADE)
    cita = models.OneToOneField(Cita, on_delete=models.CASCADE, related_name='resena')
    origen = models.CharField(max_length=6, default='web', editable=False,
                              help_text='Las reseñas solo se escriben desde la web o la app del paciente.')
    puntaje = models.PositiveSmallIntegerField(validators=ESTRELLAS)
    puntualidad = models.PositiveSmallIntegerField(null=True, blank=True, validators=ESTRELLAS)
    explicacion = models.PositiveSmallIntegerField(null=True, blank=True, validators=ESTRELLAS)
    trato = models.PositiveSmallIntegerField(null=True, blank=True, validators=ESTRELLAS)
    limpieza = models.PositiveSmallIntegerField(null=True, blank=True, validators=ESTRELLAS)
    comentario = models.TextField(max_length=600, blank=True)
    firma = models.CharField(max_length=10, choices=Firma.choices, default=Firma.INICIALES)
    autoriza_publicar = models.BooleanField(default=False)
    estado = models.CharField(max_length=12, choices=Estado.choices)
    motivo_filtro = models.CharField(max_length=200, blank=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    editada_en = models.DateTimeField(auto_now=True)
    respuesta = models.TextField(max_length=600, blank=True)
    respondida_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    respondida_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-creada_en']
        verbose_name = 'reseña'

    def __str__(self):
        return f'{self.puntaje}★ para {self.profesional} ({self.get_estado_display()})'

    def clean(self):
        c = self.cita
        if c.paciente_id != self.paciente_id or c.profesional_id != self.profesional_id or c.clinica_id != self.clinica_id:
            raise ValidationError('La reseña debe corresponder a una cita de este paciente con este odontólogo.')

    @property
    def nombre_publico(self):
        if self.firma == self.Firma.ANONIMO:
            return 'Paciente verificado'
        return f'{self.paciente.nombres.split()[0]} {self.paciente.apellidos[:1]}.'


class ResenaModeracion(models.Model):
    """Cada vez que alguien oculta, aprueba o restituye una reseña. Solo motivos de una lista cerrada:
    no se puede ocultar una reseña por ser negativa."""

    class Accion(models.TextChoices):
        OCULTAR = 'ocultar', 'Ocultar'
        APROBAR = 'aprobar', 'Aprobar (pasó el filtro automático)'
        RESTITUIR = 'restituir', 'Restituir'

    class Motivo(models.TextChoices):
        DATOS = 'datos', 'Contiene datos personales o de salud'
        OFENSIVO = 'ofensivo', 'Insultos o lenguaje ofensivo'
        SPAM = 'spam', 'Spam o publicidad'
        NO_RELACIONADO = 'no_relacionado', 'No trata sobre la atención'
        DUPLICADA = 'duplicada', 'Duplicada'

    class Nivel(models.TextChoices):
        CLINICA = 'clinica', 'Clínica'
        PLATAFORMA = 'plataforma', 'Plataforma'

    resena = models.ForeignKey(Resena, on_delete=models.CASCADE, related_name='moderaciones')
    accion = models.CharField(max_length=10, choices=Accion.choices)
    motivo = models.CharField(max_length=15, choices=Motivo.choices, blank=True)
    nivel = models.CharField(max_length=10, choices=Nivel.choices)
    usuario = models.ForeignKey(Usuario, null=True, on_delete=models.SET_NULL, related_name='+')
    nota = models.CharField(max_length=300, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)
    paciente_avisado = models.BooleanField(default=False,
                                           help_text='Pendiente hasta conectar el envío por correo o WhatsApp.')

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'moderación de reseña'
        verbose_name_plural = 'moderaciones de reseñas'


class ResenaReporte(models.Model):
    """Botón "Reportar" de la página pública: lo atiende la plataforma."""

    class Estado(models.TextChoices):
        ABIERTO = 'abierto', 'Abierto'
        RESUELTO = 'resuelto', 'Resuelto'

    resena = models.ForeignKey(Resena, on_delete=models.CASCADE, related_name='reportes')
    motivo = models.CharField(max_length=15, choices=ResenaModeracion.Motivo.choices)
    detalle = models.CharField(max_length=300, blank=True)
    reportado_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ABIERTO)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-creado_en']
        verbose_name = 'reporte de reseña'
        verbose_name_plural = 'reportes de reseñas'
