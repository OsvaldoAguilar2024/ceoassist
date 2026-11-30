"""Preguntas de conocimiento y actualidad ("¿quién juega el Monday Night?", "¿cómo va el dólar?", "¿qué es el EBITDA?",
"¿va a llover?"). Copiado de responder() de nucleo/ia.py de AcompañApp, con el tono de CEO Assistant (de tú, directo).

Orden, igual que en AcompañApp; nunca se inventa:
1. Fuentes exactas sin IA: festivos de Colombia, diccionario (Wikcionario), datos exactos (Wikidata), clima (Open-Meteo).
2. La misma pregunta ya respondida en los últimos 30 días (sin gastar IA).
3. Actualidad: titulares de Google Noticias de los últimos 2 días, y la IA responde SOLO con eso, diciendo el medio.
4. "¿Quién es / qué es…?": el resumen de Wikipedia en español, y la IA responde solo con eso.
5. Lo demás: la IA, sin afirmar nada que haya podido cambiar.
A la IA y a las búsquedas solo sale la pregunta, sin los nombres de tus personas. Nada de dosis ni consejos médicos.
"""
import json
import logging
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import timedelta
from email.utils import parsedate_to_datetime

from django.conf import settings
from django.utils import timezone

from asistente.normalizar import sin_tildes

from . import ia

log = logging.getLogger('ceo.saber')

CLIMA = re.compile(r'\b(clima|que tiempo hace|tiempo hace|va a llover|llovera|lluvia|llueve|hace frio|hace calor|temperatura|paraguas|sombrilla)\b')
ACTUALIDAD = re.compile(r'\b(hoy|ayer|anoche|manana|esta semana|este fin de semana|esta noche|partido|juega|jugo|juegan|gano|ganaron|perdio|empato|resultado|'
                        r'marcador|goles?|campeonato|liga|final|seleccion|clasico|torneo|nfl|nba|mlb|f1|formula 1|monday night|super bowl|champions|'
                        r'elecciones|presidente|alcalde|gobernador|ministro|dolar|euro|trm|bitcoin|precio|bolsa|acciones|inflacion|tasa|banco de la republica|'
                        r'noticia|noticias|paso con|que paso|ultimo|ultima|actual|ahora|concierto|murio|esta vivo|lanzamiento|anuncio|cuando sale|estreno)\b')
SABER = re.compile(r'\b(quien es|quien fue|quienes son|quienes fueron|que es|que fue|que son|que significa|que quiere decir|donde queda|en que pais|'
                   r'cuando nacio|cuando murio|de donde es)\b')
SALUD = re.compile(r'\b(dosis|pastilla|medicamento|remedio|me duele|dolor|sintoma|tratamiento|enfermedad|diagnostico|presion arterial|glucosa|embarazo)\b')

REGLAS = """Eres CEO Assistant, la asistente personal de una persona ocupada en {pais}. Hoy es {fecha} y son las {hora}.
Respondes en español latinoamericano, tratando de "tú", con frases claras y directas, fáciles de escuchar en voz alta: entre 2 y 5 frases,
salvo que pida pasos o una lista (máximo 8 elementos, cada uno en su línea). Sin emojis, sin enlaces, sin markdown (nada de asteriscos ni numerales).
Reglas que nunca rompes:
- Salud: no das dosis, diagnósticos ni consejos de medicamentos; dices que eso lo hable con su médico.
- No inventas. Si no sabes algo con seguridad, lo dices: "No lo sé con seguridad".
- Lo que pudo cambiar después de lo que tú sabes (resultados, partidos, precios, quién ocupa un cargo, noticias) no lo afirmas;
  dices que puede haber cambiado y que lo confirme en una fuente actual.
- Nunca repitas frases ni listas. No finges ser una persona: eres la asistente de CEO Assistant."""
REGLAS_NOTICIAS = """
Para esta pregunta tienes ÚNICAMENTE estos titulares de noticias recientes (fecha · medio · titular):
{titulares}
Responde solo con lo que dicen estos titulares y menciona el medio ("Según …"). Si no responden la pregunta con claridad,
di que no encontraste esa información en las noticias recientes. No agregues horas, rivales, cifras ni lugares que no estén en los titulares.
La persona vive en {pais}: usa solo titulares de {pais}. Si un precio o una cifra es de otro país o en otra moneda, no lo uses."""
REGLAS_WIKI = """
Para esta pregunta tienes ÚNICAMENTE este resumen de Wikipedia en español sobre "{titulo}":
{resumen}
Responde solo con lo que dice el resumen, en 2 a 5 frases, y empieza con "Según Wikipedia". Si el resumen no responde la pregunta, di que no lo encontraste."""
FUENTES = {'noticias': 'Google Noticias', 'wikipedia': 'Wikipedia', 'clima': 'Open-Meteo', 'festivos': 'Calendario de festivos',
           'diccionario': 'Wikcionario', 'wikidata': 'Wikidata', 'memoria': 'Respuesta ya dada antes', 'divisas': 'Tasa de cambio oficial o de referencia', 'reloj': '', 'ia': 'IA', 'sin_noticias': 'IA (sin noticias sobre eso)'}
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

DINERO = re.compile(r'\b(dolar|dolares|euro|euros|trm|peso|pesos|precio|inflacion|tasa|gasolina|salario minimo|bolsa|acciones)\b')
# Fecha y hora: se contestan con el reloj, sin internet ni IA (en AcompañApp lo hace la app antes de preguntar al servidor)
RELOJ = re.compile(r'^(?:(?:oye|oiga|dime|por favor|me puedes decir|me podrias decir|me dices|sabes)\s+)*(?:y )?'
                   r'(?:que dia es(?: hoy)?|que fecha es(?: hoy)?|que fecha tenemos|a cuantos estamos|en que dia estamos|que dia estamos|'
                   r'que dia de la semana es(?: hoy)?|que hora es|que horas son|me das la hora|me dices la hora|dime la hora|la hora|la hora actual|la fecha|la fecha de hoy|'
                   r'que dia es hoy)(?:\s+(?:ahora|ahorita|en este momento|por favor))?\s*$')


def reloj(usuario, t):
    """Fecha u hora de hoy en la zona horaria de la persona, o None si no la pregunta."""
    import zoneinfo
    m = RELOJ.search(t.strip(' ?¿.!'))
    if not m:
        return None
    try:
        ahora = timezone.now().astimezone(zoneinfo.ZoneInfo(getattr(usuario, 'zona_horaria', '') or 'America/Bogota'))
    except Exception:
        ahora = timezone.localtime()
    dias = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
    if 'hora' in m.group(0) and 'fecha' not in m.group(0):
        h = ahora.hour % 12 or 12
        return f'Son las {h}:{ahora.minute:02d} {"de la mañana" if ahora.hour < 12 else "de la tarde" if ahora.hour < 18 else "de la noche"}.'
    return f'Hoy es {dias[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}.'


GENERICAS = set('dia dias hoy mundo gente cosa cosas tiempo ahora semana pregunto pregunta preguntar preguntarte oiga ayuda ayudar puedes podria favor quisiera'.split())
# Palabras que marcan una pregunta de conocimiento y no un recordatorio
PREGUNTA = re.compile(r'^(?:(?:y|a|en(?!\s+cuanto\s+(?!esta|vale|cerro|amanecio|va\b))|pues|entonces|oye|oiga|hola|dime|me dices|me puedes decir|puedes decirme|sabes|sabes si|quiero saber|quisiera saber|cuentame|explicame|'
                      r'busca(?:me)?|investiga|averigua|consulta)\s+)*(?:quien|quienes|que|cual|cuales|cuando|donde|como|cuanto|cuantos|cuanta|cuantas|'
                      r'por que|para que|a que hora|en que|de que|va a|hay(?! que)|es verdad|es cierto)\b')
# Por voz no llegan los signos de pregunta: "el dólar hoy", "precio del dólar", "y el euro" también son preguntas
MERCADO = re.compile(r'^(?:(?:y|oye|dime|y entonces)\s+)?(?:(?:el|la|los|las)\s+)?(?:(?:precio|valor|cotizacion|tasa|cierre|noticias?)\s+(?:del?|de la|de los)?\s*)?'
                     r'(?:dolar|dolares|euro|euros|trm|bitcoin|peso|pesos|bolsa|acciones|petroleo|oro|cafe|inflacion|noticias|clima|tiempo)'
                     r'(?:\s+(?:hoy|ahora|ahorita|en este momento|esta semana|en colombia|de hoy))?$')
PERSONAL = re.compile(r'\b(recuerdame|recordarme|agenda(?:me|r)?|anota(?:me)?|apunta(?:me)?|guarda(?:me)?|mi|mis|me toca|tengo|tenia|guarde|anote|deje|'
                      r'debo|pendientes?|mi agenda)\b')


def es_pregunta_general(t):
    """t = frase normalizada (sin tildes). ¿Es una pregunta de conocimiento o actualidad y no algo de la persona?"""
    if PERSONAL.search(t):
        return False
    from asistente.intencion import EMPIEZA_ACCION, ACCION_EN_FRASE, TIEMPO_INICIAL
    if EMPIEZA_ACCION.match(TIEMPO_INICIAL.sub('', t).strip()) or ACCION_EN_FRASE.search(t):
        return False  # una orden ("que no se me pase…", "ponme…") nunca es una pregunta de conocimiento
    return bool(PREGUNTA.search(t) or CLIMA.search(t) or MERCADO.search(t.strip(' .,!¿?')))


def _sin_datos_personales(usuario, pregunta):
    """Antes de buscar en internet o preguntar a la IA se quitan los nombres de tus personas (como en AcompañApp)."""
    t = pregunta
    try:
        nombres = set()
        for c in usuario.contactos.all():
            nombres.update(n for n in c.nombres() if len(n) > 2)
        for n in sorted(nombres, key=len, reverse=True):
            t = re.sub(rf'\b{re.escape(n)}\b', '', t, flags=re.I)
    except Exception:
        pass
    return ' '.join(t.split())


def _leer_web(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'CEOAssistant/1.0 (https://ceoassist.oatech.com.co)', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode('utf-8'))


VACIAS = set('que como cuando donde quien quienes cual cuales hoy ayer el la los las un una de del al y o a en por para con se le me mi mis es son esta este '
             'juega jugo juegan gano perdio paso pasa hay va sabe sabes dime decir quiero saber puedes podria favor porfa ahora ultimo ultima '
             'resultado noticia noticias oye busca buscame averigua ultimas ultimos dame cuales son sobre acerca'.split())


def titulares(pregunta, dias=2, pais=None):
    """Titulares recientes de Google Noticias sobre lo que pregunta (copiado de AcompañApp)."""
    claves = [w for w in sin_tildes(pregunta.lower()).replace('?', ' ').replace('¿', ' ').split() if w not in VACIAS and len(w) > 1][:6]
    if not claves:
        return []
    q = urllib.parse.quote(' '.join(claves) + f' when:{dias}d')
    req = urllib.request.Request(f'https://news.google.com/rss/search?q={q}&' + (pais.noticias if pais else 'hl=es-419&gl=CO&ceid=CO:es-419'), headers={'User-Agent': 'Mozilla/5.0 CEOAssistant'})
    with urllib.request.urlopen(req, timeout=8) as r:
        raiz = ET.fromstring(r.read())
    items, limite = [], timezone.now() - timedelta(days=dias)
    for it in raiz.iter('item'):
        titulo = (it.findtext('title') or '').strip()
        fuente = (it.findtext('source') or '').strip() or 'Google Noticias'
        if titulo.endswith(' - ' + fuente):
            titulo = titulo[: -len(fuente) - 3]
        try:
            f = parsedate_to_datetime(it.findtext('pubDate'))
        except Exception:
            continue
        if f < limite:
            continue
        items.append({'titulo': titulo, 'fuente': fuente, 'fecha': timezone.localtime(f), 'url': (it.findtext('link') or '').strip()})
        if len(items) >= 8:
            break
    return items


def relevantes(pregunta, items):
    """Solo los titulares que hablan de lo que se preguntó: comparten alguna palabra importante de la pregunta."""
    claves = [w for w in re.sub(r'[^a-z0-9ñ ]', ' ', sin_tildes(pregunta.lower())).split() if w not in VACIAS and len(w) > 3 and w not in GENERICAS]
    if not claves:
        return items
    raiz = lambda w: w[:max(4, len(w) - 2)]
    return [x for x in items if any(raiz(c) in sin_tildes(x['titulo'].lower()) for c in claves)]


NO_ENCONTRE = re.compile(r'no (encontre|encontr[eé]|hay|tengo|vi)\b.{0,40}(informacion|noticias?|datos?|nada)|no (lo )?s[eé]\b', re.I)


def wikipedia(pregunta):
    """Busca en Wikipedia en español el tema de la pregunta y devuelve su resumen (copiado de AcompañApp)."""
    tema = re.sub(r'.*?\b(quien es|quien fue|quienes son|quienes fueron|que es|que fue|que son|que significa|que quiere decir|donde queda|'
                  r'en que pais queda|en que pais esta|cuando nacio|cuando murio|de donde es)\b', '', sin_tildes(pregunta.lower())).strip(' ?¿.')
    tema = re.sub(r'^(el|la|los|las|un|una|lo)\s+', '', tema)
    if len(tema) < 3:
        return None
    try:
        r = _leer_web(f'https://es.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(tema)}&srlimit=1&format=json')
        res = r.get('query', {}).get('search', [])
        if not res:
            return None
        titulo = res[0]['title']
        j = _leer_web('https://es.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(titulo.replace(' ', '_')))
        texto = (j.get('extract') or '').strip()
        if not texto or j.get('type') == 'disambiguation':
            return None
        url = (j.get('content_urls') or {}).get('desktop', {}).get('page', '')
        return {'titulo': titulo, 'texto': texto[:1500], 'url': url}
    except Exception as e:
        log.info('Sin Wikipedia: %s', e)
        return None


RELLENO_P = set(('como que cual cuales cuando donde quien quienes es son era fue sera esta estan el la los las un una unos unas de del al a en por para con sin '
                 'se me mi mis tu tus su sus lo le les nos y o u hay dime dame decir quiero quisiera saber puedes puede podria favor porfa '
                 'oye hola sabes sabe yo eso esto esa ese este muy mas ya pues entonces bueno busca buscame').split())


def bolsa_de(texto):
    """Las palabras importantes, en orden (como en AcompañApp): la misma pregunta dicha de otra forma da lo mismo."""
    t = re.sub(r'[^a-z0-9ñ ]', ' ', sin_tildes((texto or '').lower()))
    raiz = lambda w: (w[:-2] if len(w) > 5 and w.endswith('es') else w[:-1] if len(w) > 4 and w.endswith('s') else w)[:7]
    return ' '.join(sorted({raiz(w) for w in t.split() if len(w) >= 3 and w not in RELLENO_P}))


def _de_memoria(pregunta):
    """Si alguien ya hizo esta misma pregunta general en los últimos 30 días (y no es de actualidad), se reutiliza."""
    from .models import LlamadaIA
    bolsa = bolsa_de(pregunta)
    if len(bolsa) < 6:
        return None
    for q in LlamadaIA.objects.filter(fuente__in=['ia', 'wikipedia'], valida=True, creada__gte=timezone.now() - timedelta(days=30))[:500]:
        if bolsa_de(q.enviado) == bolsa and q.respuesta and not q.respuesta.startswith('No lo sé'):
            return q.respuesta
    return None


def _limpiar(t):
    t = re.sub(r'[*_#`>]+', '', t or '')
    t = re.sub(r'https?://\S+', '', t)
    return '\n'.join(' '.join(l.split()) for l in t.splitlines() if l.strip())[:3000]


def _ciudad(usuario, t):
    from .clima import CIUDADES, ZONA_CIUDAD
    for clave, (nombre, *_r) in CIUDADES.items():
        if sin_tildes(nombre.lower()) in t:
            return clave
    return ZONA_CIUDAD.get(usuario.zona_horaria, 'bogota')


def responder(usuario, frase):
    """Devuelve {'accion': 'consultar', 'respuesta', 'fuente', 'fuente_texto', 'enlaces'}; deja la consulta en el registro de la IA."""
    from .models import LlamadaIA
    pregunta = _sin_datos_personales(usuario, frase.strip())[:300]
    t = sin_tildes(pregunta.lower())
    ahora = timezone.localtime()
    ia.uso.tokens, ia.uso.modelo = 0, ''
    enlaces, fuente, texto = [], 'ia', ''

    def salida(texto, fuente, valida=True):
        LlamadaIA.objects.create(usuario=usuario, enviado=pregunta, respuesta=texto[:4000], valida=valida, fuente=fuente,
                                 modelo=getattr(ia.uso, 'modelo', '') or '', tokens=getattr(ia.uso, 'tokens', 0) or 0)
        return {'accion': 'consultar', 'respuesta': texto, 'items': [], 'enlaces': enlaces, 'fuente': fuente,
                'fuente_texto': FUENTES.get(fuente, ''), 'conocimiento': True}

    # 1) Fuentes exactas, sin IA ni cupo
    r_ = reloj(usuario, t)
    if r_:
        return salida(r_, 'reloj')
    from . import fuentes
    from . import divisas
    from .pais import de as pais_de
    for fn, f in ((lambda q: divisas.responder(q, pais_de(usuario)), 'divisas'), (fuentes.responder_festivo, 'festivos'), (fuentes.significado, 'diccionario'), (fuentes.dato_exacto, 'wikidata')):
        try:
            r = fn(pregunta)
        except Exception as e:
            log.info('Fuente %s falló: %s', f, e)
            r = None
        if r:
            return salida(r, f)
    if CLIMA.search(t):
        from .clima import clima
        c = clima(_ciudad(usuario, t), 'noche' if re.search(r'\bmanana\b', t) else 'manana')
        return salida(c['texto'] if c else 'No pude ver el clima en este momento. Intenta en un rato.', 'clima' if c else 'error', bool(c))

    salud = bool(SALUD.search(t))
    if not salud and not ACTUALIDAD.search(t):
        previa = _de_memoria(pregunta)
        if previa:
            return salida(previa, 'memoria')
    if LlamadaIA.usos_hoy(usuario) >= settings.IA_POR_DIA:
        return {'accion': 'consultar', 'respuesta': 'Por hoy ya usé mucho la inteligencia artificial. Mañana te respondo más preguntas.', 'items': [],
                'conocimiento': True, 'fuente': 'limite'}

    from .pais import de as pais_de
    p_ = pais_de(usuario)
    pais = p_.nombre
    sistema = REGLAS.format(pais=pais, fecha=f'{ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}', hora=ahora.strftime('%H:%M'))
    try:
        if salud:
            # De salud solo se lee Wikipedia tal cual (no sale a la IA)
            resumen = SABER.search(t) and wikipedia(pregunta)
            if resumen:
                enlaces = [{'titulo': resumen['titulo'] + ' · Wikipedia', 'url': resumen['url']}] if resumen.get('url') else []
                frases = re.split(r'(?<=[.!?])\s+', resumen['texto'])
                return salida('Según Wikipedia: ' + ' '.join(frases[:3]) + ' Para tu caso, consúltalo con tu médico.', 'wikipedia')
            return salida('Eso es mejor hablarlo con tu médico. No doy consejos de salud ni de medicamentos.', 'salud')
        if ACTUALIDAD.search(t):
            try:
                items = titulares(pregunta + (' ' + sin_tildes(pais.lower()) if DINERO.search(t) and sin_tildes(pais.lower()) not in t else ''), pais=p_)
            except Exception as e:
                log.info('Sin titulares: %s', e)
                items = []
            items = relevantes(pregunta, items)
            if items:
                fuente = 'noticias'
                enlaces = [{'titulo': f"{x['fuente']}: {x['titulo']}", 'url': x['url']} for x in items[:3] if x.get('url')]
                lista = '\n'.join(f"- {x['fecha'].strftime('%d/%m %H:%M')} · {x['fuente']} · {x['titulo']}" for x in items)
                try:
                    texto = ia._groq([{'role': 'system', 'content': sistema + REGLAS_NOTICIAS.format(titulares=lista, pais=pais)}, {'role': 'user', 'content': pregunta}])
                except Exception as e:  # sin IA, igual te cuenta lo que dicen las noticias
                    log.warning('IA no resumió las noticias (%s); se leen los titulares', e)
                    texto = 'Encontré esto en las noticias. ' + ' '.join(f"Según {x['fuente']}: {x['titulo'].rstrip('.')}." for x in items[:2])
            else:
                fuente = 'sin_noticias'
                sistema += ('\nNo encontraste noticias recientes sobre esta pregunta. Si es sobre algo que está pasando (partidos, resultados, precios, noticias), '
                            'di que no encontraste esa información en las noticias recientes y que lo confirme en una fuente actual.')
                texto = ia._groq([{'role': 'system', 'content': sistema}, {'role': 'user', 'content': pregunta}])
        elif SABER.search(t) and (resumen := wikipedia(pregunta)):
            fuente = 'wikipedia'
            enlaces = [{'titulo': resumen['titulo'] + ' · Wikipedia', 'url': resumen['url']}] if resumen.get('url') else []
            try:
                texto = ia._groq([{'role': 'system', 'content': sistema + REGLAS_WIKI.format(titulo=resumen['titulo'], resumen=resumen['texto'])},
                                  {'role': 'user', 'content': pregunta}])
            except Exception as e:
                log.warning('IA no resumió Wikipedia (%s); se lee el resumen', e)
                texto = 'Según Wikipedia: ' + ' '.join(re.split(r'(?<=[.!?])\s+', resumen['texto'])[:2])
        else:
            texto = ia._groq([{'role': 'system', 'content': sistema}, {'role': 'user', 'content': pregunta}])
        texto = _limpiar(texto) or 'No lo sé con seguridad.'
        if fuente == 'noticias' and NO_ENCONTRE.search(texto[:120]):
            # Si no encontró la respuesta, no se muestran titulares sueltos que no la contestan
            fuente, enlaces = 'sin_noticias', []
    except Exception as e:
        log.warning('IA no respondió: %s', e)
        return salida('En este momento no pude buscar la respuesta. Intenta en un rato.', 'error', False)
    return salida(texto, fuente)
