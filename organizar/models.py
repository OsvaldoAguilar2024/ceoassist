"""Todo lo que la persona organiza. Un solo modelo Registro para lo que tiene fecha (especificación v2), así el reloj
de avisos, el calendario y las consultas recorren una sola tabla. Contacto, Cosa y Aviso vienen de AcompañApp."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


def zona(usuario):
    try:
        return ZoneInfo(usuario.zona_horaria or settings.TIME_ZONE)
    except Exception:
        return ZoneInfo(settings.TIME_ZONE)


class Contacto(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='contactos')
    nombre = models.CharField('nombre', max_length=80)
    apodos = models.CharField('apodos o cómo le dices', max_length=160, blank=True, help_text='Separados por coma: mamá, la mona')
    relacion = models.CharField('quién es', max_length=60, blank=True, help_text='Por ejemplo: mi hermano, mi socia')
    telefono = models.CharField('celular', max_length=20, blank=True)
    cumpleanos = models.DateField('cumpleaños', null=True, blank=True)
    notas = models.TextField('notas', blank=True, help_text='Gustos, talla, alergias, ideas de regalo…')
    por_clasificar = models.BooleanField('contacto rápido por clasificar', default=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    def nombres(self):
        lista = [self.nombre, self.nombre.split()[0]] + [a.strip() for a in self.apodos.split(',') if a.strip()]
        return list(dict.fromkeys(lista))

    @property
    def iniciales(self):
        return ''.join(p[0] for p in self.nombre.split()[:2]).upper()


class Registro(models.Model):
    TIPOS = [('cita', 'Cita'), ('tarea', 'Tarea'), ('pago', 'Pago'), ('cumpleanos', 'Cumpleaños'),
             ('medicamento', 'Medicamento'), ('dato', 'Dato')]
    ORIGENES = [('reglas', 'Reglas'), ('ia', 'IA de respaldo'), ('manual', 'Manual'), ('externo', 'Calendario conectado')]
    AVISO_POR_TIPO = {'pago': 1440, 'cita': 60, 'cumpleanos': 10080, 'medicamento': 0, 'tarea': 0, 'dato': 0}
    ICONO = {'cita': 'calendario', 'tarea': 'check', 'pago': 'billete', 'cumpleanos': 'regalo', 'medicamento': 'pastilla', 'dato': 'nota'}
    COLOR = {'cita': 'blue', 'tarea': 'slate', 'pago': 'amber', 'cumpleanos': 'pink', 'medicamento': 'emerald', 'dato': 'gray'}

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='registros')
    tipo = models.CharField(max_length=12, choices=TIPOS, default='tarea')
    titulo = models.CharField('qué es', max_length=160)
    nota = models.TextField('nota', blank=True)
    inicio = models.DateTimeField('fecha y hora', null=True, blank=True, help_text='Vacío = sin fecha todavía')
    todo_el_dia = models.BooleanField('todo el día', default=False)
    hora_aproximada = models.BooleanField('hora aproximada', default=False)
    repeticion = models.CharField('repetición (RRULE)', max_length=200, blank=True)
    aviso_antes = models.PositiveIntegerField('avisar antes (minutos)', default=0)
    avisar = models.BooleanField('avisar en el celular', default=True)
    fecha_limite = models.DateField('fecha límite', null=True, blank=True)
    monto = models.DecimalField('monto', max_digits=14, decimal_places=2, null=True, blank=True)
    concepto = models.CharField('concepto de gasto', max_length=14, blank=True, help_text='En qué se va la plata: servicios, salud, mercado…')
    bolsillo = models.ForeignKey('Bolsillo', null=True, blank=True, on_delete=models.SET_NULL, related_name='registros')
    viaje = models.ForeignKey('Viaje', null=True, blank=True, on_delete=models.SET_NULL, related_name='registros')
    personas = models.ManyToManyField(Contacto, blank=True, related_name='registros')
    hecho_en = models.DateTimeField('hecho', null=True, blank=True)
    frase_original = models.TextField('lo que dijo la persona', blank=True)
    calendario = models.ForeignKey('Calendario', null=True, blank=True, on_delete=models.CASCADE, related_name='registros')
    uid_externo = models.CharField('identificador en el calendario de origen', max_length=200, blank=True)
    origen = models.CharField(max_length=8, choices=ORIGENES, default='manual')
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['inicio', 'creado']
        indexes = [models.Index(fields=['usuario', 'tipo']), models.Index(fields=['usuario', 'inicio'])]
        constraints = [models.UniqueConstraint(fields=['calendario', 'uid_externo'], condition=~models.Q(uid_externo=''),
                                               name='registro_unico_por_calendario')]

    def __str__(self):
        return self.titulo

    def clean(self):
        if self.repeticion:
            try:
                rrulestr(self.repeticion, dtstart=datetime(2026, 1, 1))
            except Exception:
                raise ValidationError({'repeticion': 'La repetición no es válida.'})
        if self.repeticion and not self.inicio:
            raise ValidationError({'inicio': 'Para repetir hace falta una primera fecha.'})

    # ---------- Ocurrencias ----------
    def _local(self):
        tz = zona(self.usuario)
        return timezone.localtime(self.inicio, tz).replace(tzinfo=None), tz

    def ocurrencias(self, desde, hasta):
        """Fechas y horas (con zona) de cada vez que ocurre entre desde y hasta (datetimes con zona)."""
        if not self.inicio:
            return []
        if not self.repeticion:
            return [self.inicio] if desde <= self.inicio < hasta else []
        base, tz = self._local()
        try:
            regla = rrulestr(self.repeticion, dtstart=base)
        except Exception:
            return [self.inicio] if desde <= self.inicio < hasta else []
        d = timezone.localtime(desde, tz).replace(tzinfo=None)
        h = timezone.localtime(hasta, tz).replace(tzinfo=None)
        return [x.replace(tzinfo=tz) for x in regla.between(d - timedelta(seconds=1), h, inc=True) if d <= x < h][:500]

    def proxima(self, desde=None):
        desde = desde or timezone.now()
        if self.todo_el_dia:
            desde = desde - timedelta(hours=23, minutes=59)
        if not self.inicio:
            return None
        if not self.repeticion:
            return self.inicio if self.inicio >= desde else None
        base, tz = self._local()
        try:
            x = rrulestr(self.repeticion, dtstart=base).after(timezone.localtime(desde, tz).replace(tzinfo=None), inc=True)
        except Exception:
            return None
        return x.replace(tzinfo=tz) if x else None

    def momento_aviso(self, ocurrencia):
        """Cuándo se avisa "a la hora": los de todo el día, a las 8 de la mañana."""
        if self.todo_el_dia:
            tz = zona(self.usuario)
            return datetime.combine(timezone.localtime(ocurrencia, tz).date(), time(8, 0), tzinfo=tz)
        return ocurrencia

    @property
    def icono(self):
        return self.ICONO.get(self.tipo, 'nota')

    @property
    def color(self):
        return self.COLOR.get(self.tipo, 'gray')

    @property
    def es_importado(self):
        return self.origen == 'externo'

    @property
    def repite(self):
        return bool(self.repeticion)

    def repeticion_texto(self):
        from asistente.textos import rrule_en_palabras
        return rrule_en_palabras(self.repeticion)

    def fin_repeticion(self):
        """Último día en que se repite (fecha local) si la regla tiene UNTIL o COUNT; None si no termina."""
        if not self.repeticion or not self.inicio:
            return None
        if 'UNTIL=' not in self.repeticion and 'COUNT=' not in self.repeticion:
            return None
        try:
            base, tz = self._local()
            regla = rrulestr(self.repeticion, dtstart=base)
            ultima = None
            for ultima in regla:
                pass
            return ultima.date() if ultima else None
        except Exception:
            return None


class Aviso(models.Model):
    """Cada aviso que se manda por una ocurrencia (y si la persona marcó "Ya lo hice"). Como en AcompañApp."""
    registro = models.ForeignKey(Registro, on_delete=models.CASCADE, related_name='avisos')
    ocurrencia = models.DateTimeField()
    previo = models.DateTimeField('aviso previo enviado', null=True, blank=True)
    enviado = models.DateTimeField('aviso a la hora enviado', null=True, blank=True)
    resultado = models.CharField(max_length=20, blank=True)
    hecho = models.DateTimeField('marcó hecho', null=True, blank=True)

    class Meta:
        unique_together = [('registro', 'ocurrencia')]
        ordering = ['-ocurrencia']


class Enlace(models.Model):
    """Mis hallazgos: restaurantes, Reels, viajes, eventos. Título, imagen y sitio se leen de OpenGraph."""
    CATEGORIAS = [('restaurante', 'Restaurante'), ('viaje', 'Viaje o lugar'), ('evento', 'Evento'), ('video', 'Video o Reel'),
                  ('compra', 'Compra'), ('leer', 'Para leer'), ('otro', 'Otro')]
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enlaces')
    url = models.URLField(max_length=600)
    titulo = models.CharField(max_length=200, blank=True)
    descripcion = models.TextField(blank=True)
    imagen = models.URLField(max_length=600, blank=True)
    sitio = models.CharField(max_length=100, blank=True)
    categoria = models.CharField(max_length=12, choices=CATEGORIAS, default='otro')
    lugar = models.CharField('ciudad o lugar', max_length=80, blank=True)
    direccion = models.CharField('dirección', max_length=200, blank=True)
    nota = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-creado']

    def __str__(self):
        return self.titulo or self.url


class Archivo(models.Model):
    """Mi archivo: fotos de documentos, garantías, recetas. Privado por cuenta. La foto (ya achicada) vive en la base de datos,
    sin carpeta pública: solo se sirve a su dueño."""
    CATEGORIAS = [('documentos', 'Documentos'), ('recibos', 'Recibos y garantías'), ('recetas', 'Recetas médicas'), ('otros', 'Otros')]
    MAX_FOTO = 3 * 1024 * 1024       # por foto (ya viene achicada del celular, ~0,4 MB)
    MAX_ARCHIVOS = 60                # por persona
    MAX_TOTAL = 40 * 1024 * 1024     # por persona
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='archivos')
    titulo = models.CharField(max_length=120)
    categoria = models.CharField(max_length=12, choices=CATEGORIAS, default='documentos')
    nota = models.TextField(blank=True, max_length=1000)
    foto = models.BinaryField()
    tipo_mime = models.CharField(max_length=40, default='image/jpeg')
    peso = models.PositiveIntegerField(default=0)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-creado']

    def __str__(self):
        return self.titulo


class Cosa(models.Model):
    """"¿Dónde dejé…?" Copiado de AcompañApp."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cosas')
    nombre = models.CharField('qué', max_length=60)
    lugar = models.CharField('dónde está', max_length=240)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class Correccion(models.Model):
    """Cada vez que la persona corrige el borrador: la lista de trabajo semanal para mejorar las reglas."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    frase = models.TextField()
    propuesto = models.JSONField()
    guardado = models.JSONField()
    campos = models.CharField('campos que cambió', max_length=200)
    origen = models.CharField(max_length=8)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-creada']
        verbose_name_plural = 'correcciones'


class Suscripcion(models.Model):
    """Un navegador o celular donde la persona activó los avisos (Web Push)."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='suscripciones')
    endpoint = models.TextField(unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    nombre = models.CharField(max_length=120, blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    activa = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre or self.endpoint[:40]


class Frase(models.Model):
    """Cada frase que le dicen al asistente, para el panel del piloto (como PreguntaIA de AcompañApp).
    Nunca se guarda la frase tal cual: los nombres, montos y números salen enmascarados y las de salud no se guardan."""
    ACCIONES = [('crear', 'Crear'), ('consultar', 'Pregunta'), ('editar', 'Cambiar'), ('no_entendido', 'No entendió')]
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='frases')
    texto = models.CharField('frase sin datos personales', max_length=300)
    clave = models.CharField(max_length=300, blank=True, db_index=True)  # para reconocer la misma pregunta
    accion = models.CharField(max_length=14, choices=ACCIONES)
    tipos = models.CharField(max_length=80, blank=True)
    origen = models.CharField(max_length=8, blank=True)  # reglas | ia
    canal = models.CharField(max_length=6, default='texto')  # voz | texto
    entendida = models.BooleanField('la entendió', default=True)
    salud = models.BooleanField(default=False)
    guardada = models.BooleanField('la confirmó y quedó guardada', default=False)
    corregida = models.BooleanField(default=False)
    creada = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-creada']


class ReglaConcepto(models.Model):
    """Lo que la persona corrigió: la próxima vez que un pago se llame parecido, ya sale con ese concepto."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reglas_concepto')
    clave = models.CharField(max_length=80)
    concepto = models.CharField(max_length=14)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('usuario', 'clave')]


class Bolsillo(models.Model):
    """Una plata separada para algo (regalos, cenas, viaje): se le pone un presupuesto y avisa cuánto va gastado."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='bolsillos')
    nombre = models.CharField('para qué es', max_length=60)
    presupuesto = models.DecimalField('presupuesto', max_digits=14, decimal_places=2)
    aviso_80 = models.BooleanField(default=False)
    aviso_100 = models.BooleanField(default=False)
    archivado = models.BooleanField(default=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['archivado', 'nombre']
        unique_together = [('usuario', 'nombre')]

    def __str__(self):
        return self.nombre

    def _gastos(self):
        """(pagos hechos, compras marcadas) con su valor."""
        from decimal import Decimal
        pagado = Decimal(0)
        for r in self.registros.all():
            if r.repeticion:
                pagado += (r.monto or 0) * Aviso.objects.filter(registro=r, hecho__isnull=False).count()
            elif r.hecho_en:
                pagado += r.monto or 0
        compras = sum((i.valor or 0 for i in ItemLista.objects.filter(lista__bolsillo=self, comprado=True)), Decimal(0))
        return pagado, compras

    @property
    def gastado(self):
        a, b = self._gastos()
        return a + b

    @property
    def por_pagar(self):
        """Pagos asignados que todavía no se han hecho."""
        from decimal import Decimal
        return sum((r.monto or 0 for r in self.registros.filter(hecho_en__isnull=True, repeticion='')), Decimal(0))

    @property
    def disponible(self):
        return self.presupuesto - self.gastado

    @property
    def porcentaje(self):
        return int(self.gastado * 100 / self.presupuesto) if self.presupuesto else 0

    @property
    def estado(self):
        p = self.porcentaje
        return 'agotado' if p >= 100 else 'alerta' if p >= 80 else 'bien'


class Lista(models.Model):
    """Una lista de compras con nombre (Mercado, Regalos de Navidad). Puede colgar de un fondo."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='listas')
    nombre = models.CharField(max_length=60)
    bolsillo = models.ForeignKey(Bolsillo, null=True, blank=True, on_delete=models.SET_NULL, related_name='listas')
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    @property
    def total(self):
        from decimal import Decimal
        return sum((i.valor or 0 for i in self.items.all()), Decimal(0))

    @property
    def total_comprado(self):
        from decimal import Decimal
        return sum((i.valor or 0 for i in self.items.all() if i.comprado), Decimal(0))


class ItemLista(models.Model):
    lista = models.ForeignKey(Lista, on_delete=models.CASCADE, related_name='items')
    nombre = models.CharField(max_length=120)
    cantidad = models.CharField('cantidad', max_length=20, blank=True, help_text='2, 1 kg, una docena…')
    valor = models.DecimalField('valor', max_digits=14, decimal_places=2, null=True, blank=True, help_text='Lo que cuesta o lo que pagaste')
    comprado = models.BooleanField(default=False)
    semana = models.DateField('semana', null=True, blank=True, help_text='Solo en la lista de Mercado: el lunes de la semana a la que pertenece. Vacío = la semana en curso.')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['comprado', 'creado', 'id']

    def __str__(self):
        return self.nombre


class Viaje(models.Model):
    """Un viaje con destino, fechas y presupuesto. Su agenda son los Registros (papeles, visas, tiquetes, pagos) que cuelgan de él:
    así salen también en Mi tiempo y avisan como cualquier otro recordatorio."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='viajes')
    destino = models.CharField('a dónde', max_length=80)
    ida = models.DateField('fecha de salida', null=True, blank=True)
    vuelta = models.DateField('fecha de regreso', null=True, blank=True)
    presupuesto = models.DecimalField('presupuesto', max_digits=14, decimal_places=2, null=True, blank=True)
    nota = models.TextField('nota', blank=True)
    archivado = models.BooleanField(default=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['archivado', 'ida', 'creado']

    def __str__(self):
        return self.destino

    def _pagos(self):
        return self.registros.filter(tipo='pago', monto__isnull=False)

    @property
    def gastado(self):
        from decimal import Decimal
        return sum((r.monto for r in self._pagos() if r.hecho_en), Decimal(0))

    @property
    def por_pagar(self):
        from decimal import Decimal
        return sum((r.monto for r in self._pagos() if not r.hecho_en), Decimal(0))

    @property
    def porcentaje(self):
        return int(self.gastado * 100 / self.presupuesto) if self.presupuesto else 0

    @property
    def estado(self):
        p = self.porcentaje
        return 'agotado' if p >= 100 else 'alerta' if p >= 80 else 'bien'

    def dias_faltan(self, hoy):
        return (self.ida - hoy).days if self.ida else None


class MenuCasilla(models.Model):
    """Una casilla del menú semanal: qué se come ese día (lunes a domingo) en el desayuno, el almuerzo o la comida. Privado por cuenta."""
    COMIDAS = [('desayuno', 'Desayuno'), ('almuerzo', 'Almuerzo'), ('comida', 'Comida')]
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='menu_casillas')
    semana = models.DateField('lunes de la semana')
    dia = models.PositiveSmallIntegerField('día (0 = lunes … 6 = domingo)')
    comida = models.CharField(max_length=10, choices=COMIDAS)
    plato = models.CharField(max_length=80)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['semana', 'dia']
        constraints = [models.UniqueConstraint(fields=['usuario', 'semana', 'dia', 'comida'], name='menu_casilla_unica')]

    def __str__(self):
        return f'{self.semana} d{self.dia} {self.comida}: {self.plato}'


class Calendario(models.Model):
    """Un calendario de otra app (Google, iCloud, Outlook) que la persona conectó con su enlace iCal.
    El enlace es secreto: cualquiera que lo tenga ve las citas. Se guarda cifrado y nunca se muestra completo."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='calendarios')
    nombre = models.CharField('nombre', max_length=60)
    url_cifrada = models.TextField()
    huella = models.CharField(max_length=64, help_text='Para no conectar dos veces el mismo enlace')
    sitio = models.CharField('sitio del enlace', max_length=120, blank=True)
    ultima_sincronizacion = models.DateTimeField(null=True, blank=True)
    ultimo_intento = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.CharField(max_length=160, blank=True)
    citas = models.PositiveIntegerField('citas traídas', default=0)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nombre']
        unique_together = [('usuario', 'huella')]

    def __str__(self):
        return self.nombre
