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


AGENDA = re.compile(r'\b(pago|pagos|pagar|pague|pagado|debo|deuda|deudas|vence|vencen|vencido|vencidos|vencida|vencidas|vencimiento|vencimientos|cuentas|facturas|cuotas|'
                    r'que tengo|tengo algo|tengo alguna|tengo algun\w*|tengo (?:citas|pagos|reuniones|eventos|compromisos|tareas|cosas|pendientes)|tengo nada|que hay|hay algo|hay alguna|hay algun\w*|que me toca|me toca|mi agenda|mi dia|mis citas|'
                    r'como tengo|resumen|pendientes?|me falta|me faltan|que falta|falta por|por hacer|atrasad\w+|citas|reuniones|compromisos|eventos|agendado|'
                    r'quien cumple|quienes cumplen|cumpleanos|cumple|tareas|medicamentos?|pastillas?|remedios?|medicina|vitaminas?|tomar)\b')
TIPOS_PALABRAS = (('pago', r'\b(pago|pagos|pagar|pague|pagado|debo|deuda|deudas|vence|vencen|vencido|vencidos|vencida|vencidas|vencimiento|vencimientos|cuentas|facturas|cuotas|cobros)\b'),
                  ('cumpleanos', r'\b(cumple|cumples|cumpleanos|quien cumple|quienes cumplen)\b'),
                  ('cita', r'\b(cita|citas|reunion|reuniones|compromiso|compromisos|eventos?|agendado)\b'),
                  ('medicamento', r'\b(medicamentos?|pastillas?|remedios?|medicina|vitaminas?|tomar|tomo)\b'),
                  ('tarea', r'\b(tareas?|por hacer|me falta hacer|me faltan)\b'))
ETIQUETA = {'medicamento': 'medicamentos', 'pago': 'pagos', 'cita': 'citas', 'cumpleanos': 'cumpleaños', 'tarea': 'tareas'}


def _agenda(usuario, t, normal, ahora):
    """Una sola ruta para "¿qué tengo…?", "¿debo pagar algo…?", "¿cuánto debo?", "¿qué cumpleaños vienen?", "¿qué me falta?"."""
    from organizar.agenda import como_json, ocurrencias, rango_dias
    hoy = ahora.date()
    normal = re.sub(r'\bde (hoy|manana|pasado manana)\b', r'\1', normal)
    tipos = [tp for tp, rx in TIPOS_PALABRAS if re.search(rx, t)]
    solo_pagos = tipos == ['pago']
    f = fechas_mod.extraer(normal, ahora)
    pide_total = bool(re.search(r'\b(cuanto|total|cuanta plata|cuanta)\b', t)) and solo_pagos
    vencidos = bool(re.search(r'\b(vencid\w+|atrasad\w+|sin pagar|se me paso|se me pasaron|retrasad\w+)\b', t))
    faltan = (bool(re.search(r'\b(me falta|me faltan|que falta|falta por|por hacer|pendientes?)\b', t)) and not (solo_pagos and re.search(r'\bpendientes?\b', t)) or tipos == ['tarea']) and not f.fecha and not re.search(r'\b(semana|mes)\b', t)
    from calendar import monthrange

    pendientes_pago = solo_pagos and bool(re.search(r'\bpendientes?\b', t))
    if vencidos or (faltan and solo_pagos and not pendientes_pago):
        xs = [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy - timedelta(days=90), 90), tipos=tipos or None, incluir_hechos=False) if x['vencido']]
        nombre = ETIQUETA.get(tipos[0], 'cosas') if len(tipos) == 1 else 'cosas'
        if not xs:
            return {'accion': 'consultar', 'respuesta': f'No tienes {nombre} vencidos. ¡Estás al día!', 'items': []}
        total = sum(x['monto'] or 0 for x in xs)
        cola = f' En total son {pesos(total)}.' if total and solo_pagos else ''
        return {'accion': 'consultar', 'respuesta': f'Tienes {len(xs)} vencido{"s" if len(xs) > 1 else ""}: ' + _unir(_lista(xs)) + '.' + cola, 'items': [como_json(x) for x in xs[:8]]}

    if faltan:
        # Lo que me falta por hacer: lo atrasado, lo de hoy y lo que no tiene fecha
        atras = [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy - timedelta(days=30), 30), tipos=tipos or None, incluir_hechos=False) if x['vencido']]
        de_hoy = ocurrencias(usuario, *rango_dias(usuario, hoy, 1), tipos=tipos or None, incluir_hechos=False)
        sin = list(usuario.registros.filter(inicio__isnull=True, hecho_en__isnull=True).exclude(tipo__in=['dato', 'enlace'])[:6])
        partes = []
        if atras:
            partes.append('Atrasado: ' + _unir(_lista(atras)) + '.')
        if de_hoy:
            partes.append('Para hoy: ' + _unir(_lista(de_hoy)) + '.')
        if sin:
            partes.append('Pendientes sin fecha: ' + _unir([r.titulo for r in sin]) + '.')
        if not partes:
            return {'accion': 'consultar', 'respuesta': 'No te falta nada por ahora. ¡Estás al día!', 'items': []}
        return {'accion': 'consultar', 'respuesta': ' '.join(partes), 'items': [como_json(x) for x in (atras + de_hoy)[:10]]}

    # ¿De qué días hablas?
    if re.search(r'\bsemana\b', t):
        ini, fin, cuando = *rango_dias(usuario, hoy, 7), 'esta semana'
    elif re.search(r'\bmes\b', t):
        ini, fin, cuando = *rango_dias(usuario, hoy, monthrange(hoy.year, hoy.month)[1] - hoy.day + 1), 'este mes'
    elif f.fecha:
        ini, fin = rango_dias(usuario, f.fecha, 1)
        cuando = fecha_texto(f.fecha, hoy)
    elif tipos == ['cumpleanos']:
        ini, fin, cuando = *rango_dias(usuario, hoy, 60), 'los próximos dos meses'
    elif solo_pagos:
        ini, fin, cuando = *rango_dias(usuario, hoy, 31), 'los próximos 30 días'
    else:
        ini, fin = rango_dias(usuario, hoy, 1)
        cuando = 'hoy'
    xs = ocurrencias(usuario, ini, fin, tipos=tipos or None, incluir_hechos=False)
    nombre = ETIQUETA.get(tipos[0], 'cosas') if len(tipos) == 1 else None
    if not xs and pide_total:
        return {'accion': 'consultar', 'respuesta': f'No debes nada para {cuando}. ¡Estás al día!', 'items': []}
    if not xs:
        if nombre:
            return {'accion': 'consultar', 'respuesta': f'No tienes {nombre} para {cuando}.' if cuando.startswith(('hoy', 'mañana', 'pasado', 'el ', 'esta ', 'este ')) else f'No tienes {nombre} en {cuando}.', 'items': []}
        libre = cuando in ('hoy', 'mañana', 'pasado mañana')
        return {'accion': 'consultar', 'respuesta': f'No tienes nada para {cuando}. ¡Día libre!' if libre else f'No tienes nada agendado para {cuando}.', 'items': []}
    total = sum(x['monto'] or 0 for x in xs)
    if solo_pagos:
        cola = f' En total son {pesos(total)}.' if total else ''
        if pide_total or pendientes_pago:
            # Lo que debes = lo vencido que sigue sin pagar + lo que cae en esos días
            atras = [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy - timedelta(days=90), 90), tipos=['pago'], incluir_hechos=False) if x['vencido'] and x not in xs]
            todos = atras + xs
            total = sum(x['monto'] or 0 for x in todos)
            ven = f' (incluye {len(atras)} vencido{"s" if len(atras) > 1 else ""})' if atras else ''
            return {'accion': 'consultar', 'respuesta': f'Debes {pesos(total)} para {cuando}{ven}: ' + _unir(_lista(todos)) + '.' if total else 'Tienes ' + _unir(_lista(todos)) + '.',
                    'items': [como_json(x) for x in todos[:8]]}
        return {'accion': 'consultar', 'respuesta': f'Sí. Para {cuando} tienes {len(xs)} pago{"s" if len(xs) > 1 else ""}: ' + _unir(_lista(xs)) + '.' + cola,
                'items': [como_json(x) for x in xs[:8]]}
    cabeza = f'Para {cuando} tienes: ' if not nombre else f'{ETIQUETA[tipos[0]].capitalize()} para {cuando}: '
    return {'accion': 'consultar', 'respuesta': cabeza + _unir(_lista(xs)) + '.', 'items': [como_json(x) for x in xs[:12]]}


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

    # ¿Cuándo es X? ("cuándo es la reunión con Camila", "cuándo tengo el dentista"): la próxima vez que aparece
    m = re.search(r'\b(?:cuando|a que hora) (?:es|son|tengo|toca|era|fue|me toca|voy a tener|tendre|vence|vencen) (?:mi |mis |la |el |los |las |lo de |lo del |ese |esa )?(.+)$', t)
    if m and not re.search(r'\b(cumple|cumpleanos)\b', t):
        buscadas = _palabras(re.sub(r'\b(proxima|proximo|siguiente|otra vez|lunes|martes|miercoles|jueves|viernes|sabado|domingo|hoy|manana|semana)\b', '', m.group(1)))
        if buscadas:
            xs = [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy, 366), incluir_hechos=False)
                  if all(w[:5] in sin_tildes((x['titulo'] + ' ' + ' '.join(x['personas'])).lower()) for w in buscadas)]
            if xs:
                x = xs[0]
                cuando = x['fecha_texto'] + (f" a las {x['hora_texto']}" if x['hora_texto'] and not x['hora_texto'].startswith('hacia') else (f" {x['hora_texto']}" if x['hora_texto'] else ''))
                return {'accion': 'consultar', 'respuesta': f"{x['titulo']}: {cuando.rstrip('.')}.", 'items': [como_json(x)]}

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

    # Todo lo de la agenda: pagos, citas, cumpleaños y pendientes de hoy, mañana, el viernes, esta semana, este mes, vencidos…
    if AGENDA.search(t):
        r = _agenda(usuario, t, normal, ahora)
        if r:
            return r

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
