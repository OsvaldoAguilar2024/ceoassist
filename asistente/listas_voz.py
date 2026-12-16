"""Listas de compras y fondos por voz, sin IA: "agrega leche a la lista del mercado", "¿qué hay en la lista del mercado?",
"¿cómo voy en el fondo de regalos?". Agregar siempre se confirma antes de guardar."""
import re

from .normalizar import normalizar, sin_tildes

VERBO = r'(?:agrega|agregar|agregame|agregale|anade|anademe|anadir|anadele|pon|ponme|ponle|anota|anotame|anotale|apunta|apuntame|incluye|incluyeme|mete|suma|sumame|aniade)'
AGREGAR = re.compile(r'^(?:(?:por favor|oye|hola|me|puedes|podrias)\s+)*' + VERBO + r'\s+(?P<items>.+?)\s+(?:a|en|dentro de|para)\s+(?:mi\s+|la\s+|el\s+|esta\s+)*(?:lista|listado)\b\s*(?P<resto>.*)$')
# El nombre de la lista va antes de los productos: "agrega a la lista de mercado leche, comida de gato y queso"
AGREGAR_ADELANTE = re.compile(r'^(?:(?:por favor|oye|hola|me|puedes|podrias)\s+)*' + VERBO + r'\s+(?:a|en|dentro de|para)\s+(?:mi\s+|la\s+|el\s+|esta\s+)*(?:lista|listado)\b(?P<resto>.*)$')
CREAR = re.compile(r'^(?:(?:por favor|oye|hola|me|puedes|podrias)\s+)*(?:(?:crea|crear|creame|haz|hazme|abre|abreme|arma|armame|nueva)\s+(?:una\s+|otra\s+)?|(?:crea|crear|creame|arma|armame)\s+(?:la\s+|mi\s+))(?:nueva\s+)?lista\s*(?P<resto>.*)$')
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
    return ' '.join(w[:-1] if len(w) > 4 and w.endswith('s') else w for w in pals)  # "regalos" y "regalo" son la misma lista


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



# "Lista de personas para regalo de Navidad: falta mamá, falta Roxana y falta detallito, profesoras de yoga":
# el dictado trae el nombre de la lista y las personas/cosas; no es un pendiente.
DICTADO_LISTA = re.compile(r'^(?:(?:por favor|oye|hola|bueno|ahora)\s+)*(?:(?:crea|haz|arma|anota|apunta|abre)\w*\s+)?(?:(?:mi|la|una|otra|esta|nueva)\s+)*lista\s+de\s+(?P<que>.+)$')
FALTA = re.compile(r'\b(?:me\s+)?falt(?:a|an|o|aron)\b', re.I)
INFINITIVO_DESPUES = re.compile(r'\bfalt(?:a|an)\s+(?:por\s+|de\s+)?\w+(?:ar|er|ir)\b')


def _quitar_falta(original):
    """Quita los "falta/faltan" del dictado sin cambiar nada más ("falta mamá, falta Roxana" → "mamá, Roxana")."""
    return re.sub(r'\s{2,}', ' ', FALTA.sub('', original)).strip(' ,.;:')


def _nombre_de_dictado(que_original, que_norm):
    """"personas para regalo de Navidad" → "Regalos Navidad"; "cosas para el viaje" → "Viaje"; sin "para": lo que dijo."""
    m = re.search(r'\bpara\s+(?:(?:el|la|los|las)\s+)?(?P<x>.+)$', que_norm)
    x = que_original[m.start('x'):m.end('x')] if m else que_original
    n = sin_tildes(x.lower())
    if re.match(r'^regalos?\b', n):
        resto = re.sub(r'^regalos?\s+(?:de\s+|del\s+)?', '', x, flags=re.I).strip()
        return _titulo('Regalos ' + resto) if resto else 'Regalos'
    return _titulo(x.strip(' ,.;:'))


def dictado_de_lista(usuario, frase, t):
    """Devuelve la respuesta 'lista' si la frase es el dictado de una lista (con nombre y personas/cosas), o None."""
    m = DICTADO_LISTA.match(t)
    if m:
        i0 = m.start('que')
        # normalizar() cambia los signos por espacios: los dos puntos y el punto se buscan en la frase original (mismo largo)
        cortes = [c.start() for c in (re.search(r'[:.;]', frase[i0:]), re.search(r'\bfalt(?:a|an)\b', t[i0:])) if c]
        corte = min(cortes) if cortes else None
        fin = i0 + (corte if corte is not None else len(t) - i0)
        nombre = _nombre_de_dictado(frase[i0:fin].strip(' ,'), t[i0:fin].strip(' ,'))
        resto_o = frase[fin:]
        if corte is not None and resto_o[:1] in (':', '.', ';'):
            resto_o = resto_o[1:]
        if not nombre or SIN_LISTA.match(sin_tildes(nombre.lower())):
            return None
        resto_o = _quitar_falta(resto_o)
        items = _items(resto_o, normalizar(resto_o)[0]) if resto_o.strip() else []
        l = _buscar_lista(usuario, nombre)
        if not items and not l and re.match(r'^(?:(?:por favor|oye|hola|bueno|ahora|me|puedes|podrias)\s+)*(?:crea|crear|creame|haz|hazme|arma|armame|abre|abreme)\b', t):
            plano = _titulo(re.sub(r'^para\s+(?:(?:el|la|los|las)\s+)?', '', frase[i0:fin].strip(' ,.;:'), flags=re.I)) or nombre
            return {'accion': 'lista', 'respuesta': f'Creo la lista {plano}.', 'lista': {'id': None, 'nombre': plano}, 'items': []}  # «crea una lista de regalos de Navidad»: se crea vacía, con el nombre tal cual
        if not items:
            n = l.nombre if l else nombre
            return {'accion': 'consultar', 'items': [], 'respuesta': f'¿Qué va en la lista {n}? Dime por ejemplo «agrega mamá y Roxana a la lista {n.lower()}».'}
        nombre_final = l.nombre if l else nombre
        cuales = ', '.join(i['nombre'] for i in items)
        txt = f'Agrego {cuales} a la lista {nombre_final}.' if l else f'Creo la lista {nombre_final} y agrego {cuales}.'
        return {'accion': 'lista', 'respuesta': txt, 'lista': {'id': l.id if l else None, 'nombre': nombre_final}, 'items': items,
                'revisar': any(i.get('separado_por_palabras') for i in items)}
    # Solo las personas, en otro dictado: "Falta mamá, falta Roxana y falta detallito" (dos o más "falta" y ningún verbo después)
    if t.startswith(('falta', 'faltan')) and len(FALTA.findall(t)) >= 2 and not INFINITIVO_DESPUES.search(t):
        resto = _quitar_falta(frase)
        items = _items(resto, normalizar(resto)[0]) if resto else []
        listas = list(usuario.listas.all())
        if len(items) < 2 or not listas:
            return None
        ultima = max(listas, key=lambda x: x.creada)
        return {'accion': 'lista', 'respuesta': f'Agrego {", ".join(i["nombre"] for i in items)} a la lista {ultima.nombre}.', 'lista': {'id': ultima.id, 'nombre': ultima.nombre},
                'items': items, 'opciones': [{'id': x.id, 'nombre': x.nombre} for x in listas], 'revisar': False}
    return None


def _agregar_adelante(usuario, frase, t, m):
    """"Agrega a la lista de mercado leche, comida de gato y queso": el nombre de la lista va primero y los productos después.
    El nombre es una lista que ya existe; si no existe, la primera palabra ("mercado") o lo que va antes de los dos puntos."""
    i = m.start('resto')
    pre = re.match(r'\s*:?\s*(?:(?:de\s+(?:la\s+|las\s+|los\s+|el\s+)?|del\s+)(?:compras?\s+(?:de\s+(?:la\s+|el\s+)?|del\s+)?)?)?', t[i:])
    j = i + pre.end()
    tiene_de = bool(re.search(r'\b(?:de|del)\b', t[i:j]))
    nombre_ini = nombre_fin = None
    lista = None
    for l in sorted(usuario.listas.all(), key=lambda x: -len(x.nombre)):
        pals = re.sub(r'[^a-z0-9ñ ]+', ' ', sin_tildes(l.nombre.lower())).split()
        cand = re.match(r'\s*' + r'\s+(?:de\s+|del\s+|la\s+|el\s+)?'.join(re.escape(w) for w in pals) + r'\b', t[j:])
        if pals and cand:
            lista, nombre_ini, nombre_fin = l, j + cand.start(), j + cand.end()
            break
    if not lista and tiene_de:
        c = re.match(r'\s*([^\s,;:.]+)', t[j:])
        dos = re.match(r'\s*([^:]{2,40}):', frase[j:])
        if dos:
            nombre_ini, nombre_fin = j + dos.start(1), j + dos.end(1)
        elif c:
            nombre_ini, nombre_fin = j + c.start(1), j + c.end(1)
    if nombre_fin is None:
        nombre_ini = nombre_fin = j
    items_ini = nombre_fin
    while items_ini < len(frase) and frase[items_ini] in ' ,.;:':
        items_ini += 1
    items = _items(frase[items_ini:], t[items_ini:]) if t[items_ini:].strip(' ,.;:') else []
    if not items:
        return None
    nombre = frase[nombre_ini:nombre_fin].strip(' ,.;:')
    if SIN_LISTA.match(sin_tildes(nombre.lower()) or 'x') and nombre:
        return None
    if not lista and nombre:
        lista = _buscar_lista(usuario, nombre)
    if not nombre and not lista:
        unica = list(usuario.listas.all()[:2])
        lista = unica[0] if len(unica) == 1 else None
        nombre = '' if lista else 'Compras'
    nombre_final = lista.nombre if lista else _titulo(nombre)
    cuales = ', '.join(i['nombre'].lower() for i in items)
    txt = (f'Agrego {cuales} a la lista {nombre_final}.' if lista else f'Creo la lista {nombre_final} y agrego {cuales}.')
    return {'accion': 'lista', 'respuesta': txt, 'lista': {'id': lista.id if lista else None, 'nombre': nombre_final}, 'items': items,
            'revisar': any(i.get('separado_por_palabras') for i in items)}


def detectar(usuario, frase):
    """Devuelve la respuesta de 'lista' (para confirmar), de consulta, o None si la frase no trata de listas ni fondos."""
    t = normalizar(frase)[0]
    off = len(t) - len(t.lstrip())  # un "¿" del inicio queda como espacio: se corta de las dos (mismo largo)
    t, frase = t[off:].rstrip(), frase[off:]
    dictado = dictado_de_lista(usuario, frase, t)
    if dictado:
        return dictado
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
    m = AGREGAR_ADELANTE.match(t)
    if m:
        r = _agregar_adelante(usuario, frase, t, m)
        if r:
            return r
    m = CREAR.match(t)
    if m:
        nombre = _nombre_lista(m.group('resto'))
        if SIN_LISTA.match(nombre or 'x') and nombre:
            return None
        if not nombre:
            if re.match(r'^de\s+compras?\b', m.group('resto').strip()):
                nombre, nombre_final = 'compras', 'Compras'
            else:
                return {'accion': 'consultar', 'items': [], 'sin_datos': True, 'respuesta': '¿Cómo se llama la lista? Dime por ejemplo «crea una lista de regalos de Navidad».'}
        else:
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
    # Estado de un fondo: "¿cuánto llevo gastado en regalos?", "¿cómo voy en el fondo de cenas?"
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
