"""Cierre de la compra: la factura/tirilla del mercado contra la lista de mercado abierta.
Compara en código (sin IA): minúsculas, sin tildes, singular/plural y marcas ("Pollo entero Pimpollo" cuenta como «Pollo»).
Solo lo que el código no pudo emparejar se le pregunta a la IA de respaldo (opcional, nunca bloquea).
Devuelve tres bloques que la persona corrige antes de confirmar: se compró, no se compró y se compró de más."""
import difflib
import logging
import re
import unicodedata

log = logging.getLogger(__name__)
RELLENO = {'de', 'del', 'la', 'el', 'los', 'las', 'con', 'sin', 'en', 'y', 'o', 'a', 'para', 'por', 'un', 'una', 'x', 'kg', 'kilo', 'kilos', 'gr', 'g', 'lb', 'libra', 'libras',
           'litro', 'litros', 'lt', 'ml', 'und', 'unidad', 'unidades', 'paquete', 'paquetes', 'bolsa', 'bolsas', 'medio', 'media', 'docena', 'tipo', 'marca'}


def _sin_tildes(t):
    return ''.join(c for c in unicodedata.normalize('NFD', t) if unicodedata.category(c) != 'Mn')


def raiz(p):
    """Singular simple: papas→papa, limones→limon, lentejas→lenteja, huevos→huevo, pures→pure."""
    if len(p) > 4 and p.endswith('es') and p[-3] in 'nrlzdj':
        return p[:-2]
    if len(p) > 3 and p.endswith('s'):
        return p[:-1]
    return p


def palabras(texto):
    t = _sin_tildes((texto or '').lower())
    t = re.sub(r'\d+([.,]\d+)?', ' ', t)
    return [raiz(p) for p in re.findall(r'[a-zñ]+', t) if p not in RELLENO and len(p) > 1]


def _parecidas(a, b):
    return a == b or (len(a) >= 5 and len(b) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.86)


def coincide(item, producto):
    """El ítem de la lista está dentro del producto de la factura (o al revés): «Leche» ~ «Leche entera Alpina»; «Papa» ~ «Papas pastusas»."""
    a, b = palabras(item), palabras(producto)
    if not a or not b:
        return False
    corto, largo = (a, b) if len(a) <= len(b) else (b, a)
    return all(any(_parecidas(x, y) for y in largo) for x in corto)


def lista_abierta(usuario):
    """La lista de Mercado con cosas por comprar esta semana, o None. Devuelve (lista, ítems pendientes)."""
    from organizar import views_mercado as vm
    l = vm.lista_de(usuario, crear=False)
    if not l:
        return None, []
    pend = list(vm._esta_semana(l, vm._lunes(usuario)).filter(comprado=False))
    return (l, pend) if pend else (None, [])


def _ia(pendientes, sobrantes):
    """Respaldo: la IA empareja lo que el código no pudo. Devuelve [(índice ítem, índice producto)]; si falla, nada."""
    try:
        from .ia import json_de
        msg = [{'role': 'system', 'content': 'Empareja productos de una lista de mercado con productos de una factura colombiana. Solo si son claramente el mismo producto '
                'aunque cambie el nombre o la marca (ej. "Jugo de mora" y "Mora Hit"). Responde JSON: {"pares": [[indice_lista, indice_factura]]}. No inventes pares.'},
               {'role': 'user', 'content': 'LISTA: ' + '; '.join(f'{i}={n}' for i, n in enumerate(pendientes)) + '\nFACTURA: ' + '; '.join(f'{i}={n}' for i, n in enumerate(sobrantes))}]
        pares = json_de(msg, 300).get('pares') or []
        return [(int(i), int(j)) for i, j in pares if 0 <= int(i) < len(pendientes) and 0 <= int(j) < len(sobrantes)]
    except Exception as e:
        log.info('Cierre de compra: sin respaldo de IA (%s)', e)
        return []


def comparar(items, productos, usar_ia=True):
    """items: [(id, nombre)] de la lista abierta; productos: nombres leídos en la factura.
    → {'compro': [{id, nombre}], 'no_compro': [{id, nombre}], 'de_mas': [nombre]}"""
    libres = list(range(len(productos)))
    compro, resto = [], []
    for iid, nombre in items:
        k = next((j for j in libres if coincide(nombre, productos[j])), None)
        if k is None:
            resto.append((iid, nombre))
        else:
            libres.remove(k)
            compro.append({'id': iid, 'nombre': nombre})
    if usar_ia and resto and libres:
        pares = _ia([n for _, n in resto], [productos[k] for k in libres])
        usados_i, usados_j = set(), set()
        for i, j in pares:
            if i in usados_i or j in usados_j:
                continue
            usados_i.add(i); usados_j.add(j)
        compro += [{'id': resto[i][0], 'nombre': resto[i][1]} for i in sorted(usados_i)]
        libres = [k for n, k in enumerate(libres) if n not in usados_j]
        resto = [r for n, r in enumerate(resto) if n not in usados_i]
    return {'compro': compro, 'no_compro': [{'id': i, 'nombre': n} for i, n in resto], 'de_mas': [productos[k] for k in libres]}


def propuesta(usuario, productos_texto, usar_ia=True):
    """Lo que se le muestra a la persona, o None si no hay lista abierta o la factura no trae productos legibles.
    «productos_texto» puede ser el texto con comas de la IA o una lista ya limpia."""
    if isinstance(productos_texto, (list, tuple)):
        productos = [str(p).strip() for p in productos_texto if str(p).strip() and len(str(p)) <= 60][:60]
    else:
        crudos = [p.strip(' .;:-•') for p in re.split(r'[,;\n]+', productos_texto or '')]
        productos = [p for p in crudos if p and len(p) <= 60]
    l, pend = lista_abierta(usuario)
    if not l or len(productos) < 2:
        return None
    items = [(i.id, i.nombre) for i in pend]
    r = comparar(items, productos, usar_ia)
    r.update(lista_id=l.pk, lista=l.nombre)
    return r
