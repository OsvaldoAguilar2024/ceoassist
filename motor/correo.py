"""Envío de correos desde el servidor (Resend, por su API https).

Se activa poniendo RESEND_API_KEY en Railway → Variables. Sin esa variable no se envía nada:
el correo queda registrado en los logs y el equipo lo ve en "Familias nuevas" para enviarlo a mano."""
import json
import logging
import urllib.request

from django.conf import settings

log = logging.getLogger(__name__)


def configurado():
    return bool(getattr(settings, 'RESEND_API_KEY', ''))


def enviar(para, asunto, texto, html=None, responder_a=None):
    """Devuelve True si el proveedor aceptó el correo."""
    if not configurado():
        log.warning('Correo sin enviar (falta RESEND_API_KEY): %s · %s', para, asunto)
        return False
    cuerpo = {'from': settings.CORREO_DESDE, 'to': [para] if isinstance(para, str) else list(para),
              'subject': asunto, 'text': texto}
    if html:
        cuerpo['html'] = html
    if responder_a:
        cuerpo['reply_to'] = responder_a
    req = urllib.request.Request('https://api.resend.com/emails', data=json.dumps(cuerpo).encode(), method='POST',
                                 headers={'Authorization': f'Bearer {settings.RESEND_API_KEY}', 'Content-Type': 'application/json',
                                          'User-Agent': 'CEOAssistant/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return 200 <= r.status < 300
    except Exception as e:  # sin internet, clave mala, dominio sin verificar…
        detalle = getattr(e, 'read', lambda: b'')()[:300]
        log.error('No se pudo enviar el correo a %s: %s %s', para, e, detalle)
        return False
