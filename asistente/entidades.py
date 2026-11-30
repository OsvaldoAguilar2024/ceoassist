"""Montos, personas de los contactos, números largos, correos y palabras de salud.

Se sacan ANTES de cualquier llamada a la IA: a la IA solo llega la frase con marcadores ([MONTO_1], [PERSONA_1]…),
y si la frase tiene un dato de salud no sale (especificación v2, "Privacidad y datos sensibles").
"""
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
    numeros: list = field(default_factory=list)     # [(ini, fin)]
    correos: list = field(default_factory=list)
    salud: bool = False

    @property
    def monto(self):
        return self.montos[0][2] if self.montos else None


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
            e.montos.append((m.start(), m.end(), int(_numero(m.group(1)) * mult)))
            usar(*m.span())
    for m in MONTO_MIL_SOLO.finditer(normal):
        if libre(*m.span()):
            e.montos.append((m.start(), m.end(), 1000 if m.group(1) == 'mil' else 1_000_000))
            usar(*m.span())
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
    cambios += [(a, b, f'[PERSONA_{i}]') for i, (a, b, *_ ) in enumerate(ent.personas, 1)]
    cambios += [(a, b, f'[NUMERO_{i}]') for i, (a, b) in enumerate(ent.numeros, 1)]
    cambios += [(a, b, f'[CORREO_{i}]') for i, (a, b) in enumerate(ent.correos, 1)]
    t = original
    for a, b, marca in sorted(cambios, reverse=True):
        t = t[:a] + marca + t[b:]
    return ' '.join(t.split())
