"""Pantallas de CEO Assistant (diseño Flowbite admin con la marca)."""
import calendar
import json
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from asistente.textos import MESES, fecha_texto, pesos

from .agenda import como_json, hoy_y_proximos, ocurrencias, pendientes_sin_fecha, rango_dias
from .forms import ContactoForm, CosaForm, EnlaceForm, PerfilForm, RegistroForm, RegistroUsuarioForm
from .models import Contacto, Correccion, Cosa, Enlace, Registro, zona

EJEMPLOS = ['Recuérdame pagar la tarjeta el 25 por 1 millón', 'Reunión con el equipo el próximo lunes a las 9 am',
            'El cumpleaños de mi mamá es el 15 de febrero', '¿Qué tengo hoy?', 'Llamar a mi hermano el viernes',
            'Pagar el arriendo el 5 de cada mes', '¿Qué pagos tengo pendientes?', 'Las escrituras están en la caja fuerte']


def _hoy(u):
    return timezone.localtime(timezone.now(), zona(u)).date()


def _saludo(u):
    h = timezone.localtime(timezone.now(), zona(u)).hour
    parte = 'Buenos días' if h < 12 else 'Buenas tardes' if h < 19 else 'Buenas noches'
    return f'{parte}, {u.trato or u.primer_nombre}'


@login_required
def inicio(request):
    u = request.user
    hoy = _hoy(u)
    de_hoy, proximos = hoy_y_proximos(u, 8)
    ini, fin = rango_dias(u, hoy, 31)
    pagos = ocurrencias(u, ini, fin, tipos=['pago'], incluir_hechos=False)
    cumples = ocurrencias(u, *rango_dias(u, hoy, 60), tipos=['cumpleanos'])
    contexto = {
        'saludo': _saludo(u), 'hoy_texto': fecha_texto(hoy, hoy.replace(year=hoy.year - 1)).capitalize(),
        'de_hoy': de_hoy, 'proximos': proximos[:10], 'pagos': pagos[:6], 'total_pagos': pesos(sum(p['monto'] or 0 for p in pagos)),
        'n_pagos': len(pagos), 'cumples': cumples[:5], 'sin_fecha': pendientes_sin_fecha(u)[:6],
        'pendientes_hoy': sum(1 for x in de_hoy if not x['hecho']), 'enlaces': u.enlaces.all()[:4],
        'ejemplos': EJEMPLOS, 'activo': 'inicio', 'tiene_avisos': u.suscripciones.filter(activa=True).exists(),
        'n_registros': u.registros.count(),
    }
    return render(request, 'app/inicio.html', contexto)


@login_required
def agenda(request):
    u = request.user
    hoy = _hoy(u)
    try:
        a, m = [int(x) for x in request.GET.get('mes', '').split('-')]
        primero = date(a, m, 1)
    except ValueError:
        primero = hoy.replace(day=1)
    dias_mes = calendar.monthrange(primero.year, primero.month)[1]
    inicio_grilla = primero - timedelta(days=primero.weekday())
    total = ((primero.weekday() + dias_mes + 6) // 7) * 7
    ini, fin = rango_dias(u, inicio_grilla, total)
    todo = ocurrencias(u, ini, fin)
    por_dia = {}
    for x in todo:
        por_dia.setdefault(x['fecha'], []).append(x)
    semanas, fila = [], []
    for i in range(total):
        d = inicio_grilla + timedelta(days=i)
        fila.append({'fecha': d, 'del_mes': d.month == primero.month, 'hoy': d == hoy, 'items': por_dia.get(d, [])})
        if len(fila) == 7:
            semanas.append(fila)
            fila = []
    anterior = (primero - timedelta(days=1)).replace(day=1)
    siguiente = (primero + timedelta(days=32)).replace(day=1)
    lista = [x for x in todo if x['fecha'] >= hoy and x['fecha'].month == primero.month] if primero.month == hoy.month else [x for x in todo if x['fecha'].month == primero.month]
    return render(request, 'app/agenda.html', {
        'semanas': semanas, 'titulo_mes': f'{MESES[primero.month - 1].capitalize()} {primero.year}', 'lista': lista,
        'anterior': anterior.strftime('%Y-%m'), 'siguiente': siguiente.strftime('%Y-%m'), 'activo': 'agenda',
        'dias_semana': ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'], 'sin_fecha': pendientes_sin_fecha(u)})


def _lista_tipo(request, tipos, plantilla, activo, dias=62, extra=None):
    u = request.user
    hoy = _hoy(u)
    ini, fin = rango_dias(u, hoy - timedelta(days=7), dias + 7)
    xs = ocurrencias(u, ini, fin, tipos=tipos)
    registros = u.registros.filter(tipo__in=tipos).prefetch_related('personas').order_by('titulo')
    contexto = {'items': [x for x in xs if x['fecha'] >= hoy or not x['hecho']], 'registros': registros, 'activo': activo}
    contexto.update(extra or {})
    return render(request, plantilla, contexto)


@login_required
def pagos(request):
    u = request.user
    hoy = _hoy(u)
    ini, fin = rango_dias(u, hoy, 31)
    pend = ocurrencias(u, ini, fin, tipos=['pago'], incluir_hechos=False)
    vencidos = ocurrencias(u, *rango_dias(u, hoy - timedelta(days=30), 30), tipos=['pago'], incluir_hechos=False)
    return _lista_tipo(request, ['pago'], 'app/pagos.html', 'pagos', 62, {
        'total_mes': pesos(sum(x['monto'] or 0 for x in pend)), 'n_pend': len(pend), 'vencidos': vencidos})


@login_required
def cumpleanos(request):
    return _lista_tipo(request, ['cumpleanos'], 'app/cumpleanos.html', 'cumpleanos', 366)


@login_required
def bienestar(request):
    return _lista_tipo(request, ['medicamento'], 'app/bienestar.html', 'bienestar', 14)


@login_required
def tareas(request):
    u = request.user
    hoy = _hoy(u)
    xs = ocurrencias(u, *rango_dias(u, hoy - timedelta(days=14), 45), tipos=['tarea', 'cita'], incluir_hechos=True)
    return render(request, 'app/tareas.html', {'items': [x for x in xs if x['fecha'] >= hoy or not x['hecho']],
                                               'sin_fecha': pendientes_sin_fecha(u),
                                               'hechas': u.registros.filter(hecho_en__isnull=False).order_by('-hecho_en')[:10], 'activo': 'tareas'})


@login_required
def descubrimientos(request):
    u = request.user
    form = EnlaceForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        from .opengraph import categoria, leer
        e = form.save(commit=False)
        e.usuario = u
        og = leer(e.url)
        e.titulo, e.descripcion, e.imagen, e.sitio = og['titulo'], og['descripcion'], og['imagen'], og['sitio']
        if e.categoria == 'otro':
            e.categoria = categoria(e.url + ' ' + e.titulo + ' ' + e.descripcion)
        e.save()
        messages.success(request, 'Guardado en tus descubrimientos.')
        return redirect('descubrimientos')
    cat = request.GET.get('c', '')
    enlaces = u.enlaces.all()
    if cat:
        enlaces = enlaces.filter(categoria=cat)
    q = request.GET.get('q', '').strip()
    if q:
        from django.db.models import Q
        enlaces = enlaces.filter(Q(titulo__icontains=q) | Q(descripcion__icontains=q) | Q(lugar__icontains=q) | Q(nota__icontains=q))
    return render(request, 'app/descubrimientos.html', {'form': form, 'enlaces': enlaces, 'categorias': Enlace.CATEGORIAS, 'cat': cat, 'q': q,
                                                         'activo': 'descubrimientos'})


@login_required
@require_POST
def enlace_borrar(request, pk):
    get_object_or_404(Enlace, pk=pk, usuario=request.user).delete()
    messages.success(request, 'Enlace borrado.')
    return redirect('descubrimientos')


@login_required
def memoria(request):
    u = request.user
    form_cosa = CosaForm(request.POST or None, prefix='cosa')
    if request.method == 'POST' and form_cosa.is_valid():
        c = form_cosa.save(commit=False)
        c.usuario = u
        c.save()
        messages.success(request, 'Guardado.')
        return redirect('memoria')
    return render(request, 'app/memoria.html', {'datos': u.registros.filter(tipo='dato').order_by('-creado'), 'cosas': u.cosas.all(),
                                                'contactos': u.contactos.all(), 'form_cosa': form_cosa, 'activo': 'memoria'})


@login_required
@require_POST
def cosa_borrar(request, pk):
    get_object_or_404(Cosa, pk=pk, usuario=request.user).delete()
    return redirect('memoria')


@login_required
def contacto(request, pk=None):
    c = get_object_or_404(Contacto, pk=pk, usuario=request.user) if pk else None
    form = ContactoForm(request.POST or None, instance=c)
    if request.method == 'POST' and form.is_valid():
        c = form.save(commit=False)
        c.usuario = request.user
        c.save()
        if c.cumpleanos and not c.registros.filter(tipo='cumpleanos').exists():
            r = Registro.objects.create(usuario=request.user, tipo='cumpleanos', titulo=f'Cumpleaños de {c.nombre}', repeticion='FREQ=YEARLY',
                                        inicio=datetime.combine(_proxima_fecha_anual(c.cumpleanos, _hoy(request.user)), datetime.min.time(), tzinfo=zona(request.user)),
                                        todo_el_dia=True, aviso_antes=10080, origen='manual')
            r.personas.add(c)
        messages.success(request, 'Contacto guardado.')
        return redirect('memoria')
    return render(request, 'app/form.html', {'form': form, 'titulo': c.nombre if c else 'Nuevo contacto', 'activo': 'memoria',
                                             'borrar': reverse_lazy_str('contacto_borrar', c.pk) if c else ''})


def _proxima_fecha_anual(f, hoy):
    try:
        x = f.replace(year=hoy.year)
    except ValueError:
        x = f.replace(year=hoy.year, day=28)
    return x if x >= hoy else x.replace(year=hoy.year + 1)


def reverse_lazy_str(nombre, *args):
    from django.urls import reverse
    return reverse(nombre, args=args)


@login_required
@require_POST
def contacto_borrar(request, pk):
    get_object_or_404(Contacto, pk=pk, usuario=request.user).delete()
    messages.success(request, 'Contacto borrado.')
    return redirect('memoria')


@login_required
def registro(request, pk=None):
    r = get_object_or_404(Registro, pk=pk, usuario=request.user) if pk else None
    inicial = {}
    if not r and request.GET.get('tipo'):
        inicial['tipo'] = request.GET['tipo']
    if not r and request.GET.get('fecha'):
        inicial['fecha'] = request.GET['fecha']
    form = RegistroForm(request.POST or None, instance=r, usuario=request.user, initial=inicial)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Guardado.')
        return redirect(request.GET.get('volver') or 'inicio')
    return render(request, 'app/form.html', {'form': form, 'titulo': r.titulo if r else 'Nuevo', 'activo': '',
                                             'borrar': reverse_lazy_str('registro_borrar', r.pk) if r else '', 'registro': r})


@login_required
@require_POST
def registro_borrar(request, pk):
    get_object_or_404(Registro, pk=pk, usuario=request.user).delete()
    messages.success(request, 'Borrado.')
    return redirect('inicio')


@login_required
def ajustes(request):
    u = request.user
    form = PerfilForm(request.POST or None, instance=u)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Ajustes guardados.')
        return redirect('ajustes')
    return render(request, 'app/ajustes.html', {'form': form, 'activo': 'ajustes', 'suscripciones': u.suscripciones.filter(activa=True)})


@login_required
@require_POST
def salud(request):
    u = request.user
    if request.POST.get('quitar'):
        u.salud_autorizada_en = None
        u.registros.filter(tipo='medicamento').delete()
        messages.success(request, 'Quitaste la autorización y se borraron tus medicamentos.')
    else:
        u.salud_autorizada_en = timezone.now()
        messages.success(request, 'Gracias. Ya puedo guardar tus medicamentos y citas de salud.')
    u.save(update_fields=['salud_autorizada_en'])
    return redirect('ajustes')


@login_required
def exportar(request):
    u = request.user
    datos = {
        'usuario': {'nombre': u.nombre, 'correo': u.correo, 'zona_horaria': u.zona_horaria},
        'registros': list(u.registros.values('tipo', 'titulo', 'nota', 'inicio', 'todo_el_dia', 'repeticion', 'aviso_antes', 'fecha_limite',
                                             'monto', 'hecho_en', 'frase_original', 'creado')),
        'contactos': list(u.contactos.values('nombre', 'apodos', 'relacion', 'telefono', 'cumpleanos', 'notas')),
        'enlaces': list(u.enlaces.values('url', 'titulo', 'descripcion', 'categoria', 'lugar', 'nota', 'creado')),
        'cosas': list(u.cosas.values('nombre', 'lugar')),
    }
    r = HttpResponse(json.dumps(datos, default=str, ensure_ascii=False, indent=2), content_type='application/json; charset=utf-8')
    r['Content-Disposition'] = 'attachment; filename="ceo-assistant-mis-datos.json"'
    return r


@login_required
def borrar_cuenta(request):
    if request.method == 'POST' and request.POST.get('confirmo') == 'BORRAR':
        u = request.user
        logout(request)
        u.delete()
        messages.success(request, 'Tu cuenta y todos tus datos fueron borrados.')
        return redirect('entrar')
    return render(request, 'app/borrar_cuenta.html', {'activo': 'ajustes'})


def crear_cuenta(request):
    if request.user.is_authenticated:
        return redirect('inicio')
    form = RegistroUsuarioForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        u = form.save(commit=False)
        u.acepto_terminos_en = timezone.now()
        u.version_terminos = '2026-11'
        u.save()
        login(request, u, backend='django.contrib.auth.backends.ModelBackend')
        return redirect('inicio')
    return render(request, 'cuentas/crear.html', {'form': form})


def privacidad(request):
    return render(request, 'cuentas/privacidad.html')


def salud_servidor(request):
    return HttpResponse('ok')


@login_required
def equipo(request):
    """Para el equipo: cuánto resuelven las reglas, cuánto la IA y qué corrige la gente (la lista de trabajo semanal)."""
    if not request.user.is_staff:
        return redirect('inicio')
    from motor.models import LlamadaIA
    hace7 = timezone.now() - timedelta(days=7)
    origenes = dict(Registro.objects.filter(creado__gte=hace7).values_list('origen').annotate(n=Count('id')))
    return render(request, 'app/equipo.html', {
        'origenes': origenes, 'correcciones': Correccion.objects.all()[:40], 'llamadas': LlamadaIA.objects.select_related('usuario')[:40],
        'ia_semana': LlamadaIA.objects.filter(creada__gte=hace7).count(),
        'tokens_semana': LlamadaIA.objects.filter(creada__gte=hace7).aggregate(t=Sum('tokens'))['t'] or 0,
        'usuarios': Registro._meta.get_field('usuario').related_model.objects.count(), 'activo': 'equipo'})


def manifiesto(request):
    p = settings.PREFIJO
    datos = {'name': 'CEO Assistant', 'short_name': 'CEO Assistant', 'description': 'Tu vida también merece una asistente personal.',
             'start_url': f'{p}/', 'scope': f'{p}/', 'display': 'standalone', 'background_color': '#0F2140', 'theme_color': '#0F2140', 'lang': 'es-CO',
             'icons': [{'src': f'{p}/static/marca/icono-192.png', 'sizes': '192x192', 'type': 'image/png'},
                       {'src': f'{p}/static/marca/icono-512.png', 'sizes': '512x512', 'type': 'image/png'},
                       {'src': f'{p}/static/marca/icono-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}]}
    return JsonResponse(datos, content_type='application/manifest+json')


def sw(request):
    from django.template.loader import render_to_string
    r = HttpResponse(render_to_string('sw.js', {'PREFIJO': settings.PREFIJO, 'VERSION': settings.VERSION_CODIGO}), content_type='application/javascript')
    r['Service-Worker-Allowed'] = settings.PREFIJO + '/'
    r['Cache-Control'] = 'no-cache'
    return r
