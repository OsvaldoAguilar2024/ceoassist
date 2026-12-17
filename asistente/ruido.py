"""Ruido del dictado: frases sin contenido ("Gracias", "Recuérdame", "Desempacarla y ponerlo") y basura de fondo
("Personas Reyes, M. R. R. R. R. R.", "Maestro Jair, Dio, Juanita, Mami, Juanita, Yawa").
Todo en código, sin IA. Lo que se detecta no se guarda ni muestra la tarjeta "Esto entendí": se pide escribir."""
import re

from .normalizar import normalizar

MENSAJE = 'Noto mucho ruido. Por favor escribe lo que necesitas.'

# Palabras que solas no piden nada: cortesías, muletillas, pronombres y verbos de orden sin objeto
VACIAS = set('''
gracias muchas muchisimas hola buenas buenos dias tardes noches chao adios ok okay vale listo bueno bien claro perfecto si no ya pues entonces
eh ah mmm mm um uh aja ajá oye oiga mira disculpa disculpe favor porfa por asistente clara mi
eso esto esa este ese esos esas aquello aquel todo asi tambien ademas luego despues y e o u que de del la las lo los le les me te se nos un una el
recuerdame recuerdeme recuerda recuerdan recuerdas recuerdo recordar recordarme acuerdame acuerdate anota anotame apunta apuntame guarda guardame agenda agendame
avisame avisa pon ponme poner ponlo ponla tengo debo hay
'''.split())
INFINITIVO_CON_CLITICO = re.compile(r'^\w{3,}(?:ar|er|ir)(?:la|lo|las|los|le|les|me|se|nos)$')

RELLENO = {'para', 'con', 'como', 'cuando', 'donde', 'porque', 'tengo', 'tiene', 'tienes', 'dentro', 'sobre', 'entre', 'desde', 'hasta', 'cada', 'todos', 'todas'}
SOLAS = re.compile(r'^[a-z]$')
LETRAS_VALIDAS = {'y', 'a', 'o', 'e'}


def _palabras(frase):
    return normalizar(frase)[0].split()


def es_vacia(frase):
    """Una parte sin contenido: solo cortesías, muletillas, pronombres o verbos con "lo/la" sin decir qué."""
    pals = _palabras(frase)
    if not pals or len(pals) > 6:
        return not pals
    return all(p in VACIAS or INFINITIVO_CON_CLITICO.match(p) for p in pals)


def es_repeticion(frase):
    """Letras sueltas ("M. R. R. R.") o la misma palabra tres veces o más: el micrófono recogió ruido, no una frase."""
    originales = [re.sub(r'[^\w]', '', w) for w in frase.split()]
    sueltas = [w for w in originales if len(w) == 1 and w.isalpha() and w.lower() not in LETRAS_VALIDAS]
    if len(sueltas) >= 3:
        return True
    pals = _palabras(frase)
    return any(pals.count(p) >= 3 and len(p) >= 4 and p not in VACIAS and p not in RELLENO for p in set(pals))


def lista_suelta(frase):
    """Nombres inconexos sin ninguna orden ("Maestro Jair, Dio, Juanita, Mami, Juanita, Yawa"): cuatro o más trocitos cortos,
    todos con mayúscula inicial, o con alguno repetido. Solo se usa cuando las reglas no encontraron qué hacer con la frase."""
    trozos = [t.strip() for t in re.split(r'[,;.]+', frase) if t.strip()]
    if len(trozos) < 4 or any(len(t.split()) > 2 or re.search(r'\d', t) for t in trozos):
        return False
    claves = [' '.join(_palabras(t)) for t in trozos]
    return len(set(claves)) < len(claves) or all(t[:1].isupper() for t in trozos)


MENSAJE_DICTADO = 'Noto mucho ruido alrededor. Busca un lugar sin ruido o escríbeme lo que necesitas.'
CONECTORES = {'de', 'del', 'la', 'las', 'el', 'los', 'y', 'e', 'o', 'en', 'a', 'con', 'para', 'por', 'un', 'una'}
ORDENES = re.compile(r'\b(recu[eé]rd|agend|anot|apunt|pagar|pago|pagu|compr|llamar|cita|tengo|gast|cumple|mercado|lista|cancel|cambi|mueve|borr|elimin|viaj|fondo|medicina|pastilla|reuni|av[ií]sa)', re.I)


def transcripcion_basura(texto, bytes_audio=0):
    """El dictado salió como basura (ruido de fondo, Whisper "inventando"), antes de mostrar "¿Dijiste esto?" o interpretarlo:
    palabras o pares de palabras repetidos, letras sueltas, nombres inconexos sin ninguna orden, o demasiadas palabras para el audio."""
    texto = (texto or '').strip()
    pals = _palabras(texto)
    if not pals:
        return False
    if es_vacia(texto) or es_repeticion(texto) or lista_suelta(texto):
        return True
    pares = [' '.join(pals[i:i + 2]) for i in range(len(pals) - 1)]
    if any(pares.count(x) >= 3 for x in set(pares)):
        return True
    if ORDENES.search(texto):
        return False
    originales = [re.sub(r'[^\w]', '', w) for w in texto.split()]
    con_peso = [w for w in originales if w and w.lower() not in CONECTORES]
    if len(con_peso) >= 6 and sum(1 for w in con_peso if w[:1].isupper()) / len(con_peso) >= 0.7 and not re.search(r'\d', texto):
        return True  # pura sopa de nombres propios, sin ninguna orden
    if bytes_audio and len(pals) >= 15 and len(pals) / max(bytes_audio / 4000, 1) > 6:
        return True  # más palabras por segundo de las que una persona dice
    return False
