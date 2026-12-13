"""¿El dinero ya salió o todavía hay que pagarlo? "Gasté 120.000 en el restaurante" es un gasto hecho;
"recuérdame pagar la luz el 15" es un pago por pagar. Primero palabras clave; si no hay pista, se pregunta con dos botones."""
import re

from .conceptos import por_palabras_clave

PAGADO, POR_PAGAR, AMBIGUO = 'pagado', 'por_pagar', 'ambiguo'

# Verbos en pasado: la plata ya salió. El dictado del celular se come letras: "pagué" sale "pagé", "page" o "pague"
PASADO = re.compile(r'\b(gaste|gastamos|gastaron|gastado|pague|page|pagamos|pagaron|compre|compramos|me compre|me costo|nos costo|me cobraron|nos cobraron|'
                    r'me salio en|se me fueron|desembolse|abone|consigne)\b')
# Verbos o frases de futuro: todavía hay que pagarlo
FUTURO = re.compile(r'\b(recuerdame|recordarme|recordar|recuerda|acuerdame|avisame|tengo que|tenemos que|debo|hay que|toca|me toca|voy a|vamos a|necesito|vence|vencen|se vence|'
                    r'fecha limite|a mas tardar|no se me olvide|que no se me pase|programa\w*|agenda\w*)\b')
# "Pagar la luz", "abonar a la tarjeta": orden o intención sin tiempo pasado
INFINITIVO = re.compile(r'^(?:\w+ )?(?:pagar|pagarle|abonar|abonarle|consignar|consignarle|transferir|transferirle|girar|girarle|liquidar|cancelar)\b')


# "landing page", "web page": en inglés, no es "pagué" mal dictado
PAGINA_INGLES = re.compile(r'\b(landing|web|home|front|main|first|next|sales|product|facebook|fan|about|contact|login|thank you|website|site) page\b')


def _sin_ingles(t):
    return PAGINA_INGLES.sub(lambda m: m.group(1) + ' pagina', t)


def inferir(frase_normal, tiene_fecha=False, repite=False):
    """frase_normal = la frase sin tildes ni mayúsculas. Devuelve 'pagado', 'por_pagar' o 'ambiguo'."""
    t = _sin_ingles(' '.join((frase_normal or '').split()))
    if repite or FUTURO.search(t):
        return POR_PAGAR
    if PASADO.search(t):
        return PAGADO
    if INFINITIVO.match(t) or tiene_fecha:
        return POR_PAGAR
    return AMBIGUO


def es_gasto_hecho(t, tiene_fecha=False, tiene_monto=False):
    """¿La frase cuenta un gasto que ya pasó o nombra un gasto suelto ("restaurante 120000")? Para clasificarla como pago."""
    t = _sin_ingles(' '.join((t or '').split()))
    if FUTURO.search(t):
        return False
    if re.search(r'\b(pague|page|pagamos|pagaron)\b', t) or (PASADO.search(t) and tiene_monto):
        return True
    # Un gasto suelto: una cosa y un monto, sin verbo ni fecha ("restaurante 120000", "taxi 15 mil")
    palabras = t.split()
    if not tiene_monto or tiene_fecha or re.search(r'\b(con|para|cuando|donde|que|si)\b', t) or any(re.search(r'(ar|er|ir|arme|erme|irme)$', w) for w in palabras if len(w) > 3):
        return False
    return len(palabras) <= 7 and (bool(por_palabras_clave(t)) or len(palabras) <= 5)


def titulo_de_gasto(titulo):
    """"Gasté en el restaurante" → "Restaurante"; "Pagé en Restaurante Continental" → "Restaurante Continental"; "Pagué la luz" → "Pago de la luz"."""
    t = (titulo or '').strip()
    m = re.match(r'^(?:gast[eé]|gastamos|compr[eé]|compramos|me cost[oó]|nos cost[oó]|me cobraron|nos cobraron|me compr[eé])\s+(?:(?:en|el|la|los|las|un|una|unos|unas|de|por|del)\s+)*(.+)$', t, re.I)
    if m:
        t = m.group(1)
    else:
        m = re.match(r'^(?:pagu[eé]|pag[eé]|pagamos|pagaron)\s+(?:(en|por)\s+)?(?:(el|la|los|las|al|a la|a|un|una)\s+)?(.+)$', t, re.I)
        if m:
            art = (m.group(2) or '').lower()
            if m.group(1):
                t = m.group(3)  # "pagué en Restaurante Continental" → el lugar
            else:
                t = 'Pago ' + {'el': 'del', 'la': 'de la', 'los': 'de los', 'las': 'de las', 'al': 'al', 'a la': 'a la', 'a': 'a', 'un': 'de un', 'una': 'de una', '': 'de'}[art] + ' ' + m.group(3)
        elif re.fullmatch(r'(?:pagu[eé]|pag[eé])', t, re.I):
            t = 'Pago'
    t = re.sub(r'^(?:(?:en|el|la)\s+)+', '', t, flags=re.I).strip(' ,.;:-')
    return t[:1].upper() + t[1:] if t else titulo


def acortar_titulo(titulo, limite=48):
    """Un título de gasto es corto ("Restaurante Continental"), no la frase dictada entera: se corta en una palabra completa.
    La frase completa queda guardada aparte (frase_original)."""
    t = ' '.join((titulo or '').split())
    if len(t) <= limite:
        return t
    corte = t[:limite].rsplit(' ', 1)[0].rstrip(' ,.;:-')
    # Si queda terminando en una palabra de enlace ("de", "en", "para"), se quita
    corte = re.sub(r'(?:\s+(?:de|del|en|la|el|los|las|y|a|al|para|por|con|un|una))+$', '', corte, flags=re.I)
    return (corte or t[:limite]).strip()
