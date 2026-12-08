"""Extractor propio de fechas, horas, repeticiones (RRULE), aviso previo y fecha límite, para el español de Colombia.

Recibe la frase ya normalizada (ver normalizar.py) y la fecha y hora actuales de la persona. Devuelve lo que encontró
y los tramos de texto que usó (para limpiar el título). Lo que no encuentra queda vacío: nunca adivina.
Orden: primero las expresiones largas y después las cortas, para que la corta no se coma a la larga.
"""
import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

DIAS = {'lunes': 0, 'martes': 1, 'miercoles': 2, 'jueves': 3, 'viernes': 4, 'sabado': 5, 'domingo': 6}
DIA_RE = r'(lunes|martes|miercoles|jueves|viernes|sabados?|domingos?)'
CODIGO = ['MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU']
MESES = {'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
         'septiembre': 9, 'setiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12}
MES_RE = r'(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)'
MESES_NOMBRE = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
ORDINAL = {'primer': 1, 'primero': 1, 'primera': 1, 'segundo': 2, 'segunda': 2, 'tercer': 3, 'tercero': 3, 'tercera': 3,
           'cuarto': 4, 'cuarta': 4, 'ultimo': -1, 'ultima': -1, 'penultimo': -2}
ORD_RE = r'(primer|primero|primera|segundo|segunda|tercer|tercero|tercera|cuarto|cuarta|ultimo|ultima|penultimo)'
UNIDAD_MIN = {'minuto': 1, 'minutos': 1, 'hora': 60, 'horas': 60, 'dia': 1440, 'dias': 1440, 'semana': 10080, 'semanas': 10080}
EP = r'(?:de la (?P<ep>manana|tarde|noche|madrugada)|(?P<ap>am|pm|a\s+m|p\s+m|a\.m|p\.m)\b)'


def _dia(nombre):
    return DIAS[nombre.rstrip('s') if nombre.endswith('os') else nombre]


@dataclass
class Resultado:
    fecha: date | None = None
    hora: time | None = None
    hora_aproximada: bool = False
    hora_supuesta: bool = False          # "a las 3" sin decir de la tarde: se supone 3 p. m.
    repeticion: str = ''                 # RRULE sin DTSTART
    aviso_antes: int | None = None       # minutos
    fecha_limite: date | None = None
    sin_fecha: str = ''                  # "cuando me paguen la quincena": hay que preguntar
    por_confirmar: bool = False
    dudas: list = field(default_factory=list)
    tramos: list = field(default_factory=list)

    def como_dict(self):
        return {'fecha': self.fecha.isoformat() if self.fecha else None,
                'hora': self.hora.strftime('%H:%M') if self.hora else None,
                'hora_aproximada': self.hora_aproximada, 'hora_supuesta': self.hora_supuesta,
                'repeticion': self.repeticion or None, 'aviso_antes': self.aviso_antes,
                'fecha_limite': self.fecha_limite.isoformat() if self.fecha_limite else None,
                'sin_fecha': self.sin_fecha or None, 'dudas': self.dudas}


class _Texto:
    """La frase (con los espacios juntados) y una máscara: lo que ya usó una regla no lo vuelve a usar otra.
    Los tramos se devuelven en posiciones de la frase original."""

    def __init__(self, t):
        self.mapa = []
        partes = []
        previo_espacio = True
        for i, c in enumerate(t):
            if c == ' ':
                if previo_espacio:
                    continue
                previo_espacio = True
            else:
                previo_espacio = False
            partes.append(c)
            self.mapa.append(i)
        self.t = ''.join(partes)
        self.mapa.append(len(t))
        self.usado = [False] * len(self.t)
        self.tramos = []

    def buscar(self, patron):
        for m in re.finditer(patron, self.t):
            if not any(self.usado[m.start():m.end()]):
                yield m

    def usar(self, ini, fin):
        for i in range(ini, fin):
            self.usado[i] = True
        fin_original = self.mapa[fin - 1] + 1 if fin > ini else self.mapa[ini]
        self.tramos.append((self.mapa[ini], fin_original))


def _proximo_dia_semana(hoy, dia, incluir_hoy=False):
    delta = (dia - hoy.weekday()) % 7
    if delta == 0 and not incluir_hoy:
        delta = 7
    return hoy + timedelta(days=delta)


def _fecha_valida(a, m, d):
    try:
        return date(a, m, d)
    except ValueError:
        return None


def _dia_semana_pasado(hoy, dia):
    """El día de la semana más reciente que ya pasó (nunca hoy): "el domingo" dicho de algo que ya ocurrió."""
    delta = (hoy.weekday() - dia) % 7 or 7
    return hoy - timedelta(days=delta)


def _dia_del_mes_pasado(hoy, d):
    """"el 6" dicho de algo que ya ocurrió: este mes si ya llegó ese día, si no el mes anterior que lo tenga."""
    a, m = hoy.year, hoy.month
    for _ in range(12):
        f = _fecha_valida(a, m, d)
        if f and f <= hoy:
            return f
        a, m = (a - 1, 12) if m == 1 else (a, m - 1)
    return None


def _dia_del_mes(hoy, d, pasado=False):
    """"el 25": este mes si no ha pasado, si no el próximo. Si ya ocurrió (pasado), el más reciente que no sea futuro."""
    if pasado:
        return _dia_del_mes_pasado(hoy, d)
    f = _fecha_valida(hoy.year, hoy.month, d)
    if f and f >= hoy:
        return f
    a, m = (hoy.year + 1, 1) if hoy.month == 12 else (hoy.year, hoy.month + 1)
    return _fecha_valida(a, m, d)


def _fecha_con_mes(hoy, d, mes, anio=None, pasado=False):
    """"6 de diciembre" sin año. Si es algo por venir, la próxima vez que llega esa fecha; si ya ocurrió (pasado),
    la más reciente que no sea futura (el 6 de diciembre dicho el 8 de diciembre de 2026 es 2026, nunca 2027)."""
    if anio:
        return _fecha_valida(anio, mes, d)
    if pasado:
        f = _fecha_valida(hoy.year, mes, d)
        if f is None or f > hoy:
            f = _fecha_valida(hoy.year - 1, mes, d) or (_fecha_valida(hoy.year - 4, mes, d) if mes == 2 and d == 29 else None)
        return f
    f = _fecha_valida(hoy.year, mes, d)
    if f and f < hoy:
        f = _fecha_valida(hoy.year + 1, mes, d)
    return f


def _nth_dia_del_mes(anio, mes, dia, n):
    dias = [d for d in range(1, calendar.monthrange(anio, mes)[1] + 1) if date(anio, mes, d).weekday() == dia]
    try:
        return date(anio, mes, dias[n - 1] if n > 0 else dias[n])
    except IndexError:
        return None


def _proximo_nth(hoy, dia, n):
    a, m = hoy.year, hoy.month
    for _ in range(3):
        f = _nth_dia_del_mes(a, m, dia, n)
        if f and f >= hoy:
            return f
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return None


def _sumar_meses(f, n):
    m = f.month - 1 + n
    a, m = f.year + m // 12, m % 12 + 1
    return date(a, m, min(f.day, calendar.monthrange(a, m)[1]))


def _hora(h, mi, ep=None, ap=None):
    """Convierte 3 + "de la tarde" en 15:00. Devuelve (hora, supuesta)."""
    h, mi = int(h), int(mi or 0)
    if not (0 <= h <= 24 and 0 <= mi < 60):
        return None, False
    supuesta = False
    ap = (ap or '').replace('.', '').replace(' ', '')
    if ep in ('tarde', 'noche') or ap == 'pm':
        if h < 12:
            h += 12
        if ep == 'noche' and h == 24:
            h = 0
    elif ep in ('manana', 'madrugada') or ap == 'am':
        if h == 12:
            h = 0
    elif 1 <= h <= 6:  # "a las 3" en Colombia casi siempre es de la tarde; el borrador lo deja ver
        h += 12
        supuesta = True
    if h == 24:
        h = 0
    return time(h % 24, mi), supuesta


def extraer(t, ahora, pasado=False):
    """t = frase normalizada; ahora = datetime local de la persona.
    pasado=True cuando la frase cuenta algo que ya ocurrió ("gasté 120 mil el domingo"): las fechas sin año o sin mes
    miran hacia atrás y nunca caen en el futuro."""
    hoy = ahora.date()
    t = re.sub(r'(?<=\ba la )una\b', '1  ', t)  # "a la una" = 1 (mismo largo)
    x = _Texto(t)
    r = Resultado()

    # ---------- Sin fecha: "cuando me paguen la quincena", "apenas me entreguen" ----------
    for m in x.buscar(r'\b(cuando me (paguen|pague|llegue|entreguen|devuelvan|confirmen|avisen)|apenas (me )?\w+|en cuanto (me )?\w+)\b[^,]*'):
        r.sin_fecha = '¿Qué día es eso?'
        x.usar(*m.span())
        break

    # ---------- Aviso previo ----------
    for m in x.buscar(r'\b(?:y )?(?:avisame |recuerdamelo |me avisas )?(?:con )?(?:(\d+) )?(minutos?|horas?|dias?|semanas?) (?:antes|de anticipacion)\b'
                      r'|\b(?:avisame |recuerdamelo )?con (\d+) (minutos?|horas?|dias?|semanas?)\b'):
        if m.group(3):
            r.aviso_antes = int(m.group(3)) * UNIDAD_MIN[m.group(4)]
            x.usar(*m.span())
            break
        n = int(m.group(1) or 1)
        r.aviso_antes = n * UNIDAD_MIN[m.group(2)]
        x.usar(*m.span())
        break
    for m in x.buscar(r'\b(?:y )?(?:avisame |recuerdamelo )?(?:el|un) dia (?:antes|anterior)\b|\bla vispera\b'):
        r.aviso_antes = 1440
        x.usar(*m.span())
        break

    # ---------- Repeticiones ----------
    m = next(x.buscar(r'\bcada (\d+) horas?( hoy)?\b'), None)
    if m:
        fin = datetime.combine(hoy, time(23, 59)).strftime('%Y%m%dT%H%M%S')
        r.repeticion = f'FREQ=HOURLY;INTERVAL={int(m.group(1))}' + (f';UNTIL={fin}' if m.group(2) else '')
        r.fecha = hoy
        x.usar(*m.span())
    for m in x.buscar(r'\b(?:el )?' + ORD_RE + r' ' + DIA_RE + r' (?:de cada mes|de todos los meses|del mes|de mes)\b'):
        n, d = ORDINAL[m.group(1)], _dia(m.group(2))
        r.repeticion = f'FREQ=MONTHLY;BYDAY={n}{CODIGO[d]}'
        r.fecha = _proximo_nth(hoy, d, n)
        x.usar(*m.span())
        break
    for m in x.buscar(r'\b(?:el |los )?(primero|ultimo dia|ultimo) (?:de cada mes|de todos los meses|de mes)\b'):
        r.repeticion = 'FREQ=MONTHLY;BYMONTHDAY=' + ('1' if m.group(1) == 'primero' else '-1')
        r.fecha = _dia_del_mes(hoy, 1) if m.group(1) == 'primero' else date(hoy.year, hoy.month, calendar.monthrange(hoy.year, hoy.month)[1])
        x.usar(*m.span())
        break
    for m in x.buscar(r'\b(?:el |los )?(\d{1,2}) (?:de )?(?:cada mes|todos los meses|de cada mes)\b|\b(?:cada|todos los) (\d{1,2})(?: (?:de cada mes|del mes))?\b(?! (?:horas?|dias?|semanas?|meses|minutos?))'):
        d = int(m.group(1) or m.group(2))
        if 1 <= d <= 31:
            r.repeticion = f'FREQ=MONTHLY;BYMONTHDAY={d}'
            r.fecha = _dia_del_mes(hoy, d) or _dia_del_mes(hoy, 28)
            x.usar(*m.span())
            break
    for m in x.buscar(r'\bel ' + DIA_RE + r'(?:,? y ' + DIA_RE + r')+'):
        dias = sorted(set(_dia(w) for w in re.findall(DIA_RE, m.group(0))))
        if len(dias) > 1 and not r.repeticion:
            r.repeticion = 'FREQ=WEEKLY;BYDAY=' + ','.join(CODIGO[d] for d in dias)
            r.fecha = min(_proximo_dia_semana(hoy, d, incluir_hoy=True) for d in dias)
            r.dudas.append('Entendí que se repite cada semana esos días. Si es solo esta vez, quita la repetición.')
            x.usar(*m.span())
            break
    for m in x.buscar(r'\b(?:todos los|todas las|cada|los) ' + DIA_RE + r'((?:,? (?:y )?' + DIA_RE + r')*)'):
        if m.group(0).startswith('los ') and not m.group(1).endswith('s') and not m.group(2):
            continue  # "los" + día en singular no es repetición
        dias = [_dia(m.group(1))] + [_dia(w) for w in re.findall(DIA_RE, m.group(2) or '')]
        dias = sorted(set(dias))
        r.repeticion = 'FREQ=WEEKLY;BYDAY=' + ','.join(CODIGO[d] for d in dias)
        r.fecha = min(_proximo_dia_semana(hoy, d, incluir_hoy=True) for d in dias)
        x.usar(*m.span())
        break
    for m in x.buscar(r'\b(todos los dias|todas las (?:mananas|tardes|noches)|cada dia|diariamente|a diario|diario)\b'):
        r.repeticion = 'FREQ=DAILY'
        x.usar(*m.span())
        if 'mananas' in m.group(0) and not r.hora:
            r.hora, r.hora_aproximada = time(7, 0), True
        elif 'tardes' in m.group(0):
            r.hora, r.hora_aproximada = time(15, 0), True
        elif 'noches' in m.group(0):
            r.hora, r.hora_aproximada = time(19, 0), True
        break
    for m in x.buscar(r'\bcada (\d+) (dias|semanas|meses|anos)\b|\bcada (15|8) dias\b|\b(quincenal(?:mente)?|cada quincena)\b'):
        if m.group(4) or m.group(3) == '15':
            r.repeticion = 'FREQ=WEEKLY;INTERVAL=2'
        elif m.group(3) == '8':
            r.repeticion = 'FREQ=WEEKLY'
        else:
            n, u = int(m.group(1)), m.group(2)
            r.repeticion = {'dias': 'FREQ=DAILY', 'semanas': 'FREQ=WEEKLY', 'meses': 'FREQ=MONTHLY', 'anos': 'FREQ=YEARLY'}[u] + (f';INTERVAL={n}' if n > 1 else '')
        x.usar(*m.span())
        break
    for m in x.buscar(r'\b(cada semana|todas las semanas|semanalmente|semanal|cada mes|todos los meses|mensualmente|mensual|cada ano|todos los anos|anualmente|anual)\b'):
        w = m.group(1)
        r.repeticion = r.repeticion or ('FREQ=WEEKLY' if 'seman' in w else 'FREQ=MONTHLY' if 'mes' in w or 'mensual' in w else 'FREQ=YEARLY')
        x.usar(*m.span())
        break

    # ---------- Fecha límite: "antes del jueves", "a más tardar el 30", "hasta el viernes" ----------
    limite = None
    for m in x.buscar(r'\b(antes del?|a mas tardar(?: el)?|maximo el|hasta el|plazo(?: hasta)?(?: el)?)\b'):
        limite = m
        break

    # ---------- Horas ----------
    horas = []
    for m in x.buscar(r'\b(?:dentro de|en) (\d+|media) (minutos?|horas?)\b'):
        n = 30 if m.group(1) == 'media' else int(m.group(1))
        cuando = ahora + timedelta(minutes=n * UNIDAD_MIN[m.group(2)])
        horas.append((cuando.time().replace(second=0, microsecond=0), False, False))
        r.fecha = cuando.date()
        x.usar(*m.span())
    patrones_hora = [
        (r'\b(?:a las?|a eso de las?|tipo|como a las?|sobre las?|para las?|desde las?)?\s*(\d{1,2})(?::(\d{2}))?\s*(?:y (media|cuarto|veinticinco|veinte|diez|cinco|\d{2})|menos cuarto)?\s*' + EP, True),
        (r'\b(?:a las?|a eso de las?|tipo|como a las?|sobre las?|para las?)\s+(\d{1,2})(?::(\d{2}))?(?:\s*(?:y (media|cuarto|veinticinco|veinte|diez|\d{2})|(menos cuarto)))?(?!\s*(?:de (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)|dias|semanas|meses|horas|mil|pesos|/))', False),
        (r'\b(\d{1,2}):(\d{2})\b', False),
    ]
    for patron, con_ep in patrones_hora:
        for m in x.buscar(patron):
            h, mi = m.group(1), m.group(2)
            extra = m.group(3) if m.lastindex and m.lastindex >= 3 else None
            if extra == 'media':
                mi = 30
            elif extra == 'cuarto':
                mi = 15
            elif extra:
                mi = int(extra) if extra.isdigit() else {'cinco': 5, 'diez': 10, 'veinte': 20, 'veinticinco': 25}[extra]
            menos = 'menos cuarto' in m.group(0)
            gd = m.groupdict()
            hh, supuesta = _hora(h, mi, gd.get('ep'), gd.get('ap')) if con_ep else _hora(h, mi)
            if hh is None:
                continue
            if not gd.get('ep') and not gd.get('ap') and 1 <= hh.hour < 12 and re.search(r'\b(esta noche|en la noche|por la noche|esta tarde|en la tarde|por la tarde|todas las noches|todas las tardes|cada noche|cada tarde)\b', t):
                hh = hh.replace(hour=hh.hour + 12)  # "esta noche a las 8" es 8 p. m.
            if menos:
                hh = (datetime.combine(hoy, hh) - timedelta(minutes=15)).time()
            horas.append((hh, supuesta, False))
            x.usar(*m.span())
    for patron, hh, aprox in [(r'\bal? mediodia\b|\ba las 12 del dia\b', time(12, 0), False), (r'\ba (?:la )?medianoche\b', time(0, 0), False),
                              (r'\ba primera hora\b|\bbien temprano\b|\btemprano\b', time(7, 0), True),
                              (r'\ba media manana\b|\bmedia manana\b', time(10, 0), True),
                              (r'\b(?:en|por|de|esta) la manana\b|\besta manana\b', time(9, 0), True),
                              (r'\b(?:en|por) la tarde\b|\besta tarde\b|\ba media tarde\b', time(15, 0), True),
                              (r'\b(?:en|por) la noche\b|\besta noche\b', time(19, 0), True),
                              (r'\bal almuerzo\b|\ba la hora del almuerzo\b', time(12, 30), True)]:
        for m in x.buscar(patron):
            horas.append((hh, False, aprox))
            x.usar(*m.span())
            break
    if horas:
        exactas = [h for h in horas if not h[2]]
        h = (exactas or horas)[0]
        r.hora, r.hora_supuesta, r.hora_aproximada = h[0], h[1], h[2] and not exactas

    # ---------- Fechas ----------
    encontradas = []  # (fecha, ini, fin)

    def fecha(f, m, grupo=0):
        if f:
            encontradas.append((f, m.start(grupo), m.end(grupo)))
            x.usar(m.start(grupo), m.end(grupo))

    for m in x.buscar(r'\b(?:el )?' + DIA_RE + r' en (8|15) dias\b'):
        base = _proximo_dia_semana(hoy, _dia(m.group(1)))
        fecha(base + timedelta(days=7 if m.group(2) == '15' else 0), m)
    for m in x.buscar(r'\b(?:dentro de|en|de aqui a) (\d+) (dias|semanas|meses|anos)\b'):
        n, u = int(m.group(1)), m.group(2)
        if u == 'dias':
            f = hoy + timedelta(days={8: 7, 15: 14}.get(n, n))  # "ocho días" = una semana; "quince" = dos
        elif u == 'semanas':
            f = hoy + timedelta(weeks=n)
        elif u == 'meses':
            f = _sumar_meses(hoy, n)
        else:
            f = _sumar_meses(hoy, 12 * n)
        fecha(f, m)
    for m in x.buscar(r'\b(?:el )?' + DIA_RE + r' (?:de|en) (?:la )?(?:proxima|siguiente|otra) semana\b|\b(?:la )?(?:proxima|siguiente|otra) semana (?:el )?' + DIA_RE + r'\b|\bla semana (?:que viene|entrante) (?:el )?' + DIA_RE + r'\b'):
        d = _dia(next(g for g in m.groups() if g))
        fecha(_proximo_dia_semana(hoy, 0) + timedelta(days=d), m)
    for m in x.buscar(r'\b(?:la )?(proxima|siguiente) semana|la semana (?:que viene|entrante)\b'):
        fecha(_proximo_dia_semana(hoy, 0), m)
        r.dudas.append('Dijiste "la próxima semana": puse el lunes.')
    for m in x.buscar(r'\b(?:el )?(?:proximo mes|mes que viene|mes siguiente|otro mes)\b'):
        fecha(_sumar_meses(hoy.replace(day=1), 1), m)
        r.dudas.append('Dijiste "el próximo mes": puse el día 1. Cámbialo si es otro día.')
    for m in x.buscar(r'\b(?:el )?(?:proximo trimestre|trimestre que viene|trimestre siguiente)\b'):
        fecha(_sumar_meses(hoy.replace(day=1, month=((hoy.month - 1) // 3) * 3 + 1), 3), m)
        r.dudas.append('Dijiste "el próximo trimestre": puse el primer día. Cámbialo si es otro día.')
    for m in x.buscar(r'\b(?:el )?' + DIA_RE + r',? (?:el )?(?:dia )?(\d{1,2}) de ' + MES_RE + r'(?: (?:de |del )?(20\d\d))?\b'):
        # "domingo 6 de diciembre": se revisa que el 6 de diciembre sí caiga en domingo
        dicho, d, mes = _dia(m.group(1)), int(m.group(2)), MESES[m.group(3)]
        anio = int(m.group(4)) if m.group(4) else None
        f = _fecha_con_mes(hoy, d, mes, anio, pasado)
        if f and f.weekday() != dicho:
            alt = None
            for a in range(f.year - 1, f.year - 8, -1) if (pasado or anio) else range(f.year + 1, f.year + 8):
                g = _fecha_valida(a, mes, d)
                if g and g.weekday() == dicho and (not pasado or g <= hoy):
                    alt = g
                    break
            nombre = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
            r.dudas.append(f'Dijiste {nombre[dicho]} {d} de {MESES_NOMBRE[mes - 1]}, pero el {d} de {MESES_NOMBRE[mes - 1]} de {f.year} cae {nombre[f.weekday()]}. '
                           f'Revisa cuál es: {nombre[f.weekday()]} {d} de {MESES_NOMBRE[mes - 1]} de {f.year}' +
                           (f' o {nombre[dicho]} {d} de {MESES_NOMBRE[mes - 1]} de {alt.year}.' if alt else '.'))
        fecha(f, m)
    for m in x.buscar(r'\b(?:el )?(?:(?:dia )?(\d{1,2}|primero) de |(\d{1,2}) )' + MES_RE + r'(?: (?:de |del )?(20\d\d))?\b'):
        d = 1 if m.group(1) == 'primero' else int(m.group(1) or m.group(2))
        fecha(_fecha_con_mes(hoy, d, MESES[m.group(3)], int(m.group(4)) if m.group(4) else None, pasado), m)
    for m in x.buscar(r'\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b'):
        a = int(m.group(3)) if m.group(3) else None
        if a and a < 100:
            a += 2000
        fecha(_fecha_con_mes(hoy, int(m.group(1)), int(m.group(2)), a, pasado) if 1 <= int(m.group(2)) <= 12 else None, m)
    for m in x.buscar(r'\b(?:a |para )?(?:el )?fin(?:al)? de(?:l)? mes\b|\ba fin de mes\b'):
        fecha(date(hoy.year, hoy.month, calendar.monthrange(hoy.year, hoy.month)[1]), m)
    for m in x.buscar(r'\b(?:anteayer|antier|antes de ayer)\b'):
        fecha(hoy - timedelta(days=2), m)
    for m in x.buscar(r'\b(?:ayer|anoche)\b'):
        fecha(hoy - timedelta(days=1), m)
    for m in x.buscar(r'\bhace (\d+|una|dos|tres) (dias?|semanas?)\b'):
        n = {'una': 1, 'dos': 2, 'tres': 3}.get(m.group(1)) or int(m.group(1))
        fecha(hoy - timedelta(days=n * (7 if m.group(2).startswith('semana') else 1)), m)
    for m in x.buscar(r'\bpasado manana\b'):
        fecha(hoy + timedelta(days=2), m)
    for m in x.buscar(r'(?<!\bla )(?<!\bmedia )(?<!\besta )(?<!\bpor )(?<!\bde )\bmanana\b'):
        fecha(hoy + timedelta(days=1), m)
    for m in x.buscar(r'\b(?:hoy|el dia de hoy|esta (?=noche|tarde|manana))\b'):
        fecha(hoy, m)
    for m in x.buscar(r'\b(?:(?:el|este|esta|para el) )?(?:(proximo|siguiente) )?' + DIA_RE + r'(?: (\d{1,2})(?![:\d]|\s*(?:am|pm|a m|p m|de la|y media|y cuarto|horas)))?(?: (que viene|entrante|siguiente|proximo|pasado|pasada))?\b'):
        d = _dia(m.group(2))
        futuro = bool(m.group(1)) or m.group(4) in ('que viene', 'entrante', 'siguiente', 'proximo')
        f = _dia_semana_pasado(hoy, d) if (m.group(4) in ('pasado', 'pasada') or (pasado and not futuro)) else _proximo_dia_semana(hoy, d)
        if m.group(3):  # "el martes 25": se revisa que el 25 sí sea martes
            otra = _dia_del_mes(hoy, int(m.group(3)), pasado)
            if otra and otra.weekday() != d:
                r.dudas.append(f'El {int(m.group(3))} no es {m.group(2)}: ¿cuál de las dos fechas es?')
                f = otra
            elif otra:
                f = otra
        fecha(f, m)
    for m in x.buscar(r'\b(?:el|del|para el|este|desde el) (?:dia )?(\d{1,2})\b(?! (?:de la|horas?|minutos?|dias?|semanas?|meses|mil|pesos|am|pm|y media|y cuarto))(?!:)'):
        d = int(m.group(1))
        if 1 <= d <= 31:
            fecha(_dia_del_mes(hoy, d, pasado), m)

    # ---------- Fecha principal o límite ----------
    if limite and encontradas:
        despues = [e for e in encontradas if e[1] >= limite.start()]
        if despues:
            r.fecha_limite = despues[0][0]
            x.usar(limite.start(), limite.end())
            encontradas = [e for e in encontradas if e is not despues[0]]
    distintas = sorted({e[0] for e in encontradas})
    if distintas:
        if r.fecha and r.repeticion:
            pass  # la repetición ya dio la primera fecha
        else:
            r.fecha = distintas[0]
        if len(distintas) > 1:
            r.dudas.append('Encontré dos fechas: ' + ' y '.join(f.strftime('%d/%m') for f in distintas) + '. ¿Cuál es?')

    if r.repeticion and not r.fecha:
        r.fecha = hoy
    # Si solo dijo la hora y ya pasó, es mañana; si no dijo fecha pero sí hora, es hoy
    if r.hora and not r.fecha and not r.repeticion and not r.fecha_limite:
        r.fecha = hoy if r.hora > ahora.time() else hoy + timedelta(days=1)
    if r.fecha and r.fecha < hoy and not r.repeticion and not pasado:
        r.dudas.append('Esa fecha ya pasó.')
    r.tramos = sorted(x.tramos)
    return r
