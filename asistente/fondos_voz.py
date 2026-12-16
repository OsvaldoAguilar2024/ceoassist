"""Crear un fondo (bolsillo) por voz, sin IA: «crea un nuevo fondo llamado gastos de la casa», «crea un fondo de regalos con 1 millón»,
«nuevo bolsillo de viajes por 500 mil». Siempre se confirma antes de crear. Sin monto se crea con presupuesto 0 (se puede poner después)."""
import re
from decimal import Decimal

from .dinero import formato
from .normalizar import normalizar, sin_tildes

SALUDOS = r'(?:(?:por favor|porfa|oye|hola|me|puedes|podrias|quiero|necesito)\s+)*'
INICIO = re.compile(r'^' + SALUDOS + r'(?:(?:crea|crear|creame|haz|hazme|abre|abreme|arma|armame|agrega|agregame|anade|anademe|inicia|apertura)\s+)?'
                    r'(?:(?:un|una|otro|otra|mi|el)\s+)*(?:nuevo\s+|nueva\s+)?(?:fondo|bolsillo)s?\b\s*(?P<resto>.*)$')
VERBO = re.compile(r'\b(?:crea|crear|creame|haz|hazme|abre|abreme|arma|armame|agrega|agregame|anade|anademe|inicia|nuevo|nueva)\b')
PREGUNTA = re.compile(r'[?¿]|^\W*(?:que|cual|cuales|cuanto|como|dime|muestrame|ensename)\b')
RELLENO = re.compile(r'^(?:(?:llamado|llamada|que se llama|se llama|con el nombre de|con nombre|nombre|de|del|para|la|el|las|los)\s+)+', re.I)
CORTE_MONTO = re.compile(r'\s*(?:,|\.\s)?\s*\b(?:con|por|de|del|y|presupuesto|que tenga|y que tenga|con un presupuesto|con presupuesto)?\s*(?:un\s+)?(?:presupuesto\s+(?:de\s+)?)?\$?\s*\d', re.I)


def _titulo(t):
    t = t.strip(' ,.;:')
    return t[:1].upper() + t[1:]


def detectar(usuario, frase):
    """{'accion': 'fondo', ...} para confirmar, o None si la frase no es «crear un fondo»."""
    t = normalizar(frase)[0]
    off = len(t) - len(t.lstrip())
    t, frase = t[off:].rstrip(), frase[off:]
    if not t or PREGUNTA.search(frase.lower()) or not sin_tildes(t).startswith(tuple(['crea', 'haz', 'abre', 'arma', 'agrega', 'anade', 'inicia', 'nuevo', 'nueva', 'por favor', 'oye', 'hola', 'me ', 'puedes', 'podrias', 'quiero', 'necesito', 'un ', 'una ', 'otro', 'otra', 'fondo', 'bolsillo', 'porfa'])):
        return None
    m = INICIO.match(sin_tildes(t))
    if not m or not VERBO.search(sin_tildes(t)[:m.start('resto')]):
        return None
    # El nombre se lee de la frase original (con tildes); el monto, de la frase normalizada ("1 millón" → 1000000)
    resto_o = frase[len(frase) - len(frase.lstrip()):]
    mo = re.search(r'\b(?:fondos?|bolsillos?)\b', resto_o, re.I)
    resto_o = resto_o[mo.end():] if mo else ''
    corte = CORTE_MONTO.search(resto_o)
    nombre_o = resto_o[:corte.start()] if corte else resto_o
    nombre = _titulo(RELLENO.sub('', nombre_o.strip(' ,.;:')).strip(' ,.;:'))
    nombre = re.sub(r'\s+(?:y|con|por|de)$', '', nombre, flags=re.I)
    if not nombre or len(nombre) > 60 or len(nombre.split()) > 6:
        return {'accion': 'consultar', 'items': [], 'respuesta': '¿Cómo se llama el fondo? Dime por ejemplo «crea un fondo llamado regalos con 1 millón».', 'sin_datos': True}
    monto = None
    n = re.search(r'(?:con|por|de|presupuesto|presupuesto de)\s+(?:un\s+)?(?:presupuesto\s+(?:de\s+)?)?\$?\s*(\d[\d.,]*)\s*$', t)
    if n:
        from .dinero import leer
        v = leer(n.group(1))
        monto = v if v and v > 0 else None
    ya = next((b for b in usuario.bolsillos.all() if sin_tildes(b.nombre.lower()) == sin_tildes(nombre.lower())), None)
    if ya:
        return {'accion': 'consultar', 'items': [], 'respuesta': f'Ya tienes el fondo {ya.nombre}. Dime por ejemplo «cuánto llevo gastado en {ya.nombre.lower()}».'}
    txt = f'Creo el fondo {nombre}' + (f' con presupuesto de {formato(monto, usuario.moneda)}.' if monto else '. Después le pones el presupuesto.')
    return {'accion': 'fondo', 'respuesta': txt, 'fondo': {'nombre': nombre, 'presupuesto': str(monto) if monto else None}}
