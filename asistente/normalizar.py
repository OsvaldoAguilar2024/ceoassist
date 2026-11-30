"""Normalizar una frase sin perder la posición de cada letra.

La frase normalizada tiene EXACTAMENTE el mismo largo que la original: minúsculas, sin tildes, signos cambiados por
espacios y números en palabras pasados a cifras (rellenando con espacios). Así lo que las reglas encuentran en la
normalizada se puede borrar de la original para dejar el título limpio y con sus tildes.
Base: _n() de ia.py de AcompañApp.
"""
import re
import unicodedata

UNIDADES = {'cero': 0, 'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8,
            'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14, 'quince': 15, 'dieciseis': 16,
            'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20, 'veintiun': 21, 'veintiuno': 21, 'veintiuna': 21,
            'veintidos': 22, 'veintitres': 23, 'veinticuatro': 24, 'veinticinco': 25, 'veintiseis': 26, 'veintisiete': 27,
            'veintiocho': 28, 'veintinueve': 29}
DECENAS = {'treinta': 30, 'cuarenta': 40, 'cincuenta': 50, 'sesenta': 60, 'setenta': 70, 'ochenta': 80, 'noventa': 90}
CENTENAS = {'cien': 100, 'ciento': 100, 'doscientos': 200, 'doscientas': 200, 'trescientos': 300, 'trescientas': 300,
            'cuatrocientos': 400, 'cuatrocientas': 400, 'quinientos': 500, 'quinientas': 500, 'seiscientos': 600,
            'seiscientas': 600, 'setecientos': 700, 'setecientas': 700, 'ochocientos': 800, 'ochocientas': 800,
            'novecientos': 900, 'novecientas': 900}
MULT = {'mil': 1000, 'millon': 1_000_000, 'millones': 1_000_000}
# "un", "una" solo son número delante de estas palabras ("una cita" no es "1 cita")
UNIDADES_DE_MEDIDA = re.compile(r'^(mil|millon|millones|minuto|minutos|hora|horas|dia|dias|semana|semanas|mes|meses|ano|anos|cuarto)$')


def sin_tildes(t):
    """Minúsculas y sin tildes, letra por letra (mismo largo)."""
    salida = []
    for c in (t or ''):
        d = unicodedata.normalize('NFD', c.lower())
        base = ''.join(x for x in d if unicodedata.category(x) != 'Mn')
        salida.append(base[:1] if base else ' ')
    return ''.join(salida)


_CORREO = re.compile(r'[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}')


def _limpiar_signos(t):
    # Los correos se cuidan enteros (con su punto y su +): si no, "gerencia@empresa.com" queda partido y no se puede enmascarar
    t = _CORREO.sub(lambda m: m.group(0).replace('.', '\x01').replace('+', '\x02').replace('%', '\x03'), t)
    # Se conservan $ : / y los puntos y comas que van entre cifras ("180.000", "3:30", "25/12")
    t = re.sub(r'[^a-z0-9$:/.,@ñ_\-\x01\x02\x03 ]', ' ', t)
    t = re.sub(r'(?<![0-9])[.,]|[.,](?![0-9])', ' ', t)
    return t.replace('\x01', '.').replace('\x02', '+').replace('\x03', '%')


def _valor_palabra(w):
    if w in UNIDADES:
        return 'u', UNIDADES[w]
    if w in DECENAS:
        return 'd', DECENAS[w]
    if w in CENTENAS:
        return 'c', CENTENAS[w]
    if w in MULT:
        return 'm', MULT[w]
    if re.fullmatch(r'\d+', w):
        return 'n', int(w)
    return None, None


def _numeros(t):
    """Pasa números en palabras a cifras. Devuelve el texto (mismo largo) y los tramos que usaron mil/millón (posibles montos)."""
    fichas = [(m.start(), m.end(), m.group()) for m in re.finditer(r'\S+', t)]
    salida = list(t)
    montos = []
    i = 0
    while i < len(fichas):
        clase, _ = _valor_palabra(fichas[i][2])
        if clase is None:
            i += 1
            continue
        total, actual, j, uso_mult, previa, solo_cifras, ult = 0, 0, i, False, None, True, 0
        while j < len(fichas):
            w = fichas[j][2]
            if w == 'y' and previa == 'd' and j + 1 < len(fichas) and _valor_palabra(fichas[j + 1][2])[0] == 'u':
                j += 1
                continue
            clase, v = _valor_palabra(w)
            if clase is None:
                break
            if clase in ('u',) and w in ('un', 'una', 'uno') and not (j + 1 < len(fichas) and UNIDADES_DE_MEDIDA.match(fichas[j + 1][2])):
                break
            if clase == 'n':
                if previa not in (None, 'm'):  # "3 30" no se suma; "2 millones 300 mil" sí
                    break
                actual += v
            elif clase == 'm':
                if previa is None and w == 'mil' and j == i:  # "mil" solo: lo maneja el extractor de montos
                    pass
                if v == 1000:
                    actual = (actual or 1) * 1000
                    total += actual
                    actual = 0
                else:
                    total = (total + (actual or 1)) * v
                    actual = 0
                uso_mult = True
                ult = v
            else:
                if previa == 'n':
                    break
                actual += v
                solo_cifras = False
            previa = clase
            j += 1
        if j == i:
            i += 1
            continue
        if uso_mult and previa == 'm' and ult >= 1000 and j + 1 < len(fichas) and fichas[j][2] == 'y' and fichas[j + 1][2] == 'medio':
            actual += ult // 2  # "un millón y medio", "2 millones y medio"
            j += 2
        valor = total + actual
        ini, fin = fichas[i][0], fichas[j - 1][1]
        texto = str(valor)
        if (j - i == 1 and fichas[i][2].isdigit()) or len(texto) > fin - ini:
            i = j if j > i else i + 1  # nada que cambiar o no cabe ("mil" → "1000")
            continue
        salida[ini:fin] = list(texto.ljust(fin - ini))
        if uso_mult:
            montos.append((ini, fin, valor))
        i = j
    return ''.join(salida), montos


def normalizar(t):
    """Devuelve (texto_normalizado, tramos_con_mil_o_millon). Mismo largo que la frase original."""
    base = _limpiar_signos(sin_tildes(t))
    return _numeros(base)


def compacta(t):
    """Normalizada y con los espacios juntados (para comparar palabras clave)."""
    return ' '.join(normalizar(t)[0].split())
