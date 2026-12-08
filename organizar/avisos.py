"""Avisos automáticos: cada minuto revisa los registros y manda el aviso al celular a la hora (Web Push).

Copiado de nucleo/avisos.py de AcompañApp: corre dentro del mismo servidor web y solo un proceso trabaja a la vez gracias
a un candado de Postgres (pg_try_advisory_lock). Cambia la fuente: aquí se recorre Registro con su RRULE.
Dos avisos por ocurrencia: el previo (aviso_antes) y el de la hora (los de todo el día, a las 8 a. m.).
"""
import logging
import os
import sys
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections, connection
from django.utils import timezone

log = logging.getLogger('ceo.avisos')

VENTANA = timedelta(minutes=10)  # si el servidor estuvo caído un rato, igual manda lo de los últimos 10 minutos
CANDADO = 727101


def llaves_vapid():
    from motor import webpush
    from motor.models import Ajuste
    if settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY:
        return settings.VAPID_PUBLIC_KEY, settings.VAPID_PRIVATE_KEY
    pub = Ajuste.objects.filter(clave='vapid_publica').first()
    priv = Ajuste.objects.filter(clave='vapid_privada').first()
    if not (pub and priv):
        ll = webpush.generar_llaves()
        pub, _ = Ajuste.objects.update_or_create(clave='vapid_publica', defaults={'valor': ll['publica']})
        priv, _ = Ajuste.objects.update_or_create(clave='vapid_privada', defaults={'valor': ll['privada']})
    return pub.valor, priv.valor


def enviar(usuario, datos):
    """Manda el aviso a los celulares de la persona. Devuelve 'enviado', 'sin_avisos' o 'error'."""
    from motor import webpush
    subs = list(usuario.suscripciones.filter(activa=True))
    if not subs:
        return 'sin_avisos'
    pub, priv = llaves_vapid()
    resultado = 'error'
    for s in subs:
        try:
            estado = webpush.enviar(s.endpoint, s.p256dh, s.auth, datos, pub, priv, settings.VAPID_SUBJECT, ttl=1800)
        except Exception as e:
            log.warning('Aviso no enviado a %s: %s', s, e)
            continue
        if estado in (200, 201, 202):
            resultado = 'enviado'
        elif estado in (404, 410):  # ese navegador ya no recibe avisos
            s.activa = False
            s.save(update_fields=['activa'])
    return resultado


def _mensaje(r, ocurrencia, previo=False):
    from asistente.textos import fecha_texto, hora_texto, minutos_texto, pesos
    from .models import zona
    tz = zona(r.usuario)
    local = timezone.localtime(ocurrencia, tz)
    hoy = timezone.localtime(timezone.now(), tz).date()
    cuando = fecha_texto(local.date(), hoy).capitalize()
    if not r.todo_el_dia:
        cuando += f' a las {hora_texto(local.time())}'
    extra = f' · {pesos(r.monto, r.usuario.moneda)}' if r.monto else ''
    titulo = {'pago': 'Pago', 'cita': 'Cita', 'cumpleanos': 'Cumpleaños', 'medicamento': 'Medicamento'}.get(r.tipo, 'Recordatorio')
    if previo:
        titulo += f' · {minutos_texto(r.aviso_antes).replace(" antes", "")}'
        if r.tipo == 'cumpleanos':
            texto = f'{cuando}: {r.titulo}. ¡Ojo! Ya está cerca. ¿Ya tenemos regalo?'
        else:
            texto = f'{cuando}: {r.titulo}{extra}.'
    else:
        texto = f'{r.titulo}{extra}.' + ('' if r.todo_el_dia else f' {cuando}.')
    tag = f'{r.pk}-{ocurrencia.isoformat()}'
    return {'titulo': titulo, 'texto': texto, 'url': f'{settings.PREFIJO}/?registro={r.pk}', 'tag': ('p-' if previo else '') + tag}


def revisar(ahora=None):
    """Una vuelta: manda los avisos que tocan ahora. Devuelve cuántos mandó."""
    from .models import Aviso, Registro
    ahora = ahora or timezone.now()
    enviados = 0
    registros = (Registro.objects.filter(avisar=True, inicio__isnull=False, hecho_en__isnull=True)
                 .exclude(tipo='dato').select_related('usuario').filter(usuario__suscripciones__activa=True).distinct())
    for r in registros:
        antes = timedelta(minutes=r.aviso_antes or 0)
        # Ocurrencias cuyo aviso previo o de la hora cae en la ventana
        desde = ahora - VENTANA - timedelta(days=1)
        hasta = ahora + antes + timedelta(days=1)
        for oc in r.ocurrencias(desde, hasta):
            a_la_hora = r.momento_aviso(oc)
            momento_previo = a_la_hora - antes if antes else None
            if r.todo_el_dia and antes >= timedelta(days=1):
                momento_previo = a_la_hora - antes  # el día antes a las 8 a. m.
            if momento_previo and ahora - VENTANA < momento_previo <= ahora:
                aviso, _ = Aviso.objects.get_or_create(registro=r, ocurrencia=oc)
                if not aviso.previo and not aviso.hecho:
                    aviso.resultado = enviar(r.usuario, _mensaje(r, oc, previo=True))
                    aviso.previo = ahora
                    aviso.save(update_fields=['previo', 'resultado'])
                    enviados += 1
            if ahora - VENTANA < a_la_hora <= ahora:
                aviso, _ = Aviso.objects.get_or_create(registro=r, ocurrencia=oc)
                if not aviso.enviado and not aviso.hecho:
                    aviso.resultado = enviar(r.usuario, _mensaje(r, oc))
                    aviso.enviado = ahora
                    aviso.save(update_fields=['enviado', 'resultado'])
                    enviados += 1
    return enviados


# ---------- El reloj que corre dentro del servidor (igual que en AcompañApp) ----------
def _tomar_candado():
    if connection.vendor != 'postgresql':
        return True
    with connection.cursor() as c:
        c.execute('SELECT pg_try_advisory_lock(%s)', [CANDADO])
        return c.fetchone()[0]


def _bucle():
    tengo = False
    while True:
        time.sleep(60 - time.time() % 60 + 2)
        try:
            if not tengo:
                close_old_connections()
                tengo = _tomar_candado()
            if tengo:
                n = revisar()
                if n:
                    log.info('Avisos enviados: %s', n)
                if int(time.time() // 60) % 5 == 0:  # cada 5 minutos mira si algún calendario conectado toca actualizarlo (cada 30)
                    from .calendarios import sincronizar_pendientes
                    sincronizar_pendientes()
        except Exception:
            log.exception('Falló la revisión de avisos')
            tengo = False
            try:
                connection.close()
            except Exception:
                pass


_iniciado = False


def iniciar():
    global _iniciado
    auto = os.environ.get('AVISOS_AUTO')
    en_servidor = 'gunicorn' in os.path.basename(sys.argv[0] if sys.argv else '') and bool(os.environ.get('RAILWAY_ENVIRONMENT'))
    if _iniciado or not (auto == '1' or (auto is None and en_servidor)):
        return
    _iniciado = True
    threading.Thread(target=_bucle, name='avisos', daemon=True).start()
