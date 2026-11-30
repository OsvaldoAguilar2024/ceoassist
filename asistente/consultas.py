"""Consultas que se responden con la base de datos, sin IA ("¿qué tengo hoy?", "¿cuándo es el cumpleaños de María?",
"¿dónde dejé…?", "¿qué había guardado sobre Cartagena?"). Si no está, se dice "no lo encuentro": nunca se inventa.
Mismo espíritu de responder() y buscarEnAgenda() de AcompañApp."""
import re
from datetime import timedelta

from django.db.models import Q

from . import fechas as fechas_mod
from .normalizar import normalizar, sin_tildes
from .textos import fecha_texto, pesos

VACIAS = set('que cual cuales cuando donde quien es son era eran el la los las un una unos unas de del al a en por para con sin se me mi mis '
             'tu tus su sus lo le les y o hay habia tengo tenia guarde guardado guardada deje esta estan sobre ese esa eso este esta '
             'dime sabes quiero queria saber era'.split())


def _palabras(t):
    return [w for w in t.split() if len(w) > 2 and w not in VACIAS]


def _lista(items, max_n=8):
    out = []
    for x in items[:max_n]:
        cuando = x['fecha_texto'] + (f" a las {x['hora_texto']}" if x['hora_texto'] and not x['hora_texto'].startswith('hacia') else (f" {x['hora_texto']}" if x['hora_texto'] else ''))
        extra = f" ({x['monto_texto']})" if x['monto_texto'] else ''
        out.append(f"{x['titulo']}{extra}, {cuando}")
    return out


def _unir(frases):
    if not frases:
        return ''
    t = frases[0] if len(frases) == 1 else '; '.join(frases[:-1]) + ' y ' + frases[-1]
    return t[:-1] if t.endswith('.') else t


def responder(usuario, frase, ahora):
    from organizar.agenda import como_json, ocurrencias, rango_dias
    normal, _ = normalizar(frase)
    t = ' '.join(normal.split())
    hoy = ahora.date()

    # Lo que sé de una persona: "¿qué sé de María?", "¿qué le gusta a mi mamá?", "¿qué tengo con Camila?"
    m = re.search(r'(?:que se de|que sabes de|que sabemos de|que le gusta (?:a|al)|que tengo (?:pendiente )?con) (?:mi |la |el )?(.+?)\??$', t)
    if m:
        quien = m.group(1).strip()
        c = next((c for c in usuario.contactos.all() if any(sin_tildes(n.lower()) == quien or sin_tildes(n.lower()).replace('mi ', '') == quien
                                                              for n in c.nombres())), None)
        if not c:
            return {'accion': 'consultar', 'respuesta': f'Todavía no sé nada de {quien}. Cuando me hables de esa persona, la guardo.', 'items': []}
        partes = [f'{c.nombre}' + (f', tu {c.relacion}' if c.relacion else '') + '.']
        if c.cumpleanos:
            partes.append(f'Cumple el {c.cumpleanos.day} de {_mes(c.cumpleanos)}.')
        if c.notas:
            partes.append(c.notas.strip().rstrip('.') + '.')
        for r in c.registros.filter(tipo='dato').order_by('-creado')[:5]:
            partes.append(r.titulo.rstrip('.') + '.')
        xs = [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy, 60)) if c in x['registro'].personas.all() and not x['hecho']][:6]
        if xs:
            partes.append('Lo que viene con ' + c.nombre.split()[0] + ': ' + '; '.join(f"{x['titulo']} ({x['fecha_texto']})" for x in xs) + '.')
        elif len(partes) == 1:
            partes.append('No tengo más datos todavía.')
        return {'accion': 'consultar', 'respuesta': ' '.join(partes), 'items': [como_json(x) for x in xs]}

    # Cumpleaños de alguien
    m = re.search(r'(?:cumpleanos|cumple) (?:de|del) (?:mi |la |el )?(.+)$|cuando cumple (?:anos )?(?:mi |la |el )?(.+)$', t)
    if m:
        quien = (m.group(1) or m.group(2)).strip()
        for c in usuario.contactos.all():
            if any(sin_tildes(n) in quien or quien in sin_tildes(n) for n in c.nombres()) and c.cumpleanos:
                return {'accion': 'consultar', 'respuesta': f'El cumpleaños de {c.nombre} es el {c.cumpleanos.day} de {_mes(c.cumpleanos)}.', 'items': []}
        for r in usuario.registros.filter(tipo='cumpleanos'):
            if all(w in sin_tildes(r.titulo) for w in _palabras(quien)) and r.inicio:
                return {'accion': 'consultar', 'respuesta': f'{r.titulo}: el {r.inicio.day} de {_mes(r.inicio)}.', 'items': []}
        return {'accion': 'consultar', 'respuesta': f'No tengo guardado el cumpleaños de {quien}. Dime "el cumpleaños de {quien} es el…" y lo guardo.', 'items': []}

    # Cumpleaños que vienen
    if re.search(r'\b(quien cumple|que cumpleanos|cumpleanos)\b', t):
        ini, fin = rango_dias(usuario, hoy, 60)
        xs = ocurrencias(usuario, ini, fin, tipos=['cumpleanos'])
        if not xs:
            return {'accion': 'consultar', 'respuesta': 'No hay cumpleaños en los próximos dos meses.', 'items': []}
        return {'accion': 'consultar', 'respuesta': 'Cumpleaños que vienen: ' + _unir(_lista(xs)) + '.', 'items': [como_json(x) for x in xs[:8]]}

    # Pagos
    if re.search(r'\b(pago|pagos|pagar|debo|vence|vencen|vencimiento|cuentas|facturas)\b', t):
        ini, fin = rango_dias(usuario, hoy, 31)
        xs = ocurrencias(usuario, ini, fin, tipos=['pago'], incluir_hechos=False)
        if not xs:
            return {'accion': 'consultar', 'respuesta': 'No tienes pagos pendientes en los próximos 30 días.', 'items': []}
        total = sum(x['monto'] or 0 for x in xs)
        cola = f' En total son {pesos(total)}.' if total else ''
        return {'accion': 'consultar', 'respuesta': f'Tienes {len(xs)} pago{"s" if len(xs) > 1 else ""} en los próximos 30 días: ' + _unir(_lista(xs)) + '.' + cola,
                'items': [como_json(x) for x in xs[:8]]}

    # ¿Dónde dejé…?
    m = re.search(r'\b(?:donde (?:deje|estan|esta|guarde|quedo|quedaron)) (?:mis |mi |las |los |el |la )?(.+)$', t)
    if m:
        buscadas = _palabras(m.group(1))
        for c in usuario.cosas.all():
            n = sin_tildes(c.nombre)
            if any(w[:5] in n for w in buscadas):
                return {'accion': 'consultar', 'respuesta': f'{c.nombre}: {c.lugar}.', 'items': []}
        datos = _buscar_registros(usuario, buscadas, tipos=['dato'])
        if datos:
            return {'accion': 'consultar', 'respuesta': datos[0].titulo + (f'. {datos[0].nota}' if datos[0].nota else '.'), 'items': []}
        return {'accion': 'consultar', 'respuesta': f'No tengo guardado dónde está eso. Cuando lo guardes, dime por ejemplo "las llaves del carro están en el cajón".', 'items': []}

    # ¿Qué tengo? (hoy, mañana, el lunes, esta semana…)
    if re.search(r'\b(que tengo|tengo algo|que hay|mi agenda|mi dia|que me toca|mis citas|como tengo|resumen|pendientes?)\b', t):
        if re.search(r'\b(semana)\b', t):
            ini, fin = rango_dias(usuario, hoy, 7)
            cuando = 'esta semana'
        elif re.search(r'\bmes\b', t):
            ini, fin = rango_dias(usuario, hoy, 31)
            cuando = 'este mes'
        else:
            f = fechas_mod.extraer(normal, ahora)
            dia = f.fecha or hoy
            ini, fin = rango_dias(usuario, dia, 1)
            cuando = fecha_texto(dia, hoy)
        xs = ocurrencias(usuario, ini, fin, incluir_hechos=False)
        sin = list(usuario.registros.filter(inicio__isnull=True, hecho_en__isnull=True).exclude(tipo='dato')[:5]) if 'pendiente' in t else []
        if not xs and not sin:
            return {'accion': 'consultar', 'respuesta': f'No tienes nada para {cuando}. ¡Día libre!' if cuando in ('hoy', 'mañana', 'pasado mañana') else f'No tienes nada agendado para {cuando}.', 'items': []}
        texto = f'Para {cuando} tienes: ' + _unir(_lista(xs)) + '.' if xs else ''
        if sin:
            texto += (' ' if texto else '') + 'Pendientes sin fecha: ' + _unir([r.titulo for r in sin]) + '.'
        return {'accion': 'consultar', 'respuesta': texto, 'items': [como_json(x) for x in xs[:12]]}

    # Búsqueda general: "¿qué había guardado sobre Cartagena?", "¿cuál era ese restaurante…?"
    palabras = _palabras(t)
    enlaces = _buscar_enlaces(usuario, palabras)
    registros = _buscar_registros(usuario, palabras)
    if enlaces or registros:
        partes = [f'{e.titulo or e.url}' + (f' ({e.lugar})' if e.lugar else '') for e in enlaces[:5]]
        partes += [r.titulo for r in registros[:5]]
        return {'accion': 'consultar', 'respuesta': 'Encontré esto: ' + _unir(partes) + '.',
                'enlaces': [{'titulo': e.titulo or e.url, 'url': e.url, 'imagen': e.imagen, 'sitio': e.sitio} for e in enlaces[:5]], 'items': []}
    return {'accion': 'consultar', 'respuesta': 'No lo encuentro entre lo que me has contado.', 'items': [], 'sin_datos': True}


def _mes(f):
    from .textos import MESES
    return MESES[f.month - 1]


def _buscar_registros(usuario, palabras, tipos=None):
    if not palabras:
        return []
    qs = usuario.registros.all()
    if tipos:
        qs = qs.filter(tipo__in=tipos)
    q = Q()
    for w in palabras:
        q |= Q(titulo__icontains=w[:6]) | Q(nota__icontains=w[:6])
    return list(qs.filter(q)[:10])


def _buscar_enlaces(usuario, palabras):
    if not palabras:
        return []
    q = Q()
    for w in palabras:
        q |= Q(titulo__icontains=w[:6]) | Q(descripcion__icontains=w[:6]) | Q(lugar__icontains=w[:6]) | Q(nota__icontains=w[:6]) | Q(categoria__icontains=w[:6])
    return list(usuario.enlaces.filter(q)[:10])
