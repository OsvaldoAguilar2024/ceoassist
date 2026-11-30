from django.conf import settings
from django.db import models


class Ajuste(models.Model):
    """Valores internos (por ejemplo, las llaves de los avisos si no están en Variables). Igual que en AcompañApp."""
    clave = models.CharField(max_length=60, unique=True)
    valor = models.TextField()

    def __str__(self):
        return self.clave


class LlamadaIA(models.Model):
    """Cada llamada a la IA de respaldo: qué salió exactamente (para auditar), qué volvió y cuánto gastó.
    Como PreguntaIA de AcompañApp: lo que cae seguido a la IA se vuelve regla."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='llamadas_ia')
    enviado = models.TextField('texto exacto que salió a la IA')
    respuesta = models.TextField(blank=True)
    valida = models.BooleanField('la respuesta pasó las revisiones', default=False)
    modelo = models.CharField(max_length=80, blank=True)
    tokens = models.PositiveIntegerField(default=0)
    # frases | foto | lugar | ia | noticias | sin_noticias | wikipedia | clima | festivos | diccionario | wikidata | memoria | error
    fuente = models.CharField(max_length=20, blank=True, default='frases')
    creada = models.DateTimeField(auto_now_add=True)

    SIN_CUPO = ('reloj', 'divisas', 'clima', 'festivos', 'diccionario', 'wikidata', 'memoria', 'limite')  # no gastan IA: no cuentan en el cupo diario

    @classmethod
    def usos_hoy(cls, usuario):
        from django.utils import timezone
        return cls.objects.filter(usuario=usuario, creada__date=timezone.localdate()).exclude(fuente__in=cls.SIN_CUPO).count()

    class Meta:
        ordering = ['-creada']
        verbose_name = 'llamada a la IA'
        verbose_name_plural = 'llamadas a la IA'

    def __str__(self):
        return self.enviado[:80]
