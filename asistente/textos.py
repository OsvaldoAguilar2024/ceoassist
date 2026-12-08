"""Textos para mostrar: repeticiones, fechas y horas en palabras."""
import re
from datetime import date, datetime, timedelta

DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
COD = {'MO': 0, 'TU': 1, 'WE': 2, 'TH': 3, 'FR': 4, 'SA': 5, 'SU': 6}
ORD = {1: 'primer', 2: 'segundo', 3: 'tercer', 4: 'cuarto', -1: 'último', -2: 'penúltimo'}


def hora_texto(h):
    if h is None:
        return ''
    hh = h.hour % 12 or 12
    sufijo = 'a. m.' if h.hour < 12 else 'p. m.'
    return f'{hh}:{h.minute:02d} {sufijo}'


def fecha_texto(f, hoy=None):
    if not f:
        return ''
    if isinstance(f, datetime):
        f = f.date()
    hoy = hoy or date.today()
    if f == hoy:
        return 'hoy'
    if f == hoy + timedelta(days=1):
        return 'mañana'
    if f == hoy + timedelta(days=2):
        return 'pasado mañana'
    texto = f'{DIAS[f.weekday()]} {f.day} de {MESES[f.month - 1]}'
    if f.year != hoy.year:
        texto += f' de {f.year}'
    return texto


def pesos(v, moneda=None):
    """Dinero en la moneda de la persona (pesos colombianos si no se dice otra). Ver asistente/dinero.py."""
    if v is None:
        return ''
    from .dinero import formato
    return formato(v, moneda)


def minutos_texto(n):
    if not n:
        return 'a la hora'
    if n % 10080 == 0:
        k = n // 10080
        return 'una semana antes' if k == 1 else f'{k} semanas antes'
    if n % 1440 == 0:
        k = n // 1440
        return 'un día antes' if k == 1 else f'{k} días antes'
    if n % 60 == 0:
        k = n // 60
        return 'una hora antes' if k == 1 else f'{k} horas antes'
    return f'{n} minutos antes'


def rrule_en_palabras(r):
    if not r:
        return ''
    p = dict(x.split('=', 1) for x in r.split(';') if '=' in x)
    frec, intervalo = p.get('FREQ'), int(p.get('INTERVAL', 1))
    if frec == 'DAILY':
        return 'todos los días' if intervalo == 1 else f'cada {intervalo} días'
    if frec == 'HOURLY':
        return f'cada {intervalo} horas' if intervalo > 1 else 'cada hora'
    if frec == 'WEEKLY':
        dias = [DIAS[COD[d]] for d in p.get('BYDAY', '').split(',') if d in COD]
        base = 'cada semana' if intervalo == 1 else 'cada quince días' if intervalo == 2 else f'cada {intervalo} semanas'
        if dias:
            lista = ', '.join(dias[:-1]) + (' y ' if len(dias) > 1 else '') + dias[-1]
            return f'todos los {lista}' if intervalo == 1 else f'{base}: {lista}'
        return base
    if frec == 'MONTHLY':
        if 'BYMONTHDAY' in p:
            return f'el {p["BYMONTHDAY"]} de cada mes'
        m = re.fullmatch(r'(-?\d)([A-Z]{2})', p.get('BYDAY', ''))
        if m:
            return f'el {ORD.get(int(m.group(1)), m.group(1))} {DIAS[COD[m.group(2)]]} de cada mes'
        return 'cada mes' if intervalo == 1 else f'cada {intervalo} meses'
    if frec == 'YEARLY':
        return 'cada año'
    return r
