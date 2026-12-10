"""Viajes: cada viaje con destino, fechas, presupuesto y su agenda (papeles, visas, tiquetes, pagos)."""
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from asistente.dinero import formato, leer
from asistente.textos import fecha_texto

from . import viajes as srv
from .agenda import item
from .forms import ViajeForm
from .models import Viaje, zona


def _tarjeta(v, hoy):
    m = v.usuario.moneda
    f = lambda d: fecha_texto(d, hoy) if d else ''
    faltan = v.dias_faltan(hoy)
    if v.ida and v.vuelta:
        cuando = f'{f(v.ida).capitalize()} → {f(v.vuelta)}'
    else:
        cuando = f(v.ida).capitalize() if v.ida else 'Sin fecha todavía'
    if faltan is None:
        cuenta = ''
    elif faltan > 1:
        cuenta = f'Faltan {faltan} días'
    elif faltan == 1:
        cuenta = 'Es mañana'
    elif faltan == 0:
        cuenta = '¡Es hoy!'
    else:
        cuenta = 'Ya pasó' if not (v.vuelta and v.vuelta >= hoy) else 'Estás de viaje'
    pend = v.registros.filter(hecho_en__isnull=True).exclude(tipo='cita').count()
    return {'v': v, 'cuando': cuando, 'cuenta': cuenta, 'pendientes': pend, 'gastado': formato(v.gastado, m), 'presupuesto': formato(v.presupuesto, m) if v.presupuesto else '',
            'pct': v.porcentaje, 'ancho': min(v.porcentaje, 100), 'estado': v.estado}


@login_required
def viajes(request):
    u = request.user
    hoy = srv.hoy_de(u)
    form = ViajeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        v = srv.crear(u, d['destino'], d['ida'], d['vuelta'], d['presupuesto'])
        messages.success(request, f'Creé tu viaje a {v.destino}. Agrégale lo que no puedes olvidar.')
        return redirect('viaje', v.pk)
    todos = list(u.viajes.all())
    proximos = [_tarjeta(v, hoy) for v in todos if not v.archivado and (not v.ida or (v.vuelta or v.ida) >= hoy)]
    pasados = [_tarjeta(v, hoy) for v in todos if v.archivado or (v.ida and (v.vuelta or v.ida) < hoy)]
    return render(request, 'app/viajes.html', {'activo': 'viajes', 'proximos': proximos, 'pasados': pasados, 'form': form, 'moneda': u.moneda})


@login_required
def viaje(request, pk):
    u = request.user
    v = get_object_or_404(Viaje, pk=pk, usuario=u)
    hoy = srv.hoy_de(u)
    form = ViajeForm(request.POST or None, instance=v)
    if request.method == 'POST' and form.is_valid():
        form.save()
        srv.sincronizar_fechas(v)
        messages.success(request, 'Viaje actualizado.')
        return redirect('viaje', v.pk)
    tz = zona(u)
    regs = list(v.registros.prefetch_related('personas').order_by('hecho_en', 'inicio', 'creado'))
    # Primero lo que falta (con fecha por orden, luego sin fecha), al final lo ya hecho
    pendientes = [item(r, r.inicio, None, tz) for r in regs if not r.hecho_en]
    pendientes.sort(key=lambda x: (x['cuando'] is None, x['cuando'].timestamp() if x['cuando'] else 0))
    hechos = [item(r, r.inicio, r.hecho_en, tz) for r in regs if r.hecho_en]
    t = _tarjeta(v, hoy)
    t['disponible'] = formato(abs(v.presupuesto - v.gastado), u.moneda) if v.presupuesto else ''
    t['pasado'] = bool(v.presupuesto and v.gastado > v.presupuesto)
    t['por_pagar'] = formato(v.por_pagar, u.moneda) if v.por_pagar else ''
    return render(request, 'app/viaje.html', {'activo': 'viajes', 'v': v, 't': t, 'form': form, 'pendientes': pendientes, 'hechos': hechos, 'moneda': u.moneda,
                                              'hay_sugeridas': bool(regs), 'hoy': hoy.isoformat()})


@login_required
@require_POST
def viaje_agregar(request, pk):
    v = get_object_or_404(Viaje, pk=pk, usuario=request.user)
    titulo = (request.POST.get('titulo') or '').strip()
    if not titulo:
        messages.error(request, 'Escribe qué necesitas para el viaje.')
        return redirect('viaje', v.pk)
    try:
        dia = date.fromisoformat(request.POST.get('fecha') or '')
    except ValueError:
        dia = None
    monto = leer(request.POST.get('monto'))
    srv.agregar_pendiente(v, titulo, dia, monto, pago=bool(monto))
    messages.success(request, 'Listo, quedó en la agenda del viaje.')
    return redirect('viaje', v.pk)


@login_required
@require_POST
def viaje_sugeridas(request, pk):
    v = get_object_or_404(Viaje, pk=pk, usuario=request.user)
    clase = request.POST.get('clase')
    n = srv.agregar_sugeridas(v, clase)
    messages.success(request, f'Agregué {n} pendiente{"s" if n != 1 else ""} a tu viaje.' if n else 'Ya los tenías todos.')
    return redirect('viaje', v.pk)


@login_required
@require_POST
def viaje_accion(request, pk):
    v = get_object_or_404(Viaje, pk=pk, usuario=request.user)
    a = request.POST.get('accion')
    if a == 'archivar':
        v.archivado = True
        v.save(update_fields=['archivado'])
        messages.success(request, f'El viaje a {v.destino} quedó archivado.')
        return redirect('viajes')
    if a == 'activar':
        v.archivado = False
        v.save(update_fields=['archivado'])
    elif a == 'borrar':
        v.registros.filter(hecho_en__isnull=True).delete()  # lo ya pagado o hecho se queda en el historial
        v.delete()
        messages.success(request, 'Viaje borrado, con sus pendientes. Los pagos ya hechos siguen en tus finanzas.')
        return redirect('viajes')
    return redirect('viaje', pk)
