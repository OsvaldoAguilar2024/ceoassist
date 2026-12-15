"""Cliente de IA (Groq), copiado de nucleo/ia.py de AcompañApp: escoge un modelo disponible, cambia al de respaldo
cuando se acaba el cupo y deja en `uso` los tokens gastados. En CEO Assistant solo se usa como respaldo del motor de frases."""
import json
import logging
import re
import threading
import urllib.error
import urllib.request

from django.conf import settings

log = logging.getLogger('ceo.ia')

URL = 'https://api.groq.com/openai/v1/chat/completions'


# Según console.groq.com/docs/deprecations (15 dic 2026) ya salieron llama-4-maverick (9 mar), kimi-k2 (15 abr), qwen3-32b y llama-4-scout (17 jul),
# llama-3.1-8b y llama-3.3-70b (16 ago) y qwen3.6-27b (14 sep). Hoy solo quedan gpt-oss-120b y gpt-oss-20b en producción; qwen3.8-27b está
# en vista previa (sin fecha de retiro, pero puede salir con poco aviso). Los retirados se ignoran si no están en /models.
PREFERIDOS = ['openai/gpt-oss-120b', 'openai/gpt-oss-20b', 'qwen/qwen3.8-27b']
RESPALDO = ['openai/gpt-oss-20b', 'qwen/qwen3.8-27b']  # si al principal se le acaba el cupo gratis del día (cada modelo tiene el suyo)
TOPE_TOKENS_DIA = 200_000  # plan gratis de Groq, por modelo (console.groq.com/docs/rate-limits: 200K tokens/día, 100 pedidos/día, 8K tokens/min)
_modelo = None
uso = threading.local()  # lo que gastó la última consulta (tokens y modelo), para guardarlo con la pregunta


def _pedir(url, clave, cuerpo=None, con_encabezados=False):
    req = urllib.request.Request(url, data=cuerpo, method='POST' if cuerpo else 'GET',
                                 headers={'Authorization': f'Bearer {clave}', 'Content-Type': 'application/json', 'User-Agent': 'CEOAssistant/1.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        j = json.loads(r.read().decode())
        return (j, dict(r.headers)) if con_encabezados else j


def _escoger_modelo(clave):
    """Groq retira modelos con el tiempo: se escoge uno de los que tiene disponibles hoy."""
    ids = [m['id'] for m in _pedir('https://api.groq.com/openai/v1/models', clave).get('data', []) if m.get('active', True)]
    for m in PREFERIDOS:
        if m in ids:
            return m
    utiles = [i for i in ids if not re.search(r'whisper|guard|tts|playai|orpheus|prompt|distil|compound|vision|safeguard|muse|minimax', i)]
    if not utiles:
        raise RuntimeError('sin_modelos')
    return utiles[0]


def _una(clave, modelo, mensajes, max_tokens):
    pide = {'model': modelo, 'messages': mensajes, 'temperature': 0.2, 'max_tokens': max_tokens}
    if 'gpt-oss' in modelo:  # modelos que "piensan" antes de responder: que piensen poco
        pide.update(reasoning_effort='low', max_tokens=max_tokens + 1000)
    if 'qwen3' in modelo:  # qwen3 y qwen3.8
        pide.update(reasoning_effort='none')
    j, enc = _pedir(URL, clave, json.dumps(pide).encode(), con_encabezados=True)
    uso.tokens = int((j.get('usage') or {}).get('total_tokens') or 0)
    uso.modelo = modelo
    try:
        from django.core.cache import cache
        cache.set('ia-quedan-pedidos', int(enc.get('x-ratelimit-remaining-requests') or enc.get('X-Ratelimit-Remaining-Requests')), 24 * 3600)
    except (TypeError, ValueError):
        pass
    texto = (j['choices'][0]['message']['content'] or '').strip()
    return re.sub(r'<think>.*?</think>', '', texto, flags=re.S).strip()


def _log_error(e):
    try:
        log.warning('Groq respondió %s: %s', e.code, e.read()[:300].decode('utf-8', 'replace'))
    except Exception:
        pass


def repetida(t):
    """La respuesta se 'enloqueció': repite el mismo pedazo una y otra vez (pasa a veces con los modelos de IA)."""
    p = re.findall(r'\w+', (t or '').lower())
    if len(p) < 30:
        return False
    cuenta = {}
    for i in range(len(p) - 5):
        g = tuple(p[i:i + 6])
        cuenta[g] = cuenta.get(g, 0) + 1
        if cuenta[g] >= 3:
            return True
    return False


def _groq(mensajes, max_tokens=900):
    """Pide la respuesta; si sale repitiendo lo mismo, se pide una vez más a otro modelo. Si tampoco, no se inventa nada."""
    texto = _groq_base(mensajes, max_tokens)
    if not repetida(texto):
        return texto
    log.warning('Respuesta repetida de %s; se pide a otro modelo', uso.modelo)
    gastados = uso.tokens
    clave = getattr(settings, 'GROQ_API_KEY', '')
    for m in [x for x in [PREFERIDOS[0], *RESPALDO] if x != uso.modelo][:2]:
        try:
            texto = _una(clave, m, mensajes, max_tokens)
            uso.tokens += gastados
            if not repetida(texto):
                return texto
        except urllib.error.HTTPError as e:
            _log_error(e)
    return ''


def _groq_base(mensajes, max_tokens=900):
    global _modelo
    from django.core.cache import cache
    clave = getattr(settings, 'GROQ_API_KEY', '')
    if not clave:
        raise RuntimeError('sin_clave')
    _modelo = _modelo or cache.get('ia-modelo') or PREFERIDOS[0]
    uso.tokens, uso.modelo = 0, ''
    for intento in range(2):
        try:
            return _una(clave, _modelo, mensajes, max_tokens)
        except urllib.error.HTTPError as e:
            _log_error(e)
            if e.code == 429:  # se acabó el cupo de este modelo: se prueban los de respaldo
                for m in [x for x in RESPALDO if x != _modelo]:
                    try:
                        log.warning('Cupo de %s agotado; se usa %s', _modelo, m)
                        return _una(clave, m, mensajes, max_tokens)
                    except urllib.error.HTTPError as e2:
                        _log_error(e2)
                raise
            if e.code not in (400, 404) or intento:
                raise
            nuevo = _escoger_modelo(clave)
            log.warning('Modelo %s no disponible (%s); se usa %s', _modelo, e.code, nuevo)
            if nuevo == _modelo:
                raise
            _modelo = nuevo
            cache.set('ia-modelo', nuevo, 24 * 3600)


def json_de(mensajes, max_tokens=700):
    """Pide una respuesta en JSON (modo json_object) y la devuelve como dict. Lanza error si no se puede."""
    global _modelo
    from django.core.cache import cache
    clave = getattr(settings, 'GROQ_API_KEY', '')
    if not clave:
        raise RuntimeError('sin_clave')
    modelos = [_modelo or cache.get('ia-modelo') or PREFERIDOS[0], *RESPALDO]
    ultimo = None
    for modelo in dict.fromkeys(modelos):
        pide = {'model': modelo, 'messages': mensajes, 'temperature': 0, 'max_tokens': max_tokens,
                'response_format': {'type': 'json_object'}}
        if 'gpt-oss' in modelo:
            pide.update(reasoning_effort='low', max_tokens=max_tokens + 800)
        try:
            j = _pedir(URL, clave, json.dumps(pide).encode())
        except urllib.error.HTTPError as e:
            _log_error(e)
            ultimo = e
            if e.code in (400, 404) and modelo == modelos[0]:
                try:
                    _modelo = _escoger_modelo(clave)
                    cache.set('ia-modelo', _modelo, 24 * 3600)
                except Exception:
                    pass
            continue
        uso.tokens = int((j.get('usage') or {}).get('total_tokens') or 0)
        uso.modelo = modelo
        texto = (j['choices'][0]['message']['content'] or '').strip()
        texto = re.sub(r'<think>.*?</think>', '', texto, flags=re.S).strip()
        return json.loads(texto)
    raise ultimo or RuntimeError('sin_respuesta')
