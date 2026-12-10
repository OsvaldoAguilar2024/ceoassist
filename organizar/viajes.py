"""Viajes: crear el viaje con sus fechas en la agenda, y la lista sugerida de papeles y pendientes (visas, tiquetes, seguro…)."""
from datetime import date, datetime, time, timedelta

from django.utils import timezone

from .models import Registro, Viaje, zona

# (días antes de la salida, qué hacer, tipo). Los de "exterior" van además de los de "nacional".
NACIONAL = [
    (30, 'Comprar los tiquetes', 'tarea'),
    (20, 'Reservar el hospedaje', 'tarea'),
    (7, 'Mirar el clima y armar la maleta', 'tarea'),
    (1, 'Hacer el check-in en línea', 'tarea'),
]
EXTERIOR = [
    (120, 'Revisar que el pasaporte tenga vigencia de más de 6 meses', 'tarea'),
    (90, 'Averiguar si necesito visa u otro permiso de entrada', 'tarea'),
    (75, 'Tramitar la visa o el permiso de entrada', 'tarea'),
    (60, 'Comprar los tiquetes', 'tarea'),
    (45, 'Reservar el hospedaje', 'tarea'),
    (30, 'Sacar el seguro médico de viaje', 'tarea'),
    (21, 'Revisar vacunas y requisitos de salud del destino', 'tarea'),
    (14, 'Avisar al banco y cambiar algo de dinero', 'tarea'),
    (7, 'Imprimir reservas y documentos', 'tarea'),
    (1, 'Hacer el check-in en línea', 'tarea'),
    (1, 'Pasaporte, visa y tiquetes en la maleta de mano', 'tarea'),
]
SUGERIDAS = {'nacional': NACIONAL, 'exterior': EXTERIOR}


def _a_las_cero(usuario, dia):
    return datetime.combine(dia, time(0, 0), tzinfo=zona(usuario))


def hoy_de(usuario):
    return timezone.localtime(timezone.now(), zona(usuario)).date()


def _hito(v, prefijo, dia):
    return Registro.objects.create(usuario=v.usuario, viaje=v, tipo='cita', titulo=f'{prefijo} {v.destino}', inicio=_a_las_cero(v.usuario, dia),
                                   todo_el_dia=True, aviso_antes=1440, origen='manual')


def sincronizar_fechas(v):
    """Pone (o actualiza, o quita) las dos citas del viaje: la salida y el regreso. Se reconocen por su título."""
    hitos = {'Salida a': v.ida, 'Regreso de': v.vuelta}
    for prefijo, dia in hitos.items():
        existentes = list(v.registros.filter(tipo='cita', titulo__startswith=prefijo + ' '))
        if not dia:
            for r in existentes:
                r.delete()
        elif existentes:
            r = existentes[0]
            r.titulo, r.inicio, r.todo_el_dia = f'{prefijo} {v.destino}', _a_las_cero(v.usuario, dia), True
            r.save(update_fields=['titulo', 'inicio', 'todo_el_dia', 'actualizado'])
        else:
            _hito(v, prefijo, dia)


def crear(usuario, destino, ida=None, vuelta=None, presupuesto=None, sugeridas=None):
    v = Viaje.objects.create(usuario=usuario, destino=destino.strip()[:80], ida=ida, vuelta=vuelta, presupuesto=presupuesto)
    sincronizar_fechas(v)
    if sugeridas in SUGERIDAS:
        agregar_sugeridas(v, sugeridas)
    return v


def agregar_sugeridas(v, clase):
    """Agrega la lista de pendientes del viaje (sin repetir los que ya hay). Cada uno cae unos días antes de la salida; si ese día ya
    pasó, queda para hoy; si no hay fecha de salida, quedan sin fecha. Devuelve cuántos agregó."""
    hoy = hoy_de(v.usuario)
    hay = {t.lower() for t in v.registros.values_list('titulo', flat=True)}
    n = 0
    for antes, titulo, tipo in SUGERIDAS.get(clase, []):
        if titulo.lower() in hay:
            continue
        dia = None
        if v.ida:
            dia = max(v.ida - timedelta(days=antes), hoy) if v.ida >= hoy else None
            if dia and dia > v.ida:
                dia = v.ida
        Registro.objects.create(usuario=v.usuario, viaje=v, tipo=tipo, titulo=titulo, inicio=_a_las_cero(v.usuario, dia) if dia else None,
                                todo_el_dia=bool(dia), aviso_antes=0, avisar=bool(dia), origen='manual')
        n += 1
    return n


def agregar_pendiente(v, titulo, dia=None, monto=None, pago=False):
    """Un pendiente del viaje, con fecha opcional. Si es un pago con monto, cuenta en el presupuesto del viaje."""
    return Registro.objects.create(usuario=v.usuario, viaje=v, tipo='pago' if pago else 'tarea', titulo=titulo.strip()[:160],
                                   inicio=_a_las_cero(v.usuario, dia) if dia else None, todo_el_dia=bool(dia), monto=monto if pago else None,
                                   aviso_antes=1440 if (dia and pago) else 0, avisar=bool(dia), origen='manual', concepto='ocio' if pago else '')
