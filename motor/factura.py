"""'Léeme esto' con una factura: el lector dice primero de qué papel se trata (líneas de control al inicio) y, si es el comprobante
de algo que ya se pagó, la foto se guarda sola como gasto pagado. Etiquetas, cartas, medicamentos y facturas por pagar solo se leen.
Todo lo de aquí es código sin IA: la IA solo escribe las líneas de control; el monto, el concepto y la fecha se validan aquí."""
import re
from datetime import date, timedelta
from decimal import Decimal

CONTROL = re.compile(r'^\s*(TIPO|TOTAL|COMERCIO|CATEGORIA|CATEGORÍA|FECHA_?LIMITE|FECHA|PRODUCTOS|ITEMS|TITULO|ARCHIVO)\s*:\s*(.*?)\s*$', re.I)
MAX_MONTO = Decimal(99_999_999)


def separar(texto):
    """(control, texto): las líneas TIPO/TOTAL/… del inicio salen del texto que se lee en voz alta."""
    control, lineas = {}, (texto or '').splitlines()
    i = 0
    while i < len(lineas):
        m = CONTROL.match(lineas[i])
        if m:
            control[m.group(1).upper().replace('Í', 'I').replace('_', '')] = m.group(2)
        elif lineas[i].strip():
            break
        i += 1
    return control, '\n'.join(lineas[i:]).strip()


def monto(valor):
    """"131.900", "$ 131,900", "131900.00" → Decimal(131900). Pesos: lo que sigue a un último punto o coma de 1-2 cifras son centavos."""
    v = re.sub(r'[^\d.,]', '', valor or '')
    v = re.sub(r'[.,]\d{1,2}$', '', v)
    v = re.sub(r'[.,]', '', v)
    if not v:
        return None
    n = Decimal(v)
    return n if 0 < n <= MAX_MONTO else None


def limite(valor, hoy):
    """La fecha límite de pago de un cobro: de hoy a un año adelante (una ya vencida también sirve, queda vencida)."""
    try:
        f = date.fromisoformat((valor or '').strip()[:10])
    except ValueError:
        return None
    return f if hoy - timedelta(days=60) <= f <= hoy + timedelta(days=366) else None


def fecha(valor, hoy):
    """La fecha de la factura si es creíble (no futura, no de hace más de un año); si no, None y se usa hoy."""
    try:
        f = date.fromisoformat((valor or '').strip()[:10])
    except ValueError:
        return None
    return f if hoy - timedelta(days=366) <= f <= hoy else None


PARECE_FACTURA = re.compile(r'\b(factura|tirilla|recibo|cuenta de cobro|propina|subtotal|total a pagar|nit|mesa)\b', re.I)
NO_ES_GASTO = ('lista', 'medic', 'carta', 'menu', 'menú', 'etiqueta', 'document', 'lugar')


def tipo_de(control, texto=''):
    """'compra' | 'cobro' | 'duda' | None. La IA a veces escribe 'venta', 'restaurante' o ni siquiera la línea TIPO: ante una factura
    que no se sabe si está pagada, es 'duda' y la pantalla pregunta (nunca se queda sin ofrecer nada)."""
    t = (control.get('TIPO') or '').strip().lower()
    if t == 'compra' or re.search(r'compra|venta|tirilla|restaurante|recibo|pagad', t):
        return 'compra'
    if t == 'cobro' or re.search(r'cobro|por pagar|servicio', t):
        return 'cobro'
    if t.startswith(NO_ES_GASTO):
        return None
    # TIPO vacío, 'otro', 'factura'…: si el texto leído habla de una factura/cuenta con total, se pregunta
    if PARECE_FACTURA.search(texto or '') and (monto(control.get('TOTAL')) or re.search(r'factura|tirilla|total', texto or '', re.I)):
        return 'duda'
    return None


def propuesta(usuario, control, hoy, texto=''):
    """El gasto a guardar o None. Comprobante de algo ya pagado = 'compra'; cobro = 'cobro'; sin certeza = 'duda' (se ofrecen las dos opciones)."""
    from asistente import conceptos as cpt
    from asistente.estado_pago import acortar_titulo
    from organizar import finanzas
    tipo = tipo_de(control, texto)
    if tipo == 'cobro':
        return _cobro(usuario, control, hoy)
    if tipo is None:
        return None
    total = monto(control.get('TOTAL'))
    if tipo == 'compra' and not total:
        tipo = 'duda'  # no se leyó el total: se pregunta con un campo para escribirlo
    categoria = (control.get('CATEGORIA') or '').strip().lower()
    if not categoria and re.search(r'restaurante|pizzer|mesero|mesa|propina|cafeter', (texto or '') + ' ' + (control.get('TIPO') or ''), re.I):
        categoria = 'restaurante'
    base = {'mercado': 'Compra de mercado', 'restaurante': 'Restaurante'}.get(categoria, 'Compra')
    comercio = re.sub(r'\s+', ' ', re.sub(r'[*#_`]+', '', control.get('COMERCIO') or '')).strip(' .,;:-')
    titulo = acortar_titulo(comercio) if 2 <= len(comercio) <= 80 else base
    # Lo que la persona ya corrigió antes gana; después, el tipo de papel que vio el lector; después, las palabras clave
    concepto = (cpt.aprendido(titulo, finanzas.reglas(usuario)) or {'mercado': 'mercado', 'restaurante': 'restaurantes'}.get(categoria)
                or cpt.por_palabras_clave(titulo) or 'otros')
    f = fecha(control.get('FECHA'), hoy)
    return {'tipo': tipo, 'titulo': titulo, 'monto': int(total) if total else None, 'fecha': f.isoformat() if f else '', 'fecha_limite': '', 'concepto': concepto, 'concepto_nombre': cpt.nombre(concepto)}


MAX_PRODUCTOS = 60  # una tirilla larga real ronda los 40 renglones; muy por encima es la IA repitiendo o inventando (vimos 191)


def _clave(p):
    import unicodedata
    return re.sub(r'[^a-z0-9ñ]+', ' ', ''.join(c for c in unicodedata.normalize('NFD', p.lower()) if unicodedata.category(c) != 'Mn')).strip()


def lista_productos(control, cortada=False):
    """(productos, sospechosa). Los productos de la tirilla sin repetidos. Sospechosa = la IA se pasó (lista larguísima, muchos repetidos o respuesta cortada
    a mitad de la lista): casi seguro inventó renglones y NO hay que guardar ni comparar nada con esa lectura."""
    crudos = [re.sub(r'\s+', ' ', p).strip(' .;:-•') for p in re.split(r'[,;\n]+', control.get('PRODUCTOS') or '')]
    crudos = [p for p in crudos if p and len(p) <= 40]
    vistos, unicos = set(), []
    for p in crudos:
        k = _clave(p)
        if k and k not in vistos:
            vistos.add(k)
            unicos.append(p)
    repetidos = len(crudos) - len(unicos)
    sospechosa = len(unicos) > MAX_PRODUCTOS or (cortada and len(unicos) >= 15) or (len(crudos) >= 10 and repetidos * 4 > len(crudos))
    return unicos, sospechosa


def productos(control):
    """Los productos de la tirilla como texto de lista ("Es una lista de mercado. A, B, C.") para ofrecer «Guardar como lista», o ''."""
    crudos, sospechosa = lista_productos(control)
    return 'Es una lista de mercado. ' + ', '.join(crudos) + '.' if len(crudos) >= 2 and not sospechosa else ''


def _cobro(usuario, control, hoy):
    """Una factura por pagar (luz, agua, gas, internet…): no se guarda sola. La pantalla pregunta «Recuérdame pagarla» o «Ya la pagué»."""
    from asistente import conceptos as cpt
    from asistente.estado_pago import acortar_titulo
    from organizar import finanzas
    total = monto(control.get('TOTAL'))
    comercio = re.sub(r'\s+', ' ', re.sub(r'[*#_`]+', '', control.get('COMERCIO') or '')).strip(' .,;:-')
    if not total and not comercio:
        return None
    titulo = acortar_titulo('Pagar ' + comercio) if 2 <= len(comercio) <= 80 else 'Pagar factura'
    concepto = cpt.aprendido(titulo, finanzas.reglas(usuario)) or cpt.por_palabras_clave(titulo) or 'servicios'
    f = limite(control.get('FECHALIMITE'), hoy)
    return {'tipo': 'cobro', 'titulo': titulo, 'monto': int(total) if total else None, 'fecha': '', 'fecha_limite': f.isoformat() if f else '',
            'concepto': concepto, 'concepto_nombre': cpt.nombre(concepto)}


def validar_items(control, productos):
    """Contra lo que dice la tirilla ("TOTAL ITEMS 41"): (ok, esperados). Faltan muchos = lectura incompleta; sobran muchos = inventó.
    Los repetidos de la tirilla (dos «Atún» iguales) se cuentan una vez, por eso se deja un margen."""
    m = re.search(r'\d+', control.get('ITEMS') or '')
    n = int(m.group()) if m else 0
    if not 3 <= n <= 200:
        return True, 0
    u = len(productos)
    return (n * 0.6 <= u <= n * 1.3 + 2), n
