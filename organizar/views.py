"""Pantallas de CEO Assistant (diseño Flowbite admin con la marca)."""
import calendar
import json
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from asistente.textos import MESES, fecha_texto, pesos

from .agenda import agrupar_repetidos, como_json, hoy_y_proximos, ocurrencias, pendientes_sin_fecha, rango_dias
from .forms import ContactoForm, ContactoRapidoForm, CosaForm, EnlaceForm, PerfilForm, RegistroForm, RegistroUsuarioForm
from .models import Archivo, Bolsillo, Calendario, Contacto, Correccion, Cosa, Enlace, Frase, Lista, ReglaConcepto, Registro, Viaje, zona

EJEMPLOS = ['Recuérdame pagar la tarjeta el 25 por 1 millón', 'Reunión con el equipo el próximo lunes a las 9 am',
            'El cumpleaños de mi mamá es el 15 de febrero', '¿Qué tengo hoy?', 'Llamar a mi hermano el viernes a las 5 pm',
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
    # Los medicamentos siguen avisando, pero no llenan la pantalla principal (pedido de Osvaldo)
    de_hoy = [x for x in de_hoy if x['tipo'] != 'medicamento']
    proximos = [x for x in proximos if x['tipo'] != 'medicamento']
    semana = [x for x in proximos if x['fecha'] <= hoy + timedelta(days=7)]
    proximos = agrupar_repetidos(proximos, hoy, excluir_ids={x['id'] for x in de_hoy})
    ini, fin = rango_dias(u, hoy, 31)
    pagos = ocurrencias(u, ini, fin, tipos=['pago'], incluir_hechos=False)
    cumples = ocurrencias(u, *rango_dias(u, hoy, 60), tipos=['cumpleanos'])
    contexto = {
        'saludo': _saludo(u), 'hoy_texto': fecha_texto(hoy, hoy.replace(year=hoy.year - 1)).capitalize(),
        'de_hoy': de_hoy, 'proximos': proximos[:10], 'n_semana': len(semana), 'pagos': pagos[:6], 'total_pagos': pesos(sum(p['monto'] or 0 for p in pagos), u.moneda),
        'n_pagos': len(pagos), 'cumples': cumples[:5], 'sin_fecha': pendientes_sin_fecha(u)[:6],
        'pendientes_hoy': sum(1 for x in de_hoy if not x['hecho']), 'enlaces': u.enlaces.all()[:4],
        'ejemplos': EJEMPLOS, 'activo': 'inicio', 'tiene_avisos': u.suscripciones.filter(activa=True).exists(),
        'n_registros': u.registros.count(),
        'n_viajes': u.viajes.filter(archivado=False).filter(Q(vuelta__gte=hoy) | Q(vuelta__isnull=True, ida__gte=hoy)).count(),
    }
    return render(request, 'app/inicio.html', contexto)


@login_required
def agenda(request):
    """Mi tiempo, con Día / Semana / Mes y filtro por tipo (igual que el calendario de AcompañApp).
    Tocar un día del mes abre ese día. Semana y Día arrancan hoy, así no se ve lo que ya pasó."""
    u = request.user
    hoy = _hoy(u)
    vista = request.GET.get('vista') or request.COOKIES.get('ceo_vista') or 'semana'
    if vista not in ('dia', 'semana', 'mes'):
        vista = 'semana'
    tipo = request.GET.get('tipo', request.COOKIES.get('ceo_tipo', ''))
    tipos_validos = dict(Registro.TIPOS)
    if tipo not in tipos_validos:
        tipo = ''
    try:
        d = date.fromisoformat(request.GET.get('d', ''))
    except ValueError:
        d = hoy
    # "Todo" deja por fuera los medicamentos (siguen avisando); se ven con su propio filtro
    filtro = [tipo] if tipo else [k for k, _ in Registro.TIPOS if k != 'medicamento']

    if vista == 'mes':
        primero = d.replace(day=1)
        dias_mes = calendar.monthrange(primero.year, primero.month)[1]
        inicio = primero - timedelta(days=primero.weekday())
        total = ((primero.weekday() + dias_mes + 6) // 7) * 7
        antes = (primero - timedelta(days=1)).replace(day=1)
        despues = (primero + timedelta(days=32)).replace(day=1)
        titulo = f'{MESES[primero.month - 1].capitalize()} {primero.year}'
        es_hoy = primero == hoy.replace(day=1)
    elif vista == 'semana':
        inicio, total = d, 7
        antes, despues = d - timedelta(days=7), d + timedelta(days=7)
        fin_sem = d + timedelta(days=6)
        titulo = f'{d.day} {MESES[d.month - 1][:3]}. – {fin_sem.day} {MESES[fin_sem.month - 1][:3]}.'
        es_hoy = d == hoy
    else:
        inicio, total = d, 1
        antes, despues = d - timedelta(days=1), d + timedelta(days=1)
        titulo = 'Hoy' if d == hoy else ('Mañana' if d == hoy + timedelta(days=1) else ('Ayer' if d == hoy - timedelta(days=1) else fecha_texto(d, hoy).capitalize()))
        es_hoy = d == hoy

    todo = ocurrencias(u, *rango_dias(u, inicio, total), tipos=filtro)
    por_dia = {}
    for x in todo:
        por_dia.setdefault(x['fecha'], []).append(x)
    celdas = []
    for i in range(total):
        f = inicio + timedelta(days=i)
        items = por_dia.get(f, [])
        celdas.append({'fecha': f, 'hoy': f == hoy, 'pasado': f < hoy, 'fuera': vista == 'mes' and f.month != d.month,
                       'items': items, 'largo': fecha_texto(f, hoy), 'hechos': sum(1 for x in items if x['hecho'])})
    bloques = []
    if vista == 'dia':
        items = celdas[0]['items']
        for nombre, cond in (('Todo el día', lambda x: not x['hora']), ('Mañana', lambda x: x['hora'] and x['hora'].hour < 12),
                             ('Tarde', lambda x: x['hora'] and 12 <= x['hora'].hour < 18), ('Noche', lambda x: x['hora'] and x['hora'].hour >= 18)):
            it = [x for x in items if cond(x)]
            if it:
                bloques.append({'nombre': nombre, 'items': it})
    chips = [{'clave': '', 'nombre': 'Todo', 'on': not tipo}] + [
        {'clave': k, 'nombre': {'cumpleanos': 'Cumpleaños', 'medicamento': 'Medicamentos', 'cita': 'Citas', 'pago': 'Pagos', 'tarea': 'Tareas', 'dato': 'Datos'}[k], 'on': tipo == k}
        for k, _ in Registro.TIPOS if k != 'dato']
    r = render(request, 'app/agenda.html', {
        'vista': vista, 'vistas': [('dia', 'Día'), ('semana', 'Semana'), ('mes', 'Mes')], 'tipo': tipo, 'chips': chips, 'd': d, 'titulo_cal': titulo, 'es_hoy': es_hoy,
        'antes': antes.isoformat(), 'despues': despues.isoformat(), 'celdas': celdas, 'bloques': bloques,
        'semanas': [celdas[i:i + 7] for i in range(0, len(celdas), 7)] if vista == 'mes' else [],
        'activo': 'agenda', 'sin_calendarios': not u.calendarios.exists(), 'dias_semana': ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'], 'sin_fecha': pendientes_sin_fecha(u)})
    # Recuerda la última vista y el filtro (como AcompañApp)
    r.set_cookie('ceo_vista', vista, max_age=31536000, path=settings.PREFIJO + '/', samesite='Lax')
    r.set_cookie('ceo_tipo', tipo, max_age=31536000, path=settings.PREFIJO + '/', samesite='Lax')
    return r


def _lista_tipo(request, tipos, plantilla, activo, dias=62, extra=None):
    u = request.user
    hoy = _hoy(u)
    ini, fin = rango_dias(u, hoy - timedelta(days=7), dias + 7)
    xs = ocurrencias(u, ini, fin, tipos=tipos)
    registros = u.registros.filter(tipo__in=tipos).prefetch_related('personas').order_by('titulo')
    contexto = {'items': agrupar_repetidos([x for x in xs if x['fecha'] >= hoy or not x['hecho']], hoy), 'registros': registros, 'activo': activo}
    contexto.update(extra or {})
    return render(request, plantilla, contexto)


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
    return render(request, 'app/tareas.html', {'items': agrupar_repetidos([x for x in xs if x['fecha'] >= hoy or not x['hecho']], hoy),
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
        if og.get('generico'):
            messages.info(request, f'Lo guardé, pero {og["sitio"]} no deja ver el contenido sin iniciar sesión. Para tener el nombre y la dirección, '
                                   'toma una captura de pantalla y súbela con "Desde una captura".')
        else:
            messages.success(request, 'Guardado en tus hallazgos.')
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
def archivo(request):
    """Mi archivo: categorías grandes, buscador y lo último guardado."""
    u = request.user
    cat = request.GET.get('c', '')
    q = request.GET.get('q', '').strip()
    base = u.archivos.defer('foto')
    cuentas = dict(base.values_list('categoria').annotate(n=Count('id')))
    items = base
    if cat in dict(Archivo.CATEGORIAS):
        items = items.filter(categoria=cat)
    if q:
        items = items.filter(Q(titulo__icontains=q) | Q(nota__icontains=q))
    return render(request, 'app/archivo.html', {'items': items[:60], 'cat': cat, 'q': q, 'activo': 'archivo',
                                                'categorias': [(v, t, cuentas.get(v, 0)) for v, t in Archivo.CATEGORIAS], 'total': sum(cuentas.values())})


@login_required
def archivo_detalle(request, pk):
    a = get_object_or_404(Archivo.objects.defer('foto'), pk=pk, usuario=request.user)
    if request.method == 'POST':
        a.titulo = (request.POST.get('titulo') or '').strip()[:120] or a.titulo
        if request.POST.get('categoria') in dict(Archivo.CATEGORIAS):
            a.categoria = request.POST['categoria']
        a.nota = (request.POST.get('nota') or '').strip()[:1000]
        a.save(update_fields=['titulo', 'categoria', 'nota'])
        messages.success(request, 'Listo, guardé los cambios.')
        return redirect('archivo_detalle', pk=a.pk)
    return render(request, 'app/archivo_detalle.html', {'arch': a, 'categorias': Archivo.CATEGORIAS, 'activo': 'archivo'})


@login_required
def archivo_foto(request, pk):
    """La foto, solo para su dueña o dueño (nunca en una carpeta pública) y sin guardarla en cachés compartidas."""
    a = get_object_or_404(Archivo, pk=pk, usuario=request.user)
    r = HttpResponse(bytes(a.foto), content_type=a.tipo_mime)
    r['Cache-Control'] = 'private, max-age=3600'
    r['X-Content-Type-Options'] = 'nosniff'
    if request.GET.get('descargar'):
        r['Content-Disposition'] = 'attachment; filename="mi-archivo-%s.jpg"' % a.pk
    return r


@login_required
@require_POST
def archivo_borrar(request, pk):
    get_object_or_404(Archivo, pk=pk, usuario=request.user).delete()
    messages.success(request, 'Borré esa foto de Mi archivo.')
    return redirect('archivo')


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
                                                'contactos': u.contactos.filter(por_clasificar=False), 'rapidos': u.contactos.filter(por_clasificar=True).order_by('-creado'), 'form_cosa': form_cosa, 'activo': 'memoria'})


@login_required
@require_POST
def cosa_borrar(request, pk):
    get_object_or_404(Cosa, pk=pk, usuario=request.user).delete()
    return redirect('memoria')


@login_required
def contacto(request, pk=None, rapido=False):
    c = get_object_or_404(Contacto, pk=pk, usuario=request.user) if pk else None
    form = (ContactoRapidoForm if rapido else ContactoForm)(request.POST or None, instance=c)
    if request.method == 'POST' and form.is_valid():
        c = form.save(commit=False)
        c.usuario = request.user
        if rapido:
            c.por_clasificar = True
        c.save()
        if c.cumpleanos and not c.registros.filter(tipo='cumpleanos').exists():
            r = Registro.objects.create(usuario=request.user, tipo='cumpleanos', titulo=f'Cumpleaños de {c.nombre}', repeticion='FREQ=YEARLY',
                                        inicio=datetime.combine(_proxima_fecha_anual(c.cumpleanos, _hoy(request.user)), datetime.min.time(), tzinfo=zona(request.user)),
                                        todo_el_dia=True, aviso_antes=10080, origen='manual')
            r.personas.add(c)
        messages.success(request, 'Guardado.')
        return redirect('contacto', c.pk)
    if not c:
        return render(request, 'app/form.html', {'form': form, 'titulo': 'Guardar contacto rápido' if rapido else 'Nueva persona', 'activo': 'memoria', 'borrar': ''})
    # Ficha: lo que solo tú sabes de la persona y lo que tienes pendiente con ella (no es otra agenda de contactos)
    hoy = _hoy(request.user)
    ids = set(c.registros.values_list('id', flat=True))
    viene = [x for x in ocurrencias(request.user, *rango_dias(request.user, hoy, 90)) if x['id'] in ids and not x['hecho']][:10]
    return render(request, 'app/persona.html', {'c': c, 'form': form, 'viene': viene, 'datos': c.registros.filter(tipo='dato').order_by('-creado'),
                                                'sin_fecha': c.registros.filter(inicio__isnull=True, hecho_en__isnull=True).exclude(tipo='dato'),
                                                'activo': 'memoria', 'borrar': reverse_lazy_str('contacto_borrar', c.pk)})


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
def contacto_clasificar(request, pk):
    """El botón de la ficha: pasa un contacto rápido a contacto normal (queda en Personas, sin la marca "por clasificar")."""
    c = get_object_or_404(Contacto, pk=pk, usuario=request.user)
    c.por_clasificar = False
    c.save(update_fields=['por_clasificar'])
    messages.success(request, f'Listo: {c.nombre} ya es un contacto normal. Cuéntame quién es y cuándo cumple, si quieres.')
    return redirect('contacto', c.pk)


@login_required
@require_POST
def contacto_borrar(request, pk):
    get_object_or_404(Contacto, pk=pk, usuario=request.user).delete()
    messages.success(request, 'Contacto borrado.')
    return redirect('memoria')


@login_required
def registro(request, pk=None):
    r = get_object_or_404(Registro, pk=pk, usuario=request.user) if pk else None
    if r and r.es_importado:
        return render(request, 'app/cita_importada.html', {'r': r, 'activo': 'agenda', 'volver': request.GET.get('volver') or ''})
    inicial = {}
    if not r and request.GET.get('tipo'):
        inicial['tipo'] = request.GET['tipo']
    if not r and request.GET.get('fecha'):
        inicial['fecha'] = request.GET['fecha']
    form = RegistroForm(request.POST or None, instance=r, usuario=request.user, initial=inicial)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Guardado.')
        if getattr(form, 'aviso_bolsillo', ''):
            messages.warning(request, form.aviso_bolsillo)
        return redirect(request.GET.get('volver') or 'inicio')
    return render(request, 'app/form.html', {'form': form, 'titulo': r.titulo if r else 'Nuevo', 'activo': '',
                                             'borrar': reverse_lazy_str('registro_borrar', r.pk) if r else '', 'registro': r})


@login_required
@require_POST
def registro_borrar(request, pk):
    r = get_object_or_404(Registro, pk=pk, usuario=request.user)
    if r.es_importado:
        messages.error(request, 'Esa cita viene de tu calendario; si la borras aquí volvería a aparecer. Bórrala en tu calendario.')
        return redirect('agenda')
    from .api import instantanea
    request.session['ultimo_borrado'] = instantanea(r)  # para el «Deshacer» del aviso
    r.delete()
    messages.success(request, 'Borrado.', extra_tags='deshacer')
    return redirect('inicio')


@login_required
def diagnostico(request):
    return render(request, 'app/diagnostico.html', {'activo': 'ajustes'})


@login_required
def ajustes(request):
    u = request.user
    form = PerfilForm(request.POST or None, instance=u)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Ajustes guardados.')
        return redirect('ajustes')
    return render(request, 'app/ajustes.html', {'form': form, 'activo': 'ajustes', 'suscripciones': u.suscripciones.filter(activa=True),
                                                'calendarios': u.calendarios.all(), 'zona_nombre': u.zona_horaria})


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
        'usuario': {'nombre': u.nombre, 'correo': u.correo, 'zona_horaria': u.zona_horaria, 'moneda': u.moneda},
        'registros': list(u.registros.values('tipo', 'titulo', 'nota', 'inicio', 'todo_el_dia', 'repeticion', 'aviso_antes', 'fecha_limite',
                                             'monto', 'concepto', 'hecho_en', 'frase_original', 'creado')),
        'contactos': list(u.contactos.values('nombre', 'apodos', 'relacion', 'telefono', 'cumpleanos', 'notas')),
        'enlaces': list(u.enlaces.values('url', 'titulo', 'descripcion', 'categoria', 'lugar', 'nota', 'creado')),
        'cosas': list(u.cosas.values('nombre', 'lugar')),
        'bolsillos': list(u.bolsillos.values('nombre', 'presupuesto', 'archivado')),
        'listas': [{'nombre': l.nombre, 'bolsillo': l.bolsillo.nombre if l.bolsillo else '', 'productos': list(l.items.values('nombre', 'cantidad', 'valor', 'comprado'))} for l in u.listas.select_related('bolsillo')],
    }
    r = HttpResponse(json.dumps(datos, default=str, ensure_ascii=False, indent=2), content_type='application/json; charset=utf-8')
    r['Content-Disposition'] = 'attachment; filename="ceo-assistant-mis-datos.json"'
    return r


def _cuenta_datos(u):
    """Cuántas cosas guardó la persona, para decirle claro qué se va a borrar."""
    return [(n, c) for n, c in [
        ('tareas, citas, pagos, medicamentos y datos', u.registros.count()),
        ('personas en Mi memoria', u.contactos.count()),
        ('Bolsillos', u.bolsillos.count()),
        ('listas', u.listas.count()),
        ('viajes', u.viajes.count()),
        ('calendarios conectados', u.calendarios.count()),
        ('hallazgos guardados', u.enlaces.count()),
        ('fotos y documentos en Mi archivo', u.archivos.count()),
        ('cosas "¿dónde dejé…?"', u.cosas.count()),
    ] if c]


def borrar_datos_de(u):
    """Borra lo que la persona guardó y deja su cuenta, su inicio de sesión y sus ajustes básicos (moneda, zona horaria,
    trato, avisos del celular, autorizaciones). Solo toca a ese usuario. No borra el registro de consumo de IA (LlamadaIA):
    sirve para el tope diario y así "empezar de cero" no sirve para saltárselo."""
    with transaction.atomic():
        Registro.objects.filter(usuario=u).delete()      # también sus avisos
        Lista.objects.filter(usuario=u).delete()         # también sus productos
        Bolsillo.objects.filter(usuario=u).delete()
        Viaje.objects.filter(usuario=u).delete()
        Calendario.objects.filter(usuario=u).delete()
        Contacto.objects.filter(usuario=u).delete()
        Enlace.objects.filter(usuario=u).delete()
        Archivo.objects.filter(usuario=u).delete()
        Cosa.objects.filter(usuario=u).delete()
        ReglaConcepto.objects.filter(usuario=u).delete()
        Frase.objects.filter(usuario=u).delete()
        Correccion.objects.filter(usuario=u).delete()


@login_required
def empezar_de_cero(request):
    """Dos pasos: 1) explicar qué se borra; 2) escribir BORRAR y la contraseña. Solo por POST y con CSRF."""
    u = request.user
    contexto = {'activo': 'ajustes', 'datos': _cuenta_datos(u), 'paso': 1}
    if request.method == 'POST':
        if request.POST.get('paso') == '1':
            contexto['paso'] = 2
        elif request.POST.get('paso') == '2':
            contexto['paso'] = 2
            if request.POST.get('confirmo', '').strip() != 'BORRAR':
                contexto['error'] = 'Escribe la palabra BORRAR, en mayúsculas, tal cual.'
            elif not u.check_password(request.POST.get('clave', '')):
                contexto['error'] = 'La contraseña no es correcta.'
            else:
                borrar_datos_de(u)
                messages.success(request, 'Listo, empezamos de cero. Tu cuenta sigue igual y todo lo que habías guardado se borró.')
                return redirect('inicio')
    return render(request, 'app/empezar_de_cero.html', contexto)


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
    """Panel del piloto (como el del equipo de AcompañApp): usuarios, consumo de IA, lo que más preguntan y lo que no entendió."""
    if not request.user.is_staff:
        return redirect('inicio')
    from .monitoreo import datos_panel
    return render(request, 'app/equipo.html', {**datos_panel(), 'activo': 'equipo'})


@login_required
def probar_sentry(request):
    """Solo equipo: manda UN error de prueba a Sentry (sin datos de nadie) y dice si Sentry está activo."""
    if not request.user.is_staff:
        return redirect('inicio')
    import sentry_sdk
    activo = sentry_sdk.get_client().is_active()
    evento = None
    if activo:
        try:
            raise RuntimeError('Prueba de Sentry (error de mentira, no pasa nada)')
        except RuntimeError as e:
            evento = sentry_sdk.capture_exception(e)
        sentry_sdk.flush(timeout=5)
    return JsonResponse({'sentry_activo': activo, 'evento': evento, 'version': settings.VERSION_APP})


def manifiesto(request):
    p = settings.PREFIJO
    datos = {'name': 'MiAliada · Tu asistente inteligente', 'short_name': 'MiAliada', 'description': 'Tu asistente inteligente. Tú me lo cuentas, yo lo recuerdo y te ayudo a organizarlo.',
             'start_url': f'{p}/', 'scope': f'{p}/', 'display': 'standalone', 'background_color': '#FFF7E6', 'theme_color': '#FFF7E6', 'lang': 'es-CO',
             'icons': [{'src': f'{p}/static/marca/icono-192.png', 'sizes': '192x192', 'type': 'image/png'},
                       {'src': f'{p}/static/marca/icono-512.png', 'sizes': '512x512', 'type': 'image/png'},
                       {'src': f'{p}/static/marca/icono-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}]}
    return JsonResponse(datos, content_type='application/manifest+json')


def sw(request):
    from django.template.loader import render_to_string
    r = HttpResponse(render_to_string('sw.js', {'PREFIJO': settings.PREFIJO, 'VERSION': settings.VERSION_CODIGO}), content_type='application/javascript')
    r['Service-Worker-Allowed'] = settings.PREFIJO + '/'
    r['Cache-Control'] = 'no-cache'
    return r
