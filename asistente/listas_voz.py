"""Listas de compras y bolsillos por voz, sin IA: "agrega leche a la lista del mercado", "¿qué hay en la lista del mercado?",
"¿cómo voy en el bolsillo de regalos?". Agregar siempre se confirma antes de guardar."""
import re

from .normalizar import normalizar, sin_tildes

VERBO = r'(?:agrega|agregar|agregame|agregale|anade|anademe|anadir|anadele|pon|ponme|ponle|anota|anotame|anotale|apunta|apuntame|incluye|incluyeme|mete|suma|sumame|aniade)'
AGREGAR = re.compile(r'^(?:(?:por favor|oye|hola|me|puedes|podrias)\s+)*' + VERBO + r'\s+(?P<items>.+?)\s+(?:a|en|dentro de|para)\s+(?:mi\s+|la\s+|el\s+|esta\s+)*(?:lista|listado)\b\s*(?P<resto>.*)$')
CREAR = re.compile(r'^(?:(?:por favor|oye|hola|me|puedes|podrias)\s+)*(?:crea|crear|creame|haz|hazme|abre|abreme|arma|armame|nueva)\s+(?:una\s+|otra\s+)?(?:nueva\s+)?lista\s*(?P<resto>.*)$')
CONTENIDO = re.compile(r'^(?:(?:oye|dime|me dices|por favor)\s+)*(?:que|cuales|cuantos?)\s+(?:hay|tengo|falta|faltan|me falta|me faltan|productos?|cosas|son)\b.*\b(?:lista|listado)\b\s*(?P<resto>.*)$|'
                       r'^(?:muestrame|leeme|dime|ensename|abre)\s+(?:mi\s+|la\s+|el\s+)*(?:lista|listado)\b\s*(?P<resto2>.*)$')
BOLSILLO_ESTADO = re.compile(r'\b(?:cuanto|como)\s+(?:llevo|he gastado|gaste|va|voy|me queda|queda|tengo disponible|me sobra|gastamos)\b|\b(?:gastado|disponible|presupuesto)\b')
SIN_LISTA = re.compile(r'^(?:pendientes?|tareas?|por hacer|agenda|recordatorios?|mis pendientes|mis tareas)\b')
UNIDAD = r'(?:kilos?|kg|libras?|lb|litros?|lt|gramos?|gr|unidades?|paquetes?|docenas?|botellas?|bolsas?|cajas?|latas?|barras?|frascos?)'
CANTIDAD = re.compile(r'^(?P<n>\d+(?:[.,]\d+)?)\s*(?P<u>' + UNIDAD + r')?(?:\s+de)?\s+(?P<nombre>.+)$')
RELLENO_NOMBRE = re.compile(r'^(?:de\s+compras?\s*|de\s+(?:la\s+|las\s+|los\s+|el\s+)?|del\s+|para\s+(?:la\s+|las\s+|el\s+|los\s+)?|llamada\s+|que se llama\s+)+')


def _nombre_lista(resto):
    n = RELLENO_NOMBRE.sub('', resto.strip()).strip(' ,.;')
    return n


def _clave(t):
    pals = [w for w in re.sub(r'[^a-z0-9ñ ]+', ' ', sin_tildes(t)).split() if w not in ('de', 'del', 'la', 'las', 'los', 'el', 'para', 'compras', 'compra', 'lista')]
    return ' '.join(pals)


def _buscar_lista(usuario, nombre):
    k = _clave(nombre)
    if not k:
        return None
    for l in usuario.listas.all():
        lk = _clave(l.nombre)
        if lk == k or (lk and (lk in k or k in lk) and min(len(lk), len(k)) >= 4):
            return l
    return None


def _titulo(t):
    t = t.strip(' ,.;')
    return t[:1].upper() + t[1:]


# Palabras que cuelgan del producto anterior ("papel higiénico", "leche entera"): no se parten
ADJETIVO = {'entera', 'descremada', 'deslactosada', 'integral', 'blanco', 'blanca', 'fresco', 'fresca', 'light', 'dental', 'higienico', 'toalla', 'liquido', 'liquida',
            'molida', 'molido', 'verde', 'verdes', 'rojo', 'roja', 'amarillo', 'amarilla', 'maduro', 'madura', 'maduros', 'maduras', 'picada', 'picado', 'tajado', 'tajada',
            'natural', 'dulce', 'sin', 'grande', 'grandes', 'pequeno', 'pequena', 'congelado', 'congelada', 'cocido', 'cocida', 'vegetal', 'cabello', 'ropa', 'platos', 'manos'}
CONECTORES = {'de', 'del', 'con', 'en', 'para', 'por', 'sin', 'al', 'a', 'o', 'la', 'el', 'los', 'las', 'un', 'una', 'tipo', 'marca'}


def _separar_palabras(orig, norm):
    """Dictado sin comas ("huevos tomate arroz"): cada palabra suelta es un producto, salvo los que van pegados ("papel higiénico", "leche entera"),
    los que traen cantidad o conector ("arroz con leche", "2 kilos de arroz"). Devuelve [(orig, norm)] y si hubo duda."""
    ps = [(m.start(), m.end()) for m in re.finditer(r'\S+', norm)]
    pals = [norm[a:b] for a, b in ps]
    if len(pals) < 2 or re.match(r'^\d', norm) or any(w in CONECTORES for w in pals):
        return [(orig, norm)], False
    grupos = []
    for (a, b), w in zip(ps, pals):
        if grupos and (w in ADJETIVO or (len(grupos[-1][2]) == 1 and grupos[-1][2][0] in ('papel', 'crema', 'pasta', 'cepillo', 'jabon', 'salsa', 'aceite'))):
            grupos[-1][1] = b
            grupos[-1][2].append(w)
        else:
            grupos.append([a, b, [w]])
    if len(grupos) < 2:
        return [(orig, norm)], False
    return [(orig[a:b], norm[a:b]) for a, b, _ in grupos], True


def _items(original, normal):
    """Separa "leche, pan y 2 kilos de arroz" en productos con su cantidad. Los cortes se buscan en la frase normalizada (mismo largo)."""
    cortes, ultimo = [], 0
    # normalizar() cambia las comas por espacios (mismo largo): las comas y punto y coma se miran en la frase original
    con_comas = ''.join(',' if o in ',;' else n for o, n in zip(original, normal))
    for m in re.finditer(r'\s*[,;]\s*|\s+(?:y|e|mas|tambien|ademas)\s+', con_comas):
        cortes.append((ultimo, m.start()))
        ultimo = m.end()
    cortes.append((ultimo, len(normal)))
    salida, trozos = [], []
    for a, b in cortes:
        orig, norm = original[a:b], normal[a:b]
        lead = len(orig) - len(orig.lstrip(' ,.;'))
        orig, norm = orig.strip(' ,.;'), norm[lead:lead + len(orig.strip(' ,.;'))]
        if not norm or norm in ('la', 'el', 'un', 'una'):
            continue
        partes, dudoso = _separar_palabras(orig, norm)
        trozos += [(o, n, dudoso) for o, n in partes]
    for orig, norm, dudoso in trozos:
        norm = re.sub(r'^(?:un|una|unos|unas|el|la|los|las)\s+', '', norm) if not re.match(r'^(?:un|una)\s+(?:docena|kilo|libra|litro|paquete)', norm) else norm
        m = CANTIDAD.match(norm)
        if m:
            i = norm.index(m.group('nombre'))
            salida.append({'nombre': _titulo(orig[i:i + len(m.group('nombre'))]), 'cantidad': (m.group('n') + (' ' + m.group('u') if m.group('u') else '')).strip()})
        else:
            q = orig[len(orig) - len(norm):] if len(orig) >= len(norm) else orig
            salida.append({'nombre': _titulo(q), 'cantidad': ''})
        if dudoso:
            salida[-1]['separado_por_palabras'] = True
    return salida[:30]


def detectar(usuario, frase):
    """Devuelve la respuesta de 'lista' (para confirmar), de consulta, o None si la frase no trata de listas ni bolsillos."""
    t = normalizar(frase)[0]
    off = len(t) - len(t.lstrip())  # un "¿" del inicio queda como espacio: se corta de las dos (mismo largo)
    t, frase = t[off:].rstrip(), frase[off:]
    m = AGREGAR.match(t)
    if m:
        resto = m.group('resto')
        nombre = _nombre_lista(resto)
        if SIN_LISTA.match(nombre or 'x') and nombre:
            return None  # "anota llamar al contador en mi lista de pendientes" es una tarea
        i0 = m.start('items')
        items = _items(frase[i0:m.end('items')], t[i0:m.end('items')])
        if not items:
            return None
        l = _buscar_lista(usuario, nombre) if nombre else None
        if not nombre and not l:
            unica = list(usuario.listas.all()[:2])
            l = unica[0] if len(unica) == 1 else None
            nombre = '' if l else 'Compras'
        if l:
            nombre_final = l.nombre
        else:
            ini = t.rfind(nombre, m.start('resto')) if nombre else -1
            nombre_final = _titulo(frase[ini:ini + len(nombre)]) if ini >= 0 else _titulo(nombre)
        cuales = ', '.join(i['nombre'].lower() for i in items)
        txt = (f'Agrego {cuales} a la lista {nombre_final}.' if l else f'Creo la lista {nombre_final} y agrego {cuales}.')
        return {'accion': 'lista', 'respuesta': txt, 'lista': {'id': l.id if l else None, 'nombre': nombre_final}, 'items': items,
                'revisar': any(i.get('separado_por_palabras') for i in items)}
    m = CREAR.match(t)
    if m:
        nombre = _nombre_lista(m.group('resto'))
        if not nombre or SIN_LISTA.match(nombre):
            return None
        ini = t.rfind(nombre)
        nombre_final = _titulo(frase[ini:ini + len(nombre)])
        l = _buscar_lista(usuario, nombre)
        if l:
            return {'accion': 'consultar', 'respuesta': f'Ya tienes la lista {l.nombre}. Dime «agrega … a la lista {l.nombre.lower()}».', 'items': []}
        return {'accion': 'lista', 'respuesta': f'Creo la lista {nombre_final}.', 'lista': {'id': None, 'nombre': nombre_final}, 'items': []}
    m = CONTENIDO.match(t)
    if m:
        nombre = _nombre_lista(m.group('resto') or m.group('resto2') or '')
        l = _buscar_lista(usuario, nombre) if nombre else (usuario.listas.first() if usuario.listas.count() == 1 else None)
        if not l:
            return {'accion': 'consultar', 'respuesta': 'No encuentro esa lista. Mira tus listas en Mis finanzas.' if nombre else '¿De cuál lista? Dime por ejemplo «qué hay en la lista del mercado».', 'items': [], 'sin_datos': True}
        pend = [i for i in l.items.all() if not i.comprado]
        if not pend:
            return {'accion': 'consultar', 'respuesta': f'La lista {l.nombre} no tiene nada pendiente.', 'items': []}
        return {'accion': 'consultar', 'respuesta': f'En {l.nombre} falta: ' + ', '.join((f'{i.nombre} ({i.cantidad})' if i.cantidad else i.nombre) for i in pend[:15]) + '.', 'items': []}
    # Estado de un bolsillo: "¿cuánto llevo gastado en regalos?", "¿cómo voy en el bolsillo de cenas?"
    if BOLSILLO_ESTADO.search(t):
        for b in sorted(usuario.bolsillos.filter(archivado=False), key=lambda b: -len(b.nombre)):
            if re.search(r'\b' + re.escape(sin_tildes(b.nombre)) + r'\b', t):
                from organizar.finanzas import estado_texto
                return {'accion': 'consultar', 'respuesta': estado_texto(b), 'items': []}
    return None


# ---- Léeme esto: si la foto es una lista escrita a mano, se ofrece guardarla en una lista de compras ----
NO_ES_LISTA = re.compile(r'medicament|pastilla|tableta|capsula|jarabe|factura|recibo|carta|contrato|menu|etiqueta|dosis|\bpagar\b')
INTRO_LISTA = re.compile(r'\b(?:lista|listado|nota)\b.*\b(?:mercado|compras?|super\w*|plaza|farmacia|regalos?|pendientes?)\b|\b(?:lista|listado)\b|^(?:mercado|compras?)\b')
TITULOS = {'mercado', 'compras', 'compra', 'supermercado', 'plaza', 'farmacia', 'regalos', 'pendientes', 'lista'}


def desde_lectura(usuario, texto):
    """Lo leído en la foto parece una lista (de mercado, de compras…)? Devuelve los productos separados y las listas donde guardarlos, o None.
    El título ("MERCADO") no cuenta como producto. Sin IA: el lector ya dice «Es una lista de mercado.» y luego los productos con comas."""
    texto = (texto or '').strip()
    if not texto or len(texto) > 700:
        return None
    partes = re.split(r'(?<=[.!:])\s+|\n+', texto, maxsplit=1)
    intro, cuerpo = partes[0], (partes[1] if len(partes) > 1 else '')
    ni = normalizar(intro)[0].strip()
    if NO_ES_LISTA.search(ni) or not INTRO_LISTA.search(ni):
        return None
    # Nombre sugerido: "lista de mercado" → Mercado; si no se dice, "Compras"
    m = re.search(r'(?:lista|listado|nota)\s+(?:de\s+)?(?:(?:las?|los|el)\s+)?(?:compras\s+(?:de\s+|del\s+)?)?([a-zñ]+)', ni)
    nombre = _titulo(m.group(1)) if m and m.group(1) not in ('una', 'un', 'cosas', 'productos') else ''
    if not nombre:
        nombre = 'Mercado' if 'mercado' in ni else 'Compras'
    cuerpo = re.sub(r'^\s*(?:dice|dicen|contiene|tiene|son|lista)\s*:?\s*', '', cuerpo.strip(), flags=re.I)
    crudos = [c.strip(' .;:-•*') for c in re.split(r'[,;\n]+|\.(?!\d)|\s+y\s+', cuerpo)]
    items = []
    for c in crudos:
        n = normalizar(c)[0].strip()
        if not c or n in TITULOS or len(c.split()) > 5 or len(c) > 60:
            continue  # el título ("MERCADO") y las frases largas no son productos
        mc = CANTIDAD.match(n)
        if mc:
            i = n.index(mc.group('nombre'))
            items.append({'nombre': _titulo(c[i:i + len(mc.group('nombre'))]), 'cantidad': (mc.group('n') + (' ' + mc.group('u') if mc.group('u') else '')).strip()})
        else:
            items.append({'nombre': _titulo(c), 'cantidad': ''})
    if len(items) < 2 or len(items) > 30:
        return None
    existente = _buscar_lista(usuario, nombre)
    listas = [{'id': l.id, 'nombre': l.nombre} for l in usuario.listas.all()]
    return {'accion': 'lista', 'items': items, 'lista': {'id': existente.id if existente else None, 'nombre': existente.nombre if existente else nombre},
            'opciones': listas}
