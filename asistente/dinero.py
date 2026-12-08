"""Monedas: cada persona elige la suya en Ajustes (pesos colombianos por defecto). Solo cambia cómo se escribe el dinero."""
from decimal import Decimal, InvalidOperation

# código: (nombre, símbolo, separador de miles, separador decimal, decimales, símbolo al final)
MONEDAS = {
    'COP': ('Peso colombiano (COP)', '$', '.', ',', 0, False),
    'MXN': ('Peso mexicano (MXN)', '$', ',', '.', 2, False),
    'ARS': ('Peso argentino (ARS)', '$', '.', ',', 2, False),
    'CLP': ('Peso chileno (CLP)', '$', '.', ',', 0, False),
    'PEN': ('Sol peruano (PEN)', 'S/ ', ',', '.', 2, False),
    'USD': ('Dólar (USD)', 'US$', ',', '.', 2, False),
    'EUR': ('Euro (EUR)', '€', '.', ',', 2, True),
}
POR_DEFECTO = 'COP'
OPCIONES = [(k, v[0]) for k, v in MONEDAS.items()]


def formato(valor, moneda=None):
    """1250000 → "$1.250.000" en COP, "US$1,250,000.00" en USD. Sin valor devuelve texto vacío."""
    if valor is None or valor == '':
        return ''
    try:
        v = Decimal(str(valor))
    except InvalidOperation:
        return ''
    _, simbolo, miles, dec, nd, al_final = MONEDAS.get(moneda or POR_DEFECTO, MONEDAS[POR_DEFECTO])
    signo = '-' if v < 0 else ''
    v = abs(v).quantize(Decimal(1).scaleb(-nd)) if nd else abs(v).quantize(Decimal(1))
    entero, _, fraccion = f'{v:.{nd}f}'.partition('.')
    entero = f'{int(entero):,}'.replace(',', miles)
    numero = entero + (dec + fraccion if nd else '')
    return f'{signo}{numero} {simbolo.strip()}' if al_final else f'{signo}{simbolo}{numero}'


def simbolo(moneda=None):
    return MONEDAS.get(moneda or POR_DEFECTO, MONEDAS[POR_DEFECTO])[1].strip()


def leer(texto):
    """Número que escribe la persona: acepta coma o punto decimal y separadores de miles ("1.250.000", "12,5"). None si no se entiende."""
    t = str(texto or '').strip().replace(' ', '').replace('$', '')
    if not t:
        return None
    if ',' in t and '.' in t:
        t = t.replace('.', '').replace(',', '.') if t.rfind(',') > t.rfind('.') else t.replace(',', '')
    elif t.count('.') > 1 or (t.count('.') == 1 and len(t.split('.')[1]) == 3 and len(t.split('.')[0]) <= 3 and t.split('.')[0] != '0'):
        t = t.replace('.', '')
    else:
        t = t.replace(',', '.')
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return d if d >= 0 else None


def numero(valor, moneda=None):
    """El valor para un campo de texto: "500.000" en pesos (sin símbolo ni decimales sobrantes)."""
    if valor is None or valor == '':
        return ''
    f = formato(valor, moneda)
    simb = MONEDAS.get(moneda or POR_DEFECTO, MONEDAS[POR_DEFECTO])[1].strip()
    return f.replace(simb, '').strip().lstrip('-') if Decimal(str(valor)) >= 0 else f
