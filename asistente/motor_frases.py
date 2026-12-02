"""El flujo de una frase (especificación v2): segmentar → normalizar → fechas → entidades → intención → (IA de respaldo) → borrador.

Una sola petición por frase: el navegador manda el texto y recibe el borrador "Esto entendí" o la respuesta a la consulta.
Sin IA tarda milisegundos.
"""
import re
from datetime import datetime, time, timedelta

from django.utils import timezone

from . import entidades as ent_mod
from . import fechas as fechas_mod
from .intencion import intencion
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
                 r'ponme|pon|poner|pones|ponga|crea|crear|creame|creas|cree|agrega|agregar|agregame|agregas|agregue|reservame|reserva|reservar|reservas|separame|separa|'
                 r'tengo que|debo|hay que')
_RELLENO_ORDEN = r'que|de|del|la|el|una|un|lo|mi|me|por favor|para|tarea|recordatorio|pendiente|cita nueva'
_ME_VERBO = r'me(?= (?:agendas|agendarias|anotas|apuntas|guardas|registras|programas|reservas|pones|recuerdas|grabas|separas|ayudas|das|haces)\b)'
_ORDEN_TODO = _VERBOS_ORDEN + '|' + _CORTESIAS + '|' + _ME_VERBO
ORDEN = re.compile(r'^\s*[,.;:]*\s*(?:(?:' + _ORDEN_TODO + r')\b[\s,]*)(?:(?:' + _ORDEN_TODO + '|' + _RELLENO_ORDEN + r')\b[\s,]*)*')
# "cita para de odontología", "cita para odontología" → "cita de odontología"
PARA_DE = re.compile(r'\b(cita|consulta|control|examen|cirugia|terapia|sesion|turno|revision|chequeo|procedimiento)\s+para(?:\s+de)?\s+(?!el\b|la\b|los\b|las\b|un\b|una\b|hoy\b|manana\b)', re.I)
SOBRANTE_FIN = re.compile(r'(?:\s+|^)(?:el|la|los|las|a|al|de|del|en|para|por|que|y|con|a las|a la|el dia|este|esta|desde|hasta|antes de|antes del|cada|todos los|avisame|recuerdamelo|me avisas|es|son|sera|era|queda)\s*$')
SOBRANTE_INI = re.compile(r'^(?:y|que|de|el|la|para|por)\s+')
PISTA_FECHA = re.compile(r'\b(quincena|semana|mes|antes de|despues de|proxim\w*|fin de|navidad|ano nuevo|semana santa|puente|vacaciones|'
                         r'cuando|apenas|primeros dias|ultimos dias|inicio de|principio de|mitad de)\b')


# Nombre de una pantalla pegado al inicio ("Personas, ¿cuándo es mi próxima cita?"): no es parte de lo que se pide
ETIQUETA_PANTALLA = re.compile(r'^\s*(?:mi |mis |el |la )?(?:personas|pendientes|tareas|pagos|citas|agenda|cumplea[ñn]os|bienestar|medicamentos|medicinas|'
                               r'descubrimientos|memoria|inicio|asistente|ajustes|contactos)\s*[,:;\-–—]\s*(?=\S)', re.I)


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
    return titulo[:1].upper() + titulo[1:] if titulo else ''


def _contactos(usuario):
    return [(c.id, c.nombres()) for c in usuario.contactos.all()]


def _medicamentos(usuario):
    return list(usuario.registros.filter(tipo='medicamento').values_list('titulo', flat=True)[:30])


def analizar(frase, ahora, contactos=(), medicamentos=()):
    """Una parte de la frase → borrador por reglas (sin IA ni base de datos). Se puede probar sin Django."""
    normal, montos_palabras = normalizar(frase)
    f = fechas_mod.extraer(normal, ahora)
    e = ent_mod.extraer(frase, normal, montos_palabras, contactos, f.tramos, medicamentos)
    compacta = ' '.join(normal.split())
    accion, tipo = intencion(compacta, tiene_fecha=bool(f.fecha or f.repeticion or f.fecha_limite), tiene_monto=bool(e.montos))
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
        'nuevas': [{'nombre': n, 'relacion': r} for _, _, n, r in e.nuevas], '_ahora': ahora,
    }
    return completar(b)


def completar(b):
    """Valores por tipo: cumpleaños cada año, avisos por defecto, todo el día, preguntas que faltan."""
    tipo = b.get('tipo')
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
        partes.append(pesos(b['monto']))
    if (b.get('fecha') or b.get('fecha_limite')) and b.get('tipo') != 'dato':
        partes.append('te aviso ' + minutos_texto(b.get('aviso_antes') or 0))
    return ' · '.join(partes)


def entender(usuario, frase, ahora=None):
    """Punto de entrada: devuelve {'accion': 'crear', 'borradores': [...]} o {'accion': 'consultar', ...}."""
    from organizar.models import zona
    tz = zona(usuario)
    ahora = timezone.localtime(ahora or timezone.now(), tz).replace(tzinfo=None, second=0, microsecond=0)
    frase = quitar_etiqueta((frase or '').strip()[:600]).strip()
    if not frase:
        return {'accion': 'no_entendido', 'respuesta': 'No escuché nada. Intenta de nuevo.'}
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
    contactos, meds = _contactos(usuario), _medicamentos(usuario)
    partes = segmentar(frase)
    primera = analizar(partes[0], ahora, contactos, meds)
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
    borradores = [primera] + [analizar(p, ahora, contactos, meds) for p in partes[1:]]
    from .respaldo import completar_con_ia
    for i, b in enumerate(borradores):
        if b['accion'] == 'consultar':
            b['accion'], b['tipo'] = 'crear', b['tipo'] or 'tarea'
        necesita = (not b['tipo']) or (b['pista_fecha'] and not b['pregunta'])
        if necesita and not b['salud']:
            borradores[i] = completar_con_ia(usuario, b, ahora)
    nombres = dict(usuario.contactos.values_list('id', 'nombre'))
    for b in borradores:
        b['resumen'] = describir(b, ahora.date())
        # Quiénes: los que ya conozco y los que guardo nuevos al confirmar
        b['quienes'] = [{'nombre': nombres[i]} for i in b.get('personas') or [] if i in nombres] + \
            [{'nombre': n['nombre'], 'nueva': True} for n in b.get('nuevas') or []]
        for k in ('mascara', 'pista_fecha', 'marcas_personas', '_ahora'):
            b.pop(k, None)
    return {'accion': 'crear', 'borradores': borradores}
