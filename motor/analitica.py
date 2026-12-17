"""Analítica y errores SIN datos personales (PostHog y Sentry). Si faltan las claves, no hace nada y la app funciona igual.

Reglas (la app maneja salud, finanzas y documentos):
- Solo eventos técnicos («dictado_guardado», «tirilla_leida»…) con un identificador anónimo: un hash de la cuenta que no se puede
  devolver a un correo ni a un nombre. Nunca el texto dictado, ni montos, ni títulos, ni el contenido de fotos o documentos.
- PostHog se llama desde el servidor (sin su script en el navegador): no hay grabación de pantalla ni captura automática de texto.
- Sentry: sin datos personales por defecto, sin cuerpos de petición, sin variables locales y sin migas de pan con texto.
"""
import hashlib
import hmac
import json
import logging
import re
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.urls import Resolver404, resolve

log = logging.getLogger('ceo.analitica')
_cola = ThreadPoolExecutor(max_workers=2, thread_name_prefix='posthog')

# Únicos eventos y propiedades que pueden salir. Todo lo demás se descarta.
EVENTOS_CLIENTE = {'instalacion'}
PROPIEDADES_OK = {'pantalla', 'acciones', 'cantidad', 'tipos', 'estado'}
ACCIONES_OK = {'crear', 'editar', 'consultar', 'lista', 'viaje', 'fondo', 'menu', 'responder', 'nada'}
TIPOS_OK = {'tarea', 'cita', 'pago', 'recordatorio', 'medicamento', 'cumpleanos', 'registro', 'enlace', 'contacto', 'regalo', 'lista', 'viaje'}


def activa():
    return bool(settings.POSTHOG_KEY)


def id_anonimo(usuario):
    """Identificador que no revela quién es: HMAC de la cuenta con la llave secreta del servidor."""
    return hmac.new(settings.SECRET_KEY.encode(), f'analitica:{usuario.pk}'.encode(), hashlib.sha256).hexdigest()[:24]


def _enviar(cuerpo):
    try:
        req = urllib.request.Request(settings.POSTHOG_HOST.rstrip('/') + '/capture/', data=json.dumps(cuerpo).encode(),
                                     headers={'Content-Type': 'application/json'}, method='POST')
        urllib.request.urlopen(req, timeout=3).close()
    except Exception as e:  # la analítica nunca debe estorbar a la persona
        log.debug('PostHog no respondió: %s', e.__class__.__name__)


def evento(usuario, nombre, **props):
    """Registra un evento técnico. Segundo plano: no hace esperar la respuesta."""
    if not activa() or not getattr(usuario, 'is_authenticated', False):
        return
    limpias = {k: v for k, v in props.items() if k in PROPIEDADES_OK and isinstance(v, (str, int, float, bool, list)) and len(str(v)) <= 120}
    limpias.update({'version_app': settings.VERSION_APP, '$process_person_profile': False, '$geoip_disable': True, '$lib': 'ceo-servidor'})
    _cola.submit(_enviar, {'api_key': settings.POSTHOG_KEY, 'event': nombre, 'distinct_id': id_anonimo(usuario), 'properties': limpias})


def _json(respuesta):
    try:
        return json.loads(respuesta.content or b'{}')
    except ValueError:
        return {}


class AnaliticaMiddleware:
    """Traduce cada llamada a un evento técnico, mirando solo la ruta y el código de respuesta."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if activa() and request.user.is_authenticated:
            try:
                self._mirar(request, respuesta)
            except Exception:
                log.debug('Analítica: no se pudo mirar la llamada', exc_info=True)
        return respuesta

    def _mirar(self, request, respuesta):
        ruta = request.path[len(settings.PREFIJO):].strip('/')
        u, ok = request.user, respuesta.status_code < 400
        if request.method == 'GET':
            if ok and 'text/html' in respuesta.get('Content-Type', '') and not ruta.startswith(('static', 'admin')):
                try:
                    nombre = resolve(request.path).url_name
                except Resolver404:
                    nombre = None
                if nombre:
                    evento(u, 'pantalla_abierta', pantalla=nombre)
            return
        if request.method != 'POST':
            return
        if ruta == 'api/entender':
            if not ok:
                return evento(u, 'dictado_fallido', estado=str(respuesta.status_code))
            d = _json(respuesta)
            accion = d.get('accion') if d.get('accion') in ACCIONES_OK else 'nada'
            evento(u, 'dictado_iniciado', acciones=accion)
        elif ruta == 'api/escuchar':
            evento(u, 'dictado_audio_leido' if ok else 'dictado_fallido', estado=str(respuesta.status_code))
        elif ruta == 'api/guardar':
            if not ok:
                return evento(u, 'dictado_fallido', estado=str(respuesta.status_code))
            g = _json(respuesta).get('guardados') or []
            tipos = sorted({x.get('tipo') for x in g if x.get('tipo') in TIPOS_OK})
            evento(u, 'dictado_guardado', cantidad=len(g), tipos=tipos)
            if 'pago' in tipos:
                evento(u, 'gasto_guardado', cantidad=sum(1 for x in g if x.get('tipo') == 'pago'))
        elif ruta == 'api/mercado/cerrar' and ok:
            evento(u, 'compra_cerrada')
        elif ruta in ('api/leer', 'api/tirilla/juntar'):
            evento(u, 'tirilla_leida' if ok else 'tirilla_fallida', estado=str(respuesta.status_code))
        elif ruta == 'api/evento' and ok:
            nombre = (_json_pedido(request).get('nombre'))
            if nombre in EVENTOS_CLIENTE:
                evento(u, nombre)


def _json_pedido(request):
    try:
        d = json.loads(request.body or b'{}')
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


# ---------- Sentry ----------
_TEXTO_PERSONAL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def limpiar_evento(evento_, pista=None):
    """Antes de salir a Sentry: sin cuerpos, cookies, cabeceras, usuario ni variables; los correos en mensajes se tapan."""
    req = evento_.get('request') or {}
    for k in ('data', 'cookies', 'headers', 'query_string', 'env'):
        req.pop(k, None)
    evento_.pop('user', None)
    evento_.pop('breadcrumbs', None)
    evento_.pop('extra', None)
    for ex in (evento_.get('exception') or {}).get('values') or []:
        for fr in (ex.get('stacktrace') or {}).get('frames') or []:
            fr.pop('vars', None)
        if isinstance(ex.get('value'), str):
            ex['value'] = _TEXTO_PERSONAL.sub('[correo]', ex['value'])[:300]
    if isinstance(evento_.get('message'), str):
        evento_['message'] = _TEXTO_PERSONAL.sub('[correo]', evento_['message'])[:300]
    return evento_


def iniciar_sentry():
    if not settings.SENTRY_DSN:
        return
    try:
        _iniciar_sentry()
    except Exception as e:  # un DSN mal pegado no debe tumbar la app
        log.warning('Sentry no arrancó: %s', e.__class__.__name__)


def _iniciar_sentry():
    import sentry_sdk
    sentry_sdk.init(dsn=settings.SENTRY_DSN, release='miAliada@' + settings.VERSION_APP, environment=settings.SENTRY_ENTORNO,
                    send_default_pii=False, max_request_body_size='never', include_local_variables=False, traces_sample_rate=0,
                    before_send=limpiar_evento, before_breadcrumb=lambda b, h: None)
