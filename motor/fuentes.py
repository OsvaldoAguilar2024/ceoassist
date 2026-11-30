"""Copiado de nucleo/fuentes.py de AcompañApp. Fuentes exactas y gratuitas para responder sin inventar (antes de la IA):

- Festivos de Colombia: Nager.Date (date.nager.at), sin clave.
- Significado de palabras: Wikcionario en español (es.wiktionary.org).
- Datos exactos (edad, nacimiento, muerte, capital, población): Wikidata.


Cada función devuelve None si no sabe o si la fuente falla; así la pregunta sigue su camino normal.
"""
import json
import logging
import re
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, timedelta

from django.core.cache import cache
from django.utils import timezone

log = logging.getLogger('ceo.fuentes')
UA = {'User-Agent': 'CEOAssistant/1.0 (https://ceoassist.oatech.com.co)', 'Accept': 'application/json'}
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def _n(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return ' '.join(re.sub(r'[¿?¡!.,;:"“”]', ' ', t).split())


def _json(url, timeout=8):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def _fecha_txt(d, con_dia=True, con_anio=False):
    t = f'{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}' if con_dia else f'{d.day} de {MESES[d.month - 1]}'
    return t + (f' de {d.year}' if con_anio else '')


# ---------- Festivos de Colombia ----------
FESTIVO = re.compile(r'\b(festivo|festivos|feriado|feriados|puente|puentes|dia libre)\b')


def festivos(anio):
    clave = f'festivos-co-{anio}'
    hit = cache.get(clave)
    if hit is not None:
        return hit
    try:
        lista = [(date.fromisoformat(x['date']), x.get('localName') or x.get('name')) for x in _json(f'https://date.nager.at/api/v3/PublicHolidays/{anio}/CO')]
    except Exception as e:
        log.info('Sin festivos: %s', e)
        return None
    cache.set(clave, lista, 7 * 24 * 3600)
    return lista


def _dia_pedido(t, hoy):
    """El día del que habla: hoy, mañana, pasado mañana, el lunes, el 17 de noviembre…"""
    if re.search(r'\bpasado manana\b', t):
        return hoy + timedelta(days=2)
    if re.search(r'\bhoy\b', t):
        return hoy
    if re.search(r'\bmanana\b', t):
        return hoy + timedelta(days=1)
    m = re.search(r'\b(\d{1,2}) de (' + '|'.join(MESES) + r')\b', t)
    if m:
        try:
            d = date(hoy.year, MESES.index(m.group(2)) + 1, int(m.group(1)))
            return d if d >= hoy - timedelta(days=1) else d.replace(year=hoy.year + 1)
        except ValueError:
            return None
    for i, nombre in enumerate(['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo']):
        if re.search(rf'\b{nombre}\b', t):
            return hoy + timedelta(days=(i - hoy.weekday()) % 7 or 7) if i != hoy.weekday() else hoy
    return None


def responder_festivo(pregunta):
    t = _n(pregunta)
    if not FESTIVO.search(t):
        return None
    hoy = timezone.localdate()
    lista = (festivos(hoy.year) or []) + (festivos(hoy.year + 1) or [])
    if not lista:
        return None
    dia = _dia_pedido(t, hoy)
    if dia and not re.search(r'\b(proximo|siguiente|cuando)\b', t):
        nombre = next((n for d, n in lista if d == dia), None)
        cuando = 'Hoy' if dia == hoy else 'Mañana' if dia == hoy + timedelta(days=1) else f'El {_fecha_txt(dia)}'
        if nombre:
            return f'Sí. {cuando} es festivo en Colombia: {nombre}.'
        prox = next(((d, n) for d, n in lista if d > dia), None)
        extra = f' El siguiente festivo es el {_fecha_txt(prox[0])}: {prox[1]}.' if prox else ''
        return f'No. {cuando} no es festivo en Colombia.{extra}'
    proximos = [(d, n) for d, n in lista if d >= hoy][:2]
    if not proximos:
        return None
    d, n = proximos[0]
    falta = (d - hoy).days
    texto = f'El próximo festivo es {"hoy" if falta == 0 else "mañana" if falta == 1 else "el " + _fecha_txt(d)}: {n}.'
    if d.weekday() == 0 and falta > 0:
        texto += ' Cae en lunes, así que hay puente.'
    if len(proximos) > 1:
        texto += f' Después viene el {_fecha_txt(proximos[1][0])}: {proximos[1][1]}.'
    return texto


# ---------- Wikcionario: qué significa una palabra ----------
SIGNIFICA = re.compile(r'\b(?:que significa|que quiere decir|que es la palabra|significado de|definicion de|que significa la palabra)\s+(?:la palabra\s+)?(.+)$')


def _limpiar_wiki(s):
    s = re.sub(r'<ref[^>]*>.*?</ref>|<ref[^>]*/>', '', s)
    s = re.sub(r'\{\{[^{}]*\}\}', '', s)
    s = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]+)\]\]', r'\1', s)
    s = re.sub(r"'{2,}", '', s)
    return ' '.join(s.split()).strip(' .;:')


def significado(pregunta):
    m = SIGNIFICA.search(_n(pregunta))
    if not m:
        return None
    # La palabra tal como la dijo (con tildes), sin "el/la/un"
    original = re.sub(r'[¿?¡!.,;:"“”]', ' ', pregunta).split()
    palabras = [w for w in m.group(1).split() if w not in ('el', 'la', 'los', 'las', 'un', 'una', 'lo')]
    if not palabras or len(palabras) > 3:
        return None
    buscada = ' '.join(original[-len(palabras):]).lower()
    try:
        url = 'https://es.wiktionary.org/w/api.php?action=parse&prop=wikitext&format=json&redirects=1&page=' + urllib.parse.quote(buscada)
        j = _json(url)
        texto = j.get('parse', {}).get('wikitext', {}).get('*', '')
    except Exception as e:
        log.info('Sin Wikcionario: %s', e)
        return None
    if '{{ES' not in texto and '== {{lengua|es}} ==' not in texto:
        return None
    defs = []
    for linea in texto.splitlines():
        mm = re.match(r'^;\s*\d+[^:]*:\s*(.+)$', linea)
        if mm:
            d = _limpiar_wiki(mm.group(1))
            if len(d) > 8:
                defs.append(d)
        if len(defs) >= 2:
            break
    if not defs:
        return None
    texto = f'Según el diccionario, "{buscada}" significa: {defs[0]}.'
    if len(defs) > 1:
        texto += f' También puede ser: {defs[1]}.'
    return texto


# ---------- Wikidata: datos exactos ----------
EDAD = re.compile(r'\b(?:cuantos anos tiene|que edad tiene|cuantos anos tenia|edad de)\s+(.+)$')
NACIO = re.compile(r'\b(?:cuando nacio|en que ano nacio|fecha de nacimiento de)\s+(.+)$')
MURIO = re.compile(r'\b(?:cuando murio|en que ano murio|cuando fallecio)\s+(.+)$')
CAPITAL = re.compile(r'\b(?:cual es la capital de|capital de)\s+(.+)$')
POBLACION = re.compile(r'\b(?:cuantos habitantes tiene|cuanta gente vive en|cuantas personas viven en|poblacion de|cuantos habitantes hay en)\s+(.+)$')


def _entidad(nombre):
    url = ('https://www.wikidata.org/w/api.php?action=wbsearchentities&format=json&language=es&uselang=es&type=item&limit=1&search='
           + urllib.parse.quote(nombre))
    r = _json(url).get('search', [])
    if not r:
        return None, None
    qid = r[0]['id']
    e = _json(f'https://www.wikidata.org/wiki/Special:EntityData/{qid}.json')['entities'][qid]
    return e, (e.get('labels', {}).get('es') or e.get('labels', {}).get('en') or {}).get('value', nombre)


def _fecha_wd(e, prop):
    for c in e.get('claims', {}).get(prop, []):
        v = c.get('mainsnak', {}).get('datavalue', {}).get('value', {})
        m = re.match(r'^\+(\d{4})-(\d{2})-(\d{2})', v.get('time', ''))
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if v.get('precision', 11) >= 11 and mo and d:
                return date(y, mo, d)
            return date(y, 1, 1) if y else None
    return None


def _edad(nac, hasta):
    return hasta.year - nac.year - ((hasta.month, hasta.day) < (nac.month, nac.day))


def dato_exacto(pregunta):
    t = _n(pregunta)
    for patron, tipo in ((EDAD, 'edad'), (NACIO, 'nacio'), (MURIO, 'murio'), (CAPITAL, 'capital'), (POBLACION, 'poblacion')):
        m = patron.search(t)
        if m:
            break
    else:
        return None
    nombre = re.sub(r'^(el|la|los|las)\s+', '', m.group(1)).strip()
    if len(nombre) < 3:
        return None
    try:
        e, etiqueta = _entidad(nombre)
        if not e:
            return None
        if tipo in ('edad', 'nacio', 'murio'):
            nac, mue = _fecha_wd(e, 'P569'), _fecha_wd(e, 'P570')
            if not nac:
                return None
            if mue:
                return f'Según Wikidata, {etiqueta} nació el {_fecha_txt(nac, False, True)} y murió el {_fecha_txt(mue, False, True)}, a los {_edad(nac, mue)} años.'
            if tipo == 'murio':
                return f'Según Wikidata, {etiqueta} está vivo o viva: no aparece fecha de muerte. Nació el {_fecha_txt(nac, False, True)}.'
            return f'Según Wikidata, {etiqueta} nació el {_fecha_txt(nac, False, True)}, así que tiene {_edad(nac, timezone.localdate())} años.'
        if tipo == 'capital':
            caps = e.get('claims', {}).get('P36', [])
            if not caps:
                return None
            cid = caps[0]['mainsnak']['datavalue']['value']['id']
            c = _json(f'https://www.wikidata.org/wiki/Special:EntityData/{cid}.json')['entities'][cid]
            cap = (c.get('labels', {}).get('es') or {}).get('value')
            return f'Según Wikidata, la capital de {etiqueta} es {cap}.' if cap else None
        if tipo == 'poblacion':
            mejor = None
            for c in e.get('claims', {}).get('P1082', []):
                cant = c.get('mainsnak', {}).get('datavalue', {}).get('value', {}).get('amount')
                anio = next((re.match(r'^\+(\d{4})', q['datavalue']['value']['time']).group(1) for q in c.get('qualifiers', {}).get('P585', [])
                             if q.get('datavalue')), '0')
                if cant and (not mejor or anio > mejor[1]):
                    mejor = (int(float(cant)), anio)
            if not mejor:
                return None
            n = mejor[0]
            txt = f'{n / 1_000_000:.1f} millones'.replace('.', ',').replace(',0 ', ' ') if n >= 1_000_000 else f'{n:,}'.replace(',', '.')
            return f'Según Wikidata, {etiqueta} tiene unos {txt} de habitantes' + (f' (dato de {mejor[1]}).' if mejor[1] != '0' else '.')
    except Exception as e:
        log.info('Sin Wikidata: %s', e)
        return None
    return None
