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


def _cuando_natural(x):
    """"el viernes 4 de diciembre a la 1:00 p. m.", "mañana a las 3:00 p. m.", "hoy"."""
    dia = x['fecha_texto']
    if dia not in ('hoy', 'mañana', 'pasado mañana') and not dia.startswith('el '):
        dia = 'el ' + dia
    h = x['hora_texto']
    if not h:
        return dia
    if h.startswith('hacia'):
        return f'{dia} {h}'
    return f"{dia} {'a la' if h.startswith('1:') else 'a las'} {h}"


NOMBRES_DE_EVENTO = re.compile(r'^(cita|reunion|reunión|junta|consulta|entrevista|audiencia|clase|examen|control|sesion|sesión|terapia|vuelo|almuerzo|cena|desayuno|llamada|visita|evento)\b', re.I)


def _respuesta_cuando(x):
    """"Tu cita médica es el viernes 4 de diciembre a la 1:00 p. m." (y no "Graba una cita médica: viernes 4…")."""
    titulo = x['titulo'].strip().rstrip('.')
    if NOMBRES_DE_EVENTO.match(titulo):
        return f'Tu {titulo[0].lower() + titulo[1:]} es {_cuando_natural(x).rstrip(".")}.'
    return f'{titulo}: {_cuando_natural(x).rstrip(".")}.'


def _respuesta_proxima_cita(x):
    """"Tu próxima cita de odontología es mañana a las 11:00 a. m." (sin repetir el título entre paréntesis)."""
    titulo = x['titulo'].strip().rstrip('.')
    cuando = _cuando_natural(x).rstrip('.')
    m = re.match(r'^cita\b\s*(.*)$', titulo, re.I)
    if m:
        resto = m.group(1).strip()
        return f'Tu próxima cita{" " + resto if resto else ""} es {cuando}.'
    return f'Tu próxima cita es {titulo}, {cuando}.'


def _unir(frases):
    if not frases:
        return ''
    t = frases[0] if len(frases) == 1 else '; '.join(frases[:-1]) + ' y ' + frases[-1]
    return t[:-1] if t.endswith('.') else t


def _grupos_atrasados(xs):
    """Lo atrasado agrupado: un medicamento o pago que se repite sale UNA vez ("sin marcar desde el 7 de diciembre"), no una por día."""
    grupos, orden = {}, []
    for x in xs:
        clave = x['registro'].id if x['registro'].repeticion else ('uno', x['id'], x['ocurrencia'])
        if clave not in grupos:
            grupos[clave] = []
            orden.append(clave)
        grupos[clave].append(x)
    return [grupos[c] for c in orden]


def _desde(x):
    d = x['fecha_texto']
    return d if d.startswith('el ') or d in ('hoy', 'ayer') else 'el ' + d


def _frase_grupo(g):
    x = g[0]
    if len(g) == 1:
        extra = f" ({x['monto_texto']})" if x['monto_texto'] else ''
        return f"{x['titulo']}{extra}, {x['fecha_texto']}"
    return f"{x['titulo']} ({len(g)} días sin marcar, desde {_desde(x)})"


def _una_linea_atrasados(xs, ids_hoy=()):
    """"Tienes atrasado: Medicamentos para la noche (7 días sin marcar, desde el lunes 7 de diciembre)." o, si son varias cosas, solo cuántas."""
    gs = _grupos_atrasados(xs)
    if len(gs) == 1 and gs[0][0]['id'] in ids_hoy:  # lo mismo que ya se dijo para hoy: no repetir el título
        return f"De eso mismo tienes {len(gs[0])} día{'s' if len(gs[0]) > 1 else ''} atrasado{'s' if len(gs[0]) > 1 else ''}, desde {_desde(gs[0][0])}."
    if len(gs) <= 2:
        return 'Tienes atrasado: ' + _unir([_frase_grupo(g) for g in gs]) + '.'
    return f'Tienes {len(gs)} cosas atrasadas, la más antigua desde {_desde(min(xs, key=lambda x: x["cuando"]))}.'


AGENDA = re.compile(r'\b(hueco|huecos|libre|disponible|disponibilidad|espacio|actividades|actividad|recordatorios|recordatorio|planes|proxim[oa]|siguiente|que sigue|suma|sumar|pago|pagos|pagar|pague|pagado|debo|deuda|deudas|vence|vencen|vencido|vencidos|vencida|vencidas|vencimiento|vencimientos|cuentas|facturas|cuotas|'
                    r'que tengo|tengo algo|tengo alguna|tengo algun\w*|tengo (?:citas|pagos|reuniones|eventos|compromisos|tareas|cosas|pendientes)|tengo nada|que hay|hay algo|hay alguna|hay algun\w*|que me toca|me toca|mi agenda|mi dia|mis citas|'
                    r'como tengo|resumen|pendientes?|me falta|me faltan|que falta|falta por|por hacer|atrasad\w+|citas|reuniones|compromisos|eventos|agendado|'
                    r'quien cumple|quienes cumplen|cumpleanos|cumple|tareas|medicamentos?|pastillas?|remedios?|medicina|vitaminas?|tomar)\b')
TIPOS_PALABRAS = (('pago', r'\b(pago|pagos|pagar|pague|pagado|debo|deuda|deudas|vence|vencen|vencido|vencidos|vencida|vencidas|vencimiento|vencimientos|cuentas|facturas|cuotas|cobros)\b'),
                  ('cumpleanos', r'\b(cumple|cumples|cumpleanos|quien cumple|quienes cumplen)\b'),
                  ('cita', r'\b(cita|citas|reunion|reuniones|compromiso|compromisos|eventos?)\b'),
                  ('medicamento', r'\b(medicamentos?|pastillas?|remedios?|medicina|vitaminas?|tomar|tomo)\b'),
                  ('tarea', r'\b(tareas?|por hacer|me falta hacer|me faltan)\b'))
ETIQUETA = {'medicamento': 'medicamentos', 'pago': 'pagos', 'cita': 'citas', 'cumpleanos': 'cumpleaños', 'tarea': 'tareas'}


GENERICAS = {'cita', 'citas', 'pago', 'pagos', 'reunion', 'reuniones', 'evento', 'eventos', 'compromiso', 'compromisos', 'tarea', 'tareas', 'cumpleanos', 'actividad'}
MEDICA = re.compile(r'^(?:medic[oa]s?|medicas|salud)$')
MEDICOS = re.compile(r'(medic|doctor|dentista|odontolog|cardiolog|pediatr|ginecolog|dermatolog|oftalmolog|optometr|ortoped|urolog|psicolog|psiquiatr|'
                     r'nutricion|fisioterap|terapia|laboratorio|examen|vacuna|especialista|clinica|hospital|eps|salud|control|consulta)')
ESTRUCTURA = set(('pago pagos pagar pague pagado debo deuda deudas vence vencen vencido vencidos vencida vencidas vencimiento vencimientos cuentas facturas cuotas '
                  'tengo tener hay algo alguna algun cita citas reunion reuniones compromiso compromisos evento eventos actividad actividades recordatorio recordatorios '
                  'tarea tareas pendiente pendientes cumpleanos cumple cumples medicamento medicamentos agenda agendado programado hoy manana pasado semana mes proximo proxima '
                  'siguiente este esta estos estas esa ese del para por con sin sobre antes despues tarde noche mañana suma total cuanto cuanta falta faltan hacer toca '
                  'viernes lunes martes miercoles jueves sabado domingo sigue lleva voy llevo mis mi tus tu '
                  'como resumen dia dias vienen viene vendran enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre '
                  'tomo tomar remedio remedios pastilla pastillas medicina vitamina vitaminas dime decir puedes sabes quiero favor porfa saber cuando cuales cual quien '
                  'ahorita ahora oiga oye disculpe disculpa entonces pues ver ya vencer venciendo vencera venceran quedan queda cuantas cuantos estan esta estoy semana proximos proximas siguientes ultimos algunos algunas ninguno ninguna nada agendados agendadas programados').split())
MOMENTO = (('manana', r'\b(en la manana|por la manana|de la manana|temprano)\b', 0, 12), ('tarde', r'\b(en la tarde|por la tarde|de la tarde)\b', 12, 19),
           ('noche', r'\b(en la noche|por la noche|de la noche)\b', 19, 24))


def _agenda(usuario, t, normal, ahora):
    """Una sola ruta para "¿qué tengo…?", "¿debo pagar algo…?", "¿cuánto debo?", "¿qué cumpleaños vienen?", "¿qué me falta?",
    "¿cuál es mi próxima cita?", "¿cuánto es el arriendo?"…"""
    from calendar import monthrange

    from organizar.agenda import como_json, ocurrencias, rango_dias
    hoy = ahora.date()
    normal = re.sub(r'\bde (hoy|manana|pasado manana)\b', r'\1', normal)
    t = re.sub(r'\b(?:ahorita|ahora|en este momento)\b', 'hoy', t)
    normal = re.sub(r'\b(?:ahorita|ahora|en este momento)\b', 'hoy', normal)
    # "qué debo hacer hoy" pregunta por todo lo de hoy, no solo por pagos
    t = re.sub(r'\b(?:debo|tengo que|hay que|me toca|toca) hacer\b', 'que tengo', t)
    normal = re.sub(r'\b(?:debo|tengo que|hay que|me toca|toca) hacer\b', 'que tengo', normal)
    tipos = [tp for tp, rx in TIPOS_PALABRAS if re.search(rx, t)]
    solo_pagos = tipos == ['pago']
    nombre = ETIQUETA.get(tipos[0], 'cosas') if len(tipos) == 1 else None
    f = fechas_mod.extraer(normal, ahora)
    mm = re.search(r'\b(?:en|durante|para|de|del mes de)(?: el mes de)? ' + fechas_mod.MES_RE + r'\b(?! \d)', t)
    mes_pedido = fechas_mod.MESES[mm.group(1)] if mm else None
    proximo_mes = bool(re.search(r'\b(proximo mes|mes que viene|mes siguiente)\b', t))
    sin_dia = not (f.fecha or f.fecha_limite) or proximo_mes
    # Palabras sueltas que piden algo concreto ("arriendo", "contador", "tarjeta visa")
    extras = [w for w in _palabras(re.sub(r'\b(que se|que tengo que|lo que)\b', ' ', t)) if w not in ESTRUCTURA and len(w) > 3 and not w.isdigit()]
    libre = bool(re.search(r'\b(hueco|huecos|libre|disponible|disponibilidad|espacio)\b', t))
    if libre:
        extras = []
        tipos = []
        solo_pagos = False
        nombre = None
    pide_total = bool(re.search(r'\b(cuanto|cuanta|total|suma|sumar)\b', t)) and solo_pagos
    proximo = bool(re.search(r'\b(proxim[oa]|siguiente|que sigue)\b', t)) and not proximo_mes and not re.search(r'\b(proximos|siguientes)\b', t)
    vencidos = bool(re.search(r'\b(vencid\w+|atrasad\w+|sin pagar|se me paso|se me pasaron|retrasad\w+)\b', t))
    pendientes_pago = solo_pagos and bool(re.search(r'\bpendientes?\b', t))
    faltan = (bool(re.search(r'\b(me falta|me faltan|que falta|falta por|por hacer|pendientes?)\b', t)) and not pendientes_pago or tipos == ['tarea']) \
        and not f.fecha and not f.fecha_limite and not re.search(r'\b(semana|mes)\b', t)

    def atrasados(tp=None):
        return [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy - timedelta(days=90), 90), tipos=tp or None, incluir_hechos=False) if x['vencido']]

    def filtrar(xs):
        """Por momento del día ("en la tarde"), por hora exacta ("a las 10 am") y por palabras concretas ("arriendo")."""
        for _, rx, h0, h1 in MOMENTO:
            if re.search(rx, t):
                xs = [x for x in xs if x['hora'] and h0 <= x['hora'].hour < h1]
        if f.hora and not f.hora_aproximada:
            xs = [x for x in xs if x['hora'] and x['hora'].hour == f.hora.hour]
        if extras:
            def coincide(x, w):
                texto = sin_tildes((x['titulo'] + ' ' + ' '.join(x['personas'])).lower())
                if MEDICA.match(w):  # "cita médica" también es el dentista, el cardiólogo, el laboratorio…
                    return bool(MEDICOS.search(texto))
                return w[:5] in texto
            xs = [x for x in xs if any(coincide(x, w) for w in extras)]
        return xs

    if vencidos or (faltan and solo_pagos):
        xs = atrasados(tipos)
        if not xs:
            return {'accion': 'consultar', 'respuesta': f'No tienes {nombre or "cosas"} vencidos. ¡Estás al día!', 'items': []}
        total = sum(x['monto'] or 0 for x in xs)
        cola = f' En total son {pesos(total, usuario.moneda)}.' if total and solo_pagos else ''
        gs = _grupos_atrasados(xs)
        return {'accion': 'consultar', 'respuesta': f'Tienes {len(gs)} vencido{"s" if len(gs) > 1 else ""}: ' + _unir([_frase_grupo(g) for g in gs[:8]]) + '.' + cola,
                'items': [como_json(g[0]) for g in gs[:8]]}

    if faltan:
        # "¿Qué tengo pendiente?": primero lo de hoy, corto. Lo atrasado va en una sola línea y lo demás se ofrece como pregunta.
        atras = atrasados(tipos)
        de_hoy = ocurrencias(usuario, *rango_dias(usuario, hoy, 1), tipos=tipos or None, incluir_hechos=False)
        sin = list(usuario.registros.filter(inicio__isnull=True, hecho_en__isnull=True).exclude(tipo__in=['dato', 'enlace'])[:6])
        partes = []
        if de_hoy:
            partes.append('Para hoy: ' + _unir(_lista(de_hoy, 5)) + ('' if len(de_hoy) <= 5 else f' y {len(de_hoy) - 5} más') + '.')
        if sin:
            partes.append('Sin fecha: ' + _unir([r.titulo for r in sin[:3]]) + ('' if len(sin) <= 3 else f' y {len(sin) - 3} más') + '.')
        if atras:
            partes.append(_una_linea_atrasados(atras, {x['id'] for x in de_hoy}))
        if not partes:
            return {'accion': 'consultar', 'respuesta': 'No te falta nada por ahora. ¡Estás al día!', 'items': []}
        if not de_hoy:
            partes.insert(0, 'Para hoy no tienes nada.')
        partes.append('¿Quieres saber lo de mañana' + (' o lo atrasado' if atras else '') + '?')
        return {'accion': 'consultar', 'respuesta': ' '.join(partes), 'items': [como_json(x) for x in de_hoy[:6]]}

    # ¿De qué días hablas?
    if re.search(r'\bsemana\b', t):
        ini, fin, cuando = *rango_dias(usuario, hoy, 7), 'esta semana'
    elif proximo_mes:
        sig = (hoy.replace(day=1) + timedelta(days=32)).replace(day=1)
        ini, fin = rango_dias(usuario, sig, monthrange(sig.year, sig.month)[1])
        cuando = 'el próximo mes'
    elif re.search(r'\bmes\b', t):
        ini, fin, cuando = *rango_dias(usuario, hoy, monthrange(hoy.year, hoy.month)[1] - hoy.day + 1), 'este mes'
    elif mes_pedido and not f.fecha:
        n_mes = mes_pedido
        anio = hoy.year + (1 if n_mes < hoy.month else 0)
        primero = hoy if n_mes == hoy.month else hoy.replace(year=anio, month=n_mes, day=1)
        ini, fin = rango_dias(usuario, primero, monthrange(primero.year, primero.month)[1] - primero.day + 1)
        cuando = fechas_mod.MESES_NOMBRE[n_mes - 1]
    elif f.fecha:
        ini, fin = rango_dias(usuario, f.fecha, 1)
        cuando = fecha_texto(f.fecha, hoy)
    elif f.fecha_limite:
        ini, fin = rango_dias(usuario, hoy, max(1, (f.fecha_limite - hoy).days + 1))
        cuando = ('antes del ' + ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'][f.fecha_limite.weekday()]) if (f.fecha_limite - hoy).days < 7 else 'esas fechas'
    elif proximo or extras:
        ini, fin, cuando = *rango_dias(usuario, hoy, 400), 'lo que viene'
    elif tipos == ['cumpleanos']:
        ini, fin, cuando = *rango_dias(usuario, hoy, 60), 'los próximos dos meses'
    elif solo_pagos:
        ini, fin, cuando = *rango_dias(usuario, hoy, 31), 'los próximos 30 días'
    else:
        ini, fin = rango_dias(usuario, hoy, 1)
        cuando = 'hoy'
    xs = filtrar(ocurrencias(usuario, ini, fin, tipos=tipos or None, incluir_hechos=False))
    if (pide_total or pendientes_pago) and not extras:
        # Lo que debes = lo vencido que sigue sin pagar + lo que cae en esos días
        xs = [x for x in atrasados(['pago']) if x not in xs] + xs
    if libre:
        momento = next((n for n, rx, *_ in MOMENTO if re.search(rx, t)), None)
        donde = cuando + (' en la ' + momento if momento else '')
        if not xs:
            return {'accion': 'consultar', 'respuesta': f'Sí, tienes libre {donde}: no hay nada agendado.', 'items': []}
        return {'accion': 'consultar', 'respuesta': f'{donde.capitalize()} ya tienes: ' + _unir(_lista(xs)) + '. El resto del tiempo lo tienes libre.', 'items': [como_json(x) for x in xs[:8]]}
    if proximo and xs:
        x = xs[0]
        cuando_x = _cuando_natural(x)
        pref = {'cumpleanos': 'El próximo cumpleaños es', 'pago': 'El próximo pago es', 'cita': 'Tu próxima cita es'}.get(tipos[0] if len(tipos) == 1 else '', 'Lo próximo que tienes es')
        monto = f" ({x['monto_texto']})" if x['monto_texto'] else ''
        if pref.startswith('Tu próxima cita'):
            return {'accion': 'consultar', 'respuesta': _respuesta_proxima_cita(x), 'items': [como_json(x)]}
        return {'accion': 'consultar', 'respuesta': f"{pref}: {x['titulo']}{monto}, {cuando_x.rstrip('.')}.", 'items': [como_json(x)]}
    if not xs:
        ya = ' de eso' if extras else ''
        if pide_total or pendientes_pago:
            return {'accion': 'consultar', 'respuesta': f'No debes nada para {cuando}. ¡Estás al día!', 'items': []}
        if nombre:
            return {'accion': 'consultar', 'respuesta': f'No tienes {nombre}{ya} para {cuando}.' if cuando.startswith(('hoy', 'mañana', 'pasado', 'el ', 'esta ', 'este ', 'antes', 'lo que')) else f'No tienes {nombre}{ya} en {cuando}.', 'items': []}
        libre = cuando in ('hoy', 'mañana', 'pasado mañana')
        return {'accion': 'consultar', 'respuesta': f'No tienes nada para {cuando}. ¡Día libre!' if libre and not extras else f'No tienes nada agendado{ya} para {cuando}.', 'items': []}
    total = sum(x['monto'] or 0 for x in xs)
    if solo_pagos:
        cola = f' En total son {pesos(total, usuario.moneda)}.' if total and len(xs) > 1 else ''
        if pide_total:
            ven = sum(1 for x in xs if x['vencido'])
            incl = f' (incluye {ven} vencido{"s" if ven > 1 else ""})' if ven else ''
            return {'accion': 'consultar', 'respuesta': (f'Debes {pesos(total, usuario.moneda)} para {cuando}{incl}: ' if total and not extras else 'Es: ') + _unir(_lista(xs)) + '.',
                    'items': [como_json(x) for x in xs[:8]]}
        return {'accion': 'consultar', 'respuesta': f'Sí. Para {cuando} tienes {len(xs)} pago{"s" if len(xs) > 1 else ""}: ' + _unir(_lista(xs)) + '.' + cola,
                'items': [como_json(x) for x in xs[:8]]}
    cabeza = f'Para {cuando} tienes: ' if not nombre else f'{ETIQUETA[tipos[0]].capitalize()} para {cuando}: '
    return {'accion': 'consultar', 'respuesta': cabeza + _unir(_lista(xs)) + '.', 'items': [como_json(x) for x in xs[:12]]}


def _enlaces(usuario, t, ahora):
    """"¿Qué enlaces guardé sobre recetas?", "¿qué guardé en descubrimientos la semana pasada?": solo mis descubrimientos."""
    from organizar.models import Enlace
    qs = usuario.enlaces.all()
    desde = None
    if re.search(r'\b(semana pasada|ultima semana|esta semana)\b', t):
        desde = ahora - timedelta(days=14 if 'pasada' in t else 7)
    elif re.search(r'\b(mes pasado|este mes)\b', t):
        desde = ahora - timedelta(days=31 if 'este' in t else 62)
    palabras = [w for w in _palabras(t) if w not in ('enlaces', 'enlace', 'descubrimientos', 'descubrimiento', 'hallazgos', 'hallazgo', 'guarde', 'guardado', 'guardados', 'semana', 'pasada', 'mes', 'ultima', 'links', 'link', 'sobre')]
    if desde:
        from django.utils import timezone as tz
        qs = qs.filter(creado__gte=desde if tz.is_aware(desde) else tz.make_aware(desde))
    xs = _buscar_enlaces_qs(qs, palabras) if palabras else list(qs[:8])
    tema = ' sobre ' + ' '.join(palabras) if palabras else ''
    if not xs:
        return {'accion': 'consultar', 'respuesta': f'No tienes enlaces guardados{tema}.', 'items': []}
    return {'accion': 'consultar', 'respuesta': f'Tienes {len(xs)} enlace{"s" if len(xs) > 1 else ""} guardado{"s" if len(xs) > 1 else ""}{tema}: ' + _unir([e.titulo or e.url for e in xs[:6]]) + '.',
            'enlaces': [{'titulo': e.titulo or e.url, 'url': e.url, 'imagen': e.imagen, 'sitio': e.sitio} for e in xs[:6]], 'items': []}


def _buscar_enlaces_qs(qs, palabras):
    q = Q()
    for w in palabras:
        q |= Q(titulo__icontains=w[:5]) | Q(descripcion__icontains=w[:5]) | Q(lugar__icontains=w[:5]) | Q(nota__icontains=w[:5]) | Q(categoria__icontains=w[:5])
    return list(qs.filter(q)[:10])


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
        if re.search(r'\b(proxim[oa]|siguiente)\b', m.group(1)):
            buscadas = [w for w in buscadas if w not in GENERICAS]  # "mi próxima cita" pregunta por la agenda, no por un título con "cita"
        if buscadas:
            xs = [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy, 366), incluir_hechos=False)
                  if all(w[:5] in sin_tildes((x['titulo'] + ' ' + ' '.join(x['personas'])).lower()) for w in buscadas)]
            if xs:
                x = xs[0]
                return {'accion': 'consultar', 'respuesta': _respuesta_cuando(x), 'items': [como_json(x)]}

    # ¿Dónde dejé…?
    m = re.search(r'\b(?:donde (?:deje|estan|esta|guarde|quedo|quedaron|puse|puso|meti|tengo|pongo|queda|quedan|anote|apunte)) (?:mis |mi |las |los |el |la )?(.+)$', t)
    if m:
        buscadas = _palabras(m.group(1))
        mejor, puntos = None, 0
        for c in usuario.cosas.all():
            n = sin_tildes(c.nombre.lower())
            p = sum(1 for w in buscadas if w[:5] in n)
            if p > puntos:
                mejor, puntos = c, p
        # Tiene que coincidir con casi todo lo que se pidió ("papeles del seguro del carro" no es "llaves del carro")
        if mejor and puntos >= max(1, round(len(buscadas) * 0.67)):
            return {'accion': 'consultar', 'respuesta': f'{mejor.nombre}: {mejor.lugar}.', 'items': []}
        datos = _buscar_registros(usuario, buscadas, tipos=['dato'])
        if datos:
            return {'accion': 'consultar', 'respuesta': datos[0].titulo + (f'. {datos[0].nota}' if datos[0].nota else '.'), 'items': []}
        return {'accion': 'consultar', 'respuesta': f'No tengo guardado dónde está eso. Cuando lo guardes, dime por ejemplo "las llaves del carro están en el cajón".', 'items': []}

    if re.search(r'\b(enlaces?|descubrimientos?|hallazgos?|links?)\b', t):
        return _enlaces(usuario, t, ahora)

    # «¿Cuánto gasté ayer en restaurantes?»: gastos ya hechos, sumados en código y en lista (no las citas de la agenda)
    from .gastos_consulta import es_consulta_de_gastos, responder as responder_gastos
    if es_consulta_de_gastos(t):
        return responder_gastos(usuario, t, normal, ahora)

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


def ya_hecho(usuario, t, ahora):
    """"¿Ya pagué el recibo de la luz?": busca ese pago o pendiente y dice si ya está marcado como hecho."""
    from datetime import timedelta as td
    from organizar.agenda import como_json, ocurrencias, rango_dias
    hoy = ahora.date()
    objeto = re.sub(r'^ya (pague|pago|llame|hice|compre|envie|recogi|tome|renove|entregue|mande)\s*', '', t)
    buscadas = _palabras(objeto)
    xs = [x for x in ocurrencias(usuario, *rango_dias(usuario, hoy - td(days=45), 75), incluir_hechos=True)
          if buscadas and all(w[:5] in sin_tildes((x['titulo']).lower()) for w in buscadas)]
    if not xs:
        return {'accion': 'consultar', 'respuesta': 'No encuentro eso entre lo que me has contado.', 'items': []}
    # el más cercano a hoy
    x = min(xs, key=lambda i: abs((i['fecha'] - hoy).days) if i['fecha'] else 999)
    if x['hecho']:
        return {'accion': 'consultar', 'respuesta': f"Sí, \"{x['titulo']}\" ya está marcado como hecho.", 'items': [como_json(x)]}
    return {'accion': 'consultar', 'respuesta': f"Todavía no: \"{x['titulo']}\" sigue pendiente ({x['fecha_texto']}).", 'items': [como_json(x)]}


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
