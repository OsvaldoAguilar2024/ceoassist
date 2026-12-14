"""Calendarios conectados (Ajustes): agregar el enlace, actualizar ahora y quitar.
Los mensajes llevan la etiqueta «calendario»: se muestran dentro de la tarjeta de calendarios (no arriba de la página, donde
quedaban fuera de la vista porque el enlace #calendarios baja hasta la tarjeta)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import calendarios
from .models import Calendario


def _ajustes():
    return redirect(reverse('ajustes') + '#calendarios')


@login_required
@require_POST
def agregar(request):
    try:
        cal, mensaje = calendarios.conectar(request.user, request.POST.get('nombre'), request.POST.get('enlace'))
    except calendarios.CalendarioError as e:
        messages.error(request, str(e), extra_tags='calendario')
    else:
        messages.success(request, f'«{cal.nombre}» quedó conectado. {mensaje}', extra_tags='calendario')
    return _ajustes()


@login_required
@require_POST
def sincronizar(request, pk):
    cal = get_object_or_404(Calendario, pk=pk, usuario=request.user)
    ok, mensaje = calendarios.sincronizar(cal)
    (messages.success if ok else messages.error)(request, mensaje, extra_tags='calendario')
    return _ajustes()


@login_required
@require_POST
def quitar(request, pk):
    cal = get_object_or_404(Calendario, pk=pk, usuario=request.user)
    nombre = cal.nombre
    cal.delete()  # sus citas importadas se van con él
    messages.success(request, f'Quité «{nombre}» y sus citas.', extra_tags='calendario')
    return _ajustes()
