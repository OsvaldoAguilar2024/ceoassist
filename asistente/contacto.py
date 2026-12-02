"""Contacto rápido por voz o texto: "guarda a Pedro, el pintor que conocí hoy, 300 123 4567".

Se arma un borrador de tipo 'contacto' (nombre, teléfono y nota) que la persona confirma con "Sí, guardar".
Queda marcado "por clasificar" y desde su ficha se pasa a contacto normal. Todo se resuelve con reglas, sin IA:
un teléfono y el nombre de una persona son datos personales y no salen a ningún servicio.
"""
import re

from .normalizar import sin_tildes

# Celular o fijo: 7 a 12 dígitos, con espacios, puntos o guiones, y opcionalmente +57
TELEFONO = re.compile(r'(?<![\d$.,])(\+?\s?(?:57[\s.\-]?)?\d(?:[\s.\-]{0,2}\d){6,11})(?![\d]|\s?(?:mil|millones|millon|pesos|cop)\b)', re.I)

VERBO_GUARDAR = r'(?:guarda|guardame|guardar|guardalo|anota|anotame|anotar|agrega|agregame|agregar|apunta|apuntame|apuntar|graba|grabame|grabar|registra|registrame|registrar|salva|crea|creame|incluye|incluyeme|ponme|pon)'
# "guarda a Pedro 300…", "anota el celular de Pedro…", "agrega un contacto…", "guarda este número…"
GUARDAR_CONTACTO = re.compile(r'\b' + VERBO_GUARDAR + r'\b.*\b(?:a|al|contacto|numero|celular|telefono|whatsapp)\b|\bnuevo contacto\b|\bcontacto rapido\b')
CONOCI = re.compile(r'\b(?:conoci|encontre|me encontre|me presentaron|me presento|me dio (?:el|su) (?:numero|celular|telefono|whatsapp)|me paso (?:el|su) (?:numero|celular|telefono|whatsapp))\b')
EMPIEZA_GUARDAR = re.compile(r'^\W*(?:(?:por favor|favor|porfa|oye|hola|clara|asistente|quiero|necesito|puedes|podrias|me puedes|me podrias|me ayudas a)\s+)*' + VERBO_GUARDAR + r'\b')
CELULAR_CO = re.compile(r'^3\d{9}$')
SOLO_CONTACTO = re.compile(r'\b(?:nuevo contacto|contacto rapido|(?:guarda|guardame|agrega|agregame|anota|anotame|crea|creame)\s+(?:un |el )?contacto)\b')

# Datos propios o sensibles: no son un contacto ("mi celular es…", "el número de la cédula…", "la cuenta…")
PROPIO = re.compile(r'\b(?:mi|mis)\s+(?:numero|celular|telefono|whatsapp|cuenta|cedula|clave|pin)\b|\bnumero de (?:cuenta|cedula|serie|poliza|tarjeta|radicado|guia|pedido|factura|placa)\b|\b(?:cuenta|cedula|tarjeta|clave|contrasena|pin|nit|radicado|placa|poliza|serial|guia|pedido|factura|dian)\b')
SALUD_O_FECHA = re.compile(r'\b(?:cita|medic\w+|doctor\w*|pastilla\w*|recuerdame|recuerdeme|avisame|acuerdame|manana|hoy a las|pasado manana)\b')

PARA_NOMBRE = re.compile(
    r'(?:\b(?:contacto|numero|celular|telefono|whatsapp)\s+(?:de|del)\s+|\b(?:conoci|encontre|presentaron|presento)\s+a\s+|'
    r'\b' + VERBO_GUARDAR + r'\s+(?:este\s+|un\s+|el\s+)?(?:(?:contacto|numero|celular|telefono|whatsapp)\s+(?:de(?:l)?\s+)?)?(?:nuevo\s+|rapido\s+)?(?:a\s+(?:el\s+|la\s+)?)?|\bse llama\s+|\bllamad[oa]\s+|\bcontacto\s*[:\-]\s*)'
    r'(?:(?:el\s+|la\s+)?(?:don|dona|senor|senora|doctor|doctora|ingeniero|ingeniera|profe|profesor|profesora)\s+)?', re.I)
PALABRA_NOMBRE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ'’]+")
# Palabras que terminan el nombre
CORTE = {'el', 'la', 'los', 'las', 'un', 'una', 'que', 'es', 'de', 'del', 'para', 'por', 'con', 'en', 'su', 'mi', 'y', 'o', 'se', 'ese', 'esa', 'este',
         'esta', 'quien', 'hoy', 'ayer', 'esta', 'numero', 'celular', 'telefono', 'whatsapp', 'contacto', 'trabaja', 'hace', 'vende', 'es', 'era',
         'a', 'al', 'lo', 'le', 'me', 'nos', 'ya', 'como', 'donde', 'cuando', 'pintor', 'plomero', 'electricista', 'mecanico', 'maestro', 'albanil',
         'conductor', 'carpintero', 'tecnico', 'abogado', 'contador', 'senor', 'senora'} | {
    'pintora', 'plomera', 'fontanero', 'cerrajero', 'soldador', 'jardinero', 'vidriero', 'herrero', 'enchapador', 'tapicero', 'modista', 'costurera',
    'peluquera', 'peluquero', 'taxista', 'mensajero', 'domiciliario', 'vendedor', 'vendedora', 'proveedor', 'proveedora', 'cliente', 'vecino', 'vecina',
    'amigo', 'amiga', 'socio', 'socia', 'jefe', 'jefa', 'arquitecto', 'arquitecta', 'ingeniero', 'ingeniera', 'contadora', 'abogada', 'obrero', 'ayudante',
    'trabajador', 'trabajadora', 'tecnica', 'electrico', 'mecanica', 'chofer', 'celador', 'portero', 'veterinario', 'veterinaria', 'fotografo', 'fotografa'}
# Oficios que a veces se dicen antes del nombre ("guarda plomero Gonzalo 314…"): se saltan y quedan en la nota
OFICIOS = CORTE - {'el', 'la', 'los', 'las', 'un', 'una', 'que', 'es', 'de', 'del', 'para', 'por', 'con', 'en', 'su', 'mi', 'y', 'o', 'se', 'ese', 'esa',
                   'este', 'esta', 'quien', 'hoy', 'ayer', 'numero', 'celular', 'telefono', 'whatsapp', 'contacto', 'trabaja', 'hace', 'vende', 'era', 'a',
                   'al', 'lo', 'le', 'me', 'nos', 'ya', 'como', 'donde', 'cuando', 'senor', 'senora'}
NO_ES_NOMBRE = {'contacto', 'numero', 'celular', 'telefono', 'whatsapp', 'nuevo', 'rapido', 'este', 'ese', 'un', 'una', 'el', 'la', 'dato', 'nota'}


def telefonos(frase):
    """Teléfonos que aparecen en la frase: (inicio, fin, número_legible)."""
    salida = []
    for m in TELEFONO.finditer(frase.replace('(', ' ').replace(')', ' ')):
        digitos = re.sub(r'\D', '', m.group(1))
        if digitos.startswith('57') and len(digitos) in (11, 12):
            digitos = digitos[2:]
        if not 7 <= len(digitos) <= 10:
            continue
        salida.append((m.start(1), m.end(1), formato(digitos)))
    return salida


def formato(d):
    """3001234567 → 300 123 4567; fijo de 7 → 123 4567; fijo de 10 con indicativo (601…) → 601 123 4567."""
    if len(d) == 10:
        return f'{d[:3]} {d[3:6]} {d[6:]}'
    if len(d) == 7:
        return f'{d[:3]} {d[3:]}'
    return d


def solo_digitos(t):
    return re.sub(r'\D', '', t or '')


def _palabras_nombre(resto):
    palabras, saltadas = [], 0
    for w in re.finditer(r'\S+', resto):
        limpio = w.group(0).strip(',.;:!?¿¡"()')
        if not limpio or not PALABRA_NOMBRE.fullmatch(limpio):
            break
        if not palabras and saltadas < 2 and sin_tildes(limpio.lower()) in OFICIOS:
            saltadas += 1  # "plomero Gonzalo": primero el oficio, después el nombre
            continue
        if sin_tildes(limpio.lower()) in CORTE or sin_tildes(limpio.lower()) in NO_ES_NOMBRE:
            break
        palabras.append(limpio)
        if len(palabras) == 3 or w.group(0)[-1:] in ',.;:':
            break
    return ' '.join(p[:1].upper() + p[1:] if p.islower() else p for p in palabras)


def _nombre(frase, normal, desde_inicio=False):
    """El nombre: las palabras con que se nombra a la persona justo después de "guarda / a / contacto de / conocí a…" (hasta 3), con mayúscula."""
    for m in PARA_NOMBRE.finditer(sin_tildes(frase)):
        n = _palabras_nombre(frase[m.end():])
        if n:
            return n
    return _palabras_nombre(frase) if desde_inicio else ''


def _nota(frase, nombre, tels):
    """Lo que sobra de la frase (sin la orden, el nombre ni el número) queda como nota: "el pintor que conocí hoy"."""
    t = frase
    for a, b, _ in sorted(tels, reverse=True):
        t = t[:a] + ' ' + t[b:]
    if nombre:
        t = re.sub(re.escape(nombre), ' ', t, count=1, flags=re.I)
    t = re.sub(r'\b(?:conoc[ií]|encontr[eé]|me encontr[eé]|me presentaron|me present[oó])\s+a\b\s*', 'Conocido ', t, flags=re.I)
    t = re.sub(r'^\W*(?:por favor\s+|oye\s+|hola\s+)?' + VERBO_GUARDAR + r'\b', ' ', t, flags=re.I)
    t = re.sub(r'\b(?:un |el |este )?(?:nuevo )?contacto(?: rapido| r[aá]pido)?(?: de| a)?\b|\b(?:el |su |este )?(?:numero|n[uú]mero|celular|tel[eé]fono|whatsapp)(?: de| del)?\b|\b(?:su|el) n[uú]mero es\b|\bes el\b|\bes\b(?=\s*[,.]|\s*$)|\bse llama\b', ' ', t, flags=re.I)
    t = re.sub(r'^\W*(?:a|al|y|que|,)\s+', ' ', ' '.join(t.split()), flags=re.I)
    t = ' '.join(t.split()).strip(' ,.;:-–')
    t = re.sub(r'^(?:y|que|es|a|el|la)\s+(?=\S)', '', t, flags=re.I).strip(' ,.;:-–')
    if sin_tildes(t.lower()) in {'nuevo', 'rapido', 'senor', 'senora', 'don', 'dona', 'doctor', 'doctora', 'el', 'la'}:
        return ''
    return t[:1].upper() + t[1:] if t else ''


def detectar(frase, forzar=False):
    """¿La frase pide guardar un contacto? Devuelve el borrador o None. No toca la base de datos.
    forzar=True: la persona eligió «Contacto» en los botones, así que se arma el borrador con lo que haya."""
    normal = ' '.join(sin_tildes(frase.lower()).split())
    if not forzar and (PROPIO.search(normal) or SALUD_O_FECHA.search(normal)):
        return None
    tels = telefonos(frase)
    # Con un celular colombiano (3xx xxx xxxx) basta empezar con "guarda / anota / agrega…": "Guarda Gonzalo Plomero 314-218-1020".
    # Con otro número (fijo, corto) hace falta decir "a / contacto / número / celular…" para no confundirlo con una cuenta o un dato.
    celular = bool(tels) and bool(CELULAR_CO.match(solo_digitos(tels[0][2])))
    pide = forzar or bool(SOLO_CONTACTO.search(normal)) or bool(tels and (GUARDAR_CONTACTO.search(normal) or CONOCI.search(normal)
                                                                         or (celular and EMPIEZA_GUARDAR.match(normal))))
    if not pide or len(tels) > 1:
        return None
    nombre = _nombre(frase, normal, desde_inicio=forzar)
    nota = _nota(frase, nombre, tels)
    telefono = tels[0][2] if tels else ''
    b = {'accion': 'crear', 'tipo': 'contacto', 'titulo': nombre or 'Contacto nuevo', 'nombre': nombre, 'telefono': telefono, 'nota': nota,
         'fecha': None, 'hora': None, 'hora_aproximada': False, 'repeticion': None, 'aviso_antes': 0, 'fecha_limite': None, 'monto': None,
         'personas': [], 'nuevas': [], 'quienes': [], 'dudas': [], 'origen': 'reglas', 'frase': frase.strip(), 'salud': False,
         'pregunta': None if nombre else '¿Cómo se llama?'}
    if not telefono:
        b['dudas'].append('No escuché un número de celular. Lo puedes agregar abajo, en Corregir, o después en su ficha.')
    b['resumen'] = ' · '.join(x for x in (('📞 ' + telefono) if telefono else '', nota, 'Queda como contacto rápido por clasificar') if x)
    return b
