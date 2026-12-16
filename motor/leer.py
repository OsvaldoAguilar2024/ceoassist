"""'Léeme esto': la persona toma una foto (etiqueta, factura, carta, menú, letra pequeña) y MiAliada se la lee en voz alta.
Copiado de AcompañApp (nucleo/leer.py). La foto se manda a la IA de Groq solo para leerla; no se guarda."""
import base64
import json
import logging
import re
import time
import urllib.error
from datetime import date

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import factura

log = logging.getLogger(__name__)
MAX_BYTES = 4 * 1024 * 1024
# Los que leen imágenes en Groq. Scout (retirado 17 jul 2026) y Maverick (9 mar 2026) ya no existen (console.groq.com/docs/deprecations);
# hoy solo queda qwen3.8-27b, en vista previa (puede salir con poco aviso). Si desaparece, _modelo() busca otro con visión en /models.
VISION = ['qwen/qwen3.8-27b']

INSTRUCCIONES = """Eres el lector de MiAliada. Un usuario en Colombia te muestra una foto de algo que le cuesta leer (letra pequeña).
Responde en español, en texto plano para leer en voz alta: sin asteriscos, sin viñetas, sin markdown. Trátalo de tú.
Empieza SIEMPRE, sin excepción, con líneas de control (no se leen en voz alta), una por línea, y después una línea en blanco y la lectura:
TIPO: escribe exactamente una de estas palabras: compra, cobro, lista, medicamento, lugar, documento u otro
- Una factura de restaurante (con mesa, mesero o propina) es compra aunque diga "factura de venta".
- compra = comprobante de algo que YA se pagó: tirilla o factura de venta de un supermercado, tienda, restaurante, café, droguería, gasolinera.
- cobro = factura que todavía hay que pagar (luz, agua, gas, internet, cuota, impuesto) con fecha límite.
- lista = lista escrita a mano. medicamento = caja o frasco. lugar = captura de pantalla (Instagram, TikTok, Maps, una página) de un restaurante, café, bar, hotel, tienda, plan o evento que se quiere recordar. documento = papel que la persona querría guardar: cédula, pasaporte, licencia, tarjeta de propiedad, SOAT, garantía, certificado, fórmula médica o resultado de examen, escritura, contrato. otro = carta, menú, etiqueta, aviso, cualquier otro papel.
Solo si el TIPO es compra, agrega estas líneas:
TOTAL: solo dígitos del total pagado, sin puntos ni símbolos (ejemplo: 131900)
COMERCIO: nombre del establecimiento
CATEGORIA: mercado (supermercado, tienda, plaza, panadería) o restaurante (restaurante, café, comida preparada, domicilio de comida) u otro
FECHA: AAAA-MM-DD si se ve; si no, déjala vacía
ITEMS: el número que dice la tirilla en «TOTAL ITEMS» (solo dígitos; vacío si no se ve)
PRODUCTOS: los productos comprados, separados por comas, sin precios ni cantidades (vacío si no se leen). Solo los renglones que de verdad se vean impresos, cada uno UNA sola vez, máximo 60. Si la tirilla es larga y no alcanzas, para ahí; NUNCA completes con productos que imagines.
Si el TIPO es cobro, agrega:
TOTAL: solo dígitos del valor a pagar, sin puntos ni símbolos (vacío si no se ve)
COMERCIO: la empresa que cobra (por ejemplo: Enel, Acueducto, Vanti)
FECHA_LIMITE: AAAA-MM-DD de la fecha límite de pago; vacía si no se ve
Si el TIPO es documento, escribe SOLO estas dos líneas más y, después de la línea en blanco, una sola frase corta que diga qué documento es.
Privacidad: NO copies números, nombres, direcciones ni ningún dato personal, ni en las líneas ni en la frase.
TITULO: nombre corto para guardarlo (ejemplos: Cédula, Garantía nevera Haceb, Fórmula médica)
ARCHIVO: documentos (cédula, pasaporte, licencia, contratos, certificados) o recibos (garantías, facturas importantes, manuales) o recetas (fórmulas y exámenes médicos) u otros
Primero di en una frase qué es (por ejemplo: "Es una factura de la luz."). Luego lee lo importante tal como aparece:
- Medicamento: nombre, concentración, cómo se toma y advertencias. Nunca cambies ni sugieras dosis.
- Factura o recibo: de qué empresa, el valor (total pagado o a pagar) y, si es un cobro, la fecha límite de pago. En una tirilla de compra di el comercio, los productos y el total.
- Carta, mensaje, contrato o aviso: léelo completo.
- Menú: los platos con sus precios.
- Lista escrita a mano (de mercado, de compras): empieza con "Es una lista de mercado." (o de lo que sea) y luego di solo los productos, separados por comas, sin repetir el título.
No inventes nada que no se vea. Si una parte no se lee bien, dilo. Si no hay texto, describe la imagen en una o dos frases."""


GUIA_TIRILLA = 'No pude leer bien la tirilla. Estírala sobre una mesa, acércate para que ocupe todo el ancho de la foto y con buena luz. Si es muy larga, tómala en dos fotos: arriba y abajo.'


def _modelo(clave):
    from .ia import _pedir
    ids = cache.get('groq-modelos-vision')
    if ids is None:
        ids = [m['id'] for m in _pedir('https://api.groq.com/openai/v1/models', clave).get('data', []) if m.get('active', True)]
        cache.set('groq-modelos-vision', ids, 6 * 3600)
    for m in VISION:
        if m in ids:
            return m
    otro = next((i for i in ids if re.search(r'llama-4|vision|-vl|qwen3\.[6-9]|muse', i)), None)
    if not otro:
        log.warning('Groq no tiene modelos que lean imágenes. Disponibles: %s', ', '.join(ids))
        raise RuntimeError('sin_modelo_vision')
    return otro


def _cuerpo_429(e):
    """Texto del error de Groq (se lee una sola vez) para saber CUÁL límite se activó."""
    try:
        return e.read()[:600].decode('utf-8', 'replace')
    except Exception:
        return ''


def _mensaje_429(cuerpo):
    """Groq tiene límites distintos: por día, por minuto, o pedido demasiado grande. Cada uno pide algo distinto a la persona."""
    c = cuerpo.lower()
    if 'per day' in c or '(tpd)' in c or '(rpd)' in c:
        return 'Hoy ya leí muchas fotos. Mañana te leo más.'
    if 'request too large' in c:
        return 'Esta foto es muy larga para leerla de una vez. Tómala por partes, un pedazo a la vez.'
    return 'Estoy leyendo muchas cosas a la vez. Espera un minuto y vuelve a tomar la foto.'


def _espera(cuerpo):
    m = re.search(r'try again in (\d+(?:\.\d+)?)s', cuerpo)
    return float(m.group(1)) if m else None


def _clase(control, gasto, lista):
    """Qué parece la foto, para que la pantalla pida confirmación: compra | cobro | duda | lista | medicamento | lugar | otro."""
    if gasto:
        return gasto['tipo']
    t = (control.get('TIPO') or '').strip().lower()
    if t.startswith('lugar'):
        return 'lugar'
    if t.startswith('medic'):
        return 'medicamento'
    if lista or t.startswith('lista'):
        return 'lista'
    return 'otro'


@login_required
@require_POST
def leer(request):
    from .ia import URL, _log_error, _pedir
    from .models import LlamadaIA
    u = request.user
    tipo = (request.content_type or '').split(';')[0].strip().lower()
    datos = request.body
    if not tipo.startswith('image/') or not datos or len(datos) > MAX_BYTES:
        return JsonResponse({'error': 'No pude recibir la foto. Intenta tomarla otra vez.'}, status=400)
    # Mismo cupo diario que la IA de respaldo (cada foto cuenta como una llamada)
    if LlamadaIA.usos_hoy(u) >= settings.IA_POR_DIA:
        return JsonResponse({'error': 'Hoy ya usé mucho la inteligencia artificial. Mañana te leo más fotos.'}, status=429)
    clave = getattr(settings, 'GROQ_API_KEY', '')
    if not clave:
        return JsonResponse({'error': 'El lector no está disponible en este momento.'}, status=503)
    imagen = f'data:{tipo};base64,{base64.b64encode(datos).decode()}'
    # «Solo léemela» en un documento: la persona pidió expresamente que se lea completo. Sin esto, un documento solo se identifica (sin copiar sus datos).
    completo = request.GET.get('leer') == '1'
    franja = request.GET.get('franja') == '1'  # un pedazo de una tirilla larga (la pantalla la corta en franjas): solo líneas de control, sin lectura
    parte = franja or request.GET.get('parte') == '1'  # segunda (o tercera) foto de una tirilla larga: solo se devuelven sus productos y su total
    instrucciones = INSTRUCCIONES + ('\nEsta foto es solo UN PEDAZO de una tirilla larga: el TIPO es compra. Escribe solo las líneas de control (COMERCIO, FECHA, ITEMS y TOTAL solo si se ven en este pedazo; PRODUCTOS con los renglones de ESTE pedazo) y después una línea en blanco y la palabra OK. Nada más.' if franja else '') + ('\nLa persona pidió que le leas este papel completo: el TIPO es otro (nunca documento) y léelo entero.' if completo else '')
    mensajes = [{'role': 'system', 'content': instrucciones},
                {'role': 'user', 'content': [{'type': 'text', 'text': 'Léeme esto, por favor.'},
                                             {'type': 'image_url', 'image_url': {'url': imagen}}]}]
    try:
        for intento in range(2):
            modelo = _modelo(clave)
            # Groq gratis: máximo 1000 tokens de salida por minuto. Pedir 1200 hacía que se rechazara TODA foto (error 429 «Request too large»).
            pide = {'model': modelo, 'messages': mensajes, 'temperature': 0, 'max_tokens': 900}
            if 'qwen3' in modelo:
                pide['reasoning_effort'] = 'none'  # que lea, sin "pensar" antes
            try:
                j = _pedir(URL, clave, json.dumps(pide).encode())
                break
            except urllib.error.HTTPError as e:
                if e.code in (400, 404) and not intento:  # modelo retirado o no disponible: se olvida la lista guardada y se busca otro
                    log.warning('Modelo de visión %s no disponible (%s); se vuelve a buscar uno en /models', modelo, e.code)
                    cache.delete('groq-modelos-vision')
                    continue
                if e.code == 429 and not intento:  # límite por minuto: si la espera es corta, se reintenta una vez
                    cuerpo = _cuerpo_429(e)
                    espera = _espera(cuerpo)
                    if espera is not None and espera <= 6 and 'per day' not in cuerpo.lower() and 'request too large' not in cuerpo.lower():
                        log.warning('Groq 429 por minuto; se reintenta en %ss: %s', espera, cuerpo[:200])
                        time.sleep(espera + 0.5)
                        continue
                    e.cuerpo = cuerpo
                raise
        cortada = (j['choices'][0].get('finish_reason') or '') == 'length'
        tokens = int((j.get('usage') or {}).get('total_tokens') or 0)
        texto = re.sub(r'<think>.*?</think>', '', j['choices'][0]['message']['content'] or '', flags=re.S).strip()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            cuerpo = getattr(e, 'cuerpo', None) or _cuerpo_429(e)
            log.warning('Groq respondió 429 (foto): %s', cuerpo[:300])
            return JsonResponse({'error': _mensaje_429(cuerpo)}, status=429)
        _log_error(e)
        return JsonResponse({'error': 'No pude leer la foto en este momento. Intenta en un rato.'}, status=502)
    except Exception as e:
        log.warning('Léeme esto falló: %s', e)
        return JsonResponse({'error': 'No pude leer la foto en este momento. Intenta en un rato.'}, status=502)
    control, texto = factura.separar(re.sub(r'[*#_`]+', '', texto).strip())
    if not completo and (control.get('TIPO') or '').strip().lower().startswith('document'):
        # Un documento (cédula, garantía…) solo se identifica: no se devuelve ni se guarda lo que dice, para no regar datos personales.
        LlamadaIA.objects.create(usuario=u, enviado='📷 Léeme esta foto', respuesta='📄 Documento (el texto no se guarda)', valida=True, fuente='foto', modelo=modelo, tokens=tokens)
        cat = (control.get('ARCHIVO') or '').strip().lower()
        cat = next((k for k in ('documentos', 'recibos', 'recetas', 'otros') if cat.startswith(k[:5])), 'documentos')
        titulo = re.sub(r'\s+', ' ', control.get('TITULO') or '').strip(' .,;:-')[:80] or 'Documento'
        return JsonResponse({'texto': '', 'lista': None, 'gasto': None, 'clase': 'documento', 'archivo': {'titulo': titulo, 'categoria': cat}})
    productos, sospechosa = factura.lista_productos(control, cortada)
    if sospechosa and not completo:
        # La IA se pasó leyendo una tirilla larga (lista enorme, repetida o cortada): no se guarda ni se compara nada con eso.
        log.warning('Léeme esto: lectura sospechosa de tirilla (usuario %s, %s productos, cortada=%s); no se usa', u.pk, len(productos), cortada)
        LlamadaIA.objects.create(usuario=u, enviado='📷 Léeme esta foto', respuesta='⚠️ Tirilla larga: lectura descartada (%s productos)' % len(productos), valida=False, fuente='foto', modelo=modelo, tokens=tokens)
        return JsonResponse({'error': GUIA_TIRILLA, 'larga': True, 'franjas': not franja}, status=422)
    ok, esperados = factura.validar_items(control, productos)
    if not ok and not completo and not franja:
        log.warning('Léeme esto: la tirilla dice %s ítems y se leyeron %s (usuario %s)', esperados, len(productos), u.pk)
        return JsonResponse({'error': f'Solo alcancé a leer {len(productos)} de los {esperados} ítems de la tirilla. ' + GUIA_TIRILLA, 'larga': True, 'franjas': True}, status=422)
    if parte:
        total = factura.monto(control.get('TOTAL'))
        LlamadaIA.objects.create(usuario=u, enviado='📷 Otra parte de la tirilla', respuesta=texto[:4000], valida=True, fuente='foto', modelo=modelo, tokens=tokens)
        from asistente.dinero import formato
        return JsonResponse({'texto': texto, 'productos': productos, 'total': int(total) if total else None, 'total_texto': formato(total, u.moneda) if total else '',
                             'control': {k: control.get(k) or '' for k in ('COMERCIO', 'CATEGORIA', 'FECHA', 'ITEMS', 'TOTAL')}})
    texto = texto or 'No alcancé a ver texto en la foto. Tómala más cerca y con buena luz.'
    log.info('Léeme esto: usuario %s, foto de %s KB, %s caracteres leídos con %s', u.pk, len(datos) // 1024, len(texto), modelo)
    # Queda en el registro de llamadas a la IA (la foto no se guarda, solo el texto leído)
    LlamadaIA.objects.create(usuario=u, enviado='📷 Léeme esta foto', respuesta=texto[:4000], valida=True, fuente='foto', modelo=modelo, tokens=tokens)
    return JsonResponse(_armar(u, control, productos, texto))


@login_required
@require_POST
def juntar(request):
    """Tirilla leída en franjas: la pantalla manda lo que dijo cada franja y aquí se junta, se valida contra «TOTAL ITEMS» y se arma la respuesta de siempre (gasto, lista, cierre)."""
    try:
        d = json.loads(request.body or b'{}')
    except ValueError:
        d = {}
    u = request.user
    control = {k: str((d.get('control') or {}).get(k) or '')[:120] for k in ('COMERCIO', 'CATEGORIA', 'FECHA', 'ITEMS', 'TOTAL')}
    control['TIPO'] = 'compra'
    vistos, crudos = set(), []
    for p in (d.get('productos') or [])[:300]:
        p = re.sub(r'\s+', ' ', str(p)).strip(' .;:-•')
        if p and len(p) <= 40 and factura._clave(p) not in vistos:
            vistos.add(factura._clave(p))
            crudos.append(p)
    control['PRODUCTOS'] = ', '.join(crudos)
    productos, sospechosa = factura.lista_productos(control)
    ok, esperados = factura.validar_items(control, productos)
    if sospechosa or len(productos) < 3:
        log.warning('Tirilla en franjas descartada (usuario %s): %s productos, esperados %s, sospechosa=%s', u.pk, len(productos), esperados, sospechosa)
        falto = f'Solo alcancé a leer {len(productos)} de los {esperados} ítems de la tirilla. ' if esperados and len(productos) < esperados else ''
        return JsonResponse({'error': falto + GUIA_TIRILLA, 'larga': True}, status=422)
    if not ok and esperados and len(productos) > esperados * 1.3 + 2:  # se pasó de lo que dice la tirilla: inventó
        log.warning('Tirilla en franjas con demasiados ítems (usuario %s): %s, esperados %s', u.pk, len(productos), esperados)
        return JsonResponse({'error': GUIA_TIRILLA, 'larga': True}, status=422)
    texto = 'Es una tirilla de ' + (control['COMERCIO'] or 'compra') + '. Productos: ' + ', '.join(productos) + '.'
    r = _armar(u, control, productos, texto)
    # Lectura incompleta: no se descarta; se ofrece lo leído con el aviso «leí N de 41» y la opción de agregar otra foto.
    r['parcial'] = {'leidos': len(productos), 'esperados': esperados} if esperados and len(productos) < esperados * 0.9 else None
    return JsonResponse(r)


def _armar(u, control, productos, texto):
    """De lo leído (líneas de control + productos + texto) a lo que muestra la pantalla: gasto, lista, cierre y clase."""
    from asistente.conceptos import OPCIONES
    from organizar.models import zona
    from asistente.dinero import formato
    from asistente.listas_voz import desde_lectura
    gasto = factura.propuesta(u, control, timezone.localdate(timezone.now(), zona(u)), texto)
    cierre = None
    if gasto and gasto['tipo'] in ('compra', 'duda') and gasto['concepto'] != 'restaurantes':  # con una lista de mercado abierta: se compara la compra contra la lista
        from . import cierre as _cierre
        cierre = _cierre.propuesta(u, productos)
        if cierre and gasto['concepto'] != 'mercado':
            # La lectura no dijo si era mercado (en franjas casi nunca se ve el encabezado): si lo leído coincide con la lista de mercado de la persona, lo es.
            if cierre['compro']:
                from asistente import conceptos as cpt
                gasto['concepto'], gasto['concepto_nombre'] = 'mercado', cpt.nombre('mercado')
            else:
                cierre = None
    if gasto:  # el comprobante de algo ya pagado: la pantalla lo guarda como gasto pagado y avisa con «Deshacer»
        gasto['monto_texto'] = formato(gasto['monto'], u.moneda) if gasto['monto'] else ''
        gasto['limite_texto'] = gasto.get('fecha_limite') and date.fromisoformat(gasto['fecha_limite']).strftime('%d/%m/%Y')
        gasto['conceptos'] = OPCIONES
    lista = desde_lectura(u, texto) or (desde_lectura(u, factura.productos(control)) if gasto and gasto['tipo'] in ('compra', 'duda') and gasto['concepto'] == 'mercado' else None)
    return ({'texto': texto, 'lista': lista, 'gasto': gasto, 'cierre': cierre, 'productos': productos if gasto and gasto['tipo'] in ('compra', 'duda') and gasto['concepto'] == 'mercado' else [], 'clase': 'cierre' if cierre else _clase(control, gasto, lista)})


LUGAR = """Eres el asistente de MiAliada. Te muestran una captura de pantalla (casi siempre de Instagram, TikTok, Google Maps o una página web)
de un lugar que la persona quiere recordar: un restaurante, café, bar, hotel, tienda, plan o evento en Colombia.
Responde SOLO un objeto JSON con estas claves (cadena vacía si no se ve; no inventes):
{"nombre": "", "categoria": "restaurante|viaje|evento|compra|otro", "direccion": "", "ciudad": "", "instagram": "@cuenta o vacío",
 "web": "url completa si se ve", "telefono": "", "resumen": "una frase de qué es y qué se ve (platos, precios, horario, fecha del evento)"}"""


@login_required
@require_POST
def lugar(request):
    """'Recuérdame este restaurante': la persona sube la captura de Instagram y la IA saca nombre, dirección y link.
    Devuelve un borrador para confirmar; no guarda nada todavía. La foto no se guarda."""
    from .ia import URL, _log_error, _pedir
    from .models import LlamadaIA
    u = request.user
    tipo = (request.content_type or '').split(';')[0].strip().lower()
    datos = request.body
    if not tipo.startswith('image/') or not datos or len(datos) > MAX_BYTES:
        return JsonResponse({'error': 'No pude recibir la captura. Intenta otra vez.'}, status=400)
    if LlamadaIA.usos_hoy(u) >= settings.IA_POR_DIA:
        return JsonResponse({'error': 'Hoy ya usé mucho la inteligencia artificial. Mañana leo más capturas.'}, status=429)
    clave = getattr(settings, 'GROQ_API_KEY', '')
    if not clave:
        return JsonResponse({'error': 'Esta función no está disponible en este momento.'}, status=503)
    imagen = f'data:{tipo};base64,{base64.b64encode(datos).decode()}'
    mensajes = [{'role': 'system', 'content': LUGAR},
                {'role': 'user', 'content': [{'type': 'text', 'text': '¿Qué lugar es este?'}, {'type': 'image_url', 'image_url': {'url': imagen}}]}]
    try:
        modelo = _modelo(clave)
        pide = {'model': modelo, 'messages': mensajes, 'temperature': 0, 'max_tokens': 500}
        if 'qwen3' in modelo:
            pide['reasoning_effort'] = 'none'
        j = _pedir(URL, clave, json.dumps(pide).encode())
        tokens = int((j.get('usage') or {}).get('total_tokens') or 0)
        crudo = re.sub(r'<think>.*?</think>', '', j['choices'][0]['message']['content'] or '', flags=re.S)
        m = re.search(r'\{.*\}', crudo, flags=re.S)
        d = json.loads(m.group(0)) if m else {}
    except urllib.error.HTTPError as e:
        _log_error(e)
        return JsonResponse({'error': 'No pude leer la captura en este momento. Intenta en un rato.'}, status=502)
    except Exception as e:
        log.warning('Lugar desde captura falló: %s', e)
        return JsonResponse({'error': 'No pude leer la captura en este momento. Intenta en un rato.'}, status=502)
    limpio = {k: str(d.get(k) or '').strip()[:200] for k in ('nombre', 'categoria', 'direccion', 'ciudad', 'instagram', 'web', 'telefono', 'resumen')}
    if limpio['categoria'] not in ('restaurante', 'viaje', 'evento', 'compra', 'otro'):
        limpio['categoria'] = 'otro'
    if limpio['web'] and not re.match(r'https?://', limpio['web']):
        limpio['web'] = 'https://' + limpio['web'].lstrip('/')
    LlamadaIA.objects.create(usuario=u, fuente='lugar', enviado='📷 Captura de un lugar', respuesta=json.dumps(limpio, ensure_ascii=False)[:4000],
                             valida=bool(limpio['nombre']), modelo=modelo, tokens=tokens)
    if not limpio['nombre']:
        return JsonResponse({'error': 'No alcancé a ver el nombre del lugar en la captura. Prueba con una donde se vea el nombre o la cuenta.'}, status=422)
    return JsonResponse({'lugar': limpio})
