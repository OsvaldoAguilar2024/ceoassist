"""Lector de calendarios iCal (.ics) sin librerías: eventos con zona horaria, todo el día, repetidos (RRULE, EXDATE) y cambios
de una sola vez (RECURRENCE-ID). Devuelve cada cita como una ocurrencia concreta dentro de una ventana de fechas."""
import re
from datetime import date, datetime, time, timedelta, timezone as utc_tz
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr

MAX_OCURRENCIAS_POR_EVENTO = 400
MAX_EVENTOS = 3000
MAX_DIAS_TODO_EL_DIA = 14

# Nombres de zona que usan Outlook y Windows en lugar de los de IANA
ZONAS_WINDOWS = {
    'SA Pacific Standard Time': 'America/Bogota', 'Eastern Standard Time': 'America/New_York', 'Central Standard Time': 'America/Chicago',
    'Mountain Standard Time': 'America/Denver', 'Pacific Standard Time': 'America/Los_Angeles', 'US Eastern Standard Time': 'America/Indianapolis',
    'Central America Standard Time': 'America/Guatemala', 'Central Standard Time (Mexico)': 'America/Mexico_City',
    'SA Eastern Standard Time': 'America/Sao_Paulo', 'Argentina Standard Time': 'America/Argentina/Buenos_Aires',
    'Pacific SA Standard Time': 'America/Santiago', 'SA Western Standard Time': 'America/La_Paz', 'Venezuela Standard Time': 'America/Caracas',
    'Romance Standard Time': 'Europe/Paris', 'W. Europe Standard Time': 'Europe/Berlin', 'Central Europe Standard Time': 'Europe/Budapest',
    'GMT Standard Time': 'Europe/London', 'UTC': 'UTC', 'Greenwich Standard Time': 'Atlantic/Reykjavik',
}


class IcsInvalido(ValueError):
    pass


def _desplegar(texto):
    """Une las líneas largas que el formato parte (las que siguen empiezan con espacio o tabulador)."""
    lineas = []
    for l in texto.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        if l[:1] in (' ', '\t') and lineas:
            lineas[-1] += l[1:]
        else:
            lineas.append(l)
    return lineas


def _propiedad(linea):
    """'DTSTART;TZID=America/Bogota:20261208T090000' -> ('DTSTART', {'TZID': 'America/Bogota'}, '20261208T090000')."""
    i, en_comillas = 0, False
    for i, ch in enumerate(linea):
        if ch == '"':
            en_comillas = not en_comillas
        elif ch == ':' and not en_comillas:
            break
    else:
        return None
    cabeza, valor = linea[:i], linea[i + 1:]
    partes, actual, q = [], '', False
    for ch in cabeza:
        if ch == '"':
            q = not q
        if ch == ';' and not q:
            partes.append(actual)
            actual = ''
        else:
            actual += ch
    partes.append(actual)
    params = {}
    for p in partes[1:]:
        if '=' in p:
            k, v = p.split('=', 1)
            params[k.upper()] = v.strip('"')
    return partes[0].upper(), params, valor


def _texto(v):
    return re.sub(r'\\([nN,;\\])', lambda m: '\n' if m.group(1) in 'nN' else m.group(1), v).strip()


def _zona(tzid, defecto):
    if not tzid:
        return defecto
    for nombre in (tzid, tzid.strip('/'), ZONAS_WINDOWS.get(tzid, '')):
        if nombre:
            try:
                return ZoneInfo(nombre)
            except Exception:
                continue
    m = re.search(r'((?:Africa|America|Asia|Atlantic|Australia|Europe|Pacific)/[A-Za-z_+\-/]+)', tzid)  # '/mozilla.org/20050126_1/America/Bogota'
    if m:
        try:
            return ZoneInfo(m.group(1))
        except Exception:
            pass
    return defecto


def _fecha(valor, params, defecto):
    """Devuelve (datetime con zona o date, es_todo_el_dia)."""
    v = valor.strip()
    if params.get('VALUE') == 'DATE' or re.fullmatch(r'\d{8}', v):
        return datetime.strptime(v[:8], '%Y%m%d').date(), True
    if not re.fullmatch(r'\d{8}T\d{6}Z?', v):
        raise IcsInvalido(f'fecha rara: {v[:20]}')
    naive = datetime.strptime(v[:15], '%Y%m%dT%H%M%S')
    if v.endswith('Z'):
        return naive.replace(tzinfo=utc_tz.utc), False
    return naive.replace(tzinfo=_zona(params.get('TZID'), defecto)), False


def _eventos(texto, defecto):
    lineas = _desplegar(texto)
    if not any(l.strip().upper() == 'BEGIN:VCALENDAR' for l in lineas[:50]):
        raise IcsInvalido('no es un calendario')
    zona_cal = defecto
    eventos, actual, profundidad = [], None, 0
    for l in lineas:
        p = _propiedad(l) if l else None
        if not p:
            continue
        nombre, params, valor = p
        if nombre == 'X-WR-TIMEZONE' and actual is None:
            zona_cal = _zona(valor, defecto)
        if nombre == 'BEGIN':
            if valor.upper() == 'VEVENT' and actual is None:
                actual, profundidad = {'EXDATE': [], 'RDATE': []}, 0
            elif actual is not None:
                profundidad += 1  # VALARM dentro del evento
            continue
        if nombre == 'END':
            if valor.upper() == 'VEVENT' and actual is not None and profundidad == 0:
                eventos.append(actual)
                actual = None
            elif actual is not None and profundidad:
                profundidad -= 1
            continue
        if actual is None or profundidad:
            continue
        if nombre in ('EXDATE', 'RDATE'):
            actual[nombre].extend((x, params) for x in valor.split(',') if x)
        elif nombre in ('UID', 'SUMMARY', 'DESCRIPTION', 'LOCATION', 'STATUS', 'RRULE', 'DTSTART', 'DTEND', 'DURATION', 'RECURRENCE-ID'):
            actual.setdefault(nombre, (valor, params))
        if len(eventos) >= MAX_EVENTOS:
            break
    return eventos, zona_cal


def citas_entre(texto, tz_usuario, desde, hasta):
    """Todas las citas del calendario que caen entre desde y hasta (datetimes con zona).
    Cada una: {'clave', 'titulo', 'nota', 'inicio' (datetime con zona), 'todo_el_dia'}. 'clave' es estable (UID + fecha original)."""
    eventos, zona_cal = _eventos(texto, tz_usuario)
    defecto = zona_cal
    cambios, maestros = {}, []
    for e in eventos:
        if 'DTSTART' not in e or 'UID' not in e:
            continue
        try:
            e['_ini'], e['_dia'] = _fecha(*e['DTSTART'], defecto)
        except (IcsInvalido, ValueError):
            continue
        if 'RECURRENCE-ID' in e:
            try:
                orig, _ = _fecha(*e['RECURRENCE-ID'], defecto)
            except (IcsInvalido, ValueError):
                continue
            cambios[(e['UID'][0], _como_clave(orig, e['_dia']))] = e
        else:
            maestros.append(e)
    salida = []
    for e in maestros:
        salida.extend(_ocurrencias(e, cambios, tz_usuario, defecto, desde, hasta))
    salida.sort(key=lambda c: c['inicio'])
    return salida


def _como_clave(v, todo_el_dia):
    if todo_el_dia:
        return v.isoformat() if isinstance(v, date) and not isinstance(v, datetime) else v.date().isoformat()
    return v.astimezone(utc_tz.utc).strftime('%Y%m%dT%H%M%SZ')


def _duracion_dias(e):
    """Cuántos días dura un evento de todo el día (1 si no se sabe)."""
    if 'DTEND' not in e:
        return 1
    try:
        fin, _ = _fecha(*e['DTEND'], None)
    except (IcsInvalido, ValueError):
        return 1
    if isinstance(fin, datetime) or not isinstance(e['_ini'], date):
        return 1
    return max(1, min((fin - e['_ini']).days, MAX_DIAS_TODO_EL_DIA))


def _inicio_local(v, todo_el_dia, tz_usuario):
    """Pasa el momento a la zona de la persona (los de todo el día quedan a medianoche de su zona)."""
    if todo_el_dia:
        return datetime.combine(v, time(0, 0), tzinfo=tz_usuario)
    return v.astimezone(tz_usuario)


def _cita(e, uid, clave, v, todo_el_dia, tz_usuario, extra=''):
    titulo = _texto(e.get('SUMMARY', ('', {}))[0]) or 'Cita sin título'
    notas = []
    lugar = _texto(e.get('LOCATION', ('', {}))[0])
    if lugar:
        notas.append(f'Lugar: {lugar}')
    desc = _texto(e.get('DESCRIPTION', ('', {}))[0])
    if desc:
        notas.append(desc)
    return {'clave': f'{uid}|{clave}{extra}'[:200], 'titulo': titulo[:160], 'nota': '\n'.join(notas)[:1500],
            'inicio': _inicio_local(v, todo_el_dia, tz_usuario), 'todo_el_dia': todo_el_dia}


def _ocurrencias(e, cambios, tz_usuario, defecto, desde, hasta):
    uid = e['UID'][0]
    if e.get('STATUS', ('', {}))[0].upper() == 'CANCELLED':
        return []
    ini, todo_el_dia = e['_ini'], e['_dia']
    dias = _duracion_dias(e) if todo_el_dia else 1
    inicios = []  # (valor original, valor a mostrar, evento que manda)
    if 'RRULE' in e or e['RDATE']:
        inicios = _expandir(e, ini, todo_el_dia, defecto, desde, hasta, tz_usuario)
    else:
        inicios = [ini]
    excluidas = set()
    for v, params in e['EXDATE']:
        try:
            x, d = _fecha(v, params, defecto)
            excluidas.add(_como_clave(x, d))
        except (IcsInvalido, ValueError):
            pass
    salida = []
    for orig in inicios:
        k = _como_clave(orig, todo_el_dia)
        if k in excluidas:
            continue
        fuente, valor, dia = e, orig, todo_el_dia
        cambio = cambios.get((uid, k))
        if cambio:
            if cambio.get('STATUS', ('', {}))[0].upper() == 'CANCELLED':
                continue
            fuente, valor, dia = cambio, cambio['_ini'], cambio['_dia']
        n = _duracion_dias(fuente) if dia else 1
        for i in range(n):
            v = valor + timedelta(days=i) if dia else valor
            local = _inicio_local(v, dia, tz_usuario)
            fin_local = local + timedelta(days=1) if dia else local + timedelta(seconds=1)
            if fin_local <= desde or local >= hasta:
                continue
            salida.append(_cita(fuente, uid, k, v, dia, tz_usuario, f'#{i}' if i else ''))
    return salida


def _expandir(e, ini, todo_el_dia, defecto, desde, hasta, tz_usuario):
    """Las fechas de inicio de un evento que se repite, entre desde y hasta (con margen por los eventos de varios días)."""
    base = datetime.combine(ini, time(0, 0)) if todo_el_dia else ini
    margen = timedelta(days=MAX_DIAS_TODO_EL_DIA + 1)
    resultado = []
    regla = e.get('RRULE', ('', {}))[0]
    if regla:
        regla = re.sub(r'(?i)(^|;)(RRULE:)', r'\1', regla)
        if todo_el_dia:
            regla = re.sub(r'(?i)(UNTIL=\d{8})(T\d{6}Z?)', r'\1', regla)  # base sin zona: el UNTIL también
        else:
            regla = re.sub(r'(?i)UNTIL=(\d{8})(?!T)', r'UNTIL=\1T235959Z', regla)
            regla = re.sub(r'(?i)UNTIL=(\d{8}T\d{6})(?!Z)', lambda m: f'UNTIL={m.group(1)}Z', regla)
        try:
            r = rrulestr('RRULE:' + regla, dtstart=base)
            a = (desde - margen).replace(tzinfo=None) if todo_el_dia else (desde - margen)
            b = hasta.replace(tzinfo=None) if todo_el_dia else hasta
            if todo_el_dia:
                a, b = datetime.combine(a.date(), time(0, 0)), datetime.combine(b.date(), time(0, 0))
            for x in r.between(a, b, inc=True):
                resultado.append(x.date() if todo_el_dia else x)
                if len(resultado) >= MAX_OCURRENCIAS_POR_EVENTO:
                    break
        except Exception:
            resultado = [ini]  # regla que no entiendo: al menos la primera vez
    else:
        resultado = [ini]
    for v, params in e['RDATE']:
        try:
            x, d = _fecha(v, params, defecto)
            resultado.append(x)
        except (IcsInvalido, ValueError):
            pass
    return list(dict.fromkeys(resultado))
