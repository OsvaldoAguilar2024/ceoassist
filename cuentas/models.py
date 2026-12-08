from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class GestorUsuarios(BaseUserManager):
    use_in_migrations = True

    def create_user(self, correo, password=None, **extra):
        if not correo:
            raise ValueError('El correo es obligatorio')
        u = self.model(correo=self.normalize_email(correo).lower(), **extra)
        if password:
            u.set_password(password)
        else:
            u.set_unusable_password()
        u.save(using=self._db)
        return u

    def create_superuser(self, correo, password=None, **extra):
        extra.setdefault('is_staff', True)
        extra.setdefault('is_superuser', True)
        return self.create_user(correo, password, **extra)

    def get_by_natural_key(self, correo):
        return self.get(correo__iexact=correo)


class Usuario(AbstractBaseUser, PermissionsMixin):
    """La persona que usa CEO Assistant: entra con su correo y contraseña."""
    correo = models.EmailField('correo', unique=True)
    nombre = models.CharField('nombre', max_length=120)
    celular = models.CharField('celular', max_length=20, blank=True)
    is_active = models.BooleanField('activo', default=True)
    is_staff = models.BooleanField('equipo CEO Assistant', default=False)
    creado = models.DateTimeField(default=timezone.now)
    zona_horaria = models.CharField('zona horaria', max_length=40, default='America/Bogota')
    moneda = models.CharField('moneda', max_length=3, default='COP')
    trato = models.CharField('cómo quieres que te diga la asistente', max_length=40, blank=True)
    salud_autorizada_en = models.DateTimeField('autorizó guardar datos de salud', null=True, blank=True)
    acepto_terminos_en = models.DateTimeField('aceptó términos y política de datos', null=True, blank=True)
    version_terminos = models.CharField('versión que aceptó', max_length=20, blank=True)

    objects = GestorUsuarios()
    USERNAME_FIELD = 'correo'
    EMAIL_FIELD = 'correo'
    REQUIRED_FIELDS = ['nombre']

    class Meta:
        verbose_name = 'usuario'
        verbose_name_plural = 'usuarios'

    def __str__(self):
        return f'{self.nombre} <{self.correo}>'

    @property
    def primer_nombre(self):
        return (self.nombre or self.correo).split()[0]
