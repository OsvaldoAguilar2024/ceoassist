"""Mis finanzas: concepto de cada pago, tablero del mes, Fondos y avisos de presupuesto."""
import calendar
import logging
import re
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings

from asistente import conceptos as cpt
from asistente.dinero import formato
from asistente.normalizar import sin_tildes

from .agenda import ocurrencias, rango_dias
from .models import Bolsillo, ReglaConcepto

log = logging.getLogger('ceo.finanzas')


def reglas(usuario):
    return list(ReglaConcepto.objects.filter(usuario=usuario).values_list('clave', 'concepto'))


def concepto_para(usuario, titulo, reglas_=None):
    """Concepto de un pago: lo aprendido de la persona y las palabras clave. '' si no se sabe."""
    return cpt.inferir(titulo, reglas(usuario) if reglas_ is None else reglas_)


def concepto_de(r, reglas_=None):
    """El concepto guardado, o el que se infiere si el pago es viejo y no lo tiene. Nunca vacío."""
    return r.concepto or concepto_para(r.usuario, r.titulo, reglas_) or 'otros'


def aprender(usuario, titulo, concepto):
    """La persona corrigió el concepto: queda como regla para los pagos que se llamen parecido."""
    clave = cpt.clave_de(titulo)
    if clave and concepto in cpt.CONCEPTOS:
        ReglaConcepto.objects.update_or_create(usuario=usuario, clave=clave, defaults={'concepto': concepto})


# ---------- Tablero del mes ----------

def mes_de(texto, hoy):
    try:
        a, m = (int(x) for x in (texto or '').split('-'))
        return date(a, m, 1)
    except (ValueError, TypeError):
        return hoy.replace(day=1)


def tablero_mes(usuario, primero):
    """Pagado y pendiente de cada concepto en el mes. Cada fila: pagado, pendiente, total y su parte del total."""
    dias = calendar.monthrange(primero.year, primero.month)[1]
    ini, fin = rango_dias(usuario, primero, dias)
    rg = reglas(usuario)
    filas, total_pagado, total_pend, sin_monto = {}, Decimal(0), Decimal(0), 0
    n = 0
    for x in ocurrencias(usuario, ini, fin, tipos=['pago']):
        n += 1
        clave = concepto_de(x['registro'], rg)
        f = filas.setdefault(clave, {'clave': clave, 'nombre': cpt.nombre(clave), 'emoji': cpt.emoji(clave), 'pagado': Decimal(0), 'pendiente': Decimal(0), 'n': 0})
        monto = x['monto'] or Decimal(0)
        if not x['monto']:
            sin_monto += 1
        f['n'] += 1
        if x['hecho']:
            f['pagado'] += monto
            total_pagado += monto
        else:
            f['pendiente'] += monto
            total_pend += monto
    lista = sorted(filas.values(), key=lambda f: -(f['pagado'] + f['pendiente']))
    mayor = max([f['pagado'] + f['pendiente'] for f in lista] or [Decimal(1)]) or Decimal(1)
    for f in lista:
        tot = f['pagado'] + f['pendiente']
        f['total'] = tot
        f['ancho'] = max(4, int(tot * 100 / mayor)) if tot else 0
        f['ancho_pagado'] = int(f['pagado'] * 100 / tot) if tot else 0
        for k in ('pagado', 'pendiente', 'total'):
            f[k + '_texto'] = formato(f[k], usuario.moneda)
    return {'filas': lista, 'n': n, 'sin_monto': sin_monto,
            'pagado': total_pagado, 'pendiente': total_pend, 'total': total_pagado + total_pend,
            'pagado_texto': formato(total_pagado, usuario.moneda), 'pendiente_texto': formato(total_pend, usuario.moneda),
            'total_texto': formato(total_pagado + total_pend, usuario.moneda),
            'pct_pagado': int(total_pagado * 100 / (total_pagado + total_pend)) if (total_pagado + total_pend) else 0}


# ---------- Fondos (en código: Bolsillo) ----------

def estado_texto(b):
    m = b.usuario.moneda
    return (f'Llevas {formato(b.gastado, m)} de {formato(b.presupuesto, m)} en {b.nombre} ({b.porcentaje} %). '
            + (f'Te quedan {formato(b.disponible, m)}.' if b.disponible >= 0 else f'Te pasaste por {formato(-b.disponible, m)}.'))


def revisar_bolsillo(b):
    """Avisa (una sola vez) cuando el fondo llega al 80 % y al 100 %. Si baja de nuevo, vuelve a quedar listo para avisar.
    Devuelve el texto del aviso nuevo o ''."""
    if not b:
        return ''
    p, mensaje = b.porcentaje, ''
    m = b.usuario.moneda
    if p >= 100:
        if not b.aviso_100:
            mensaje = f'Se acabó el presupuesto de {b.nombre}: llevas {formato(b.gastado, m)} de {formato(b.presupuesto, m)}.'
            b.aviso_100 = b.aviso_80 = True
    elif p >= 80:
        if not b.aviso_80:
            mensaje = f'Ya gastaste el {p} % de {b.nombre}: te quedan {formato(b.disponible, m)}.'
            b.aviso_80, b.aviso_100 = True, False
        elif b.aviso_100:
            b.aviso_100 = False
    elif b.aviso_80 or b.aviso_100:
        b.aviso_80 = b.aviso_100 = False
    b.save(update_fields=['aviso_80', 'aviso_100'])
    if mensaje:
        try:
            from .avisos import enviar
            enviar(b.usuario, {'titulo': f'Fondo · {b.nombre}', 'texto': mensaje, 'url': f'{settings.PREFIJO}/finanzas/fondos/{b.pk}', 'tag': f'bolsillo-{b.pk}-{p // 20}'})
        except Exception as e:
            log.warning('No se pudo avisar del fondo: %s', e)
    return mensaje


def revisar_de_registro(r):
    return revisar_bolsillo(r.bolsillo) if r.bolsillo_id else ''


# ---------- Voz: "para el fondo de regalos" ----------

def bolsillo_en_frase(usuario, frase):
    """Devuelve (fondo, frase sin esa parte) si la frase nombra uno de sus fondos; si no, (None, frase)."""
    base = sin_tildes(frase)
    for b in sorted(usuario.bolsillos.filter(archivado=False), key=lambda b: -len(b.nombre)):
        nombre = re.escape(sin_tildes(b.nombre))
        m = re.search(r'\s*\b(?:(?:del?|para|en|al|a|con)\s+)?(?:el\s+|mi\s+)?(?:fondo|bolsillo)\s+(?:de\s+|del\s+|de\s+la\s+|de\s+los\s+|para\s+)?' + nombre + r'\b', base)
        if m:
            return b, (frase[:m.start()] + frase[m.end():]).strip(' ,.;')
    return None, frase


def _raiz(w):
    """Singular aproximado para comparar "regalos" con "regalo", "cenas" con "cena"."""
    return w[:-2] if w.endswith('es') and len(w) > 5 else w[:-1] if w.endswith('s') and len(w) > 3 else w


def bolsillo_por_nombre(usuario, texto):
    """El fondo cuyo nombre aparece claro en el texto ("Regalo para mamá" → Regalos). Si dos coinciden o ninguno, None: que la persona elija."""
    pals = {_raiz(w) for w in re.sub(r'[^a-z0-9ñ ]+', ' ', sin_tildes(texto or '')).split()}
    halladas = []
    for b in usuario.bolsillos.filter(archivado=False):
        nombre = [_raiz(w) for w in re.sub(r'[^a-z0-9ñ ]+', ' ', sin_tildes(b.nombre)).split() if w not in ('de', 'del', 'la', 'el', 'los', 'las', 'y')]
        if nombre and all(w in pals for w in nombre):
            halladas.append(b)
    return halladas[0] if len(halladas) == 1 else None


def bolsillo_por_concepto(usuario, concepto):
    """El fondo que se llama como el concepto del gasto (concepto «Restaurantes» → fondo «Restaurante»). Sin fondo o con dos posibles: None.
    Antes un gasto de restaurante solo entraba al fondo si el título nombraba el fondo; la factura o «almuerzo en X» quedaba suelta."""
    from asistente.conceptos import CONCEPTOS
    if concepto not in CONCEPTOS or concepto == 'otros':
        return None
    quitar = ('de', 'del', 'la', 'el', 'los', 'las', 'y', 'en')
    sing = lambda w: w[:-1] if w.endswith('s') and len(w) > 3 else w  # restaurantes → restaurante
    raices = lambda t: {sing(w) for w in re.sub(r'[^a-z0-9ñ ]+', ' ', sin_tildes(t or '').lower()).split() if w not in quitar}
    del_concepto = raices(CONCEPTOS[concepto][0]) | {sing(concepto)}
    halladas = []
    for b in usuario.bolsillos.filter(archivado=False):
        nombre = raices(b.nombre)
        if nombre and nombre <= del_concepto:
            halladas.append(b)
    return halladas[0] if len(halladas) == 1 else None


VENTANA_DUPLICADO = timedelta(minutes=60)


def gasto_repetido(usuario, monto, ahora=None, antes_de=None):
    """¿Ya guardó hace poco un pago por el mismo monto? Pasa cuando dicta el mismo gasto varias veces porque no vio que ya quedó.
    Devuelve {'id', 'titulo', 'hace'} del más reciente, o None. Solo avisa: un taxi igual de caro dos veces es posible."""
    from django.utils import timezone
    try:
        monto = Decimal(str(monto))
    except Exception:
        return None
    if monto <= 0:
        return None
    ahora = ahora or timezone.now()
    q = usuario.registros.filter(tipo='pago', monto=monto, creado__gte=ahora - VENTANA_DUPLICADO)
    if antes_de:
        q = q.filter(creado__lt=antes_de)  # lo guardado en esta misma tanda no cuenta como repetido
    r = q.order_by('-creado').first()
    if not r:
        return None
    minutos = max(0, int((ahora - r.creado).total_seconds() // 60))
    return {'id': r.id, 'titulo': r.titulo, 'hace': 'hace un momento' if minutos < 2 else f'hace {minutos} minutos'}
