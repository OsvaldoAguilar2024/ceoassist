"""Cambiar lo que ya está guardado, hablando: "cancela la cita del dentista", "pasa la reunión con Camila al viernes",
"ya pagué la tarjeta". Sin IA: se busca el registro por las palabras del título (y la fecha si la dice) y SIEMPRE se
muestra para confirmar antes de tocar nada. Si no encuentra a qué se refiere, devuelve None y la frase sigue su camino
normal (así "cancelar la suscripción de Netflix el viernes" se vuelve una tarea nueva)."""
import re
from datetime import datetime, time, timedelta

from django.utils import timezone

from . import fechas as fechas_mod
from .normalizar import normalizar, sin_tildes
from .textos import fecha_texto, hora_texto

CANCELAR = re.compile(r'^(?:por favor )?(?:cancela(?:r|me|la|lo|las|los)?|borra(?:r|me|la|lo)?|elimina(?:r|me|la|lo)?|quita(?:r|me|la|lo)?|anula(?:r|la|lo)?|'
                      r'suspende(?:r|la|lo)?)\b|^ya no (?:voy|tengo|hay|va|vamos)\b|^se cancelo\b')
MOVER = re.compile(r'^(?:por favor )?(?:pasa(?:r|me|la|lo)?|mueve(?:me|la|lo)?|mover|cambia(?:r|me|la|lo)?|corre(?:r|me|la|lo)?|aplaza(?:r|la|lo)?|'
                   r'reprograma(?:r|me|la|lo)?|pospon(?:er|la|lo)|posterga(?:r|la|lo)?|adelanta(?:r|me|la|lo)?)\b|\bse (?:paso|movio|cambio|corrio|aplazo)\b')
HECHO = re.compile(r'^(?:ya )(?:pague|llame|compre|envie|mande|hice|termine|fui|recogi|entregue|reserve|confirme|renove|hable|devolvi|'
                   r'consigne|transferi|abone|revise|imprimi|firme|lleve|traje|saque|arregle|escribi)\b|'
                   r'^marca(?:r|la|lo|me)? (?:como )?(?:hech[oa]|list[oa]|pagad[oa])\b|^(?:ya )?(?:esta|quedo) (?:list[oa]|hech[oa]|pagad[oa])\b')
# Lo que el verbo "ya pagué/ya llamé" aporta al título ("pagar la tarjeta", "llamar a mi mamá")
VERBO_HECHO = {'pague': 'pagar', 'llame': 'llamar', 'compre': 'comprar', 'envie': 'enviar', 'mande': 'mandar', 'hice': 'hacer',
               'termine': 'terminar', 'recogi': 'recoger', 'entregue': 'entregar', 'reserve': 'reservar', 'confirme': 'confirmar',
               'renove': 'renovar', 'devolvi': 'devolver', 'consigne': 'consignar', 'transferi': 'transferir', 'abone': 'abonar',
               'revise': 'revisar', 'imprimi': 'imprimir', 'firme': 'firmar', 'lleve': 'llevar', 'traje': 'traer', 'saque': 'sacar',
               'arregle': 'arreglar', 'escribi': 'escribir', 'hable': 'hablar'}
VACIAS = set('el la los las lo un una unos unas de del al a en por para con sin se me mi mis tu su sus le les y o que ya no '
             'cancela cancelar cancelame cancelala cancelalo borra borrar borrame borrala borralo elimina eliminar eliminala eliminalo quita quitar '
             'quitala quitalo anula anular suspende pasa pasar pasame pasala pasalo mueve muevela muevelo mover cambia cambiar cambiala cambialo '
             'corre correr correla correlo aplaza aplazar aplazala reprograma reprogramar reprogramala posponer posponla posterga postergar adelanta '
             'adelantar adelantala marca marcar marcala marcalo como hecho hecha listo lista pagado pagada esta quedo voy tengo hay va vamos '
             'favor ese esa eso este esto aquello todo toda cosa hoy manana pasado proximo proxima semana mes dia dias hora horas '
             'lunes martes miercoles jueves viernes sabado domingo tarde noche am pm'.split()) | set(VERBO_HECHO)
FECHA_EXPLICITA = re.compile(r'\b(hoy|manana|pasado manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo|semana|mes|proxim[oa]|'
                             r'enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b|\bel \d{1,2}\b|\d{1,2}/\d{1,2}')
DESTINO = re.compile(r'\s(?=(?:para|al|a las|a la|hasta)\s)')


def _raiz(w):
    w = sin_tildes(w.lower())
    for suf in ('ciones', 'cion', 'es', 's'):
        if len(w) > 5 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _palabras(t):
    return {_raiz(w) for w in re.findall(r'[a-z0-9ñ]+', t) if len(w) > 2 and w not in VACIAS and not w.isdigit()}


def _parecido(a, b):
    return a == b or (len(a) >= 4 and len(b) >= 4 and (a.startswith(b) or b.startswith(a)))


def detectar(usuario, frase, ahora):
    """ahora: datetime local sin zona. Devuelve el borrador de cambio o None."""
    normal, _ = normalizar(frase)
    t = ' '.join(normal.split())
    if MOVER.search(t):
        cambio = 'mover'
    elif CANCELAR.search(t):
        cambio = 'cancelar'
    elif HECHO.search(t):
        cambio = 'hecho'
    else:
        return None

    nueva_fecha = nueva_hora = None
    origen = t
    if cambio == 'mover':
        # "pasa la cita del jueves al viernes a las 10": el destino es lo que va después del último "al/para/a las"
        cortes = [m.start() for m in DESTINO.finditer(' ' + t)]
        for c in cortes:
            destino = t[c:].strip()
            r = fechas_mod.extraer(re.sub(r'^al\s', 'el ', destino), ahora)
            if r.fecha or r.hora:
                nueva_fecha = r.fecha if FECHA_EXPLICITA.search(destino) else None
                nueva_hora = r.hora
                origen = t[:c]
                break
        if not (nueva_fecha or nueva_hora):
            return None

    # Fecha de lo que quiere cambiar ("lo de mañana", "la cita del jueves")
    r0 = fechas_mod.extraer(re.sub(r'\b(?:de|del) (hoy|manana|pasado manana)\b', r'\1', origen), ahora)
    fecha_origen = r0.fecha if FECHA_EXPLICITA.search(origen) else None
    # Palabras fuertes (lo propio del título: "dentista", "tarjeta", "Camila") y débiles (el verbo y el tipo: "pagar", "cita")
    TIPOS_PAL = {'cita', 'reunion', 'pago', 'tarea', 'cumpleano', 'cumple', 'medicamento', 'recordatorio', 'pendiente', 'compromiso'}
    palabras = _palabras(origen)
    debiles = {p for p in palabras if p in TIPOS_PAL}
    m = re.match(r'^(?:ya )?(\w+)', t)
    if cambio == 'hecho' and m and m.group(1) in VERBO_HECHO:
        debiles.add(_raiz(VERBO_HECHO[m.group(1)]))
    fuertes = palabras - debiles
    if not fuertes and not debiles and not fecha_origen:
        return None

    from organizar.agenda import item, ocurrencias, rango_dias
    from organizar.models import zona
    hoy = ahora.date()
    desde = hoy if cambio != 'hecho' else hoy - timedelta(days=20)
    ini, fin = rango_dias(usuario, desde, 150)
    items = [x for x in ocurrencias(usuario, ini, fin, incluir_hechos=False) if x['tipo'] != 'dato']
    vistos = set()
    unicos = []
    for x in items:  # de los que se repiten, la próxima vez (o la de la fecha que dijo)
        if fecha_origen and x['fecha'] != fecha_origen:
            continue
        if x['id'] in vistos:
            continue
        if x['repite'] and x['fecha'] < hoy and cambio != 'hecho':
            continue
        vistos.add(x['id'])
        unicos.append(x)
    if not fecha_origen:
        tz = zona(usuario)
        unicos += [item(r, None, None, tz) for r in usuario.registros.filter(inicio__isnull=True, hecho_en__isnull=True).exclude(tipo='dato')]

    def puntaje(x):
        titulo = _palabras(' '.join(normalizar(x['titulo'] + ' ' + ' '.join(x['personas']))[0].split())) | {_raiz(sin_tildes(x['tipo_nombre'].lower()))}
        f = sum(1 for p in fuertes if any(_parecido(p, w) for w in titulo))
        d = sum(1 for p in debiles if any(_parecido(p, w) for w in titulo))
        if fuertes and not f:
            return 0
        return f + d / 10

    if fuertes or debiles:
        con = [(puntaje(x), x) for x in unicos]
        mejor = max((p for p, _ in con), default=0)
        if mejor == 0:
            return _no_encontre(cambio, t)
        candidatos = [x for p, x in con if p == mejor]
    else:
        candidatos = unicos
    if not candidatos:
        return _no_encontre(cambio, t)
    candidatos.sort(key=lambda x: (x['cuando'] is None, abs((x['fecha'] - hoy).days) if x['fecha'] else 0))
    candidatos = candidatos[:5]

    def cuando(x):
        if not x['fecha']:
            return 'sin fecha'
        return x['fecha_texto'] + (f" a las {x['hora_texto']}" if x['hora_texto'] and not x['hora_texto'].startswith('hacia') else '')

    nueva_texto = ''
    if cambio == 'mover':
        if nueva_fecha:
            nueva_texto = fecha_texto(nueva_fecha, hoy) + (f' a las {hora_texto(nueva_hora)}' if nueva_hora else '')
        else:
            nueva_texto = 'las ' + hora_texto(nueva_hora)
    x = candidatos[0]
    que = f"{x['titulo']} ({cuando(x)})"
    if len(candidatos) > 1:
        respuesta = {'cancelar': '¿Cuál cancelo?', 'mover': f'¿Cuál paso para {nueva_texto}?', 'hecho': '¿Cuál marco como hecho?'}[cambio]
    else:
        respuesta = {'cancelar': f'¿Cancelo {que}?', 'mover': f'¿Paso {que} para {nueva_texto}?',
                     'hecho': f'¿Marco como hecho {que}?'}[cambio]
    return {
        'accion': 'editar', 'cambio': cambio, 'respuesta': respuesta, 'nueva_texto': nueva_texto,
        'nueva_fecha': nueva_fecha.isoformat() if nueva_fecha else None, 'nueva_hora': nueva_hora.strftime('%H:%M') if nueva_hora else None,
        'candidatos': [{'id': c['id'], 'titulo': c['titulo'], 'cuando': cuando(c), 'tipo': c['tipo'], 'tipo_nombre': c['tipo_nombre'],
                        'ocurrencia': c['ocurrencia'], 'repite': c['repite'] or '', 'salud': c['tipo'] == 'medicamento'} for c in candidatos],
    }


def _no_encontre(cambio, t):
    """Pidió mover o marcar hecho algo que no está. "Cancelar…" sin coincidencia sí puede ser una tarea nueva
    ("cancelar la suscripción de Netflix"), por eso ese sigue su camino."""
    if cambio == 'cancelar' and not t.startswith('ya no '):
        return None
    return {'accion': 'consultar', 'items': [], 'cambio_sin_coincidencia': True,
            'respuesta': 'No encontré eso en tus recordatorios. Dime el nombre como lo guardaste, o búscalo en Mi tiempo.'}


def aplicar(usuario, d):
    """Hace el cambio que la persona confirmó. Devuelve el texto para decirle."""
    from organizar.models import Aviso, Registro, zona
    r = Registro.objects.filter(usuario=usuario, pk=d.get('id')).first()
    if not r:
        raise ValueError('Ya no encuentro ese recordatorio.')
    if r.origen == 'externo':
        raise ValueError('Esa cita viene de tu calendario conectado. Para cambiarla, cámbiala allá y aquí se actualiza sola.')
    cambio = d.get('cambio')
    oc = datetime.fromisoformat(d['ocurrencia']) if d.get('ocurrencia') else None
    tz = zona(usuario)

    def saltar_esta_vez():
        a, _ = Aviso.objects.get_or_create(registro=r, ocurrencia=oc)
        a.hecho = timezone.now()
        a.save(update_fields=['hecho'])

    if cambio == 'hecho':
        if r.repeticion and oc:
            saltar_esta_vez()
        else:
            r.hecho_en = timezone.now()
            r.save(update_fields=['hecho_en'])
        from organizar.finanzas import revisar_de_registro
        aviso = revisar_de_registro(r)
        return 'Listo, lo marqué como hecho.' + (f' {aviso}' if aviso else '')
    if cambio == 'cancelar':
        if r.repeticion and oc and not d.get('todas'):
            saltar_esta_vez()
            return 'Listo, cancelé solo esa vez. Las demás siguen igual.'
        titulo = r.titulo
        r.delete()
        return f'Listo, cancelé {titulo}.'
    if cambio == 'mover':
        f = datetime.fromisoformat(d['nueva_fecha']).date() if d.get('nueva_fecha') else None
        h = time.fromisoformat(d['nueva_hora']) if d.get('nueva_hora') else None
        viejo = timezone.localtime(oc or r.inicio, tz) if (oc or r.inicio) else None
        fecha = f or (viejo.date() if viejo else timezone.localtime(timezone.now(), tz).date())
        hora = h or (None if (r.todo_el_dia or not viejo) else viejo.time())
        nuevo_inicio = datetime.combine(fecha, hora or time(0, 0), tzinfo=tz)
        if r.repeticion and oc:
            # Solo esta vez: se salta esa y queda una copia suelta en la nueva fecha
            saltar_esta_vez()
            copia = Registro.objects.create(usuario=usuario, tipo=r.tipo, titulo=r.titulo, nota=r.nota, inicio=nuevo_inicio, todo_el_dia=not hora,
                                            aviso_antes=r.aviso_antes, avisar=r.avisar, monto=r.monto, origen=r.origen)
            copia.personas.set(r.personas.all())
            extra = ' Solo esa vez; las demás siguen igual.'
        else:
            r.inicio, r.todo_el_dia, r.hora_aproximada = nuevo_inicio, not hora, False
            r.save(update_fields=['inicio', 'todo_el_dia', 'hora_aproximada'])
            extra = ''
        hoy = timezone.localtime(timezone.now(), tz).date()
        texto = f"Listo, quedó para {fecha_texto(fecha, hoy)}" + (f" a las {hora_texto(hora)}" if hora else '')
        return texto + ('' if texto.endswith('.') else '.') + extra
    raise ValueError('No entendí qué cambiar.')
