"""IA de respaldo: solo cuando las reglas no encontraron el tipo, o lo encontraron pero no la fecha y la frase parece tener una.
Una llamada, sin historial, temperatura 0, con la frase ya enmascarada. Nunca para consultas ni con datos de salud.
Lo que vuelve se revisa antes de mostrarlo; si algo falla, se descarta y queda lo de las reglas."""
import json
import logging
import re
from datetime import date, datetime, time

from dateutil.rrule import rrulestr
from django.conf import settings
from django.utils import timezone

from .textos import DIAS

log = logging.getLogger('ceo.respaldo')
TIPOS = ['cita', 'tarea', 'pago', 'cumpleanos', 'medicamento', 'dato', 'enlace']
INSTRUCCIONES = """Eres el intérprete de una asistente personal en Colombia. Conviertes UNA frase en JSON. Nunca inventas.
Hoy es {dia} {fecha} y son las {hora} (zona {zona}).
Responde SOLO un objeto JSON con esta forma exacta:
{{"items": [{{"accion": "crear|consultar|no_entendido", "tipo": "cita|tarea|pago|cumpleanos|medicamento|dato|enlace", "titulo": "texto corto",
"fecha": "YYYY-MM-DD o null", "hora": "HH:MM (24 h) o null", "repeticion": "RRULE sin DTSTART (ej. FREQ=MONTHLY;BYMONTHDAY=15) o null",
"aviso_antes_min": entero o null, "fecha_limite": "YYYY-MM-DD o null", "pregunta": "lo que hay que preguntarle a la persona si falta algo, o null"}}]}}
Reglas: conserva en el título los marcadores como [PERSONA_1] o [MONTO_1] tal cual. Si la fecha depende de algo que no sabes
(cuándo le pagan, cuándo llega algo), deja fecha en null y escribe la pregunta. "ocho días" = una semana; "quince días" = dos semanas.
Ya se sabe esto (no lo contradigas): {sabido}"""


def _usos_hoy(usuario):
    from motor.models import LlamadaIA
    return LlamadaIA.usos_hoy(usuario)


def _valida(item, ahora, mascara):
    if not isinstance(item, dict) or item.get('tipo') not in TIPOS:
        return False
    try:
        if item.get('fecha'):
            if date.fromisoformat(item['fecha']) < ahora.date():
                return False
        if item.get('fecha_limite'):
            date.fromisoformat(item['fecha_limite'])
        if item.get('hora'):
            time.fromisoformat(item['hora'])
        if item.get('repeticion'):
            rrulestr(item['repeticion'], dtstart=datetime(2026, 1, 1))
        if item.get('aviso_antes_min') is not None:
            int(item['aviso_antes_min'])
    except (ValueError, TypeError):
        return False
    titulo = item.get('titulo') or ''
    for marca in re.findall(r'\[[A-Z]+_\d+\]', mascara):
        if marca.startswith('[PERSONA') and marca in mascara and marca not in titulo and len(titulo) > 0:
            pass  # no es grave que la quite, pero no puede inventar otra
    if re.findall(r'\[[A-Z]+_\d+\]', titulo) and not set(re.findall(r'\[[A-Z]+_\d+\]', titulo)) <= set(re.findall(r'\[[A-Z]+_\d+\]', mascara)):
        return False
    return True


def completar_con_ia(usuario, b, ahora):
    """Devuelve el borrador completado (o el mismo si no hay IA, se pasó del tope o la respuesta no sirve)."""
    if not getattr(settings, 'GROQ_API_KEY', ''):
        return b
    if _usos_hoy(usuario) >= settings.IA_POR_DIA:
        return b
    from motor import ia
    from motor.models import LlamadaIA
    sabido = {k: v for k, v in (('tipo', b['tipo']), ('fecha', b['fecha']), ('hora', b['hora']), ('repeticion', b['repeticion']),
                                ('monto', bool(b['monto']))) if v}
    sistema = INSTRUCCIONES.format(dia=DIAS[ahora.weekday()], fecha=ahora.date().isoformat(), hora=ahora.strftime('%H:%M'),
                                   zona=usuario.zona_horaria, sabido=json.dumps(sabido, ensure_ascii=False))
    mensajes = [{'role': 'system', 'content': sistema}, {'role': 'user', 'content': b['mascara']}]
    registro = LlamadaIA(usuario=usuario, enviado=b['mascara'])
    try:
        j = ia.json_de(mensajes)
    except Exception as e:
        log.warning('IA de respaldo no disponible: %s', e)
        registro.respuesta = f'error: {e}'[:500]
        registro.save()
        return b
    registro.respuesta = json.dumps(j, ensure_ascii=False)[:4000]
    registro.modelo, registro.tokens = getattr(ia.uso, 'modelo', ''), getattr(ia.uso, 'tokens', 0)
    items = j.get('items') if isinstance(j, dict) else None
    item = items[0] if items else None
    registro.valida = bool(item) and _valida(item, ahora, b['mascara'])
    registro.save()
    if not registro.valida or item.get('accion') == 'no_entendido':
        return b
    # Lo que ya sabían las reglas manda; la IA solo llena lo vacío
    nuevo = dict(b)
    nuevo['tipo'] = b['tipo'] or item['tipo']
    for propio, de_ia in (('fecha', 'fecha'), ('hora', 'hora'), ('repeticion', 'repeticion'), ('fecha_limite', 'fecha_limite')):
        if not nuevo.get(propio) and item.get(de_ia):
            nuevo[propio] = item[de_ia]
    if item.get('aviso_antes_min') is not None and not b.get('aviso_antes'):
        nuevo['aviso_antes'] = int(item['aviso_antes_min'])
    if not b['tipo'] and item.get('titulo'):
        titulo = item['titulo']
        for marca, nombre in b.get('marcas_personas', {}).items():
            titulo = titulo.replace(marca, nombre)
        nuevo['titulo'] = re.sub(r'\s*\[(MONTO|NUMERO|CORREO)_\d+\]', '', titulo).strip() or b['titulo']
    nuevo['pregunta'] = None if nuevo.get('fecha') else (item.get('pregunta') or b.get('pregunta'))
    if nuevo['tipo'] and (b.get('pregunta') or '').startswith('¿Es una cita'):
        nuevo['pregunta'] = item.get('pregunta')
    nuevo['origen'] = 'ia'
    nuevo['dudas'] = list(b['dudas'])
    from .motor_frases import completar
    nuevo['aviso_antes'] = nuevo.get('aviso_antes') if nuevo.get('aviso_antes') else None
    return completar(nuevo)


def concepto_con_ia(usuario, texto):
    """Respaldo del concepto de gasto cuando ni lo aprendido ni las palabras clave lo saben. La frase sale enmascarada (sin nombres ni montos).
    Devuelve la clave del concepto o '' si no hay IA, se pasó del tope o la respuesta no sirve."""
    from .conceptos import CONCEPTOS
    if not getattr(settings, 'GROQ_API_KEY', '') or not texto or _usos_hoy(usuario) >= settings.IA_POR_DIA:
        return ''
    from motor import ia
    from motor.models import LlamadaIA
    claves = [k for k in CONCEPTOS if k != 'otros']
    sistema = ('Clasificas un pago personal en UN concepto de gasto. Responde SOLO JSON: {"concepto": "<clave>"}. '
               'Claves posibles: ' + ', '.join(claves) + ', otros. Si no estás seguro, otros. Nunca inventas claves.')
    registro = LlamadaIA(usuario=usuario, enviado=texto[:300], fuente='concepto')
    try:
        j = ia.json_de([{'role': 'system', 'content': sistema}, {'role': 'user', 'content': texto[:300]}])
    except Exception as e:
        log.warning('IA del concepto no disponible: %s', e)
        registro.respuesta = f'error: {e}'[:500]
        registro.save()
        return ''
    registro.respuesta = json.dumps(j, ensure_ascii=False)[:500]
    registro.modelo, registro.tokens = getattr(ia.uso, 'modelo', ''), getattr(ia.uso, 'tokens', 0)
    c = j.get('concepto') if isinstance(j, dict) else None
    registro.valida = c in claves
    registro.save()
    return c if registro.valida else ''
