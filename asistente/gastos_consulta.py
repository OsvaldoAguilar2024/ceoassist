"""«¿Cuánto gasté ayer en restaurantes?»: se miran los pagos que ya se hicieron (por concepto y fecha), se suman en código
y se devuelve una lista clara con el total al final. La IA no interviene: ni las fechas ni la suma.
Las fechas relativas ("ayer", "el domingo", "el mes pasado") se calculan con la fecha de hoy de la persona."""
import re
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from . import conceptos as cpt
from . import fechas as fechas_mod
from .normalizar import sin_tildes
from .textos import DIAS, MESES, fecha_texto, pesos

# Una pregunta sobre lo gastado (la frase ya viene normalizada: sin tildes ni mayúsculas)
PIDE_GASTOS = re.compile(r'\b(gaste|gastado|gastamos|gastos?|pague|pagamos|pagado)\b')
NO_ES_GASTO = re.compile(r'\b(debo|deber|por pagar|pendientes?|vencid\w+|vence\w*|proxim\w+|tengo que pagar|tengo pagos|que pagos)\b')

# Lo que dijo la persona y se parece: "restaurantes" incluye el almuerzo, la cena, el sushi…
FAMILIAS = (
    (r'restaur|comid|almuerz|cena|desayun|onces|corrientazo|domicili', r'restaur|comid|almuerz|\bcena\b|desayun|onces|corrientazo|domicili|sushi|pizza|hamburgues|cafe\b|menu|asadero|parrilla|panader'),
    (r'cafe|cafeter', r'cafe|cafeter|tinto'),
)
RELLENO = set(('dime cuanto cuanta cuantos gaste gastado gastamos gasto gastos pague pagamos pagado he llevo total suma sumame sumar muestrame ver mis los las del dia dias '
               'ayer anteayer antier hoy semana mes ano anos pasado pasada ultimo ultimos ultima este esta estos anoche lunes martes miercoles jueves viernes sabado '
               'domingo enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre todo todos todas lo que como en de la el por con '
               'para una uno unos unas favor porfa dame listame lista cual cuales gastos hice hicimos mas menos tanto vez veces').split())


def es_consulta_de_gastos(t):
    return bool(PIDE_GASTOS.search(t)) and not NO_ES_GASTO.search(t)


def _terminos(t):
    out = []
    for w in t.split():
        w = re.sub(r'[^a-zñ]', '', w)
        if len(w) > 3 and w not in RELLENO and not w.startswith('gast'):
            out.append(w)
    return out


def periodo(t, normal, ahora):
    """(desde, hasta, texto) con las dos fechas incluidas. Todo lo relativo se mide desde hoy; nunca hacia el futuro."""
    hoy = ahora.date()
    f = fechas_mod.extraer(normal, ahora, pasado=True)
    lunes = hoy - timedelta(days=hoy.weekday())
    if re.search(r'\bsemana pasada\b|\bultima semana\b', t):
        return lunes - timedelta(days=7), lunes - timedelta(days=1), 'la semana pasada', f.dudas
    if re.search(r'\bmes pasado\b|\bultimo mes\b', t):
        fin = hoy.replace(day=1) - timedelta(days=1)
        return fin.replace(day=1), fin, 'el mes pasado', f.dudas
    m = re.search(r'\bultimos (\d{1,3}) dias\b', t)
    if m:
        n = max(1, int(m.group(1)))
        return hoy - timedelta(days=n - 1), hoy, f'los últimos {n} días', f.dudas
    if re.search(r'\bsemana\b', t) and not f.fecha:
        return lunes, hoy, 'esta semana', f.dudas
    if re.search(r'\b(este|el) ano\b', t) and not f.fecha:
        return hoy.replace(month=1, day=1), hoy, 'este año', f.dudas
    if f.fecha:
        txt = {-1: 'ayer', -2: 'anteayer'}.get((f.fecha - hoy).days) or fecha_texto(f.fecha, hoy)
        return f.fecha, f.fecha, txt, f.dudas
    mm = re.search(r'\b' + fechas_mod.MES_RE + r'\b', t)
    if mm:
        n = fechas_mod.MESES[mm.group(1)]
        anio = hoy.year if n <= hoy.month else hoy.year - 1  # el mes más reciente que ya empezó, nunca uno futuro
        ini = date(anio, n, 1)
        fin = min(date(anio, n, monthrange(anio, n)[1]), hoy)
        return ini, fin, 'en ' + fechas_mod.MESES_NOMBRE[n - 1] + (f' de {anio}' if anio != hoy.year else ''), f.dudas
    return hoy.replace(day=1), hoy, 'este mes', f.dudas


def _coincide(x, termino, regla):
    """¿Este gasto es de lo que se pidió? Por familia de palabras, por concepto ("salud") o por el texto del gasto."""
    from organizar import finanzas
    texto = sin_tildes((x['titulo'] + ' ' + (x['nota'] or '')).lower())
    for clave, patron in FAMILIAS:
        if re.match(clave, termino):
            return bool(re.search(patron, texto))
    sing = re.sub(r'(es|s)$', '', termino) if len(termino) > 5 else termino
    c = cpt.por_palabras_clave(sing)
    nombre_concepto = any(termino.startswith(sin_tildes(n.lower())[:6]) for n in (v[0] for v in cpt.CONCEPTOS.values()) if len(n) > 4)
    if c and nombre_concepto:
        return finanzas.concepto_de(x['registro'], regla) == c
    return termino[:5] in texto


def responder(usuario, t, normal, ahora):
    from organizar import finanzas
    from organizar.agenda import como_json, ocurrencias, rango_dias
    desde, hasta, cuando, dudas = periodo(t, normal, ahora)
    ini, fin = rango_dias(usuario, desde, (hasta - desde).days + 1)
    regla = finanzas.reglas(usuario)
    hechos = [x for x in ocurrencias(usuario, ini, fin, tipos=['pago']) if x['hecho']]
    terminos = _terminos(t)
    xs = [x for x in hechos if not terminos or any(_coincide(x, w, regla) for w in terminos)]
    de_que = ' en ' + ' y '.join(terminos) if terminos else ''
    cap = cuando[:1].upper() + cuando[1:]
    if cuando.startswith(('ayer', 'hoy', 'anteayer')) or cuando in ('mañana',):
        pass
    elif re.match(r'^(lunes|martes|miércoles|jueves|viernes|sábado|domingo)', cuando):
        cap = 'El ' + cuando
    nota = (' ' + dudas[0]) if dudas else ''
    if not xs:
        otros = f' Ese período sí tienes {len(hechos)} gasto{"s" if len(hechos) != 1 else ""} registrado{"s" if len(hechos) != 1 else ""} de otros temas.' if hechos and terminos else ''
        return {'accion': 'consultar', 'sello': 'gastos', 'items': [],
                'respuesta': f'No encuentro gastos{de_que} registrados para {cuando}.{otros}{nota}'}
    con_monto = [x for x in xs if x['monto']]
    total = sum((x['monto'] for x in con_monto), Decimal(0))
    sin_monto = len(xs) - len(con_monto)
    por = {}
    for x in con_monto:
        c = finanzas.concepto_de(x['registro'], regla)
        por[c] = por.get(c, Decimal(0)) + x['monto']
    desglose = []
    if not terminos and len(por) > 1:
        desglose = [{'nombre': cpt.nombre(c), 'emoji': cpt.emoji(c), 'texto': pesos(v, usuario.moneda)} for c, v in sorted(por.items(), key=lambda kv: -kv[1])]
    xs.sort(key=lambda x: (x['fecha'] or date.min, x['id']))
    n = len(xs)
    texto = (f'{cap} gastaste {pesos(total, usuario.moneda)}{de_que}: {n} gasto{"s" if n != 1 else ""}.'
             if con_monto else f'{cap} registraste {n} gasto{"s" if n != 1 else ""}{de_que}, pero sin monto.')
    if sin_monto and con_monto:
        texto += f' {sin_monto} no tiene monto y no se suma.'
    return {'accion': 'consultar', 'sello': 'gastos', 'respuesta': texto + nota, 'items': [como_json(x) for x in xs[:40]],
            'total': {'texto': pesos(total, usuario.moneda), 'valor': str(total), 'n': n, 'etiqueta': f'Total · {cuando}'}, 'desglose': desglose}
