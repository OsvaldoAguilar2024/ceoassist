"""Lo que llama la pantalla por detrás (JSON): entender una frase, guardar el borrador, marcar hecho, voz y avisos."""
import json
from datetime import date, datetime, time, timedelta

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from asistente.motor_frases import entender as entender_frase

from .avisos import llaves_vapid
from decimal import Decimal, InvalidOperation

from . import finanzas
from .models import Archivo, Aviso, Bolsillo, Contacto, Correccion, Enlace, ItemLista, Lista, Registro, Suscripcion, zona

CAMPOS = ['tipo', 'titulo', 'fecha', 'hora', 'repeticion', 'aviso_antes', 'monto', 'fecha_limite']


def _json(request):
    try:
        return json.loads(request.body or b'{}')
    except ValueError:
        return {}


@login_required
@require_POST
def entender(request):
    d = _json(request)
    llave = f'entender:{request.user.pk}:{timezone.localdate().isoformat()}'
    n = cache.get(llave, 0)
    if n > 500:
        return JsonResponse({'error': 'Por hoy ya fueron muchas frases. Mañana seguimos.'}, status=429)
    cache.set(llave, n + 1, 26 * 3600)
    if d.get('tipo'):  # eligió el tipo con los botones de «¿Qué es?»: no cuenta como frase nueva en el panel
        from asistente.motor_frases import entender_como
        r = entender_como(request.user, d.get('texto', ''), d['tipo'])
        for b in r.get('borradores') or []:
            b['frase_id'] = d.get('frase_id') if isinstance(d.get('frase_id'), int) else None
        return JsonResponse(r)
    pista = d.get('pista') if isinstance(d.get('pista'), str) else ''
    r = entender_frase(request.user, d.get('texto', ''), pista=pista[:40])
    if (d.get('texto') or '').strip():
        from .monitoreo import registrar
        fid = registrar(request.user, d['texto'], r, d.get('canal'))
        for b in r.get('borradores') or []:
            b['frase_id'] = fid
        r['frase_id'] = fid
    return JsonResponse(r)


def _decimal(v):
    if v in (None, ''):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d >= 0 else None


def _normal(b):
    return {k: (b.get(k) if b.get(k) not in ('', None) else None) for k in CAMPOS}


def _personas_nuevas(u, nuevas):
    """Las personas que nombró y aún no estaban en Mi memoria se crean solas (nombre y relación; nada de formularios)."""
    from asistente.normalizar import sin_tildes
    salida = []
    for n in (nuevas or [])[:5]:
        nombre = str((n or {}).get('nombre') or '').strip()[:80]
        rel = str((n or {}).get('relacion') or '').strip()[:60]
        if not nombre:
            continue
        clave = sin_tildes(nombre.lower())
        c = next((c for c in Contacto.objects.filter(usuario=u) if sin_tildes(c.nombre.lower()) == clave), None)
        if not c:
            # "mi socia Laura" → Laura, relación socia, y "mi socia" queda como apodo para la próxima vez
            c = Contacto.objects.create(usuario=u, nombre=nombre, relacion=rel, apodos=f'mi {rel}' if rel else '')
        salida.append(c)
    return salida


def _guardar_contacto(u, b):
    """Contacto rápido: nombre, teléfono y nota; queda "por clasificar" hasta que la persona lo pase a contacto normal.
    Si ya hay uno con ese mismo teléfono, no se duplica: se le suma la nota. Devuelve (contacto, es_nuevo) o (mensaje de error, False)."""
    from asistente.contacto import formato, solo_digitos
    nombre = (b.get('nombre') or b.get('titulo') or '').strip()[:80]
    if nombre.lower() == 'contacto nuevo':
        nombre = ''
    digitos = solo_digitos(b.get('telefono'))
    if digitos.startswith('57') and len(digitos) in (11, 12):
        digitos = digitos[2:]
    if not nombre and not digitos:
        return 'Escribe al menos el nombre o el celular.', False
    nombre = nombre or f'Contacto {formato(digitos)}'
    nota = (b.get('nota') or '').strip()[:500]
    if digitos:
        for c in Contacto.objects.filter(usuario=u):
            if solo_digitos(c.telefono)[-10:] == digitos[-10:]:
                if nota and nota not in c.notas:
                    c.notas = (c.notas + '\n' + nota).strip()
                    c.save(update_fields=['notas'])
                return c, False
    return Contacto.objects.create(usuario=u, nombre=nombre, telefono=formato(digitos) if digitos else '', notas=nota, por_clasificar=True), True


@login_required
@require_POST
def guardar(request):
    """Guarda los borradores que la persona confirmó. Si cambió algo frente a lo propuesto, queda una Corrección."""
    d = _json(request)
    u = request.user
    tz = zona(u)
    guardados, avisos_bolsillo, omitidos = [], [], []
    inicio_tanda = timezone.now()
    if d.get('autorizo_salud') and not u.salud_autorizada_en:
        u.salud_autorizada_en = timezone.now()
        u.save(update_fields=['salud_autorizada_en'])
    for b, propuesto in zip(d.get('borradores', []), d.get('propuestos', []) or d.get('borradores', [])):
        tipo = b.get('tipo') or 'tarea'
        if tipo == 'enlace':
            from .opengraph import categoria, leer
            import re as _re
            m = _re.search(r'(https?://\S+|www\.\S+)', b.get('frase') or b.get('titulo') or '')
            if m:
                url = m.group(1) if m.group(1).startswith('http') else 'https://' + m.group(1)
                og = leer(url)
                e = Enlace.objects.create(usuario=u, url=url, titulo=og['titulo'] or b.get('titulo', '')[:200], descripcion=og['descripcion'],
                                          imagen=og['imagen'], sitio=og['sitio'], categoria=categoria(url + ' ' + og['titulo'] + ' ' + og['descripcion']),
                                          nota=(b.get('frase') or '').replace(m.group(1), '').strip()[:500])
                guardados.append({'id': e.id, 'tipo': 'enlace', 'titulo': e.titulo or e.url})
            continue
        if tipo == 'contacto':
            c, nuevo = _guardar_contacto(u, b)
            if isinstance(c, str):
                return JsonResponse({'error': c}, status=400)
            guardados.append({'id': c.id, 'tipo': 'contacto', 'titulo': c.nombre, 'ya_existia': not nuevo})
            if isinstance(b.get('frase_id'), int):
                from .models import Frase
                Frase.objects.filter(pk=b['frase_id'], usuario=u).update(guardada=True)
            continue
        if b.get('salud') and not u.salud_autorizada_en:
            return JsonResponse({'error': 'Para guardar datos de salud necesito tu autorización.', 'pide_salud': True}, status=400)
        if tipo == 'pago' and not b.get('es_otro_gasto') and finanzas.gasto_repetido(u, b.get('monto'), antes_de=inicio_tanda):
            omitidos.append(b.get('titulo') or 'gasto')  # el mismo monto guardado hace poco y la persona no dijo que es otro: no se duplica
            continue
        f = date.fromisoformat(b['fecha']) if b.get('fecha') else None
        h = time.fromisoformat(b['hora']) if b.get('hora') else None
        r = Registro(usuario=u, tipo=tipo, titulo=(b.get('titulo') or 'Sin título')[:160],
                     inicio=datetime.combine(f, h or time(0, 0), tzinfo=tz) if f else None, todo_el_dia=bool(f and not h),
                     hora_aproximada=bool(b.get('hora_aproximada')) and bool(h), repeticion=b.get('repeticion') or '',
                     aviso_antes=int(b.get('aviso_antes') or 0), fecha_limite=date.fromisoformat(b['fecha_limite']) if b.get('fecha_limite') else None,
                     monto=_decimal(b.get('monto')), nota=(b.get('nota') or '')[:2000],
                     frase_original=(b.get('frase') or '')[:1000], origen=b.get('origen') if b.get('origen') in ('reglas', 'ia') else 'manual')
        pagado = tipo == 'pago' and b.get('estado') == 'pagado'
        if pagado:  # un gasto que ya ocurrió: queda pagado, con su fecha, sin avisos ni repetición
            if not f:
                f = timezone.localtime(timezone.now(), tz).date()
            f = min(f, timezone.localtime(timezone.now(), tz).date())  # un gasto ya hecho nunca queda en el futuro
            r.inicio, r.todo_el_dia, r.hora_aproximada, r.repeticion, r.aviso_antes = datetime.combine(f, time(0, 0), tzinfo=tz), True, False, '', 0
            r.fecha_limite, r.avisar, r.hecho_en = None, False, timezone.now()
        if tipo == 'pago':
            from asistente.conceptos import CONCEPTOS
            r.concepto = b.get('concepto') if b.get('concepto') in CONCEPTOS else (finanzas.concepto_para(u, r.titulo) or 'otros')
            r.bolsillo = Bolsillo.objects.filter(usuario=u, pk=b['bolsillo']).first() if isinstance(b.get('bolsillo'), int) else None
            if not r.bolsillo_id:  # sin fondo elegido: el que se llama como el concepto (restaurantes → fondo Restaurante)
                r.bolsillo = finanzas.bolsillo_por_concepto(u, r.concepto)
        try:
            r.full_clean(exclude=['usuario', 'bolsillo'])
        except Exception as e:
            return JsonResponse({'error': 'Revisa los datos: ' + '; '.join(sum(getattr(e, 'message_dict', {'': [str(e)]}).values(), []))}, status=400)
        r.save()
        if pagado and r.bolsillo_id:
            alerta = finanzas.revisar_bolsillo(r.bolsillo)
            if alerta:
                avisos_bolsillo.append(alerta)
        ids = [i for i in b.get('personas') or [] if isinstance(i, int)]
        contactos = list(Contacto.objects.filter(usuario=u, id__in=ids)) if ids else []
        contactos += _personas_nuevas(u, b.get('nuevas'))
        if contactos:
            r.personas.set(contactos)
            if tipo == 'cumpleanos' and f and len(contactos) == 1 and not contactos[0].cumpleanos:
                contactos[0].cumpleanos = f
                contactos[0].save(update_fields=['cumpleanos'])
        if tipo == 'cumpleanos' and f and b.get('regalo'):
            # "¿Reservamos tiempo para buscar el regalo?": una tarea cada año, una semana antes (sale a las 8 a. m.)
            quien = contactos[0].nombre if len(contactos) == 1 else r.titulo.replace('Cumpleaños de ', '').replace('cumpleaños de ', '')
            regalo = Registro.objects.create(usuario=u, tipo='tarea', titulo=f'Buscar regalo para {quien}'[:160], todo_el_dia=True,
                                             inicio=datetime.combine(f - timedelta(days=7), time(0, 0), tzinfo=tz), repeticion='FREQ=YEARLY',
                                             aviso_antes=0, origen=r.origen, nota=f'Cumpleaños: {f.day}/{f.month}')
            if contactos:
                regalo.personas.set(contactos)
        if tipo == 'pago' and r.concepto != (propuesto.get('concepto') or r.concepto):
            finanzas.aprender(u, r.titulo, r.concepto)  # la persona lo corrigió: la próxima vez ya sale así
        antes, ahora_ = _normal(propuesto), _normal(b)
        cambios = [k for k in CAMPOS if str(antes[k] or '') != str(ahora_[k] or '')]
        if cambios:
            Correccion.objects.create(usuario=u, frase=b.get('frase') or '', propuesto=antes, guardado=ahora_, campos=','.join(cambios),
                                      origen=b.get('origen') or 'reglas')
        guardados.append({'id': r.id, 'tipo': r.tipo, 'titulo': r.titulo})
        if isinstance(b.get('frase_id'), int):
            from .models import Frase
            Frase.objects.filter(pk=b['frase_id'], usuario=u).update(guardada=True, **({'corregida': True} if cambios else {}))
    return JsonResponse({'ok': True, 'guardados': guardados, 'avisos': avisos_bolsillo, 'omitidos': omitidos})


@login_required
@require_POST
def lista(request):
    """Agrega productos a una lista de compras (la crea si no existe): lo que la persona confirmó en la tarjeta de voz."""
    d = _json(request)
    u = request.user
    l = Lista.objects.filter(usuario=u, pk=d.get('lista_id')).first() if isinstance(d.get('lista_id'), int) else None
    if not l:
        nombre = str(d.get('nombre') or '').strip()[:60]
        if not nombre:
            return JsonResponse({'error': 'No sé de qué lista hablas.'}, status=400)
        l = Lista.objects.filter(usuario=u, nombre__iexact=nombre).first() or Lista.objects.create(usuario=u, nombre=nombre)
    n = 0
    for i in (d.get('items') or [])[:30]:
        nombre = str((i or {}).get('nombre') or '').strip()[:120]
        if nombre:
            ItemLista.objects.create(lista=l, nombre=nombre, cantidad=str((i or {}).get('cantidad') or '')[:20])
            n += 1
    if isinstance(d.get('frase_id'), int):
        from .models import Frase
        Frase.objects.filter(pk=d['frase_id'], usuario=u).update(guardada=True)
    return JsonResponse({'ok': True, 'respuesta': f'Listo: agregué {n} producto{"s" if n != 1 else ""} a {l.nombre}.' if n else f'Listo: creé la lista {l.nombre}.', 'lista': l.pk})


@login_required
@require_POST
def mercado_comparar(request):
    """Tirilla en dos (o más) fotos: se juntan los productos de todas las partes y se compara UNA sola vez contra la lista abierta."""
    from motor import cierre
    d = _json(request)
    productos, vistos = [], set()
    for p in (d.get('productos') or [])[:120]:
        p = str(p).strip()
        if p and p.lower() not in vistos:
            vistos.add(p.lower())
            productos.append(p)
    c = cierre.propuesta(request.user, productos)
    if not c:
        return JsonResponse({'error': 'No encontré una lista de mercado abierta para comparar.'}, status=404)
    return JsonResponse({'cierre': c})


@login_required
@require_POST
def mercado_cerrar(request):
    """Confirmar el cierre de la compra: marca lo que se compró; lo comprado de más queda anotado. Con «proxima», lo que faltó pasa a la semana siguiente (como «Guardar para la próxima semana» de la lista). El gasto de la factura lo guarda la pantalla con el flujo de siempre (respeta duplicados)."""
    d = _json(request)
    l = Lista.objects.filter(usuario=request.user, pk=d.get('lista_id')).first() if isinstance(d.get('lista_id'), int) else None
    if not l:
        return JsonResponse({'error': 'No encontré esa lista.'}, status=404)
    ids = lambda k: [i for i in (d.get(k) or []) if isinstance(i, int)][:200]
    comprados, faltaron = ids('comprados'), ids('no_comprados')
    l.items.filter(pk__in=comprados).update(comprado=True)
    l.items.filter(pk__in=faltaron).update(comprado=False)
    for n in [str(x).strip()[:120] for x in (d.get('de_mas') or [])[:30] if str(x).strip()]:
        ItemLista.objects.create(lista=l, nombre=n, comprado=True)
    quedan = l.items.filter(comprado=False).count()
    if d.get('proxima'):  # lo que faltó pasa a la semana siguiente, igual que el botón de la lista
        from .views_mercado import pasar_a_proxima
        quedan = pasar_a_proxima(request.user, l)
    return JsonResponse({'ok': True, 'quedan': quedan, 'lista': l.pk})


@login_required
@require_POST
def viaje(request):
    """Crea el viaje que la persona confirmó en la tarjeta de voz (con la lista sugerida si la pidió)."""
    from . import viajes as srv
    d = _json(request)
    u = request.user
    destino = str(d.get('destino') or '').strip()[:80]
    if not destino:
        return JsonResponse({'error': 'Dime a dónde viajas.'}, status=400)

    def fecha(v):
        try:
            return date.fromisoformat(v) if v else None
        except (TypeError, ValueError):
            return None
    ida, vuelta = fecha(d.get('ida')), fecha(d.get('vuelta'))
    if ida and vuelta and vuelta < ida:
        vuelta = None
    v = srv.crear(u, destino, ida, vuelta, _decimal(d.get('presupuesto')), d.get('sugeridas') if d.get('sugeridas') in srv.SUGERIDAS else None)
    if isinstance(d.get('frase_id'), int):
        from .models import Frase
        Frase.objects.filter(pk=d['frase_id'], usuario=u).update(guardada=True)
    from django.urls import reverse
    return JsonResponse({'ok': True, 'respuesta': f'Listo: creé tu viaje a {v.destino}.', 'url': reverse('viaje', args=[v.pk])})


@login_required
@require_POST
def fondo(request):
    """Crea el fondo (bolsillo) que la persona confirmó en la tarjeta de voz."""
    from django.urls import reverse
    from asistente.dinero import formato, leer
    from .models import Bolsillo
    d = _json(request)
    u = request.user
    nombre = str(d.get('nombre') or '').strip()[:60]
    presupuesto = leer(d.get('presupuesto'))
    if not nombre:
        return JsonResponse({'error': 'Dime cómo se llama el fondo.'}, status=400)
    if not presupuesto or presupuesto <= 0:
        return JsonResponse({'error': 'Escribe el presupuesto del fondo, por ejemplo 1.000.000.'}, status=400)
    b = Bolsillo.objects.filter(usuario=u, nombre__iexact=nombre).first()
    if b:
        return JsonResponse({'ok': True, 'respuesta': f'Ya tenías el fondo {b.nombre}.', 'url': reverse('bolsillo', args=[b.pk])})
    b = Bolsillo.objects.create(usuario=u, nombre=nombre, presupuesto=presupuesto)
    if isinstance(d.get('frase_id'), int):
        from .models import Frase
        Frase.objects.filter(pk=d['frase_id'], usuario=u).update(guardada=True)
    return JsonResponse({'ok': True, 'respuesta': f'Listo: creé el fondo {b.nombre} con {formato(b.presupuesto, u.moneda)}.', 'url': reverse('bolsillo', args=[b.pk])})


@login_required
@require_POST
def menu(request):
    """Llena las casillas del menú semanal que la persona confirmó en la tarjeta de voz."""
    from django.contrib import messages
    from django.urls import reverse
    from asistente.menu_voz import NOMBRE_COMIDA, NOMBRE_DIA
    from . import menu as srv
    d = _json(request)
    u = request.user
    hechas, semana = [], None
    for c in (d.get('casillas') or [])[:15]:
        try:
            lunes, dia = date.fromisoformat(str(c.get('semana'))), int(c.get('dia'))
        except (TypeError, ValueError):
            continue
        plato = srv.poner(u, lunes, dia, str(c.get('comida') or ''), str(c.get('plato') or ''))
        if plato:
            semana = semana or srv.lunes_de(lunes)
            hechas.append(f'{NOMBRE_DIA[dia]} · {NOMBRE_COMIDA[c["comida"]]}')
    if not hechas:
        return JsonResponse({'error': 'No pude anotar eso en el menú.'}, status=400)
    if isinstance(d.get('frase_id'), int):
        from .models import Frase
        Frase.objects.filter(pk=d['frase_id'], usuario=u).update(guardada=True)
    messages.success(request, ('Dijiste «' + str(d.get('dicho') or '').strip()[:120] + '». ' if d.get('dicho') else '') + 'Quedó en ' + ', '.join(hechas) + '.')
    return JsonResponse({'ok': True, 'respuesta': 'Listo: quedó en tu menú.', 'url': reverse('mercado_menu') + '?semana=' + semana.isoformat()})


@login_required
@require_POST
def editar(request):
    """Aplica el cambio que la persona confirmó en la tarjeta (cancelar, mover o marcar hecho)."""
    from asistente.editar import aplicar
    d = _json(request)
    try:
        texto = aplicar(request.user, d)
    except (ValueError, KeyError) as e:
        return JsonResponse({'error': str(e) or 'No se pudo.'}, status=400)
    if isinstance(d.get('frase_id'), int):
        from .models import Frase
        Frase.objects.filter(pk=d['frase_id'], usuario=request.user).update(guardada=True)
    return JsonResponse({'ok': True, 'respuesta': texto})


@login_required
@require_POST
def gasto_deshacer(request):
    """«Deshacer» del aviso «Guardé $131.900 en Mercado»: borra ese gasto (solo pagos de la persona)."""
    r = Registro.objects.filter(usuario=request.user, pk=_json(request).get('id'), tipo='pago').first()
    if not r:
        return JsonResponse({'error': 'No existe'}, status=404)
    r.delete()
    return JsonResponse({'ok': True})


@login_required
@require_POST
def gasto_concepto(request):
    """«Cambiar concepto» del mismo aviso: queda en el pago y la app lo aprende para la próxima vez."""
    from asistente.conceptos import CONCEPTOS, nombre
    d = _json(request)
    r = Registro.objects.filter(usuario=request.user, pk=d.get('id'), tipo='pago').first()
    if not r or d.get('concepto') not in CONCEPTOS:
        return JsonResponse({'error': 'No existe'}, status=404)
    r.concepto = d['concepto']
    campos = ['concepto']
    if not r.bolsillo_id:
        r.bolsillo = finanzas.bolsillo_por_concepto(request.user, r.concepto)
        if r.bolsillo_id:
            campos.append('bolsillo')
    r.save(update_fields=campos)
    finanzas.aprender(request.user, r.titulo, r.concepto)
    aviso = finanzas.revisar_bolsillo(r.bolsillo) if r.bolsillo_id and r.hecho_en else ''
    return JsonResponse({'ok': True, 'nombre': nombre(r.concepto), 'aviso': aviso})


@login_required
@require_POST
def hecho(request):
    """Marca hecho (o deshace). En los que se repiten, solo esa vez."""
    d = _json(request)
    r = Registro.objects.filter(usuario=request.user, pk=d.get('id')).first()
    if not r:
        return JsonResponse({'error': 'No existe'}, status=404)
    deshacer = bool(d.get('deshacer'))
    real = _decimal(d.get('monto')) if r.tipo == 'pago' and not deshacer else None  # "Ya pagué": el monto real puede ser otro
    if real and real != r.monto and not r.repeticion:  # en los que se repiten el monto es el de todas las veces
        r.monto = real
        r.save(update_fields=['monto'])
    if r.repeticion and d.get('ocurrencia'):
        oc = datetime.fromisoformat(d['ocurrencia'])
        a, _ = Aviso.objects.get_or_create(registro=r, ocurrencia=oc)
        a.hecho = None if deshacer else timezone.now()
        a.save(update_fields=['hecho'])
    else:
        r.hecho_en = None if deshacer else timezone.now()
        r.save(update_fields=['hecho_en'])
    aviso = finanzas.revisar_de_registro(r) if r.bolsillo_id else ''
    if aviso:
        from django.contrib import messages
        messages.warning(request, aviso)
    return JsonResponse({'ok': True, 'aviso': aviso})


@require_GET
def vapid(request):
    return JsonResponse({'llave': llaves_vapid()[0]})


@login_required
@require_POST
def suscripcion(request):
    d = _json(request)
    s = d.get('suscripcion') or {}
    ll = s.get('keys') or {}
    if not (s.get('endpoint') and ll.get('p256dh') and ll.get('auth')):
        return JsonResponse({'error': 'Suscripción incompleta'}, status=400)
    Suscripcion.objects.update_or_create(endpoint=s['endpoint'], defaults={
        'usuario': request.user, 'p256dh': ll['p256dh'], 'auth': ll['auth'], 'activa': True,
        'nombre': (request.META.get('HTTP_USER_AGENT') or '')[:120]})
    return JsonResponse({'ok': True})


@login_required
@require_POST
def probar_aviso(request):
    from .avisos import enviar
    from django.conf import settings
    r = enviar(request.user, {'titulo': 'MiAliada', 'texto': '¡Listo! Así te llegarán los recordatorios.', 'url': settings.PREFIJO + '/', 'tag': 'prueba'})
    return JsonResponse({'resultado': r})


@login_required
@require_POST
def escuchar(request):
    """Voz por internet (Whisper en Groq) para navegadores sin reconocimiento de voz. Copiado de AcompañApp."""
    import logging
    import urllib.error
    from motor.transcribir import EXT, MAX_BYTES, revisar, transcribir
    log = logging.getLogger('ceo.voz')
    tipo = (request.content_type or '').split(';')[0].strip().lower()
    if not tipo.startswith('audio/'):
        return JsonResponse({'error': 'Formato de audio no válido.'}, status=400)
    audio = request.body
    if not audio or len(audio) > MAX_BYTES:
        return JsonResponse({'error': 'La grabación es muy larga. Intenta algo más corto.'}, status=400)
    llave = f'escuchar:{request.user.pk}:{timezone.localdate().isoformat()}'
    n = cache.get(llave, 0)
    if n >= 150:
        return JsonResponse({'error': 'Por hoy ya usaste mucho la voz. Puedes seguir escribiendo.'}, status=429)
    cache.set(llave, n + 1, 26 * 3600)
    nombres = ', '.join(c.nombre.split()[0] for c in request.user.contactos.all()[:15])
    pista = 'Recordatorios, citas, pagos y tareas en español de Colombia.' + (f' Personas: {nombres}.' if nombres else '')
    if len(audio) < 4000:  # un audio así de corto es silencio o un toque: no se manda (Whisper "inventa" el texto de apoyo)
        return JsonResponse({'texto': '', 'error': 'No te escuché. Habla un poco más cerca y vuelve a intentarlo.'}, status=422)
    try:
        texto = transcribir(audio, tipo, pista)
    except RuntimeError:
        return JsonResponse({'error': 'La voz por internet aún no está activada.'}, status=503)
    except urllib.error.HTTPError as e:
        log.warning('Groq %s: %s', e.code, e.read()[:300])
        if e.code == 429:  # plan gratis: whisper-large-v3-turbo permite 7.200 s de audio al día entre todas las personas
            return JsonResponse({'error': 'La voz por internet llegó a su límite de hoy. Puedes seguir escribiendo.'}, status=429)
        return JsonResponse({'error': 'No pude entender en este momento. Intenta de nuevo.'}, status=502)
    except Exception as e:
        log.warning('Groq: %s', e)
        return JsonResponse({'error': 'No pude entender. Revisa el internet e intenta de nuevo.'}, status=502)
    texto, estado = revisar(texto, pista)
    if estado == 'eco':
        log.warning('Voz descartada: se parecía al texto de apoyo o era una frase inventada (usuario %s, %s bytes)', request.user.pk, len(audio))
        return JsonResponse({'texto': '', 'error': 'No te escuché bien. Intenta otra vez, un poco más cerca del micrófono.'}, status=422)
    from asistente.ruido import MENSAJE_DICTADO, transcripcion_basura
    if transcripcion_basura(texto, len(audio)):
        log.warning('Voz descartada por ruido (usuario %s, %s bytes)', request.user.pk, len(audio))
        return JsonResponse({'texto': '', 'ruido': True, 'mensaje': MENSAJE_DICTADO})
    return JsonResponse({'texto': texto, 'dudoso': estado == 'dudoso'})


@login_required
@require_POST
def ruido(request):
    """¿El texto dictado en el navegador parece ruido? Se pregunta antes de mostrar "¿Dijiste esto?"."""
    from asistente.ruido import MENSAJE_DICTADO, transcripcion_basura
    basura = transcripcion_basura(str(_json(request).get('texto') or ''))
    return JsonResponse({'ruido': basura, 'mensaje': MENSAJE_DICTADO if basura else ''})


@login_required
@require_POST
def guardar_lugar(request):
    """Guarda en Descubrimientos el lugar que la persona confirmó (desde una captura) y, si quiso, un recordatorio para ir."""
    import urllib.parse
    d = _json(request)
    u = request.user
    nombre = (d.get('nombre') or '').strip()[:200]
    if not nombre:
        return JsonResponse({'error': 'Falta el nombre del lugar.'}, status=400)
    direccion, ciudad = (d.get('direccion') or '').strip()[:200], (d.get('ciudad') or '').strip()[:80]
    insta = (d.get('instagram') or '').strip().lstrip('@')
    url = (d.get('web') or '').strip()
    if not url.startswith(('http://', 'https://')):
        url = f'https://www.instagram.com/{urllib.parse.quote(insta)}/' if insta else \
            'https://www.google.com/maps/search/?api=1&query=' + urllib.parse.quote(', '.join(x for x in (nombre, direccion, ciudad) if x))
    categoria = d.get('categoria') if d.get('categoria') in dict(Enlace.CATEGORIAS) else 'otro'
    nota = ' · '.join(x for x in ((d.get('resumen') or '').strip(), ('Tel. ' + d['telefono'].strip()) if d.get('telefono') else '',
                                  ('@' + insta) if insta else '') if x)[:500]
    e = Enlace.objects.create(usuario=u, url=url[:600], titulo=nombre, descripcion=direccion, sitio='Instagram' if 'instagram.com' in url else '',
                              categoria=categoria, lugar=ciudad, direccion=direccion, nota=nota)
    respuesta = {'ok': True, 'enlace': e.id, 'titulo': nombre}
    if d.get('recordar_fecha'):
        try:
            f = date.fromisoformat(d['recordar_fecha'])
        except ValueError:
            return JsonResponse({'error': 'La fecha del recordatorio no es válida.'}, status=400)
        r = Registro.objects.create(usuario=u, tipo='tarea', titulo=f'Ir a {nombre}'[:160], inicio=datetime.combine(f, time(0, 0), tzinfo=zona(u)),
                                    todo_el_dia=True, aviso_antes=0, nota=f'{direccion} {ciudad}\n{url}'.strip()[:2000], origen='manual')
        respuesta['registro'] = r.id
    return JsonResponse(respuesta)


@login_required
@require_POST
def archivo_guardar(request):
    """Guarda en Mi archivo la foto (el cuerpo de la petición, ya achicada) con el título y la categoría que la persona confirmó."""
    u = request.user
    tipo = (request.content_type or '').split(';')[0].strip().lower()
    datos = request.body
    if tipo not in ('image/jpeg', 'image/png', 'image/webp') or not datos:
        return JsonResponse({'error': 'No pude recibir la foto. Tómala otra vez.'}, status=400)
    if len(datos) > Archivo.MAX_FOTO:
        return JsonResponse({'error': 'La foto pesa demasiado. Tómala otra vez un poco más lejos.'}, status=400)
    titulo = (request.GET.get('titulo') or '').strip()[:120] or 'Documento'
    categoria = request.GET.get('categoria') if request.GET.get('categoria') in dict(Archivo.CATEGORIAS) else 'documentos'
    from django.db.models import Count, Sum
    mios = u.archivos.aggregate(n=Count('id'), peso=Sum('peso'))
    if (mios['n'] or 0) >= Archivo.MAX_ARCHIVOS or (mios['peso'] or 0) + len(datos) > Archivo.MAX_TOTAL:
        return JsonResponse({'error': 'Mi archivo ya está lleno. Borra alguna foto que no necesites y vuelve a intentarlo.'}, status=400)
    a = Archivo.objects.create(usuario=u, titulo=titulo, categoria=categoria, foto=datos, tipo_mime=tipo, peso=len(datos))
    return JsonResponse({'ok': True, 'id': a.id, 'titulo': a.titulo, 'categoria': a.get_categoria_display()})


# Campos de un Registro que se devuelven al «Deshacer» un borrado (no hay papelera: se guarda una copia en la sesión).
_COPIA = ['tipo', 'titulo', 'nota', 'inicio', 'todo_el_dia', 'hora_aproximada', 'repeticion', 'aviso_antes', 'avisar', 'fecha_limite',
          'monto', 'concepto', 'bolsillo_id', 'viaje_id', 'hecho_en', 'frase_original', 'origen']


def instantanea(r):
    """Copia de un registro, en JSON, para poder devolverlo."""
    datos = {}
    for k in _COPIA:
        v = getattr(r, k)
        datos[k] = v.isoformat() if hasattr(v, 'isoformat') else (str(v) if isinstance(v, Decimal) else v)
    datos['personas'] = list(r.personas.values_list('pk', flat=True))
    datos['avisos_hechos'] = [[a.ocurrencia.isoformat(), a.hecho.isoformat()] for a in r.avisos.exclude(hecho=None)]
    return datos


@login_required
@require_POST
def registro_restaurar(request):
    """«Deshacer» de «Borrado»: vuelve a crear lo último que borró la persona (una sola vez)."""
    d = request.session.pop('ultimo_borrado', None)
    if not d:
        return JsonResponse({'error': 'Ya no se puede deshacer'}, status=404)
    campos = {k: d[k] for k in _COPIA if k in d}
    for k in ('inicio', 'hecho_en'):
        campos[k] = datetime.fromisoformat(campos[k]) if campos.get(k) else None
    campos['fecha_limite'] = date.fromisoformat(campos['fecha_limite']) if campos.get('fecha_limite') else None
    campos['monto'] = Decimal(campos['monto']) if campos.get('monto') else None
    if campos.get('bolsillo_id') and not Bolsillo.objects.filter(pk=campos['bolsillo_id'], usuario=request.user).exists():
        campos['bolsillo_id'] = None
    if campos.get('viaje_id'):
        from .models import Viaje
        if not Viaje.objects.filter(pk=campos['viaje_id'], usuario=request.user).exists():
            campos['viaje_id'] = None
    r = Registro.objects.create(usuario=request.user, **campos)
    r.personas.set(Contacto.objects.filter(usuario=request.user, pk__in=d.get('personas', [])))
    for oc, h in d.get('avisos_hechos', []):
        Aviso.objects.create(registro=r, ocurrencia=datetime.fromisoformat(oc), hecho=datetime.fromisoformat(h))
    return JsonResponse({'ok': True, 'id': r.pk})


@login_required
@require_POST
def evento(request):
    """Aviso técnico del navegador (solo «instalacion»). El middleware de analítica lo registra; aquí no se guarda nada."""
    return JsonResponse({'ok': True})
