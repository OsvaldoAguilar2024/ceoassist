"""Menú semanal (lunes a domingo: desayuno, almuerzo y comida): casillas por semana, y la lista de mercado que sale de él.
Privado por cuenta. Dictado → casilla (ver asistente/menu_voz.py)."""
import re
from datetime import date, timedelta

from .models import ItemLista, Lista, MenuCasilla

DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
COMIDAS = [('desayuno', 'Desayuno'), ('almuerzo', 'Almuerzo'), ('comida', 'Comida')]
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']


def lunes_de(d):
    return d - timedelta(days=d.weekday())


def leer_semana(txt, hoy):
    """El lunes de la semana pedida (?semana=2026-12-21), o el de la semana actual (la semana va de lunes a domingo)."""
    try:
        return lunes_de(date.fromisoformat(txt))
    except (TypeError, ValueError):
        return lunes_de(hoy)


def titulo_semana(lunes):
    v = lunes + timedelta(days=6)
    if lunes.month == v.month:
        return f'Semana del {lunes.day} al {v.day} de {MESES[v.month - 1]}'
    return f'Semana del {lunes.day} de {MESES[lunes.month - 1]} al {v.day} de {MESES[v.month - 1]}'


def casillas(usuario, lunes):
    """{(dia, comida): plato} de esa semana."""
    return {(c.dia, c.comida): c.plato for c in MenuCasilla.objects.filter(usuario=usuario, semana=lunes)}


def actual(usuario, lista):
    """Lo que hoy dicen las casillas que se van a cambiar: {(semana_iso, dia, comida): plato}."""
    sem = {c['semana'] for c in lista}
    return {(c.semana.isoformat(), c.dia, c.comida): c.plato for c in MenuCasilla.objects.filter(usuario=usuario, semana__in=sem)}


def poner(usuario, lunes, dia, comida, plato):
    """Escribe, cambia o (si el plato queda vacío) borra una casilla. Devuelve el plato guardado o ''."""
    plato = re.sub(r'\s+', ' ', plato or '').strip()[:80]
    if dia not in range(len(DIAS)) or comida not in dict(COMIDAS):
        return ''
    lunes = lunes_de(lunes)
    if not plato:
        MenuCasilla.objects.filter(usuario=usuario, semana=lunes, dia=dia, comida=comida).delete()
        return ''
    MenuCasilla.objects.update_or_create(usuario=usuario, semana=lunes, dia=dia, comida=comida, defaults={'plato': plato})
    return plato


# ---- De platos a ingredientes (sin IA: palabras clave y unas recetas de la casa) ----
RECETAS = {
    'sancocho': ['Pollo', 'Papa', 'Yuca', 'Plátano', 'Mazorca', 'Cilantro'],
    'ajiaco': ['Pollo', 'Papa', 'Mazorca', 'Guascas', 'Crema de leche', 'Alcaparras', 'Aguacate'],
    'bandeja paisa': ['Frijoles', 'Arroz', 'Chicharrón', 'Carne molida', 'Huevos', 'Plátano maduro', 'Aguacate', 'Arepa'],
    'sopa': ['Verduras para sopa'],
    'ensalada': ['Lechuga', 'Tomate', 'Cebolla'],
    'pasta': ['Pasta', 'Salsa de tomate'],
    'espaguetis': ['Espaguetis', 'Salsa de tomate'],
    'pizza': ['Pizza'],
    'hamburguesa': ['Carne molida', 'Pan de hamburguesa', 'Queso'],
    'tacos': ['Tortillas', 'Carne', 'Cebolla'],
    'calentado': ['Arroz', 'Frijoles', 'Huevos'],
    'changua': ['Leche', 'Huevos', 'Cebolla larga', 'Pan'],
}
ARTICULO = re.compile(r'^(?:un|una|unos|unas|el|la|los|las|de|del|al|a la|al)\s+', re.I)
SEPARA = re.compile(r'\s*(?:,|;|\s+con\s+|\s+y\s+|\s+e\s+|\s+mas\s+|\s+más\s+|\s+y de\s+)\s*', re.I)
SIN_INGREDIENTE = {'nada', 'comer afuera', 'afuera', 'sobras', 'recalentado', 'restaurante', 'domicilio', 'por fuera'}


def ingredientes(plato):
    """Los productos que pide un plato: 'Pollo con arroz' → Pollo, Arroz; 'Sancocho' → los de la receta. Los platos que dicen
    comer afuera o sobras no piden nada."""
    plato = re.sub(r'\s+', ' ', (plato or '')).strip(' .')
    if not plato or plato.lower() in SIN_INGREDIENTE:
        return []
    clave = plato.lower()
    for k, v in RECETAS.items():
        if clave == k or clave.startswith(k + ' de ') and False:
            return list(v)
    out = []
    for parte in SEPARA.split(plato):
        parte = ARTICULO.sub('', parte.strip()).strip(' .')
        if not parte:
            continue
        if parte.lower() in RECETAS:
            out += RECETAS[parte.lower()]
        else:
            out.append(parte[0].upper() + parte[1:])
    return out


def _canon(nombre):
    """Clave para comparar productos: sin tildes ni mayúsculas, y singular/plural iguales (Huevo = huevos, Tomates = tomate)."""
    import unicodedata
    t = unicodedata.normalize('NFD', (nombre or '').lower())
    t = ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn')
    palabras = []
    for w in re.findall(r'[a-zñ0-9]+', t):
        if len(w) > 3 and w.endswith('s'):
            w = w[:-1]
        if len(w) > 4 and w.endswith('e'):
            w = w[:-1]
        palabras.append(w)
    return ' '.join(palabras)


NOTA_COMIDAS = re.compile(r'^\d+ comidas?$')


def _nota(n):
    return f'{n} comida' if n == 1 else f'{n} comidas'


def generar_lista(usuario, lunes):
    """Agrega a la lista «Mercado» (se crea si no existe) un solo renglón por producto del menú de esa semana, con la nota «3 comidas»
    (en cantidad). No repite lo que ya está (aunque sea a mano) y, al volver a generar, solo agrega lo nuevo y actualiza la nota.
    Devuelve (lista, agregados, ya_estaban)."""
    lunes = lunes_de(lunes)
    from .views_mercado import lista_de
    from .viajes import hoy_de
    lista = lista_de(usuario)
    # Los productos de la semana en curso van sin semana (como los dictados); los de otra semana, con su lunes
    semana = None if lunes == lunes_de(hoy_de(usuario)) else lunes
    hay = {}
    for i in lista.items.filter(comprado=False, semana=semana):
        hay.setdefault(_canon(i.nombre), i)
    conteo, nombres = {}, {}
    orden = sorted(MenuCasilla.objects.filter(usuario=usuario, semana=lunes), key=lambda c: (c.dia, [x[0] for x in COMIDAS].index(c.comida)))
    for c in orden:
        for k, ing in {_canon(x): x for x in ingredientes(c.plato)}.items():  # una comida cuenta una sola vez por producto
            conteo[k] = conteo.get(k, 0) + 1
            nombres.setdefault(k, ing)
    nuevos, ya = [], 0
    for k, n in conteo.items():
        nota = _nota(n)
        item = hay.get(k)
        if item is None:
            ItemLista.objects.create(lista=lista, nombre=nombres[k], cantidad=nota, semana=semana)
            nuevos.append(nombres[k])
            continue
        ya += 1
        if item.cantidad != nota and (not item.cantidad or NOTA_COMIDAS.match(item.cantidad)):
            item.cantidad = nota
            item.save(update_fields=['cantidad'])
    return lista, nuevos, ya
