"""Mercado: la entrada con Menú semanal y Lista de mercado. La lista es la misma Lista de siempre (nombre «Mercado»), no un sistema aparte."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from asistente import listas_voz
from asistente.normalizar import normalizar
from asistente.textos import MESES

from .models import ItemLista, Lista
from .views import _hoy

NOMBRE = 'Mercado'


def es_mercado(l):
    return l.nombre.strip().lower() == NOMBRE.lower()


def lista_de(usuario, crear=True):
    l = Lista.objects.filter(usuario=usuario, nombre__iexact=NOMBRE).first()
    if not l and crear:
        l = Lista.objects.create(usuario=usuario, nombre=NOMBRE)
    return l


def _lunes(u):
    hoy = _hoy(u)
    return hoy - timedelta(days=hoy.weekday())


def _esta_semana(l, lunes):
    """Pendientes de la semana en curso: los sin semana (dictados, fotos) y los guardados para este lunes."""
    return l.items.filter(Q(semana__isnull=True) | Q(semana=lunes))


def pendientes_de(usuario):
    l = lista_de(usuario, crear=False)
    return _esta_semana(l, _lunes(usuario)).filter(comprado=False).count() if l else 0


def _ctx(**extra):
    return {'activo': 'mercado', **extra}


@login_required
def mercado(request):
    u = request.user
    return render(request, 'app/mercado.html', _ctx(n_pend=pendientes_de(u)))


def _semana_texto(lunes):
    return f'{lunes.day} de {MESES[lunes.month - 1]}'


@login_required
def lista_mercado(request):
    u = request.user
    l = lista_de(u)
    lunes = _lunes(u)
    items = list(_esta_semana(l, lunes))
    pend = [i for i in items if not i.comprado]
    hechos = [i for i in items if i.comprado]
    proxima = l.items.filter(semana=lunes + timedelta(days=7)).count()
    return render(request, 'app/mercado_lista.html', _ctx(
        l=l, mercado_pk=l.pk, pendientes=pend, comprados=hechos, editar=request.GET.get('editar') == '1', proxima=proxima, semana=_semana_texto(lunes)))


@login_required
@require_POST
def agregar(request):
    """Lo escrito o dictado ("medio kilo de queso, huevos y leche") se separa en productos y se agrega a la lista."""
    u = request.user
    l = lista_de(u)
    texto = (request.POST.get('texto') or '').strip()[:400]
    from asistente.pista import sin_verbo
    texto = sin_verbo(texto)  # «agrega arroz y huevos» en el campo de la lista: el verbo no es un producto
    items = listas_voz._items(texto, normalizar(texto)[0]) if texto else []
    for i in items:
        ItemLista.objects.create(lista=l, nombre=i['nombre'][:120], cantidad=(i.get('cantidad') or '')[:20])
    if items:
        messages.success(request, 'Agregué ' + (items[0]['nombre'] if len(items) == 1 else f'{len(items)} productos') + ' a la lista de mercado.')
    else:
        messages.error(request, 'Escribe o dicta qué hay que comprar.')
    return redirect(request.POST.get('siguiente') or 'mercado_lista')


def pasar_a_proxima(u, l):
    """Copia lo que no se compró a la semana siguiente (sin repetir lo ya guardado) y deja fechado lo de esta semana. Devuelve cuántos pasaron."""
    lunes = _lunes(u)
    sig = lunes + timedelta(days=7)
    ya = {normalizar(i.nombre)[0].strip() for i in l.items.filter(semana=sig)}
    n = 0
    for i in _esta_semana(l, lunes).filter(comprado=False):
        if normalizar(i.nombre)[0].strip() in ya:
            continue
        ItemLista.objects.create(lista=l, nombre=i.nombre, cantidad=i.cantidad, semana=sig)
        n += 1
    # Lo de esta semana queda fechado, para que la semana que viene no se mezcle con lo nuevo
    l.items.filter(semana__isnull=True).update(semana=lunes)
    return n


@login_required
@require_POST
def guardar_proxima(request):
    """«Guardar para la próxima semana»: copia lo que no se compró a la semana siguiente (sin repetir lo que ya estaba guardado)."""
    u = request.user
    n = pasar_a_proxima(u, lista_de(u))
    sig = _lunes(u) + timedelta(days=7)
    messages.success(request, f'Guardé {n} producto{"s" if n != 1 else ""} para la semana del {_semana_texto(sig)}.' if n else 'No había nada pendiente que guardar.')
    return redirect('mercado_lista')
