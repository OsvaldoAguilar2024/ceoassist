"""¿El dinero ya salió o todavía hay que pagarlo? "Gasté 120.000 en el restaurante" es un gasto hecho;
"recuérdame pagar la luz el 15" es un pago por pagar. Primero palabras clave; si no hay pista, se pregunta con dos botones."""
import re

from .conceptos import por_palabras_clave

PAGADO, POR_PAGAR, AMBIGUO = 'pagado', 'por_pagar', 'ambiguo'

# Verbos en pasado: la plata ya salió
PASADO = re.compile(r'\b(gaste|gastamos|pague|pagamos|compre|compramos|me costo|nos costo|me cobraron|nos cobraron|me salio en|se me fueron|desembolse|abone|consigne)\b')
# Verbos o frases de futuro: todavía hay que pagarlo
FUTURO = re.compile(r'\b(recuerdame|recordarme|recuerda|acuerdame|avisame|tengo que|tenemos que|debo|hay que|toca|me toca|voy a|vamos a|necesito|vence|vencen|se vence|'
                    r'fecha limite|a mas tardar|no se me olvide|que no se me pase|programa\w*|agenda\w*)\b')
# "Pagar la luz", "abonar a la tarjeta": orden o intención sin tiempo pasado
INFINITIVO = re.compile(r'^(?:\w+ )?(?:pagar|pagarle|abonar|abonarle|consignar|consignarle|transferir|transferirle|girar|girarle|liquidar|cancelar)\b')


def inferir(frase_normal, tiene_fecha=False, repite=False):
    """frase_normal = la frase sin tildes ni mayúsculas. Devuelve 'pagado', 'por_pagar' o 'ambiguo'."""
    t = ' '.join((frase_normal or '').split())
    if repite or FUTURO.search(t):
        return POR_PAGAR
    if PASADO.search(t):
        return PAGADO
    if INFINITIVO.match(t) or tiene_fecha:
        return POR_PAGAR
    return AMBIGUO


def es_gasto_hecho(t, tiene_fecha=False, tiene_monto=False):
    """¿La frase cuenta un gasto que ya pasó o nombra un gasto suelto ("restaurante 120000")? Para clasificarla como pago."""
    t = ' '.join((t or '').split())
    if FUTURO.search(t):
        return False
    if re.search(r'\b(pague|pagamos)\b', t) or (PASADO.search(t) and tiene_monto):
        return True
    # Un gasto suelto: una cosa y un monto, sin verbo ni fecha ("restaurante 120000", "taxi 15 mil")
    return bool(tiene_monto and not tiene_fecha and len(t.split()) <= 7 and por_palabras_clave(t) and not re.search(r'\b(con|para|cuando|donde)\b', t))


def titulo_de_gasto(titulo):
    """"Gasté en el restaurante" → "Restaurante"; "Pagué la luz" → "Pago de la luz"."""
    t = (titulo or '').strip()
    m = re.match(r'^(?:gast[eé]|gastamos|compr[eé]|compramos|me cost[oó]|nos cost[oó]|me cobraron|nos cobraron)\s+(?:(?:en|el|la|los|las|un|una|unos|unas|de|por|del)\s+)*(.+)$', t, re.I)
    if m:
        t = m.group(1)
    else:
        m = re.match(r'^(?:pagu[eé]|pagamos)\s+(?:(el|la|los|las|al|a la|a|un|una)\s+)?(.+)$', t, re.I)
        if m:
            art = (m.group(1) or '').lower()
            t = 'Pago ' + {'el': 'del', 'la': 'de la', 'los': 'de los', 'las': 'de las', 'al': 'al', 'a la': 'a la', 'a': 'a', 'un': 'de un', 'una': 'de una', '': 'de'}[art] + ' ' + m.group(2)
    t = t.strip(' ,.;:-')
    return t[:1].upper() + t[1:] if t else titulo
