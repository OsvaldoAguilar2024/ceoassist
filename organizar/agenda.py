"""La agenda de una persona entre dos fechas: cada ocurrencia de sus registros, con lo que ya marcó como hecho.
Base: agenda() y _ocurrencia() de nucleo/datos.py de AcompañApp."""
from datetime import datetime, time, timedelta

from django.utils import timezone

from asistente.textos import fecha_texto, hora_texto, minutos_texto, pesos

from .models import Aviso, Registro, zona


def rango_dias(usuario, desde_fecha, dias):
    tz = zona(usuario)
    ini = datetime.combine(desde_fecha, time(0, 0), tzinfo=tz)
    return ini, ini + timedelta(days=dias)


def ocurrencias(usuario, desde, hasta, tipos=None, incluir_hechos=True):
    qs = usuario.registros.exclude(inicio__isnull=True).prefetch_related('personas')
    if tipos:
        qs = qs.filter(tipo__in=tipos)
    tz = zona(usuario)
    hechos = {(a.registro_id, a.ocurrencia): a.hecho for a in Aviso.objects.filter(registro__usuario=usuario, hecho__isnull=False,
                                                                                   ocurrencia__gte=desde - timedelta(days=1), ocurrencia__lt=hasta)}
    salida = []
    for r in qs:
        for cuando in r.ocurrencias(desde, hasta):
            hecho = (r.hecho_en if not r.repeticion else hechos.get((r.id, cuando)))
            if hecho and not incluir_hechos:
                continue
            salida.append(item(r, cuando, hecho, tz))
    salida.sort(key=lambda x: (x['cuando'], not x['todo_el_dia']))
    return salida


def item(r, cuando, hecho=None, tz=None):
    tz = tz or zona(r.usuario)
    local = timezone.localtime(cuando, tz) if cuando else None
    hoy = timezone.localtime(timezone.now(), tz).date()
    return {
        'id': r.id, 'registro': r, 'tipo': r.tipo, 'tipo_nombre': r.get_tipo_display(), 'titulo': r.titulo, 'nota': r.nota,
        'cuando': cuando, 'fecha': local.date() if local else None, 'hora': None if (r.todo_el_dia or not local) else local.time(),
        'fecha_texto': fecha_texto(local.date(), hoy) if local else 'sin fecha',
        'hora_texto': '' if (r.todo_el_dia or not local) else (('hacia las ' if r.hora_aproximada else '') + hora_texto(local.time())),
        'todo_el_dia': r.todo_el_dia, 'monto': r.monto, 'monto_texto': pesos(r.monto, r.usuario.moneda) if r.monto else '',
        'repite': r.repeticion_texto(), 'hecho': hecho, 'color': r.color, 'icono': r.icono,
        'ocurrencia': cuando.isoformat() if cuando else '', 'aviso': minutos_texto(r.aviso_antes),
        'personas': [p.nombre for p in r.personas.all()],
        'importado': r.origen == 'externo', 'vencido': bool(local and local.date() < hoy and not hecho),
    }


def como_json(i):
    return {k: (v.isoformat() if hasattr(v, 'isoformat') else (str(v) if k == 'monto' and v is not None else v))
            for k, v in i.items() if k != 'registro'}


def hoy_y_proximos(usuario, dias=7):
    tz = zona(usuario)
    hoy = timezone.localtime(timezone.now(), tz).date()
    ini, fin = rango_dias(usuario, hoy, dias)
    todo = ocurrencias(usuario, ini, fin)
    return [x for x in todo if x['fecha'] == hoy], [x for x in todo if x['fecha'] != hoy]


def pendientes_sin_fecha(usuario):
    return usuario.registros.filter(inicio__isnull=True, hecho_en__isnull=True).exclude(tipo='dato').order_by('fecha_limite', '-creado')


def agrupar_repetidos(items, hoy, excluir_ids=()):
    """Una sola línea por cada registro que se repite (medicamentos diarios, pagos mensuales…) en vez de una por día.
    Queda la ocurrencia de hoy (o la próxima) con 'grupo': cuántas veces más viene, hasta cuándo y cuántas vencidas sin marcar.
    Lo vencido no llena la lista: solo se indica con un número."""
    salida, vistos = [], {}
    for x in items:
        r = x['registro']
        if not r.repeticion:
            salida.append(x)
            continue
        if r.id in excluir_ids:
            continue
        if r.id not in vistos:
            vistos[r.id] = {'previas': [], 'futuras': []}
            salida.append(('grupo', r.id))
        (vistos[r.id]['futuras'] if x['fecha'] >= hoy else vistos[r.id]['previas']).append(x)
    resultado = []
    for x in salida:
        if not isinstance(x, tuple):
            resultado.append(x)
            continue
        g = vistos[x[1]]
        if not g['futuras'] and not g['previas']:
            continue
        sin_marcar = [y for y in g['previas'] if not y['hecho']]
        base = dict(g['futuras'][0] if g['futuras'] else g['previas'][-1])
        r = base['registro']
        fin = r.fin_repeticion()
        base['grupo'] = {
            'cuantas': len(g['futuras']),
            'hasta': fecha_texto(fin, hoy) if fin else '',
            'vencidas': len(sin_marcar),
        }
        if not g['futuras']:
            base['vencido'] = bool(sin_marcar)
        else:
            base['vencido'] = False
        resultado.append(base)
    return resultado
