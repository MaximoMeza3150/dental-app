from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


class Pais(models.Model):
    iso = models.CharField(max_length=2, unique=True)
    nombre = models.CharField(max_length=80)

    class Meta:
        verbose_name_plural = 'países'

    def __str__(self):
        return self.nombre


class Modulo(models.Model):
    codigo = models.SlugField(max_length=40, unique=True)
    nombre = models.CharField(max_length=80)

    def __str__(self):
        return self.nombre


class Plan(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    precio_mensual = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    max_profesionales = models.PositiveIntegerField(default=1)
    modulos = models.ManyToManyField(Modulo, through='PlanModulo', blank=True)

    def __str__(self):
        return self.nombre


class PlanModulo(models.Model):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE)
    modulo = models.ForeignKey(Modulo, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['plan', 'modulo'], name='uq_plan_modulo')]


codigo_validator = RegexValidator(r'^\d{6}$', 'El código debe tener exactamente 6 dígitos.')


class Clinica(models.Model):
    class Estado(models.TextChoices):
        PRUEBA = 'prueba', 'En prueba'
        ACTIVA = 'activa', 'Activa'
        GRACIA = 'gracia', 'En gracia'
        SUSPENDIDA = 'suspendida', 'Suspendida'
        CANCELADA = 'cancelada', 'Cancelada'

    pais = models.ForeignKey(Pais, on_delete=models.PROTECT)
    codigo = models.CharField(max_length=6, validators=[codigo_validator],
                              help_text='6 dígitos: 2 de departamento (INEI) + 4 de secuencia.')
    nombre = models.CharField(max_length=120)
    logo_url = models.URLField(blank=True)
    slug_publico = models.SlugField(max_length=60, unique=True, null=True, blank=True,
                                    help_text='Dirección de la página pública de la clínica (/c/<slug>/). '
                                              'Vacío = sin página pública. No usa el código de ingreso.')
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PRUEBA)
    creada_en = models.DateTimeField(auto_now_add=True)
    modulos_extra = models.ManyToManyField(Modulo, through='ClinicaModulo', blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['pais', 'codigo'], name='uq_clinica_pais_codigo')]

    def __str__(self):
        return f'{self.nombre} ({self.codigo})'

    def puede_ingresar(self):
        return self.estado in (self.Estado.PRUEBA, self.Estado.ACTIVA, self.Estado.GRACIA)

    def tiene_modulo(self, codigo, hoy=None):
        """Decisión de acceso a un módulo: la toma el servidor, no la pantalla."""
        if not self.puede_ingresar():
            return False
        hoy = hoy or timezone.localdate()
        manual = self.clinicamodulo_set.filter(modulo__codigo=codigo)
        if manual.exists():
            return manual.filter(models.Q(vence_el__isnull=True) | models.Q(vence_el__gte=hoy)).exists()
        return PlanModulo.objects.filter(plan=self.plan, modulo__codigo=codigo).exists()


class ClinicaModulo(models.Model):
    """Módulos que el administrador habilita a mano (o por promoción) para una clínica."""

    class Origen(models.TextChoices):
        MANUAL = 'manual', 'Manual'
        PROMOCION = 'promocion', 'Promoción'

    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    modulo = models.ForeignKey(Modulo, on_delete=models.CASCADE)
    origen = models.CharField(max_length=10, choices=Origen.choices, default=Origen.MANUAL)
    vence_el = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['clinica', 'modulo'], name='uq_clinica_modulo')]


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError('El correo es obligatorio')
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault('is_staff', True)
        extra.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra)


class Usuario(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    nombre = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UsuarioManager()
    USERNAME_FIELD = 'email'

    def __str__(self):
        return self.email


class Membresia(models.Model):
    """Acceso por invitación: un usuario solo ingresa a una clínica si su membresía está activa."""

    class Rol(models.TextChoices):
        ADMIN = 'admin', 'Administrador'
        DENTISTA = 'dentista', 'Dentista'
        RECEPCION = 'recepcion', 'Recepción'
        PACIENTE = 'paciente', 'Paciente'

    class Estado(models.TextChoices):
        INVITADO = 'invitado', 'Invitado'
        ACTIVO = 'activo', 'Activo'
        SUSPENDIDO = 'suspendido', 'Suspendido'

    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE)
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='membresias')
    rol = models.CharField(max_length=10, choices=Rol.choices)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.INVITADO)
    habilitado_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name='+')
    habilitado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['clinica', 'usuario'], name='uq_membresia')]

    def __str__(self):
        return f'{self.usuario} en {self.clinica} ({self.rol})'

    @property
    def es_personal(self):
        return self.rol in (self.Rol.ADMIN, self.Rol.DENTISTA, self.Rol.RECEPCION)

    @classmethod
    def acceso(cls, clinica, email):
        """Devuelve la membresía activa de ese correo en la clínica, o None."""
        if not clinica.puede_ingresar():
            return None
        return cls.objects.filter(clinica=clinica, usuario__email=email.lower(),
                                  estado=cls.Estado.ACTIVO).first()


class Profesional(models.Model):
    membresia = models.OneToOneField(Membresia, on_delete=models.CASCADE)
    colegiatura = models.CharField(max_length=20, blank=True)
    especialidad = models.CharField(max_length=80, blank=True)

    class Meta:
        verbose_name_plural = 'profesionales'

    @property
    def clinica(self):
        return self.membresia.clinica

    def clean(self):
        if self.membresia_id and self.membresia.rol != Membresia.Rol.DENTISTA:
            raise ValidationError('Solo una membresía con rol dentista puede ser profesional.')

    def __str__(self):
        return self.membresia.usuario.nombre or self.membresia.usuario.email
