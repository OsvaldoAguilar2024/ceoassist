"""Mis finanzas: pestañas Pagos, Fondos y Listas."""
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from asistente import conceptos as cpt
from asistente.dinero import formato, leer, simbolo
from asistente.textos import MESES, pesos

from . import finanzas
from .agenda import ocurrencias, rango_dias
from .forms import BolsilloForm, ItemForm, ListaForm
from .models import Bolsillo, ItemLista, Lista, Registro, zona
from .views import _hoy, _lista_tipo
from .views_mercado import _lunes, es_mercado


def _tabs(activa):
    return [('pagos', 'Pagos', reverse('pagos')), ('bolsillos', 'Fondos', reverse('bolsillos')), ('listas', 'Listas', reverse('listas'))], activa


def _ctx(request, activa, **extra):
    tabs, act = _tabs(activa)
    return {'tabs': tabs, 'tab': act, 'activo': 'pagos', 'moneda': request.user.moneda, 'simbolo': simbolo(request.user.moneda), **extra}


_num = leer


# ---------- Pagos ----------

@login_required
def pagos(request):
    u = request.user
    hoy = _hoy(u)
    primero = finanzas.mes_de(request.GET.get('mes'), hoy)
    antes = (primero - timedelta(days=1)).replace(day=1)
    despues = (primero + timedelta(days=32)).replace(day=1)
    tablero = finanzas.tablero_mes(u, primero)
    ini, fin = rango_dias(u, hoy, 31)
    pend = ocurrencias(u, ini, fin, tipos=['pago'], incluir_hechos=False)
    vencidos = ocurrencias(u, *rango_dias(u, hoy - timedelta(days=30), 30), tipos=['pago'], incluir_hechos=False)
    rg = finanzas.reglas(u)
    for x in pend + vencidos:
        x['concepto'] = finanzas.concepto_de(x['registro'], rg)
    return _lista_tipo(request, ['pago'], 'app/pagos.html', 'pagos', 62, _ctx(request, 'pagos', **{
        'total_mes': pesos(sum(x['monto'] or 0 for x in pend), u.moneda), 'n_pend': len(pend), 'vencidos': vencidos,
        'tablero': tablero, 'mes_titulo': f'{MESES[primero.month - 1].capitalize()} {primero.year}', 'mes_antes': antes.strftime('%Y-%m'),
        'mes_despues': despues.strftime('%Y-%m'), 'es_este_mes': primero == hoy.replace(day=1), 'conceptos': cpt.OPCIONES}))


@login_required
@require_POST
def concepto_cambiar(request, pk):
    """Un toque en la etiqueta del pago: cambia el concepto y la app lo aprende."""
    r = get_object_or_404(Registro, pk=pk, usuario=request.user, tipo='pago')
    c = request.POST.get('concepto')
    if c in cpt.CONCEPTOS:
        r.concepto = c
        r.save(update_fields=['concepto'])
        finanzas.aprender(request.user, r.titulo, c)
        messages.success(request, f'Listo: «{r.titulo}» queda en {cpt.nombre(c)}. La próxima vez que algo se llame parecido, lo pongo ahí.')
    return redirect(request.POST.get('volver') or 'pagos')


# ---------- Bolsillos ----------

def _tarjeta_bolsillo(b):
    m = b.usuario.moneda
    return {'b': b, 'gastado': formato(b.gastado, m), 'presupuesto': formato(b.presupuesto, m), 'disponible': formato(abs(b.disponible), m),
            'pasado': b.disponible < 0, 'pct': b.porcentaje, 'ancho': min(b.porcentaje, 100), 'estado': b.estado, 'por_pagar': formato(b.por_pagar, m) if b.por_pagar else ''}


@login_required
def bolsillos(request):
    u = request.user
    todos = list(u.bolsillos.all())
    return render(request, 'app/bolsillos.html', _ctx(request, 'bolsillos', activos=[_tarjeta_bolsillo(b) for b in todos if not b.archivado],
                                                      archivados=[_tarjeta_bolsillo(b) for b in todos if b.archivado]))


@login_required
def bolsillo_nuevo(request):
    """Pantalla para crear un fondo (nombre y presupuesto), a la que llevan el botón «Nuevo fondo» y el «+»."""
    u = request.user
    form = BolsilloForm(request.POST or None, usuario=u)
    if request.method == 'POST' and form.is_valid():
        b = form.save(commit=False)
        b.usuario = u
        b.save()
        messages.success(request, f'Creé el fondo «{b.nombre}».')
        return redirect('bolsillo', b.pk)
    return render(request, 'app/bolsillo_nuevo.html', _ctx(request, 'bolsillos', form=form))


@login_required
def bolsillo(request, pk):
    u = request.user
    b = get_object_or_404(Bolsillo, pk=pk, usuario=u)
    form = BolsilloForm(request.POST or None, instance=b, usuario=u)
    if request.method == 'POST' and form.is_valid():
        form.save()
        finanzas.revisar_bolsillo(b)
        messages.success(request, 'Fondo actualizado.')
        return redirect('bolsillo', b.pk)
    t = _tarjeta_bolsillo(b)
    rg = finanzas.reglas(u)
    movimientos = []
    for r in b.registros.order_by('-hecho_en', '-creado'):
        movimientos.append({'r': r, 'hecho': bool(r.hecho_en), 'monto': formato(r.monto, u.moneda) if r.monto else '', 'concepto': cpt.nombre(finanzas.concepto_de(r, rg))})
    compras = [{'i': i, 'lista': i.lista} for i in ItemLista.objects.filter(lista__bolsillo=b, comprado=True).select_related('lista')]
    return render(request, 'app/bolsillo.html', _ctx(request, 'bolsillos', t=t, b=b, form=form, movimientos=movimientos, compras=compras,
                                                     listas=b.listas.all(), hoy=_hoy(u).isoformat()))


@login_required
@require_POST
def bolsillo_gasto(request, pk):
    """"Anotar un gasto": un pago ya hecho, en este fondo (sin fecha ni avisos)."""
    u = request.user
    b = get_object_or_404(Bolsillo, pk=pk, usuario=u)
    titulo = (request.POST.get('titulo') or '').strip()[:160]
    monto = _num(request.POST.get('monto'))
    if not titulo or not monto:
        messages.error(request, 'Escribe en qué fue y cuánto.')
        return redirect('bolsillo', b.pk)
    ahora = timezone.now()
    hoy = timezone.localtime(ahora, zona(u)).date()
    r = Registro.objects.create(usuario=u, tipo='pago', titulo=titulo, monto=monto, bolsillo=b, hecho_en=ahora, avisar=False, todo_el_dia=True,
                                inicio=datetime.combine(hoy, time(0, 0), tzinfo=zona(u)), concepto=finanzas.concepto_para(u, titulo) or 'otros', origen='manual')
    aviso = finanzas.revisar_bolsillo(b)
    messages.success(request, f'Anoté {formato(monto, u.moneda)} en {b.nombre}.')
    if aviso:
        messages.warning(request, aviso)
    return redirect('bolsillo', b.pk)


@login_required
@require_POST
def bolsillo_accion(request, pk):
    b = get_object_or_404(Bolsillo, pk=pk, usuario=request.user)
    a = request.POST.get('accion')
    if a == 'archivar':
        b.archivado = True
        b.save(update_fields=['archivado'])
        messages.success(request, f'«{b.nombre}» quedó archivado.')
    elif a == 'activar':
        b.archivado = False
        b.save(update_fields=['archivado'])
    elif a == 'borrar':
        b.delete()
        messages.success(request, 'Fondo borrado. Los pagos y listas siguen, sin fondo.')
        return redirect('bolsillos')
    return redirect('bolsillo', pk) if a != 'archivar' else redirect('bolsillos')


# ---------- Listas ----------

@login_required
def listas(request):
    u = request.user
    ls = []
    for l in u.listas.select_related('bolsillo').prefetch_related('items'):
        items = list(l.items.all())
        if es_mercado(l):  # Mercado cuenta solo la semana en curso
            lunes = _lunes(u)
            items = [i for i in items if i.semana in (None, lunes)]
        ls.append({'l': l, 'n': len(items), 'hechos': sum(1 for i in items if i.comprado), 'mercado': es_mercado(l)})
    ls.sort(key=lambda x: not x['mercado'])  # Mercado, la primera
    if not any(x['mercado'] for x in ls):
        ls.insert(0, {'l': Lista(nombre='Mercado'), 'n': 0, 'hechos': 0, 'mercado': True})
    return render(request, 'app/listas.html', _ctx(request, 'listas', listas=ls))


@login_required
def lista_nueva(request):
    """Pantalla para crear una lista (nombre y fondo opcional), a la que llevan el botón «Nueva lista» y el «+»."""
    u = request.user
    form = ListaForm(request.POST or None, usuario=u)
    if request.method == 'POST' and form.is_valid():
        l = form.save(commit=False)
        l.usuario = u
        l.save()
        messages.success(request, f'Creé la lista «{l.nombre}».')
        return redirect('lista', l.pk)
    return render(request, 'app/lista_nueva.html', _ctx(request, 'listas', form=form))


@login_required
def lista(request, pk):
    u = request.user
    l = get_object_or_404(Lista, pk=pk, usuario=u)
    if es_mercado(l):
        return redirect('mercado_lista')
    form = ItemForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        i = form.save(commit=False)
        i.lista = l
        i.save()
        return redirect(reverse('lista', args=[l.pk]) + '#nuevo')
    items = list(l.items.all())
    return render(request, 'app/lista.html', _ctx(request, 'listas', l=l, form=form, pendientes=[i for i in items if not i.comprado], comprados=[i for i in items if i.comprado],
                                                  n=len(items),
                                                  form_lista=ListaForm(instance=l, usuario=u), bolsillos=u.bolsillos.filter(archivado=False)))


@login_required
@require_POST
def lista_editar(request, pk):
    l = get_object_or_404(Lista, pk=pk, usuario=request.user)
    a = request.POST.get('accion')
    if a == 'borrar':
        l.delete()
        messages.success(request, 'Lista borrada.')
        return redirect('listas')
    if a == 'guardar':
        form = ListaForm(request.POST, instance=l, usuario=request.user)
        if form.is_valid():
            form.save()
            if l.bolsillo:
                finanzas.revisar_bolsillo(l.bolsillo)
    elif a == 'vaciar_comprados':
        l.items.filter(comprado=True).delete()
    return redirect('lista', pk)


@login_required
@require_POST
def item_accion(request, pk):
    """Marcar comprado, quitar un ítem."""
    i = get_object_or_404(ItemLista, pk=pk, lista__usuario=request.user)
    a = request.POST.get('accion')
    bolsillo = i.lista.bolsillo
    if a == 'alternar':
        i.comprado = not i.comprado
        i.save(update_fields=['comprado'])
    elif a == 'borrar':
        i.delete()
    if bolsillo:
        aviso = finanzas.revisar_bolsillo(bolsillo)
        if aviso:
            messages.warning(request, aviso)
    if es_mercado(i.lista):
        return redirect(reverse('mercado_lista') + ('?editar=1' if request.POST.get('editar') else ''))
    return redirect(reverse('lista', args=[i.lista_id]) + f'#i{pk}')
