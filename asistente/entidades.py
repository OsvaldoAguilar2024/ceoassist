"""Montos, personas de los contactos, números largos, correos y palabras de salud.

Se sacan ANTES de cualquier llamada a la IA: a la IA solo llega la frase con marcadores ([MONTO_1], [PERSONA_1]…),
y si la frase tiene un dato de salud no sale (especificación v2, "Privacidad y datos sensibles").
"""
import difflib
import re
from dataclasses import dataclass, field

from .normalizar import sin_tildes

# Base: EMERGENCIA y PALABRAS_CITA de AcompañApp, más especialidades, exámenes y diagnósticos comunes
SALUD = re.compile(r'\b(medic[oa]s?|doctor[a]?|odontolog\w*|dentista|psiquiatr\w*|psicolog\w*|cardiolog\w*|dermatolog\w*|ginecolog\w*|pediatr\w*|'
                   r'oftalmolog\w*|optometr\w*|neurolog\w*|ortoped\w*|urolog\w*|endocrin\w*|oncolog\w*|nutricion\w*|fisioterap\w*|terapia|'
                   r'examen(es)?|laboratorio|ecografia|radiografia|resonancia|tac|mamografia|citologia|biopsia|vacuna\w*|'
                   r'eps|urgencias|hospital|clinica|cirugia|operacion|'
                   r'pastilla\w*|capsula\w*|jarabe|gotas|inyeccion\w*|dosis|medicamento\w*|tratamiento|formula medica|'
                   r'diabetes|hipertension|presion alta|depresion|ansiedad|cancer|tiroides|colesterol|asma|migrana|embarazo|vih|'
                   r'losartan|metformina|insulina|omeprazol|acetaminofen|ibuprofeno|levotiroxina|atorvastatina|sertralina|fluoxetina)\b')

DIGITOS = re.compile(r'(?<![\d$])(\d[\d .\-]{2,}\d)(?![\d])')
CORREO = re.compile(r'\b[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}\b')
MONTO_SIGNO = re.compile(r'\$\s?(\d{1,3}(?:[.,]\d{3})+|\d+)(?:\s?(mil|millones|millon))?')
MONTO_PALABRA = re.compile(r'\b(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s?(mil|millones|millon|pesos|cop|lucas|barras)\b')
MONTO_PUNTOS = re.compile(r'\b(?:por|de|son|valor|total|cuesta|costo)\s+(\d{1,3}(?:\.\d{3})+)\b(?!\s*(?:de |/|:))')
MONTO_SUELTO = re.compile(r'(?<![\d.,/:$-])(?<!\d )\b(\d{4,9})\b(?![\d.,/:-])(?! \d)')
GASTO_CORTO = re.compile(r'\b(?:gaste|gastamos|pague|page|pagamos|compre|compramos|me costo|nos costo|me cobraron|nos cobraron)\s+(?:como |unos |unas |casi |mas o menos )?(\d{2,3})\b(?!\s*(?:[.,:/\d]|mil|millon|millones|pesos|cop|lucas|barras|dolar|dolares|usd|euro|euros|de la|de mayo|am|pm|a m|p m|horas|minutos|dias|semanas|meses|anos|%|por ciento|veces|personas|cosas))')
MONTO_MIL_SOLO = re.compile(r'(?<![\d ])\b(mil|un millon) pesos\b')


def _numero(txt):
    txt = txt.strip()
    if re.fullmatch(r'\d{1,3}(?:[.,]\d{3})+', txt):
        return int(re.sub(r'[.,]', '', txt))
    return float(txt.replace(',', '.'))


@dataclass
class Entidades:
    montos: list = field(default_factory=list)      # [(ini, fin, valor)]
    personas: list = field(default_factory=list)    # [(ini, fin, contacto_id, nombre)]
    nuevas: list = field(default_factory=list)      # [(ini, fin, nombre, relacion)] personas que aún no están en Mi memoria
    numeros: list = field(default_factory=list)     # [(ini, fin)]
    correos: list = field(default_factory=list)
    salud: bool = False
    monto_supuesto: bool = False                     # "gasté 120" se entendió como 120 mil
    aproximadas: list = field(default_factory=list)  # [(contacto_id, lo_que_dijo)]: nombre parecido, no igual (dictado: Amparo ~ Amparito)

    @property
    def monto(self):
        return self.montos[0][2] if self.montos else None


# Personas nuevas: "mi hermano", "mi socia Camila", "con Camila", "cumpleaños de María" (la persona se crea sola al guardar)
RELACIONES = (r'mama|papa|madre|padre|hermano|hermana|esposo|esposa|marido|mujer|novio|novia|pareja|hijo|hija|abuelo|abuela|nieto|nieta|'
              r'tio|tia|primo|prima|sobrino|sobrina|suegro|suegra|cunado|cunada|yerno|nuera|padrino|madrina|ahijado|ahijada|'
              r'amigo|amiga|socio|socia|jefe|jefa|asistente|secretaria|contador|contadora|abogado|abogada|conductor|chofer|'
              r'empleada|profesor|profesora|vecino|vecina|compadre|comadre')
RELACION = re.compile(r'\b(mi|mis|a mi|de mi|con mi|para mi)\s+(' + RELACIONES + r')\b')
CON_NOMBRE = re.compile(r'\b(?:con|a|de|para|llamar(?:le)? a|escribir(?:le)? a|cumpleanos de|cumple de)\s+(?:(?:el|la|los|las)\s+)?(?:(?:doctor|doctora|dr|dra|senor|senora|sr|sra|don|dona|profe|profesor|profesora|ingeniero|ingeniera|ing|licenciado|licenciada|lic|abogado|abogada|arquitecto|arquitecta|pastor|padre|madre|tio|tia)\s+)?$')
NO_NOMBRES = {'el', 'la', 'los', 'las', 'mi', 'mis', 'un', 'una', 'hoy', 'manana', 'lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado',
              'domingo', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre',
              'diciembre', 'navidad', 'bogota', 'medellin', 'cali', 'cartagena', 'barranquilla', 'colombia', 'enel', 'claro', 'movistar',
              'tigo', 'netflix', 'spotify', 'bancolombia', 'davivienda', 'nequi', 'daviplata', 'eps', 'dian', 'zoom', 'teams', 'google',
              'whatsapp', 'instagram', 'uber', 'rappi', 'epm', 'codensa', 'vanti'}


def extraer(original, normal, montos_palabras, contactos=(), tramos_fecha=(), medicamentos=()):
    """original y normal tienen el mismo largo. contactos: [(id, [nombres y apodos])]."""
    e = Entidades()
    ocupado = [False] * len(normal)
    for a, b in tramos_fecha:
        for i in range(a, min(b, len(ocupado))):
            ocupado[i] = True

    def libre(a, b):
        return not any(ocupado[a:b])

    def usar(a, b):
        for i in range(a, b):
            ocupado[i] = True

    # Montos
    for a, b, v in montos_palabras:
        if libre(a, b):
            e.montos.append((a, b, v))
            usar(a, b)
    for m in MONTO_SIGNO.finditer(normal):
        if libre(*m.span()):
            v = _numero(m.group(1)) * {None: 1, 'mil': 1000, 'millon': 1_000_000, 'millones': 1_000_000}[m.group(2)]
            e.montos.append((m.start(), m.end(), int(v)))
            usar(*m.span())
    for m in MONTO_PALABRA.finditer(normal):
        if libre(*m.span()):
            mult = {'mil': 1000, 'lucas': 1000, 'millon': 1_000_000, 'millones': 1_000_000, 'barras': 1_000_000}.get(m.group(2), 1)
            v, fin = _numero(m.group(1)) * mult, m.end()
            if mult >= 1000 and normal[fin:fin + 8] == ' y medio':
                v, fin = v + mult // 2, fin + 8
            e.montos.append((m.start(), fin, int(v)))
            usar(m.start(), fin)
    for m in MONTO_PUNTOS.finditer(normal):
        if libre(m.start(1), m.end(1)):
            e.montos.append((m.start(1), m.end(1), _numero(m.group(1))))
            usar(m.start(1), m.end(1))
    es_dato = re.search(r'\b(numero|poliza|cuenta|cedula|nit|placa|codigo|clave|pin|telefono|celular|serie|radicado|guia|pedido|ticket|nro)\b', normal)
    for m in ([] if es_dato else MONTO_SUELTO.finditer(normal)):  # "restaurante 120000": un número solo de 4 a 9 cifras (no años ni teléfonos)
        v = int(m.group(1))
        if libre(*m.span()) and not (len(m.group(1)) == 4 and 1900 <= v <= 2100) and not m.group(1).startswith('0'):
            e.montos.append((m.start(), m.end(), v))
            usar(*m.span())
    for m in MONTO_MIL_SOLO.finditer(normal):
        if libre(*m.span()):
            e.montos.append((m.start(), m.end(), 1000 if m.group(1) == 'mil' else 1_000_000))
            usar(*m.span())
    # "gasté 120 en el restaurante": después de un verbo de gasto, un número de 2 o 3 cifras sin unidad son miles
    if not e.montos and not es_dato:
        m = GASTO_CORTO.search(normal)
        if m and libre(m.start(1), m.end(1)):
            e.montos.append((m.start(1), m.end(1), int(m.group(1)) * 1000))
            e.monto_supuesto = True
            usar(m.start(1), m.end(1))
    e.montos.sort()

    # Personas de sus contactos (nombre completo, primer nombre y apodos, sin tildes ni mayúsculas)
    candidatos = []
    for cid, nombres in contactos:
        for n in nombres:
            n = ' '.join(sin_tildes(n).split())
            if len(n) > 2:
                candidatos.append((len(n), n, cid, ))
    for _, n, cid in sorted(candidatos, reverse=True):
        for m in re.finditer(r'\b' + re.escape(n).replace(r'\ ', r'\s+') + r'\b', normal):
            if libre(*m.span()):
                e.personas.append((m.start(), m.end(), cid, original[m.start():m.end()]))
                usar(*m.span())

    # Nombres parecidos a uno guardado (dictado y apodos: "Amparo" ~ "Amparito", "Sosmen" ~ "Sesmen"): se toman, pero se avisa para confirmar
    simples = [(cid, sin_tildes(x), x) for cid, nombres in contactos for x in nombres if ' ' not in x.strip() and len(x.strip()) >= 4 and not x.lower().startswith('mi ')]
    for m in re.finditer(r'[a-zñ]{5,}', normal):
        a, b = m.span()
        w = m.group(0)
        if w in NO_NOMBRES or not libre(a, b) or not (original[a].isupper() or CON_NOMBRE.search(normal[:a])):
            continue
        mejor = max(((difflib.SequenceMatcher(None, w, n).ratio(), cid) for cid, n, _ in simples if n != w), default=(0, None))
        if mejor[0] >= 0.8 and not any(c == mejor[1] for _, _, c, _ in e.personas):
            e.personas.append((a, b, mejor[1], original[a:b]))
            e.aproximadas.append((mejor[1], original[a:b]))
            usar(a, b)

    # Personas que todavía no están guardadas: "mi hermano (Juan)", o un nombre propio después de "con/a/de/para"
    for m in RELACION.finditer(normal):
        a, b = m.start(2), m.end(2)
        if not libre(a, b):
            continue
        rel = original[a:b].strip().lower()
        nombre, fin = rel.capitalize(), b
        sig = re.match(r'\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)', original[b:])
        if sig and sin_tildes(sig.group(1).split()[0].lower()) not in NO_NOMBRES:
            nombre, fin = sig.group(1), b + sig.end()
        e.nuevas.append((m.start(), fin, nombre, rel))
        usar(m.start(), fin)
    for m in re.finditer(r'(?<=\s)([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,})?)', original):
        a, b = m.span()
        palabras = [sin_tildes(x.lower()) for x in m.group(1).split()]
        if palabras[0] in NO_NOMBRES or not libre(a, b) or not CON_NOMBRE.search(normal[:a]):
            continue
        if len(palabras) == 2 and palabras[1] in NO_NOMBRES:
            b = a + len(m.group(1).split()[0])
        e.nuevas.append((a, b, original[a:b], ''))
        usar(a, b)

    # Correos y números que identifican (celulares, cédulas, cuentas, tarjetas)
    for m in CORREO.finditer(normal):
        if libre(*m.span()):
            e.correos.append(m.span())
            usar(*m.span())
    for m in DIGITOS.finditer(normal):
        if libre(*m.span()) and len(re.sub(r'\D', '', m.group(1))) >= 4:
            e.numeros.append(m.span())
            usar(*m.span())
    for m in re.finditer(r'(?<![\d$])\d{4,}(?!\d)', normal):
        if libre(*m.span()):
            e.numeros.append(m.span())
            usar(*m.span())

    meds = '|'.join(re.escape(sin_tildes(x)) for x in medicamentos if x and len(x) > 2)
    e.salud = bool(SALUD.search(normal) or (meds and re.search(r'\b(' + meds + r')\b', normal)))
    return e


def enmascarar(original, ent):
    """La frase como sale a la IA: con marcadores en lugar de montos, personas, números y correos."""
    cambios = [(a, b, f'[MONTO_{i}]') for i, (a, b, _) in enumerate(ent.montos, 1)]
    cambios += [(a, b, f'[PERSONA_{i}]') for i, (a, b, *_ ) in enumerate(ent.personas + ent.nuevas, 1)]
    cambios += [(a, b, f'[NUMERO_{i}]') for i, (a, b) in enumerate(ent.numeros, 1)]
    cambios += [(a, b, f'[CORREO_{i}]') for i, (a, b) in enumerate(ent.correos, 1)]
    t = original
    for a, b, marca in sorted(cambios, reverse=True):
        t = t[:a] + marca + t[b:]
    return ' '.join(t.split())
