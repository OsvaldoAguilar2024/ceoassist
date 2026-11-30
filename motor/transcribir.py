"""Voz a texto por internet (Whisper en Groq), copiado de AcompañApp. Solo se usa cuando el navegador no tiene
reconocimiento de voz. El audio no se guarda: se envía y se descarta."""
import json
import logging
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
