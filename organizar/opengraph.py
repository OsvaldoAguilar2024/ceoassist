"""Mis descubrimientos: título, descripción, imagen y sitio de un enlace, leídos de OpenGraph (sin IA)."""
import html
import ipaddress
import re
import socket
import urllib.request
from urllib.parse import urljoin, urlparse

AGENTE = 'Mozilla/5.0 (compatible; CEOAssistant/1.0; +https://oatech.com.co/ceoassist)'


def _segura(url):
    """Solo direcciones públicas (no se dejan leer direcciones internas del servidor)."""
    u = urlparse(url)
    if u.scheme not in ('http', 'https') or not u.hostname:
        return False
    try:
        for info in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
    except Exception:
        return False
    return True


def _meta(doc, *nombres):
    for n in nombres:
        for patron in (rf'<meta[^>]+(?:property|name)=["\']{re.escape(n)}["\'][^>]*content=["\']([^"\']*)["\']',
                       rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']{re.escape(n)}["\']'):
            m = re.search(patron, doc, re.I)
            if m and m.group(1).strip():
                return html.unescape(m.group(1).strip())
    return ''


def leer(url):
    datos = {'titulo': '', 'descripcion': '', 'imagen': '', 'sitio': urlparse(url).hostname or ''}
    if not _segura(url):
        return datos
    try:
        req = urllib.request.Request(url, headers={'User-Agent': AGENTE, 'Accept-Language': 'es-CO,es;q=0.9'})
        with urllib.request.urlopen(req, timeout=8) as r:
            doc = r.read(400_000).decode(r.headers.get_content_charset() or 'utf-8', 'replace')
    except Exception:
        return datos
    datos['titulo'] = _meta(doc, 'og:title', 'twitter:title')
    if not datos['titulo']:
        m = re.search(r'<title[^>]*>(.*?)</title>', doc, re.I | re.S)
        datos['titulo'] = html.unescape(m.group(1).strip()) if m else ''
    datos['descripcion'] = _meta(doc, 'og:description', 'description', 'twitter:description')[:600]
    img = _meta(doc, 'og:image', 'twitter:image')
    datos['imagen'] = urljoin(url, img) if img else ''
    datos['sitio'] = _meta(doc, 'og:site_name') or datos['sitio']
    datos['titulo'] = datos['titulo'][:200]
    return datos


def categoria(texto):
    t = texto.lower()
    if re.search(r'restaurante|comida|menu|carta|brunch|cafe|bar|pizza|sushi|reserva', t):
        return 'restaurante'
    if re.search(r'instagram\.com/reel|tiktok|youtube|youtu\.be|reel|video', t):
        return 'video'
    if re.search(r'hotel|airbnb|booking|viaje|playa|tour|vuelo|destino', t):
        return 'viaje'
    if re.search(r'concierto|evento|boleta|tuboleta|eticket|festival|teatro|entradas', t):
        return 'evento'
    if re.search(r'tienda|comprar|precio|amazon|mercadolibre|falabella|producto', t):
        return 'compra'
    return 'otro'
