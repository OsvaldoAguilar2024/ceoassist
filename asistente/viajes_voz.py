"""Viajes por voz, sin IA: "quiero viajar a Cartagena el 20 de diciembre", "viaje a Madrid del 5 al 12 de marzo, presupuesto 8 millones".
Siempre se confirma antes de crear. Solo se reconoce cuando la frase EMPIEZA como una intención de viajar (no "pagar el tiquete del viaje a…")."""
import re
from datetime import date

from . import fechas as fechas_mod
from .dinero import leer
from .normalizar import normalizar
from .textos import fecha_texto

SALUDOS = r'(?:(?:por favor|porfa|oye|hola|asistente|clara|ali)\s+)*'
INICIO = re.compile(r'^' + SALUDOS + r'(?:(?:quiero|queremos|necesito|necesitamos|voy a|vamos a|voy|vamos|planeo|planeamos|pienso|pensamos|me gustaria|nos gustaria|tengo|tenemos|'
                    r'crea|creame|crear|arma|armame|armar|organiza|organizame|organizar|planea|planeame|planear|programa|programame|programar|agenda|agendame|agendar|anota|anotame|'
                    r'agrega|agregame|nuevo|nos|me|va a ser|ya|por fin|finalmente)\s+){0,3}'
                    r'(?:(?:un|el|mi|nuestro|otro|nuevo)\s+){0,2}(?P<verbo>viajar|viajamos|viajo|viajare|viajaremos|viaje|vacaciones|de viaje)\b')
PREGUNTA = re.compile(r'^(?:' + SALUDOS + r')(?:que|cual|cuales|cuando|cuanto|cuantos|donde|quien|como|dime|me dices|sabes|hay|tengo algun)\b|[?¿]')
DESTINO = re.compile(r'\b(?:viajar|viajamos|viajo|viajare|viajaremos|viaje|vacaciones|de viaje)\s+(?:(?:a|al|a la|a las|para|hacia|en|por|con destino a|con destino al)\s+)(?P<dest>.+)$')
CORTE = re.compile(r'\s+(?:el|del|de|en|para|con|por|desde|hasta|a partir|presupuesto|cuando|este|esta|proxim\w*|manana|pasado|la|las|los|mas|y|durante|saliendo|salimos|salgo|regresando|\d)\b|[,.;]|\s*$')
MES = fechas_mod.MES_RE
RANGO_MES = re.compile(r'\bdel\s+(?P<a>\d{1,2})\s+al\s+(?P<b>\d{1,2})\s+de\s+(?P<mes>' + MES + r')(?:\s+(?:de|del)\s+(?P<anio>\d{4}))?')
RANGO_LIBRE = re.compile(r'\b(?:desde|del)\s+(?:el\s+)?(?P<a>.+?)\s+(?:hasta|al)\s+(?:el\s+)?(?P<b>[^,;]+?)(?=\s+(?:con|y|presupuesto)\b|[,;]|$)')
PRESUPUESTO = re.compile(r'\b(?:presupuesto|con un presupuesto)\s*(?:de|:)?\s*\$?\s*(?P<n>\d[\d.,]*)|\bcon\s+\$?\s*(?P<n2>\d[\d.,]*)\s*(?:de presupuesto|para (?:el )?viaje|para gastar)')
FECHAS_SEGURAS = 0


def _proxima(hoy, d, m, anio=None):
    """El d/m de este año, o del que viene si ya pasó."""
    for a in ([anio] if anio else [hoy.year, hoy.year + 1]):
        try:
            f = date(a, m, d)
        except ValueError:
            continue
        if f >= hoy or anio:
            return f
    return None


def _fecha(txt, ahora):
    r = fechas_mod.extraer(txt, ahora)
    return r.fecha if r and r.fecha and r.fecha >= ahora.date() else None


def detectar(usuario, frase, ahora):
    """Devuelve {'accion': 'viaje', ...} para confirmar, o None si la frase no trata de planear un viaje."""
    t = normalizar(frase)[0]
    off = len(t) - len(t.lstrip())
    t, frase = t[off:].rstrip(), frase[off:]
    if not t or PREGUNTA.search(t) or not INICIO.match(t):
        return None
    m = DESTINO.search(t)
    if not m:
        return None
    i0 = m.start('dest')
    corte = CORTE.search(t, i0)
    destino = frase[i0:corte.start() if corte else len(t)].strip(' ,.;')
    if not destino or len(destino) < 2 or len(destino.split()) > 4:
        return None
    destino = ' '.join(w if (w[:1].isupper() or w.lower() in ('de', 'del', 'la', 'el', 'las', 'los', 'y')) else w.capitalize() for w in destino.split())
    hoy = ahora.date()
    resto = t[corte.start():] if corte else ''
    ida = vuelta = None
    r = RANGO_MES.search(resto)
    if r:
        mes = fechas_mod.MESES[r.group('mes')]
        ida = _proxima(hoy, int(r.group('a')), mes, int(r.group('anio')) if r.group('anio') else None)
        if ida:
            vuelta = _proxima(ida, int(r.group('b')), mes, ida.year)
    else:
        r = RANGO_LIBRE.search(resto)
        if r:
            ida, vuelta = _fecha(r.group('a'), ahora), _fecha(r.group('b'), ahora)
        else:
            ida = _fecha(resto, ahora)
    if ida and vuelta and vuelta < ida:
        vuelta = None
    presupuesto = None
    p = PRESUPUESTO.search(resto)
    if p:
        n = leer(p.group('n') or p.group('n2'))
        presupuesto = n if n and n > 0 else None
    m_ = usuario.moneda
    from .dinero import formato
    partes = [f'un viaje a {destino}']
    if ida and vuelta:
        partes.append(f'del {fecha_texto(ida, hoy)} al {fecha_texto(vuelta, hoy)}')
    elif ida:
        partes.append(f'el {fecha_texto(ida, hoy)}')
    if presupuesto:
        partes.append(f'con presupuesto de {formato(presupuesto, m_)}')
    return {'accion': 'viaje', 'respuesta': 'Entendí ' + ' '.join(partes) + '. ¿Lo creo?',
            'viaje': {'destino': destino, 'ida': ida.isoformat() if ida else None, 'vuelta': vuelta.isoformat() if vuelta else None,
                      'presupuesto': str(presupuesto) if presupuesto else None}}
