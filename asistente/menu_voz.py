"""Menú semanal por voz, sin IA: "el lunes pollo con arroz", "el martes de desayuno arepa con huevo", "el almuerzo del jueves es pescado".
Siempre se confirma antes de llenar la casilla. Solo se reconoce cuando la frase habla de un día de lunes a domingo Y de comida
(una comida dicha, el verbo de comer, un plato conocido); "el lunes pago el recibo" o "el martes tengo cita" no son menú."""
import re
from datetime import timedelta

from .normalizar import normalizar

DIAS = {'lunes': 0, 'martes': 1, 'miercoles': 2, 'jueves': 3, 'viernes': 4, 'sabado': 5, 'domingo': 6}
NOMBRE_DIA = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
COMIDAS = [('desayuno', 'Desayuno'), ('almuerzo', 'Almuerzo'), ('comida', 'Comida')]
NOMBRE_COMIDA = dict(COMIDAS)
DIA = r'(?P<dia>lunes|martes|miercoles|jueves|viernes|sabado|domingo|fin de semana|finde)'
MEAL_RE = r'(?P<meal>desayunos?|almuerzos?|comidas?|cenas?|onces?)'
MEAL_DE = {'desayuno': 'desayuno', 'almuerzo': 'almuerzo', 'comida': 'comida', 'cena': 'comida', 'once': 'comida'}
VERBO_MEAL = {'desayunamos': 'desayuno', 'desayunar': 'desayuno', 'almorzamos': 'almuerzo', 'almorzar': 'almuerzo', 'cenamos': 'comida',
              'cenar': 'comida', 'comemos': 'comida'}
ALIMENTOS = set('''pollo carne res cerdo pescado arroz lentejas frijoles fríjoles garbanzos papa papas yuca platano plátano patacon patacón arepa arepas huevo huevos huevos
sopa sancocho ajiaco ensalada pasta espaguetis spaghetti macarrones pizza hamburguesa tacos sandwich sánduche pan tostadas calentado
changua chocolate cafe café avena fruta frutas jugo mazamorra tamal tamales empanadas empanada chuleta chicharron chicharrón pechuga
atun atún salmon salmón mojarra sudado lasagna lasaña crema bandeja paisa hígado higado bistec milanesa albondigas albóndigas
sobrebarriga cazuela mondongo fritanga cuchuco menestra legumbres verduras vegetales queso jamon jamón salchicha perro tostada'''.split())
ALIMENTOS |= {a.replace('é', 'e').replace('á', 'a').replace('í', 'i').replace('ó', 'o').replace('ú', 'u') for a in list(ALIMENTOS)}
BLOQUEO = re.compile(r'\b(cita|reunion|llamar|llamo|llama|pagar|pago|paga|recordar|recuerd\w*|recuerdame|cumple\w*|medic\w*|pastilla\w*|tengo|tenemos|voy|vamos|vence|clase|doctor|doctora|'
                     r'turno|entrega|entregar|viaje|viajar|vuelo|cobrar|comprar|compra|mercado|lista|cancela\w*|borra\w*|elimina\w*|quita\w*|pasa|mueve|agenda\w*|'
                     r'invit\w*|visita|visitas|examen|cuando|que|cual|cuanto)\b|\d{1,2}\s*(:|am|pm|a\.? ?m|p\.? ?m|h\b)|\ba las? \d|\ba la una\b|\bmediodia\b|\b(?:desayuno|almuerzo|comida|cena|once)s? (?:con|donde|en casa de)\b|[?¿]')
_UNUSED = re.compile(r'^(?:(?:de|para|es|sera|seria|va a ser|vamos a comer|vamos a almorzar|vamos a desayunar|comemos|almorzamos|desayunamos|cenamos|toca|hay|hacemos|preparamos|'
                    r'cocinamos|queda|ponle|ponemos|pon|pone|el|la|los|las|un|una|unos|unas|sera de|es de|con|:|,|-)\s+)+')


def _dia(nombre):
    """Número del día (0 = lunes … 6 = domingo); «el fin de semana» son el sábado y el domingo (5, 6)."""
    return (5, 6) if nombre in ('fin de semana', 'finde') else DIAS[nombre]


def _limpiar(s):
    s = re.sub(r'\s+', ' ', s).strip(' ,.;:-')
    s = re.sub(r'\s+(?:y|e|el|la|para|de)$', '', s)
    return s.strip(' ,.;:-')


def _es_comida(plato, meal_dicha, verbo, menu_dicho):
    if meal_dicha or verbo or menu_dicho:
        return True
    return any(w in ALIMENTOS for w in re.findall(r'[a-zñ]+', plato))


def semana_de(ahora):
    """El lunes de la semana que se planea: la semana en curso (de lunes a domingo)."""
    d = ahora.date() if hasattr(ahora, 'date') else ahora
    lunes = d - timedelta(days=d.weekday())
    return lunes


def _borrar(t, regex):
    """Cambia por espacios lo que encuentre la expresión: el texto sigue teniendo el mismo largo que la frase original."""
    return re.sub(regex, lambda m: ' ' * len(m.group(0)), t)


def _celdas(t):
    """Trozos (dia, comida o None, inicio, fin) del texto donde está el plato de cada día."""
    # "el desayuno del lunes es arepa" / "almuerzo del martes: lentejas"
    m = re.match(r'^\s*(?:el |la |para el |para la )?' + MEAL_RE + r'\s+(?:del|de|para el|para)\s+' + DIA + r'\b[\s,:]*(?:(?:es|sera|va a ser|seria|sera de)\s+)?(?P<p>.+)$', t)
    if m:
        return [(_dia(m.group('dia')), MEAL_DE[m.group('meal').rstrip('s')], m.start('p'), m.end('p'))]
    marcas = list(re.finditer(r'(?:\b(?:el|para el|este|los)\s+)?\b' + DIA + r'\b', t))
    if not marcas:
        return []
    # "pollo con arroz el lunes": el día va al final y el plato antes
    if len(marcas) == 1 and marcas[0].start() > 0 and not t[marcas[0].end():].strip(' .'):
        return [(_dia(marcas[0].group('dia')), None, 0, marcas[0].start())]
    if marcas[0].start() - (len(t) - len(t.lstrip())) > 12:
        return []
    return [(_dia(m.group('dia')), None, m.end(), marcas[i + 1].start() if i + 1 < len(marcas) else len(t)) for i, m in enumerate(marcas)]


def detectar(usuario, frase, ahora, forzar=False):
    """Devuelve {'accion': 'menu', ...} para confirmar, o None si la frase no es de un menú.
    forzar=True (pantalla Menú semanal): cualquier plato con su día cuenta, aunque no sea un alimento conocido."""
    t = normalizar(frase)[0]
    if not t.strip() or BLOQUEO.search(t) or not re.search(DIA, t):
        return None
    t_menu = bool(re.search(r'\bmenu\b', t))
    t = _borrar(t, r'^\s*(?:(?:por favor|porfa|oye|hola|asistente|clara|ali|anota|anotame|pon|ponme|agrega|agregame|agregar|apunta|apuntame|en el menu|al menu|menu)\s+)+')
    proxima = bool(re.search(r'\b(?:proxima semana|semana que viene|semana siguiente)\b', t))
    t = _borrar(t, r'\b(?:(?:de|para|en) )?(?:la )?(?:proxima semana|semana que viene|semana siguiente)\b')
    hoy = ahora.date() if hasattr(ahora, 'date') else ahora
    esta = semana_de(ahora)
    casillas = []
    trozos = []
    for dia, comida, i, j in _celdas(t):
        # "desayuno arepa, almuerzo pollo y comida sopa": un trozo por comida dicha
        cortes = [m.start() for m in re.finditer(r'(?:^|[\s,])(?:de |para |en |al |a la |en el |en la |a )?' + MEAL_RE + r'\b', t[i:j])]
        if len(cortes) > 1 or (cortes and t[i:j][:cortes[0] + 1].strip(' ,')):
            pts = [i] + [i + c for c in cortes if c] + [j]
            trozos += [(dia, comida, a, b) for a, b in zip(pts, pts[1:]) if t[a:b].strip(' ,')]
        else:
            trozos.append((dia, comida, i, j))
    for dia, comida, i, j in trozos:
        pn, pf = t[i:j], frase[i:j]
        meal_dicha = verbo = False
        mm = re.match(r'^[\s,:]*(?:de |para |en |al |a la |en el |en la |a )?' + MEAL_RE + r'\b[\s,:]*', pn)
        if mm:
            comida, meal_dicha = MEAL_DE[mm.group('meal').rstrip('s')], True
        else:
            vv = re.match(r'^[\s,:]*(' + '|'.join(VERBO_MEAL) + r')\b[\s,:]*', pn)
            if vv:
                comida, verbo = VERBO_MEAL[vv.group(1)], True
                mm = vv
        if mm:
            pn, pf = pn[mm.end():], pf[mm.end():]
        meal_dicha = meal_dicha or bool(comida)
        pf = re.sub(r'\s+(?:y|e)\s*$', '', pf)
        while True:  # muletillas: "es", "de", "con"… al principio del plato
            f = re.match(r'^\s*(?:de|para|es|sera|seria|va a ser|vamos a comer|comemos|almorzamos|desayunamos|cenamos|toca|hay|hacemos|preparamos|cocinamos|queda|ponle|ponemos|pon|el|la|los|las|un|una|unos|unas)\b[\s,:-]*', pn)
            if not f or not f.end():
                break
            pn, pf = pn[f.end():], pf[f.end():]
        pf = _limpiar(pf)
        if not pf or len(pf.split()) > 8 or len(pf) > 80:
            continue
        if not _es_comida(normalizar(pf)[0], meal_dicha, verbo, t_menu or forzar):
            return None
        for d in (dia if isinstance(dia, tuple) else (dia,)):
            casillas.append({'dia': d, 'comida': comida or 'almuerzo', 'plato': pf[0].upper() + pf[1:]})
    if not casillas:
        return None
    # Sin repetir la misma casilla; si el día ya pasó esta semana, es el de la próxima
    vistos, finales = set(), []
    for c in casillas:
        lunes = esta + timedelta(days=7) if (proxima or (c['dia'] < hoy.weekday())) else esta
        c['semana'] = lunes.isoformat()
        k = (c['semana'], c['dia'], c['comida'])
        if k not in vistos:
            vistos.add(k)
            finales.append(c)
    from organizar.menu import actual
    previos = actual(usuario, finales)
    partes = []
    for c in finales:
        antes = previos.get((c['semana'], c['dia'], c['comida']))
        partes.append(f'{NOMBRE_DIA[c["dia"]]} {lunes_dia(c).day} · {NOMBRE_COMIDA[c["comida"]].lower()}: {c["plato"]}' + (f' (hoy dice «{antes}»)' if antes and antes.lower() != c['plato'].lower() else ''))
    return {'accion': 'menu', 'respuesta': 'Entendí, en tu menú: ' + '; '.join(partes) + '. ¿Lo anoto?', 'menu': {'casillas': finales}}


def lunes_dia(c):
    from datetime import date
    return date.fromisoformat(c['semana']) + timedelta(days=c['dia'])
