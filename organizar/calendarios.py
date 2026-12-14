"""Calendarios conectados por enlace iCal: descarga segura, sincronización y cifrado del enlace.
El enlace es un secreto: no se escribe en los registros del servidor ni se muestra completo."""
import base64
import hashlib
import http.client
import ipaddress
import logging
import socket
import ssl
from datetime import timedelta
import re
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import ics
from .models import Calendario, Registro, zona

log = logging.getLogger('ceo.calendarios')

MAX_BYTES = 5 * 1024 * 1024
TIEMPO = 10  # segundos para conectar y para leer
MAX_REDIRECCIONES = 3
MAX_POR_PERSONA = 5
CADA = timedelta(minutes=30)  # cada cuánto se actualiza solo
DIAS_ATRAS = 7
DIAS_ADELANTE = 180
AVISO_ANTES = 60


class CalendarioError(Exception):
    """El mensaje se le muestra a la persona, por eso va en español sencillo y sin el enlace."""


class EnlaceNoFunciona(CalendarioError):
    """El sitio dijo «no existe» o «no tienes permiso» (401/403/404/410)."""


MENSAJE_GOOGLE_PRIVADO = ('Ese calendario de Google es privado, por eso no pude leerlo con la dirección pública. '
                          'Copia mejor «Dirección secreta en formato iCal» (en la configuración de tu calendario, bajo «Integrar el calendario») y pégala aquí.')
MENSAJE_PAGINA = ('Ese enlace abre una página web, no el calendario. En Google copia «Dirección secreta en formato iCal» '
                  '(termina en .ics); en iPhone el enlace que empieza por webcal://; en Outlook el enlace «ICS».')


# ---------- Enlace ----------
def _google_a_ics(u):
    """Si es una dirección web de Google Calendar (la «html» de la configuración o un enlace de «agregar»), la vuelve la
    dirección pública .ics. Devuelve (url, convertida)."""
    p = urlsplit(u)
    if (p.hostname or '').lower() != 'calendar.google.com':
        return u, False
    q = parse_qs(p.query)
    ids = q.get('src') or []
    if not ids and q.get('cid'):
        try:
            crudo = q['cid'][0]
            ids = [base64.b64decode(crudo + '=' * (-len(crudo) % 4), altchars=b'-_').decode()]
        except Exception:
            ids = []
    if ids and ('/embed' in p.path or '/calendar/r' in p.path or p.path.rstrip('/').endswith('/calendar') or re.search(r'/calendar/u/\d+/?$', p.path) or 'cid' in q):
        cid = ids[0].strip()
        if cid and len(cid) < 300:
            return f'https://calendar.google.com/calendar/ical/{quote(cid, safe="")}/public/basic.ics', True
    return u, False


def limpiar_url(texto, convertir=False):
    """Deja el enlace listo. Con convertir=True devuelve (url, convertida_de_google)."""
    u = (texto or '').strip()
    if '<' in u:  # pegó el código «iframe» que Google ofrece: se toma el enlace de adentro
        m = re.search(r'src\s*=\s*["\']([^"\']+)', u, re.I)
        if m:
            u = m.group(1).replace('&amp;', '&')
    u = u.strip('<>"\' ')
    if u.lower().startswith('webcal://'):
        u = 'https://' + u[9:]
    elif u.lower().startswith('webcals://'):
        u = 'https://' + u[10:]
    if len(u) > 1500:
        raise CalendarioError('Ese enlace es demasiado largo. Revisa que copiaste solo el enlace.')
    p = urlsplit(u)
    if p.scheme not in ('http', 'https') or not p.hostname:
        raise CalendarioError('Eso no parece un enlace de calendario. Debe empezar por https:// o webcal://')
    if p.username or p.password:
        raise CalendarioError('Ese enlace trae usuario y clave; no lo puedo usar.')
    try:
        puerto = p.port
    except ValueError:
        raise CalendarioError('El enlace no es válido.')
    if puerto not in (None, 80, 443):
        raise CalendarioError('El enlace usa un puerto que no admito.')
    if convertir:
        return _google_a_ics(u)
    return u


def _fernet():
    clave = base64.urlsafe_b64encode(hashlib.sha256(('calendarios:' + settings.SECRET_KEY).encode()).digest())
    return Fernet(clave)


def cifrar(url):
    return _fernet().encrypt(url.encode()).decode()


def descifrar(cal):
    try:
        return _fernet().decrypt(cal.url_cifrada.encode()).decode()
    except InvalidToken:
        raise CalendarioError('No pude leer el enlace guardado. Quita este calendario y agrégalo otra vez.')


def huella(usuario, url):
    p = urlsplit(url)
    canonica = f'{p.hostname.lower()}{p.path}?{p.query}'
    return hashlib.sha256(f'{usuario.pk}|{canonica}'.encode()).hexdigest()


def sitio(url):
    return (urlsplit(url).hostname or '')[:120]


# ---------- Descarga segura (SSRF) ----------
def _ip_publica(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if getattr(a, 'ipv4_mapped', None):
        a = a.ipv4_mapped
    return a.is_global and not a.is_multicast


def _resolver_publica(host, puerto):
    """Resuelve el nombre una sola vez y devuelve una IP pública; así no se puede cambiar la dirección entre la revisión y la conexión."""
    try:
        infos = socket.getaddrinfo(host, puerto, type=socket.SOCK_STREAM)
    except OSError:
        raise CalendarioError('No encontré esa dirección. Revisa que el enlace esté completo.')
    ips = [i[4][0] for i in infos]
    if not ips or not all(_ip_publica(ip) for ip in ips):
        raise CalendarioError('Ese enlace no se puede usar.')
    return ips[0]


def _abrir(url):
    p = urlsplit(url)
    https = p.scheme == 'https'
    puerto = p.port or (443 if https else 80)
    ip = _resolver_publica(p.hostname, puerto)
    try:
        sock = socket.create_connection((ip, puerto), timeout=TIEMPO)
        if https:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=p.hostname)
        conn = (http.client.HTTPSConnection if https else http.client.HTTPConnection)(p.hostname, puerto, timeout=TIEMPO)
        conn.sock = sock
        ruta = (p.path or '/') + (f'?{p.query}' if p.query else '')
        conn.request('GET', ruta, headers={'User-Agent': 'MiAliada/1.0 (calendario)', 'Accept': 'text/calendar, text/plain, */*',
                                           'Accept-Encoding': 'identity'})
        return conn, conn.getresponse()
    except ssl.SSLError:
        raise CalendarioError('La conexión segura con ese sitio falló.')
    except (OSError, http.client.HTTPException):
        raise CalendarioError('No pude abrir el enlace. Puede que ya no exista o que el sitio no responda.')


def descargar(url):
    """Baja el .ics (máximo 5 MB, 10 s por paso, hasta 3 redirecciones, solo sitios públicos)."""
    actual = url
    for _ in range(MAX_REDIRECCIONES + 1):
        actual = limpiar_url(actual)
        conn, resp = _abrir(actual)
        try:
            if resp.status in (301, 302, 303, 307, 308):
                destino = resp.getheader('Location')
                if not destino:
                    raise CalendarioError('El enlace redirige a ninguna parte.')
                actual = urljoin(actual, destino)
                continue
            if resp.status in (401, 403, 404, 410):
                raise EnlaceNoFunciona('Ese enlace ya no funciona o no es el correcto. Copia el enlace de nuevo desde tu calendario.')
            if resp.status != 200:
                raise CalendarioError('El calendario no respondió bien. Intenta de nuevo en un rato.')
            largo = resp.getheader('Content-Length')
            if largo and largo.isdigit() and int(largo) > MAX_BYTES:
                raise CalendarioError('Ese calendario es demasiado grande.')
            datos = bytearray()
            while True:
                try:
                    trozo = resp.read(65536)
                except (OSError, http.client.HTTPException):
                    raise CalendarioError('Se cortó la descarga del calendario.')
                if not trozo:
                    break
                datos += trozo
                if len(datos) > MAX_BYTES:
                    raise CalendarioError('Ese calendario es demasiado grande.')
            return bytes(datos).decode('utf-8-sig', errors='replace')
        finally:
            conn.close()
    raise CalendarioError('El enlace redirige demasiadas veces.')


# ---------- Sincronizar ----------
def _importar(cal, texto):
    u = cal.usuario
    tz = zona(u)
    ahora = timezone.now()
    desde, hasta = ahora - timedelta(days=DIAS_ATRAS), ahora + timedelta(days=DIAS_ADELANTE)
    if 'BEGIN:VCALENDAR' not in texto.upper():
        raise CalendarioError(MENSAJE_PAGINA if '<html' in texto[:3000].lower() or '<!doctype' in texto[:300].lower() else
                              'Ese enlace no es de un calendario. Revisa que copiaste el enlace en formato iCal (.ics).')
    try:
        citas = ics.citas_entre(texto, tz, desde, hasta)
    except ics.IcsInvalido:
        raise CalendarioError('Ese enlace no es de un calendario. Revisa que copiaste el enlace en formato iCal (.ics).')
    vistas = {}
    with transaction.atomic():
        existentes = {r.uid_externo: r for r in Registro.objects.filter(calendario=cal)}
        for c in citas:
            vistas[c['clave']] = c
        for clave, c in vistas.items():
            r = existentes.get(clave)
            campos = dict(titulo=c['titulo'], nota=c['nota'], inicio=c['inicio'], todo_el_dia=c['todo_el_dia'])
            if r is None:
                Registro.objects.create(usuario=u, calendario=cal, uid_externo=clave, tipo='cita', origen='externo', avisar=True,
                                        aviso_antes=0 if c['todo_el_dia'] else AVISO_ANTES, **campos)
            elif any(getattr(r, k) != v for k, v in campos.items()):
                for k, v in campos.items():
                    setattr(r, k, v)
                r.save(update_fields=list(campos) + ['actualizado'])
        # Lo que ya no está en el origen se borra (menos lo anterior a la ventana, que queda como historia)
        borrar = [r.pk for k, r in existentes.items() if k not in vistas and r.inicio and r.inicio >= desde]
        if borrar:
            Registro.objects.filter(pk__in=borrar).delete()
    return len(vistas)


def sincronizar(cal):
    """Trae las citas del calendario. Devuelve (ok, mensaje). Nunca escribe el enlace en los registros."""
    ahora = timezone.now()
    cal.ultimo_intento = ahora
    try:
        n = _importar(cal, descargar(descifrar(cal)))
    except CalendarioError as e:
        mensaje = MENSAJE_GOOGLE_PRIVADO if isinstance(e, EnlaceNoFunciona) and getattr(cal, '_de_google_web', False) else str(e)
        cal.ultimo_error = mensaje[:300]
        cal.save(update_fields=['ultimo_intento', 'ultimo_error'])
        return False, mensaje
    except Exception as e:
        log.warning('Calendario %s no se pudo sincronizar (%s)', cal.pk, type(e).__name__)
        cal.ultimo_error = 'No pude leer ese calendario.'
        cal.save(update_fields=['ultimo_intento', 'ultimo_error'])
        return False, cal.ultimo_error
    cal.ultima_sincronizacion, cal.ultimo_error, cal.citas = ahora, '', n
    cal.save(update_fields=['ultimo_intento', 'ultima_sincronizacion', 'ultimo_error', 'citas'])
    return True, f'Listo: traje {n} cita{"" if n == 1 else "s"}.'


def conectar(usuario, nombre, enlace):
    """Valida, guarda y trae las citas por primera vez. Si falla, no queda guardado nada."""
    if usuario.calendarios.count() >= MAX_POR_PERSONA:
        raise CalendarioError(f'Ya tienes {MAX_POR_PERSONA} calendarios conectados. Quita uno para agregar otro.')
    url, de_google_web = limpiar_url(enlace, convertir=True)
    h = huella(usuario, url)
    if usuario.calendarios.filter(huella=h).exists():
        raise CalendarioError('Ese calendario ya está conectado.')
    cal = Calendario(usuario=usuario, nombre=(nombre or '').strip()[:60] or 'Mi calendario', url_cifrada=cifrar(url), huella=h, sitio=sitio(url))
    cal._de_google_web = de_google_web
    ok, mensaje = _probar(cal)
    if not ok:
        raise CalendarioError(mensaje)
    return cal, mensaje


def _probar(cal):
    """Primera descarga: si falla, el calendario no queda guardado."""
    cal.save()
    ok, mensaje = sincronizar(cal)
    if not ok:
        cal.delete()
    return ok, mensaje


def pendientes(limite=5):
    """Los calendarios que hace más de 30 minutos no se actualizan."""
    corte = timezone.now() - CADA
    qs = Calendario.objects.filter(ultimo_intento__isnull=True) | Calendario.objects.filter(ultimo_intento__lt=corte)
    return list(qs.select_related('usuario').order_by('ultimo_intento')[:limite])


def sincronizar_pendientes(limite=5):
    n = 0
    for cal in pendientes(limite):
        # Se "reserva" el turno para que dos procesos no bajen el mismo calendario a la vez
        if Calendario.objects.filter(pk=cal.pk, ultimo_intento=cal.ultimo_intento).update(ultimo_intento=timezone.now()):
            sincronizar(cal)
            n += 1
    return n


def enmascarar(cal):
    return f'{cal.sitio} · enlace guardado'
