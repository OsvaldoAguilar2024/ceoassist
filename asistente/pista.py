"""Pista de pantalla: la barra general del asistente le dice al intérprete en qué pantalla está la persona, y las frases ambiguas se
resuelven en esa sección sin preguntar («agrega arroz» en Mercado son productos de la lista; en Inicio no hay pista y todo sigue como antes).
Lo claramente de otro tipo (cita con hora, pago con monto, llamar a alguien) sigue su camino normal.

Formato de la pista (la pone cada plantilla en `data-pista` del body): 'mercado', 'lista:<id>', 'menu', 'medicamentos', 'fondo:<id>', 'viajes'."""
import re

from .listas_voz import _items, _titulo
from .normalizar import normalizar

VERBO_AGREGAR = (r'(?:agrega|agregar|agregame|agregale|anade|anademe|anadir|aniade|pon|ponme|ponle|anota|anotame|anotale|apunta|apuntame|incluye|incluyeme|mete|suma|sumame|'
                 r'compra|comprar|comprame|necesito|me falta|me faltan|falta|faltan)')
# Lo que delata que la frase NO es de productos: fecha, hora, monto, personas o verbos de otra sección
OTRA_COSA = re.compile(r'\b(?:hoy|manana|pasado|lunes|martes|miercoles|jueves|viernes|sabado|domingo|semana|mes|dia|dias|noche|tarde|enero|febrero|marzo|abril|mayo|junio|julio|agosto|'
                       r'septiembre|octubre|noviembre|diciembre|pagar|pago|paga|debo|cita|reunion|junta|llamar|llama|llamo|recuerd\w*|recordar|cumple\w*|medic\w*|pastilla\w*|'
                       r'viaje|viajar|vuelo|tiquete|tiquetes|cobrar|mil|millon|millones|pesos|plata)\b|\b(?:a las?|a la una|por)\s+\d|\d{1,2}\s*(?:am|pm|:)|[?¿]')
INICIO_AGREGAR = re.compile(r'^(?:(?:por favor|porfa|oye|hola|asistente|clara|ali|me|puedes|podrias)\s+)*' + VERBO_AGREGAR + r'\s+(?P<items>.+)$')
VERBO_SUELTO = re.compile(r'^\w+(?:ar|er|ir|o|e|a)\s')  # primera palabra que parece verbo: no es una lista pelada de productos


def separar(pista):
    k, _, arg = (pista or '').partition(':')
    return k.strip().lower(), arg.strip()


def lista_de_pista(usuario, pista):
    """La lista a la que apunta la pantalla: ({'id', 'nombre'}, existe) o None si la pantalla no es de una lista."""
    k, arg = separar(pista)
    if k == 'mercado':
        from organizar.views_mercado import lista_de
        l = lista_de(usuario, crear=False)
        return ({'id': l.id, 'nombre': l.nombre} if l else {'id': None, 'nombre': 'Mercado'}), bool(l)
    if k == 'lista' and arg.isdigit():
        l = usuario.listas.filter(pk=int(arg)).first()
        if l:
            return {'id': l.id, 'nombre': l.nombre}, True
    return None


def productos(usuario, frase, pista):
    """En una pantalla de lista: «agrega arroz y huevos», «comprar leche» o «arroz y huevos» → los productos en ESA lista (se confirma antes de guardar)."""
    destino = lista_de_pista(usuario, pista)
    if not destino:
        return None
    t = normalizar(frase)[0]
    off = len(t) - len(t.lstrip())
    t, frase = t[off:].rstrip(), frase[off:]
    if not t or OTRA_COSA.search(t) or len(t.split()) > 14:
        return None
    m = INICIO_AGREGAR.match(t)
    if m:
        i0 = m.start('items')
        original, normal = frase[i0:], t[i0:]
    else:
        # Productos pelados: «arroz y huevos», «2 kilos de papa, leche»; sin verbo y cortos
        if len(t.split()) > 8 or VERBO_SUELTO.match(t) and not re.match(r'^\d', t) and t.split()[0] not in PRODUCTOS_EN_O_E_A:
            return None
        original, normal = frase, t
    items = _items(original, normal)
    if not items:
        return None
    lista, existe = destino
    cuales = ', '.join(i['nombre'].lower() for i in items)
    txt = f'Agrego {cuales} a la lista {lista["nombre"]}.' if existe else f'Creo la lista {lista["nombre"]} y agrego {cuales}.'
    return {'accion': 'lista', 'respuesta': txt, 'lista': lista, 'items': items, 'revisar': any(i.get('separado_por_palabras') for i in items)}


# Productos que terminan como un verbo (-o, -e, -a) y no por eso son órdenes
PRODUCTOS_EN_O_E_A = {'arroz', 'aceite', 'azucar', 'leche', 'pan', 'huevo', 'huevos', 'queso', 'cafe', 'sal', 'harina', 'pasta', 'carne', 'pollo', 'papa', 'papas', 'platano', 'tomate',
                      'cebolla', 'ajo', 'jabon', 'atun', 'jugo', 'galletas', 'frutas', 'verduras', 'mantequilla', 'crema', 'agua', 'cerveza', 'vino', 'pescado', 'zanahoria',
                      'limon', 'limones', 'banano', 'manzana', 'manzanas', 'naranja', 'naranjas', 'yuca', 'frijoles', 'lentejas', 'chocolate', 'avena', 'cereal', 'gaseosa'}


def viaje_suelto(frase):
    """En Mis viajes: «a Cartagena el 20 de diciembre», «a Madrid del 5 al 12 de marzo» → se completa como «Quiero viajar a …»."""
    t = normalizar(frase)[0]
    off = len(t) - len(t.lstrip())
    t, frase = t[off:].rstrip(), frase[off:]
    if not t or re.search(r'[?¿]|\b(?:pagar|pago|comprar|compra|tiquete\w*|reserva\w*|hotel|llamar|recuerd\w*)\b', t):
        return None
    m = re.match(r'^(?:(?:por favor|porfa|oye|hola)\s+)*(?:(?:ir|irme|irnos|vamos|voy)\s+)?(?:a|al|para)\s+(?=\S)', t)
    return ('Quiero viajar a ' + frase[m.end():]) if m else None


def sin_verbo(texto):
    """Para el campo propio de la lista: «agrega arroz y huevos» se agrega como «arroz y huevos» (el verbo no es parte del producto)."""
    t = normalizar(texto)[0]
    off = len(t) - len(t.lstrip())
    t, texto = t[off:].rstrip(), texto[off:]
    m = INICIO_AGREGAR.match(t)
    return texto[m.start('items'):m.end('items')] if m else texto
