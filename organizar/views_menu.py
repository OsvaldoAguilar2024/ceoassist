"""Menú semanal: tabla de lunes a viernes con desayuno, almuerzo y comida. Con letra grande se ve un día a la vez."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import NoReverseMatch, reverse
from django.views.decorators.http import require_POST

from . import menu as srv
from .models import MenuCasilla
from .viajes import hoy_de


def _atras():
    """Atrás va a Mercado; si esa pantalla aún no existe, a Inicio."""
    try:
        return reverse('mercado'), 'Mercado'
    except NoReverseMatch:
        return reverse('inicio'), 'Inicio'


@login_required
def menu(request):
    u = request.user
    hoy = hoy_de(u)
    lunes = srv.leer_semana(request.GET.get('semana'), hoy)
    cas = srv.casillas(u, lunes)
    dias = [{'i': i, 'nombre': srv.DIAS[i], 'abrev': srv.DIAS[i][:3].upper(), 'fecha': lunes + timedelta(days=i), 'hoy': lunes + timedelta(days=i) == hoy,
             'comidas': [{'k': k, 'nombre': n, 'plato': cas.get((i, k), '')} for k, n in srv.COMIDAS]} for i in range(5)]
    try:
        sel = int(request.GET.get('dia'))
    except (TypeError, ValueError):
        sel = (hoy - lunes).days if 0 <= (hoy - lunes).days < 5 else 0
    sel = min(max(sel, 0), 4)
    atras, texto = _atras()
    return render(request, 'app/menu_semanal.html', {
        'activo': 'menu', 'atras': atras, 'atras_texto': texto, 'titulo_semana': srv.titulo_semana(lunes), 'lunes': lunes.isoformat(), 'dias': dias,
        'filas': [{'k': k, 'nombre': n, 'abrev': n[:4].upper() + '.', 'celdas': [d['comidas'][j] | {'dia': d['i']} for d in dias]} for j, (k, n) in enumerate(srv.COMIDAS)],
        'sel': dias[sel], 'antes_dia': sel - 1 if sel > 0 else None, 'despues_dia': sel + 1 if sel < 4 else None,
        'semana_antes': (lunes - timedelta(days=7)).isoformat(), 'semana_despues': (lunes + timedelta(days=7)).isoformat(),
        'anotadas': len(cas), 'hay': bool(cas)})


@login_required
@require_POST
def casilla(request):
    """Escribe, cambia o vacía una casilla (la persona la tocó y escribió)."""
    try:
        from datetime import date
        lunes, dia = date.fromisoformat(request.POST.get('semana') or ''), int(request.POST.get('dia'))
    except (TypeError, ValueError):
        return redirect('menu_semanal')
    srv.poner(request.user, lunes, dia, request.POST.get('comida') or '', request.POST.get('plato') or '')
    return redirect(reverse('menu_semanal') + f'?semana={srv.lunes_de(lunes).isoformat()}&dia={dia}')


@login_required
@require_POST
def generar(request):
    """«Generar lista de mercado desde el menú»: agrega los ingredientes a la lista Mercado, sin repetir."""
    from datetime import date
    try:
        lunes = srv.lunes_de(date.fromisoformat(request.POST.get('semana') or ''))
    except ValueError:
        return redirect('menu_semanal')
    if not MenuCasilla.objects.filter(usuario=request.user, semana=lunes).exists():
        messages.error(request, 'Primero anota qué se come esta semana. Toca una casilla o dime «el lunes pollo con arroz».')
        return redirect(reverse('menu_semanal') + f'?semana={lunes.isoformat()}')
    lista, nuevos, ya = srv.generar_lista(request.user, lunes)
    if nuevos:
        messages.success(request, f'Agregué {len(nuevos)} producto{"s" if len(nuevos) != 1 else ""} a la lista {lista.nombre}: {", ".join(nuevos[:6])}{"…" if len(nuevos) > 6 else ""}.')
    else:
        messages.success(request, 'Todo lo del menú ya estaba en tu lista de mercado.')
    return redirect('lista', lista.pk)
