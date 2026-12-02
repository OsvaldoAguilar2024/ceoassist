"""Voz a texto por internet (Whisper en Groq), copiado de AcompañApp. Solo se usa cuando el navegador no tiene
reconocimiento de voz. El audio no se guarda: se envía y se descarta."""
import difflib
import json
import logging
import re
import unicodedata
import uuid
import urllib.error
import urllib.request

from django.conf import settings

log = logging.getLogger(__name__)
URL = 'https://api.groq.com/openai/v1/audio/transcriptions'
MODELO = 'whisper-large-v3-turbo'
MAX_BYTES = 2 * 1024 * 1024
EXT = {'audio/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'm4a', 'audio/mpeg': 'mp3', 'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/aac': 'm4a'}


def _multipart(campos, archivo, nombre, tipo):
    limite = uuid.uuid4().hex
    cuerpo = b''
    for k, v in campos.items():
        cuerpo += f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    cuerpo += f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="{nombre}"\r\nContent-Type: {tipo}\r\n\r\n'.encode()
    cuerpo += archivo + f'\r\n--{limite}--\r\n'.encode()
    return cuerpo, f'multipart/form-data; boundary={limite}'


def transcribir(audio, tipo, pista='', timeout=20):
    clave = getattr(settings, 'GROQ_API_KEY', '')
    if not clave:
        raise RuntimeError('sin_clave')
    cuerpo, ctype = _multipart({'model': MODELO, 'language': 'es', 'response_format': 'json', 'temperature': '0', 'prompt': pista},
                               audio, f'orden.{EXT.get(tipo, "webm")}', tipo)
    req = urllib.request.Request(URL, data=cuerpo, method='POST',
                                 headers={'Authorization': f'Bearer {clave}', 'Content-Type': ctype, 'User-Agent': 'CEOAssistant/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return (json.loads(r.read().decode()).get('text') or '').strip()


# Whisper, con audio vacío, muy corto o con ruido, a veces "transcribe" el texto de apoyo (prompt) en vez de lo dicho:
# a Osvaldo le devolvió "Personas, Amparito, One, Sosmen." (la lista de sus contactos). Aquí se detecta ese eco y se descarta.
ALUCINACIONES = ('subtitulos por la comunidad de amara', 'subtitulado por', 'gracias por ver', 'suscribete', 'no olvides suscribirte', 'amara org',
                 'gracias por su atencion', 'hasta la proxima', 'musica')


def _plano(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    return ' '.join(re.sub(r'[^a-z0-9ñ ]+', ' ', ''.join(c for c in t if unicodedata.category(c) != 'Mn')).split())


def _cobertura(texto, pista):
    """Qué fracción de las palabras (de 3+ letras) de lo transcrito están en el texto de apoyo, con tolerancia a errores de oído
    ("Sosmen" ~ "Sesmen"). Devuelve (fracción, cuántas palabras contó)."""
    palabras = [w for w in _plano(texto).split() if len(w) > 2]
    apoyo = set(w for w in _plano(pista).split() if len(w) > 2)
    if not palabras:
        return 0.0, 0
    en = sum(1 for w in palabras if any(w == h or difflib.SequenceMatcher(None, w, h).ratio() >= 0.8 for h in apoyo))
    return en / len(palabras), len(palabras)


def revisar(texto, pista):
    """Devuelve (texto, estado): 'ok', 'dudoso' (mostrarlo y preguntar) o 'eco' (descartarlo: no es lo que dijo la persona)."""
    plano = _plano(texto)
    if not plano:
        return '', 'eco'
    if any(x in plano for x in ALUCINACIONES):
        return '', 'eco'
    if difflib.SequenceMatcher(None, plano, _plano(pista)).ratio() >= 0.6:
        return '', 'eco'
    cob, n = _cobertura(texto, pista)
    if n >= 2 and cob >= 0.7:
        return ('', 'eco') if (n >= 3 or 'personas' in plano.split()) else (texto, 'dudoso')
    if n >= 3 and cob >= 0.5:
        return texto, 'dudoso'
    return texto, 'ok'
