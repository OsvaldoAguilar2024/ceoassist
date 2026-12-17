"""El flujo de una frase (especificación v2): segmentar → normalizar → fechas → entidades → intención → (IA de respaldo) → borrador.

Una sola petición por frase: el navegador manda el texto y recibe el borrador "Esto entendí" o la respuesta a la consulta.
Sin IA tarda milisegundos.
"""
import re
from datetime import date, datetime, time, timedelta

from django.utils import timezone

from . import entidades as ent_mod
from . import fechas as fechas_mod
from . import ruido
from .imperativos import orden_a_infinitivo
from .intencion import PREFIJO_ORDEN, intencion
from .normalizar import normalizar, sin_tildes
from .segmentar import segmentar
from .textos import fecha_texto, hora_texto, minutos_texto, pesos, rrule_en_palabras

# Cortesías y rodeos del habla ("favor, me agendas una cita para…", "quisiera que me anotes…"): no son parte del título
_CORTESIAS = (r'por favor|porfa|favor|hola|buenas|buenos dias|buenas tardes|buenas noches|disculpa|disculpe|gracias|asistente|clara|oye|oiga|dime|sea tan amable|'
              r'si es tan amable|quisiera|me gustaria|quiero|necesito|me ayudas a|me puedes|me podrias|me podria|me puede|me ayuda a|ayudame a|puedes|podrias|podria|puede|'
              r'me das|me haces el favor de|haz|haga|hazme|hagame|que me|que|para que')
_VERBOS_ORDEN = (r'recuerdame|recuerdeme|acuerdame|recordarme|me recuerdas|me recuerda|recordar|no me dejes olvidar|no se me puede olvidar|no me puedo olvidar|'
                 r'que no se me olvide|no olvides|agendame|agenda|agendar|agendas|agende|agendes|agendarias|anotame|anota|anotar|anotas|anote|anotes|apuntame|apunta|apuntar|apuntas|apunte|'
                 r'guardame|guarda|guardar|guardas|guarde|grabame|graba|grabar|grabas|registrame|registra|registrar|registras|registre|programame|programa|programar|programas|programe|'
                 r'incluye|incluyes|incluir|incluyeme|incluya|incluyas|añade|añades|añadir|añademe|añada|anade|anadir|sumame|suma|'
                 r'avisame|avisa|avisar|avisas|me avisas|recuerda|tengo|'
                 r'ponme|pon|poner|pones|ponga|crea|crear|creame|creas|cree|agrega|agregar|agregame|agregas|agregue|reservame|reserva|reservar|reservas|separame|separa|'
                 r'tengo que|debo|hay que')
_RELLENO_ORDEN = (r'que|de|del|la|el|una|un|lo|mi|me|por favor|para|tarea|recordatorio|pendiente|cita nueva|cuando|'
                  r'a mis pendientes|a mi lista de pendientes|a la lista de pendientes|a mi lista|a mi agenda|en mi agenda|en mis pendientes|a pendientes|en la agenda')
_ME_VERBO = r'me(?= (?:agendas|agendarias|anotas|apuntas|guardas|registras|programas|reservas|pones|recuerdas|grabas|separas|ayudas|das|haces)\b)'
_ORDEN_TODO = _VERBOS_ORDEN + '|' + _CORTESIAS + '|' + _ME_VERBO + '|recordatorio|tarea|pendiente|nota'
ORDEN = re.compile(r'^\s*[,.;:]*\s*(?:(?:' + _ORDEN_TODO + r')\b[\s,:;]*)(?:(?:' + _ORDEN_TODO + '|' + _RELLENO_ORDEN + r')\b[\s,:;]*)*')
# "cita para de odontología", "cita para odontología" → "cita de odontología"
PARA_DE = re.compile(r'\b(cita|consulta|control|examen|cirugia|terapia|sesion|turno|revision|chequeo|procedimiento)\s+para(?:\s+de)?\s+(?!el\b|la\b|los\b|las\b|un\b|una\b|hoy\b|manana\b)', re.I)
SOBRANTE_FIN = re.compile(r'(?:\s+|^)(?:pa|lunes|martes|miercoles|jueves|viernes|sabado|domingo|el|la|los|las|a|al|de|del|en|para|por|que|y|con|a las|a la|el dia|este|esta|desde|hasta|antes de|antes del|cada|todos los|avisame|recuerdamelo|me avisas|es|son|sera|era|queda)\s*$')
SOBRANTE_INI = re.compile(r'^(?:y|que|de|el|la|para|por)\s+')
PISTA_FECHA = re.compile(r'\b(quincena|semana|mes|antes de|despues de|proxim\w*|fin de|navidad|ano nuevo|semana santa|puente|vacaciones|'
                         r'cuando|apenas|primeros dias|ultimos dias|inicio de|principio de|mitad de)\b')


# Nombre de una pantalla pegado al inicio ("Personas, ¿cuándo es mi próxima cita?"): no es parte de lo que se pide
ETIQUETA_PANTALLA = re.compile(r'^\s*(?:mi |mis |el |la )?(?:personas|pendientes|tareas|pagos|citas|agenda|cumplea[ñn]os|bienestar|medicamentos|medicinas|'
                               r'descubrimientos|hallazgos|memoria|inicio|asistente|ajustes|contactos)\s*[,:;\-–—]\s*(?=\S)', re.I)


def quitar_etiqueta(frase):
    """Quita el nombre de la pantalla del inicio, solo si va separado con coma/dos puntos y lo que sigue es una frase completa."""
    m = ETIQUETA_PANTALLA.match(frase)
    resto = frase[m.end():] if m else frase
    return resto if m and len(resto.split()) >= 2 else frase


def _limpiar_titulo(original, tramos):
    t = list(original)
    for a, b in tramos:
        for i in range(a, min(b, len(t))):
            t[i] = ' '
    titulo = ' '.join(''.join(t).split())
    base = sin_tildes(titulo)
    m = ORDEN.match(base)
    if m and m.end() < len(titulo):
        titulo = titulo[m.end():]
    for _ in range(4):
        b = sin_tildes(titulo)
        m = SOBRANTE_FIN.search(b)
        if m and m.start() > 0:
            titulo = titulo[:m.start()]
        m = SOBRANTE_INI.match(sin_tildes(titulo))
        if m:
            titulo = titulo[m.end():]
    titulo = titulo.strip(' ,.;:-')
    for _ in range(2):
        m = PARA_DE.search(sin_tildes(titulo))
        if m:
            titulo = titulo[:m.start()] + titulo[m.start():m.end()].replace(' para de ', ' de ').replace(' para ', ' de ') + titulo[m.end():]
    titulo = orden_a_infinitivo(titulo)  # "Paga la tarjeta" → "Pagar la tarjeta"; "llámame al contador" → "Llamar al contador"
    return titulo[:1].upper() + titulo[1:] if titulo else ''


def _propio(texto):
    """Nombre propio con mayúsculas ("laura gómez" → "Laura Gómez"); "mi mamá" se deja como está."""
    t = texto.strip()
    return t if sin_tildes(t).startswith('mi ') else ' '.join(w[:1].upper() + w[1:] for w in t.split())


CUMPLE_DE = re.compile(r'\b(?:cumple\s*anos|cumple|cumpleanos|cumpla\s*anos)\s+(?:de\s+|del\s+)?(.+?)(?=\s+(?:el|es|para|este|esta|manana|y)\b|\s+\d|$)')


def titulo_cumpleanos(frase, normal, ent, contactos):
    """"Cumpleaños de Amparito": el título sale de la persona, no de la frase ("recuérdame el cumple de…", "recuerda cuando cumple años…")."""
    nombres = {cid: ns[0] for cid, ns in contactos}
    if ent.personas:
        a, b, cid, dicho = sorted(ent.personas)[0]
        quien = nombres.get(cid) if any(c == cid for c, _ in ent.aproximadas) else _propio(dicho)
        return f'Cumpleaños de {quien}'
    if ent.nuevas:
        _, _, nombre, rel = ent.nuevas[0]
        quien = f'mi {rel}' if rel and nombre.lower() == rel.lower() else nombre
        return f'Cumpleaños de {quien}'
    m = CUMPLE_DE.search(normal)
    if m and m.group(1).strip():
        a = m.start(1)
        return 'Cumpleaños de ' + _propio(frase[a:m.end(1)].strip(' ,.'))
    return ''


def _contactos(usuario):
    return [(c.id, c.nombres()) for c in usuario.contactos.all()]


def _medicamentos(usuario):
    return list(usuario.registros.filter(tipo='medicamento').values_list('titulo', flat=True)[:30])


def _con_infinitivo(compacta):
    """La intención se decide por el verbo: "toma losartán" y "paga la luz" se miran como "tomar losartán" y "pagar la luz"."""
    q = PREFIJO_ORDEN.sub('', compacta).strip()
    if not q or q == compacta:
        return orden_a_infinitivo(compacta)
    return compacta[:len(compacta) - len(q)] + orden_a_infinitivo(q)


def analizar(frase, ahora, contactos=(), medicamentos=(), pista=''):
    """Una parte de la frase → borrador por reglas (sin IA ni base de datos). Se puede probar sin Django."""
    normal, montos_palabras = normalizar(frase)
    f = fechas_mod.extraer(normal, ahora)
    e = ent_mod.extraer(frase, normal, montos_palabras, contactos, f.tramos, medicamentos)
    compacta = ' '.join(normal.split())
    accion, tipo = intencion(_con_infinitivo(compacta), tiene_fecha=bool(f.fecha or f.repeticion or f.fecha_limite), tiene_monto=bool(e.montos))
    if pista == 'medicamentos' and accion == 'crear' and tipo in (None, 'tarea') and not e.montos:
        tipo = 'medicamento'  # en Medicamentos, «tomar enalapril a las 8» es un medicamento aunque el nombre no sea conocido
    tramos = list(f.tramos)
    # El monto sale del título, con el "por" o "de" que lo precede
    for a, b, _ in e.montos:
        pre = re.search(r'(?:\b(?:por|de|son|valor|con)\s+)$', normal[:a])
        tramos.append((pre.start() if pre else a, b))
    b = {
        'accion': accion, 'tipo': tipo, 'titulo': _limpiar_titulo(frase, tramos) or frase.strip(),
        'fecha': f.fecha.isoformat() if f.fecha else None, 'hora': f.hora.strftime('%H:%M') if f.hora else None,
        'hora_aproximada': f.hora_aproximada, 'hora_supuesta': f.hora_supuesta, 'repeticion': f.repeticion or None,
        'aviso_antes': f.aviso_antes, 'fecha_limite': f.fecha_limite.isoformat() if f.fecha_limite else None,
        'monto': e.monto, 'personas': [p[2] for p in e.personas], 'pregunta': f.sin_fecha or None,
        'dudas': list(f.dudas), 'origen': 'reglas', 'frase': frase.strip(), 'salud': e.salud,
        'mascara': ent_mod.enmascarar(frase, e), 'pista_fecha': bool(PISTA_FECHA.search(compacta)) and not (f.fecha or f.fecha_limite),
        'marcas_personas': {f'[PERSONA_{i}]': (p[3] if len(p) == 4 and isinstance(p[2], int) else p[2]) for i, p in enumerate(e.personas + e.nuevas, 1)},
        'nuevas': [{'nombre': n, 'relacion': r} for _, _, n, r in e.nuevas], '_ahora': ahora, '_n_dudas_fecha': len(f.dudas),
    }
    if accion == 'crear' and tipo == 'cumpleanos' and not re.search(r'\b(aniversario|natalicio)\b', compacta):
        t = titulo_cumpleanos(frase, normal, e, contactos)
        if t:
            b['titulo'] = t
    nombres = {cid: ns[0] for cid, ns in contactos}
    b['_aprox'] = list(e.aproximadas)
    if e.monto_supuesto and e.monto:
        b['dudas'].append(f'Entendí {pesos(e.monto)} (dijiste solo {int(e.monto) // 1000}). Si no es así, corrígelo.')
    for cid, dicho in e.aproximadas:
        b['dudas'].append(f'¿Es {nombres.get(cid, dicho)}? Dijiste "{dicho}".')
    return completar(b)


RECUERDA = re.compile(r'\b(recuerd\w*|recordar\w*|acuerd\w*|avis\w*|no se me olvide|no me dejes olvidar|que no se me pase)\b')
HORA_AVISO_DIA = time(8, 0)  # los recordatorios de todo el día salen a las 8 a. m. (ver Registro.momento_aviso)


def _opciones_hora(b, ahora):
    """Horas sugeridas para un recordatorio sin hora: botones grandes ("en una hora", "esta tarde"…). Cada una trae el día, la hora y el resumen."""
    hoy = ahora.date()
    dia = datetime.fromisoformat(b['fecha']).date() if b.get('fecha') else hoy
    cand = []
    if dia == hoy:
        t = (ahora + timedelta(minutes=60)).replace(second=0, microsecond=0)
        t += timedelta(minutes=(-t.minute) % 5)
        if t.date() == hoy and t.hour < 23:
            cand.append(('En una hora', hoy, t.time()))
        for etiqueta, h in (('Esta tarde', time(15, 0)), ('Esta noche', time(20, 0))):
            if datetime.combine(hoy, h) - ahora >= timedelta(minutes=30) and all(abs(datetime.combine(hoy, h) - datetime.combine(hoy, x[2])) >= timedelta(minutes=45) for x in cand):
                cand.append((etiqueta, hoy, h))
        cand.append(('Mañana temprano', hoy + timedelta(days=1), HORA_AVISO_DIA))
    else:
        cand = [('Temprano', dia, HORA_AVISO_DIA), ('Al mediodía', dia, time(12, 0)), ('En la tarde', dia, time(15, 0)), ('En la noche', dia, time(19, 0))]
    salida = []
    for etiqueta, f, h in cand[:4]:
        nuevo = dict(b, fecha=f.isoformat(), hora=h.strftime('%H:%M'), hora_aproximada=False, aviso_antes=0)
        salida.append({'texto': f'{etiqueta} · {hora_texto(h)}' + (' (mañana)' if f != dia and dia == hoy else ''), 'fecha': f.isoformat(), 'hora': h.strftime('%H:%M'),
                       'resumen': describir(nuevo, hoy)})
    return salida


def pedir_hora(b):
    """"Recuérdame hoy" sin hora quedaba "de todo el día" y el aviso salía a las 8 a. m.: si ya pasaron, nunca avisaba.
    Ahora se pregunta la hora con botones. Si es hoy y las 8 ya pasaron, la hora es obligatoria para guardar."""
    tipo, ahora = b.get('tipo'), b.get('_ahora')
    if tipo not in ('tarea', 'cita') or not ahora or b.get('hora') or b.get('repeticion') or b.get('fecha_limite'):
        return
    if tipo == 'cita':
        if b.get('fecha'):
            b['pide_hora'] = True
        return
    if b.get('pregunta'):
        return
    pidio = bool(RECUERDA.search(sin_tildes((b.get('frase') or '').lower())))
    if not b.get('fecha') and not pidio:
        return  # una tarea suelta, sin fecha ni "recuérdame", se queda en la lista de pendientes
    hoy = ahora.date()
    dia = datetime.fromisoformat(b['fecha']).date() if b.get('fecha') else hoy
    if dia < hoy:
        return
    b['pide_hora'] = True
    b['opciones_hora'] = _opciones_hora(b, ahora)
    b['fecha_texto'] = fecha_texto(dia, hoy)
    b['fecha_base'] = dia.isoformat()
    b['pregunta'] = '¿A qué hora te recuerdo?'
    if not b.get('fecha'):
        b['pide_dia'] = True  # "recuérdame cancelar Airbnb": no trae ni día ni hora, se pregunta cuándo y a qué hora
        b['pregunta'] = '¿Cuándo y a qué hora te recuerdo?'
        b['hora_obligatoria'] = True
    elif dia == hoy and ahora.time() >= time(7, 50):
        b['hora_obligatoria'] = True  # sin hora, el aviso de las 8 a. m. de hoy ya pasó y nunca llegaría


def _estado_del_pago(b):
    """¿Ya se pagó o hay que pagarlo? Un gasto hecho queda con fecha de hoy (o la que dijo), sin avisos ni preguntas de fecha.
    Si no hay pista ("restaurante 120000") se asume pagado y se pregunta con dos botones."""
    from . import estado_pago as ep
    if b.get('estado') in (ep.PAGADO, ep.POR_PAGAR):
        return
    ahora = b.get('_ahora')
    compacta = ' '.join(normalizar(b.get('frase') or b.get('titulo') or '')[0].split())
    estado = ep.inferir(compacta, tiene_fecha=bool(b.get('fecha') or b.get('fecha_limite')), repite=bool(b.get('repeticion')))
    # Fechas de algo que ya ocurrió: se calculan mirando hacia atrás, con la fecha de hoy y en código (no la IA)
    fp = fechas_mod.extraer(compacta, ahora, pasado=True) if ahora else None
    if estado == ep.POR_PAGAR:
        b['estado'] = ep.POR_PAGAR
        b['titulo'] = ep.acortar_titulo(b.get('titulo'))
        return
    # Una fecha ya pasada sin verbo ("luz ayer 85000") también es un gasto hecho; una futura, un pago por pagar
    if estado == ep.AMBIGUO and b.get('fecha') and ahora and b['fecha'] > ahora.date().isoformat():
        # "restaurante 120000 el 6 de diciembre" dicho el 8: la fecha ya pasó hace poco; no es un pago del año entrante
        if not (fp and fp.fecha and (ahora.date() - fp.fecha).days <= 31 and (date.fromisoformat(b['fecha']) - ahora.date()).days > 300):
            b['estado'] = ep.POR_PAGAR
            return
    b['estado'] = ep.PAGADO
    if fp and fp.fecha:
        n = b.get('_n_dudas_fecha') or 0
        b['dudas'] = list(b['dudas'][n:]) + list(fp.dudas)
        b['fecha'] = fp.fecha.isoformat()
    elif fp is not None and b.get('fecha') and b['fecha'] > ahora.date().isoformat():
        b['fecha'] = None
    b['estado_dudoso'] = estado == ep.AMBIGUO
    b['titulo'] = ep.acortar_titulo(ep.titulo_de_gasto(b.get('titulo')))
    dias_atras = 1 if re.search(r'\bayer\b', compacta) else 2 if re.search(r'\b(anteayer|antier|antes de ayer)\b', compacta) else 0
    if dias_atras and ahora and not b.get('fecha'):
        b['fecha'] = (ahora.date() - timedelta(days=dias_atras)).isoformat()
        b['titulo'] = re.sub(r'\s+(?:antes de ayer|anteayer|antier|ayer)\b', '', b['titulo'], flags=re.I).strip()
    if not b.get('fecha') and ahora:
        b['fecha'] = ahora.date().isoformat()
    if ahora and b['fecha'] > ahora.date().isoformat():  # un gasto ya hecho nunca queda en el futuro
        b['dudas'].append('Un gasto que ya hiciste no puede quedar en el futuro: puse la fecha de hoy.')
        b['fecha'] = ahora.date().isoformat()
    b.update(hora=None, repeticion=None, fecha_limite=None, aviso_antes=0, pregunta=None, pide_hora=False, hora_obligatoria=False)
    if b['estado_dudoso']:
        b['pregunta'] = '¿Ya lo pagaste o quieres que te lo recuerde?'


def completar(b):
    """Valores por tipo: cumpleaños cada año, avisos por defecto, todo el día, preguntas que faltan."""
    tipo = b.get('tipo')
    if tipo == 'pago':
        _estado_del_pago(b)
    if tipo == 'cumpleanos' and not b.get('repeticion'):
        b['repeticion'] = 'FREQ=YEARLY'
    if tipo == 'medicamento' and b.get('hora') and not b.get('repeticion'):
        b['dudas'].append('¿Es todos los días? Si es así, elige "todos los días" en repetición.')
    if b.get('aviso_antes') is None:
        from organizar.models import Registro
        b['aviso_antes'] = Registro.AVISO_POR_TIPO.get(tipo or 'tarea', 0)
    if b.get('fecha_limite') and not b.get('fecha') and tipo != 'dato':
        b['fecha'] = b['fecha_limite']  # se agenda el último día para poder avisar
        if not b.get('aviso_antes'):
            b['aviso_antes'] = 1440
    # Una cita o algo con hora nunca queda sin día: si no lo dijeron, hoy (o mañana si la hora ya pasó)
    if not b.get('fecha') and not b.get('fecha_limite') and not b.get('repeticion') and tipo in ('cita', 'tarea', 'medicamento') \
            and (b.get('hora') or tipo == 'cita') and not b.get('pregunta'):
        ahora = b.get('_ahora')
        if ahora:
            from datetime import time as _t
            pasada = b.get('hora') and _t.fromisoformat(b['hora']) <= ahora.time()
            b['fecha'] = (ahora.date() + (timedelta(days=1) if pasada else timedelta(days=0))).isoformat()
            b['dudas'].append('No dijiste el día: puse ' + ('mañana' if pasada else 'hoy') + '. Cámbialo si es otro.')
    b['todo_el_dia'] = bool(b.get('fecha') and not b.get('hora'))
    if tipo == 'cita' and b.get('fecha') and not b.get('hora') and not b.get('pregunta'):
        b['pregunta'] = '¿A qué hora es?'
    pedir_hora(b)
    if tipo == 'pago' and not b.get('fecha') and not b.get('fecha_limite') and not b.get('pregunta'):
        b['pregunta'] = '¿Para qué día es el pago?'
    if tipo == 'cumpleanos' and not b.get('fecha') and not b.get('pregunta'):
        b['pregunta'] = '¿Qué día es el cumpleaños?'
    if not tipo and not b.get('pregunta'):
        b['pregunta'] = '¿Es una cita, una tarea, un pago o un dato para guardar?'
    if b.get('hora_supuesta'):
        b['dudas'].append(f'Puse la hora en la tarde ({b["hora"]}). Si es en la mañana, cámbiala.')
    b['dudas'] = list(dict.fromkeys(b.get('dudas') or []))
    return b


def describir(b, hoy):
    """Texto corto para la tarjeta: "Pago · el 15 de cada mes · $180.000 · te aviso un día antes"."""
    partes = []
    if b.get('tipo') == 'pago' and b.get('estado') == 'pagado':
        partes.append('Pagado ' + (fecha_texto(datetime.fromisoformat(b['fecha']).date(), hoy) if b.get('fecha') else 'hoy'))
        if b.get('monto'):
            partes.append(pesos(b['monto'], b.get('moneda')))
        return ' · '.join(partes)
    if b.get('repeticion'):
        partes.append(rrule_en_palabras(b['repeticion']))
        if b.get('fecha'):
            partes.append('desde ' + fecha_texto(datetime.fromisoformat(b['fecha']).date(), hoy))
    elif b.get('fecha'):
        partes.append(fecha_texto(datetime.fromisoformat(b['fecha']).date(), hoy))
    if b.get('hora'):
        hh = time.fromisoformat(b['hora'])
        partes.append(('hacia las ' if b.get('hora_aproximada') else 'a las ') + hora_texto(hh))
    if b.get('fecha_limite'):
        partes.append('a más tardar ' + fecha_texto(datetime.fromisoformat(b['fecha_limite']).date(), hoy))
    if b.get('monto'):
        partes.append(pesos(b['monto'], b.get('moneda')))
    if (b.get('fecha') or b.get('fecha_limite')) and b.get('tipo') != 'dato':
        sin_hora = not b.get('hora') and not b.get('aviso_antes')
        partes.append('te aviso ' + ('a las 8:00 a. m.' if sin_hora else minutos_texto(b.get('aviso_antes') or 0)))
    return ' · '.join(partes)


def cumple_existente(usuario, borrador, tz):
    """Si ya está guardado el cumpleaños de esa persona, responde con lo que hay en vez de proponer uno nuevo (sin duplicar).
    Devuelve la respuesta de consulta o None."""
    from django.utils import timezone as tzmod
    titulo = borrador.get('titulo') or ''
    if not titulo.lower().startswith('cumpleaños de '):
        return None
    quien = titulo[len('Cumpleaños de '):].strip()
    clave = sin_tildes(quien.lower())
    ids = set(i for i in borrador.get('personas') or [] if isinstance(i, int))
    dia = None
    for r in usuario.registros.filter(tipo='cumpleanos').order_by('-creado'):
        if (ids and ids & set(r.personas.values_list('id', flat=True))) or clave in sin_tildes(r.titulo.lower()):
            if r.inicio:
                f = tzmod.localtime(r.inicio, tz).date()
                dia = (f.month, f.day)
                break
    if not dia:
        for c in usuario.contactos.filter(id__in=ids):
            if c.cumpleanos:
                dia = (c.cumpleanos.month, c.cumpleanos.day)
                break
    if not dia:
        return None
    from .textos import MESES
    texto = f'{dia[1]} de {MESES[dia[0] - 1]}'
    dicho = borrador.get('fecha')
    if dicho:
        f = datetime.fromisoformat(dicho).date()
        if (f.month, f.day) != dia:
            nuevo = f'{f.day} de {MESES[f.month - 1]}'
            return {'accion': 'consultar', 'items': [], 'existente': True,
                    'respuesta': f'Ya tengo el cumpleaños de {quien}: el {texto}. Me dijiste el {nuevo}. Si la fecha cambió, dime «pasa el cumpleaños de {quien} al {nuevo}».'}
    return {'accion': 'consultar', 'items': [], 'existente': True,
            'respuesta': f'Ya tengo el cumpleaños de {quien}: el {texto}. Te aviso ese día. Si algo está mal, dime «pasa el cumpleaños de {quien} al…» y lo cambio.'}


TIPOS_ELEGIBLES = ('contacto', 'tarea', 'pago', 'cita', 'dato')


def _finanzas(usuario, b):
    """A un pago se le pone solo el concepto de gasto (lo aprendido, palabras clave y, si no, la IA) y el fondo si lo nombró."""
    from organizar.finanzas import bolsillo_en_frase, bolsillo_por_concepto, bolsillo_por_nombre, concepto_para
    bol, titulo = bolsillo_en_frase(usuario, b.get('titulo') or '')
    if not bol:
        bol, _ = bolsillo_en_frase(usuario, b.get('frase') or '')
    if bol:
        b['bolsillo'] = bol.id
        b['titulo'] = titulo or b['titulo']
    elif not b.get('bolsillo'):
        bol = bolsillo_por_nombre(usuario, b.get('titulo') or '')  # "Regalo para mamá" y un fondo "Regalos"
        if bol:
            b['bolsillo'] = bol.id
    if not b.get('concepto'):
        b['concepto'] = concepto_para(usuario, b.get('titulo') or '')
        if not b['concepto'] and not b.get('salud'):
            from .respaldo import concepto_con_ia
            b['concepto'] = concepto_con_ia(usuario, b.get('mascara') or b.get('titulo') or '')
        if not b['concepto']:
            b['concepto'] = 'otros'
            b['concepto_dudoso'] = True
    if not b.get('bolsillo'):  # «almuerzo en Crepes» con un fondo «Restaurantes»: el concepto lleva al fondo
        bol = bolsillo_por_concepto(usuario, b.get('concepto'))
        if bol:
            b['bolsillo'] = bol.id


def _cerrar(usuario, borradores, ahora, bolsillo_pista=None):
    """Resumen, personas y limpieza de lo interno: lo que le llega a la pantalla."""
    nombres = dict(usuario.contactos.values_list('id', 'nombre'))
    for b in borradores:
        if b.get('tipo') == 'pago':
            _finanzas(usuario, b)
            if bolsillo_pista and not b.get('bolsillo'):
                b['bolsillo'] = bolsillo_pista  # en la pantalla de un fondo, un pago es de ese fondo
            # "Pagar el regalo de mamá por 150 mil del fondo de regalos": un gasto de un fondo sin día es de hoy; no se pregunta
            if b.get('bolsillo') and not b.get('fecha') and not b.get('fecha_limite') and b.get('pregunta') == '¿Para qué día es el pago?':
                b['fecha'] = ahora.date().isoformat()
                b['pregunta'] = None
                b['todo_el_dia'] = True
                b.setdefault('dudas', []).append('No dijiste el día: puse hoy. Cámbialo si es otro.')
            from organizar.finanzas import gasto_repetido
            rep = gasto_repetido(usuario, b.get('monto'))
            if rep:
                b['duplicado'] = rep
        b['moneda'] = usuario.moneda
        b['resumen'] = b.get('resumen') if b.get('tipo') == 'contacto' else describir(b, ahora.date())
        b['quienes'] = [{'nombre': nombres[i]} for i in b.get('personas') or [] if i in nombres] + \
            [{'nombre': n['nombre'], 'nueva': True} for n in b.get('nuevas') or []]
        for k in ('mascara', 'pista_fecha', 'marcas_personas', '_ahora', '_aprox', '_n_dudas_fecha'):
            b.pop(k, None)
    from .conceptos import OPCIONES
    return {'accion': 'crear', 'borradores': borradores, 'conceptos': [{'clave': k, 'nombre': n} for k, n in OPCIONES],
            'bolsillos': [{'id': b.id, 'nombre': b.nombre} for b in usuario.bolsillos.filter(archivado=False)]}


def entender_como(usuario, frase, tipo, ahora=None):
    """La persona eligió el tipo con los botones de la tarjeta «¿Qué es?» (Contacto, Tarea, Pago, Cita, Dato): se arma el borrador de ese tipo."""
    from organizar.models import zona
    ahora = timezone.localtime(ahora or timezone.now(), zona(usuario)).replace(tzinfo=None, second=0, microsecond=0)
    frase = (frase or '').strip()[:600]
    if tipo not in TIPOS_ELEGIBLES or not frase:
        return {'accion': 'no_entendido', 'respuesta': 'No pude armar eso. Intenta de nuevo.'}
    if tipo == 'contacto':
        from .contacto import detectar as detectar_contacto
        b = detectar_contacto(frase, forzar=True)
        return _cerrar(usuario, [b], ahora)
    b = analizar(frase, ahora, _contactos(usuario), _medicamentos(usuario))
    b.update(accion='crear', tipo=tipo, pregunta=None, origen='reglas')
    if tipo == 'dato':
        b.update(fecha=None, hora=None, repeticion=None, fecha_limite=None)
    b['dudas'] = [d for d in b.get('dudas') or [] if not d.startswith('No dijiste el día')]
    return _cerrar(usuario, [completar(b)], ahora)


def respuesta_ruido():
    return {'accion': 'no_entendido', 'ruido': True, 'respuesta': ruido.MENSAJE}


def entender(usuario, frase, ahora=None, pista=''):
    """Punto de entrada: devuelve {'accion': 'crear', 'borradores': [...]} o {'accion': 'consultar', ...}.
    `pista` es la pantalla donde está la persona (ver pista.py): guía las frases ambiguas; vacía en el Asistente (Inicio)."""
    from . import pista as pista_mod
    clase_pista, arg_pista = pista_mod.separar(pista)
    from organizar.models import zona
    tz = zona(usuario)
    ahora_original = ahora
    ahora = timezone.localtime(ahora or timezone.now(), tz).replace(tzinfo=None, second=0, microsecond=0)
    frase = quitar_etiqueta((frase or '').strip()[:600]).strip()
    if not frase:
        return {'accion': 'no_entendido', 'respuesta': 'No escuché nada. Intenta de nuevo.'}
    # Respuesta corta a "¿Quieres saber lo de mañana o lo atrasado?": "lo de mañana", "lo atrasado", "sí, mañana"…
    corta = re.match(r'^(?:si|claro|ok|dale|bueno|y|pues|dime|cuentame|cuentamelo|quiero saber|me cuentas)?[\s,.]*(?:lo |las |los )?(?:de )?(manana|pasado manana|atrasad[oa]s?|vencid[oa]s?)[\s.!]*$',
                     ' '.join(normalizar(frase)[0].split()))
    if corta and '?' not in frase.replace('¿', ''):
        return entender(usuario, 'qué tengo ' + ('atrasado' if corta.group(1)[0] in 'av' else corta.group(1).replace('manana', 'mañana')), ahora_original, pista)
    # Cambiar algo que ya está guardado ("cancela…", "pasa … al jueves", "ya pagué…"): siempre se confirma
    # "¿Ya pagué el recibo de la luz?" (con o sin signos) es una pregunta: se contesta, no se marca nada como hecho
    if re.match(r'^\W*ya (pague|pago|llame|hice|compre|envie|recogi|tome|renove|entregue|mande)\b', ' '.join(normalizar(frase)[0].split())) and \
            ('?' in frase or '¿' in frase or re.match(r'^(me dices|dime|sabes|oye)\b', ' '.join(normalizar(frase)[0].split()))):
        from .consultas import ya_hecho
        return ya_hecho(usuario, ' '.join(normalizar(frase)[0].split()), ahora)
    from .editar import detectar
    cambio = detectar(usuario, frase, ahora)
    if cambio:
        return cambio
    # Contacto rápido ("guarda a Pedro, el pintor que conocí hoy, 300 123 4567"): nombre, teléfono y nota; se confirma antes de guardar
    from .contacto import detectar as detectar_contacto
    rapido = detectar_contacto(frase)
    if rapido:
        return {'accion': 'crear', 'borradores': [rapido]}
    # Listas de compras y fondos ("agrega leche a la lista del mercado", "¿cómo voy en el fondo de regalos?")
    from .fondos_voz import detectar as detectar_fondo
    fondo = detectar_fondo(usuario, frase)
    if fondo:
        return fondo
    from .listas_voz import detectar as detectar_lista
    lista = detectar_lista(usuario, frase)
    if lista:
        return lista
    # Pantalla de una lista: «agrega arroz y huevos» son productos de ESA lista, sin preguntar a cuál
    if clase_pista in ('mercado', 'lista'):
        propia = pista_mod.productos(usuario, frase, pista)
        if propia:
            return propia
    # Menú semanal ("el lunes pollo con arroz"): se confirma antes de llenar la casilla
    from .menu_voz import detectar as detectar_menu
    menu = detectar_menu(usuario, frase, ahora, forzar=clase_pista == 'menu')
    if menu:
        return menu
    # Viajes ("quiero viajar a Cartagena el 20 de diciembre"): se confirma antes de crear
    from .viajes_voz import detectar as detectar_viaje
    viaje = detectar_viaje(usuario, frase, ahora)
    if not viaje and clase_pista == 'viajes':
        completa = pista_mod.viaje_suelto(frase)
        viaje = detectar_viaje(usuario, completa, ahora) if completa else None
    if viaje:
        return viaje
    contactos, meds = _contactos(usuario), _medicamentos(usuario)
    # Ruido del dictado: frases sin contenido o basura del micrófono no se guardan ni muestran la tarjeta de guardar
    if ruido.es_repeticion(frase):
        return respuesta_ruido()
    partes = [p for p in segmentar(frase) if not ruido.es_vacia(p)]
    analisis = [analizar(p, ahora, contactos, meds, clase_pista) for p in partes]
    pares = [(p, a) for p, a in zip(partes, analisis) if not (a['accion'] == 'no_entendido' and not a['tipo'] and ruido.lista_suelta(p))]
    if not pares:
        return respuesta_ruido()
    partes, analisis = [p for p, _ in pares], [a for _, a in pares]
    primera = analisis[0]
    if primera['accion'] == 'crear' and primera.get('tipo') == 'cumpleanos' and len(partes) == 1:
        ya = cumple_existente(usuario, primera, tz)
        if ya:
            for cid, dicho in [(c, d) for c, d in (primera.get('_aprox') or [])]:
                ya['respuesta'] = f'Creo que hablas de {dict(usuario.contactos.values_list("id", "nombre")).get(cid, dicho)}. ' + ya['respuesta']
            return ya
    # Preguntas de conocimiento o actualidad ("¿quién juega el Monday Night?", "¿va a llover?"): se buscan y se responden,
    # nunca se vuelven recordatorios. Lo de la persona (su agenda, sus datos) se busca primero en lo suyo.
    from motor.saber import es_pregunta_general, responder as saber
    general = es_pregunta_general(' '.join(normalizar(frase)[0].split()))
    if primera['accion'] == 'consultar' and len(partes) == 1:
        from .consultas import responder
        r = responder(usuario, frase, ahora)
        if r.get('sin_datos') and general:
            return saber(usuario, frase)
        return r
    if general and not primera['salud']:
        return saber(usuario, frase)
    borradores = analisis
    from .respaldo import completar_con_ia
    for i, b in enumerate(borradores):
        if b['accion'] == 'consultar':
            b['accion'], b['tipo'] = 'crear', b['tipo'] or 'tarea'
        necesita = (not b['tipo']) or (b['pista_fecha'] and not b['pregunta'])
        if necesita and not b['salud']:
            borradores[i] = completar_con_ia(usuario, b, ahora)
    bol = usuario.bolsillos.filter(pk=int(arg_pista), archivado=False).first() if clase_pista == 'fondo' and arg_pista.isdigit() else None
    return _cerrar(usuario, borradores, ahora, bol.id if bol else None)
