"""Panel del piloto (copiado del panel del equipo de AcompañApp): quién entra, cuánta IA se gasta y qué le dicen al asistente.
Regla: aquí nunca se ve un dato de salud ni un nombre; las frases se guardan enmascaradas."""
import logging
import re
from datetime import timedelta

from django.db.models import Count, Max, Q, Sum
from django.utils import timezone

log = logging.getLogger('ceo.monitoreo')
NO_ENCONTRO = re.compile(r'^(no |todavia no|aun no|no tengo|no encontre|no hay)', re.I)


def texto_seguro(usuario, frase):
    """La frase con [persona], [monto] y [número] en lugar de los datos. Si es de salud, no se guarda nada de ella."""
    from asistente import entidades as ent_mod
    from asistente.motor_frases import _contactos, _medicamentos
    from asistente.normalizar import normalizar
    normal, montos = normalizar(frase)
    e = ent_mod.extraer(frase, normal, montos, _contactos(usuario), (), _medicamentos(usuario))
    if e.salud:
        return '🩺 Frase de salud (no se guarda)', '', True
    t = re.sub(r'\[(PERSONA|MONTO|NUMERO|CORREO)_\d+\]', lambda m: '[' + m.group(1).lower().replace('numero', 'número') + ']', ent_mod.enmascarar(frase, e))
    clave = ' '.join(normalizar(t)[0].split())
    return t[:300], clave[:300], False


def registrar(usuario, frase, r, canal):
    """Deja la frase en el panel. Devuelve su id (para marcarla guardada o corregida al confirmar)."""
    from .models import Frase
    try:
        texto, clave, salud = texto_seguro(usuario, frase)
        bs = r.get('borradores') or []
        if any(b.get('tipo') == 'contacto' for b in bs):  # un nombre y un teléfono nuevos: no se guardan en el panel
            texto, clave = '👤 Contacto rápido (no se guarda el texto)', ''
        if r.get('accion') == 'crear':
            entendida = all(b.get('tipo') for b in bs)
        elif r.get('accion') in ('editar', 'lista', 'viaje'):
            entendida = True
        elif r.get('accion') == 'consultar':
            from asistente.normalizar import sin_tildes
            entendida = bool(r.get('items') or r.get('enlaces')) or not NO_ENCONTRO.match(sin_tildes((r.get('respuesta') or '').lower()))
        else:
            entendida = False
        f = Frase.objects.create(usuario=usuario, texto=texto, clave=clave, accion=r.get('accion') or 'no_entendido',
                                 tipos=','.join(sorted({b.get('tipo') or '?' for b in bs} | ({'cambio:' + r['cambio']} if r.get('cambio') else set()) | ({'saber:' + r['fuente']} if r.get('conocimiento') else set())))[:80],
                                 origen='ia' if (any(b.get('origen') == 'ia' for b in bs) or r.get('fuente') in ('ia', 'noticias', 'wikipedia', 'sin_noticias')) else 'reglas', canal='voz' if canal == 'voz' else 'texto',
                                 entendida=entendida, salud=salud or any(b.get('salud') for b in bs))
        if f.salud and not salud:
            f.texto, f.clave = '🩺 Frase de salud (no se guarda)', ''
            f.save(update_fields=['texto', 'clave'])
        return f.pk
    except Exception:
        log.exception('No se pudo registrar la frase para el panel')
        return None


def consumo_hoy():
    """Copiado de consumo_hoy de AcompañApp: cuánto se ha usado hoy de Groq (plan gratis, tope por modelo)."""
    from django.core.cache import cache
    from motor import ia
    from motor.leer import VISION
    from motor.models import LlamadaIA
    hoy = timezone.localdate()
    qs = LlamadaIA.objects.filter(creada__date=hoy)
    por_modelo = list(qs.exclude(modelo='').values('modelo').annotate(n=Count('id'), tokens=Sum('tokens')).order_by('-tokens'))
    principal = por_modelo[0]['tokens'] if por_modelo else 0
    for x in por_modelo:
        x['nombre'] = (f"Respaldo {ia.RESPALDO.index(x['modelo']) + 1}" if x['modelo'] in ia.RESPALDO else
                       'Lectura de fotos' if x['modelo'] in VISION else 'Modelo principal')
        x['pct'] = min(100, round(100 * (x['tokens'] or 0) / ia.TOPE_TOKENS_DIA))
    semana = LlamadaIA.objects.filter(creada__date__gte=hoy - timedelta(days=6))
    return {'llamadas': qs.count(), 'personas': qs.values('usuario').distinct().count(), 'por_modelo': por_modelo,
            'tokens': sum(x['tokens'] or 0 for x in por_modelo), 'tope': ia.TOPE_TOKENS_DIA,
            'pct': min(100, round(100 * (principal or 0) / ia.TOPE_TOKENS_DIA)), 'quedan_pedidos': cache.get('ia-quedan-pedidos'),
            'semana': semana.count(), 'tokens_semana': semana.aggregate(t=Sum('tokens'))['t'] or 0,
            'fotos_semana': semana.filter(enviado__startswith='📷 Léeme').count(),
            'capturas_semana': semana.filter(enviado__startswith='📷 Captura').count()}


def datos_panel():
    from django.contrib.auth import get_user_model
    from motor.models import LlamadaIA
    from .models import Correccion, Frase, Registro, Suscripcion
    U = get_user_model()
    ahora = timezone.now()
    hoy = timezone.localdate()
    hace7, hace30 = ahora - timedelta(days=7), ahora - timedelta(days=30)
    f7 = Frase.objects.filter(creada__gte=hace7)
    n7 = f7.count()

    def pct(a, b):
        return round(100 * a / b) if b else 0

    activos7 = set(f7.values_list('usuario', flat=True)) | set(Registro.objects.filter(creado__gte=hace7).values_list('usuario', flat=True))
    usuarios = (U.objects.annotate(n_registros=Count('registros', distinct=True),
                                   frases7=Count('frases', filter=Q(frases__creada__gte=hace7), distinct=True),
                                   ultima=Max('frases__creada'),
                                   avisos=Count('suscripciones', filter=Q(suscripciones__activa=True), distinct=True))
                .order_by('-ultima', '-creado')[:60])
    uso = {
        'frases': n7, 'voz': f7.filter(canal='voz').count(), 'reglas': f7.filter(origen='reglas').count(), 'ia': f7.filter(origen='ia').count(),
        'no_entendio': f7.filter(entendida=False).count(), 'preguntas': f7.filter(accion='consultar').count(),
        'crear': f7.filter(accion='crear').count(), 'guardadas': f7.filter(guardada=True).count(), 'corregidas': f7.filter(corregida=True).count(),
    }
    uso.update({'pct_voz': pct(uso['voz'], n7), 'pct_reglas': pct(uso['reglas'], n7), 'pct_no': pct(uso['no_entendio'], n7),
                'pct_guardadas': pct(uso['guardadas'], uso['crear']), 'pct_corregidas': pct(uso['corregidas'], uso['guardadas'])})
    nombres = dict(Registro.TIPOS)
    tipos = [{'tipo': nombres.get(x['tipo'], x['tipo']), 'n': x['n']}
             for x in Registro.objects.filter(creado__gte=hace7).values('tipo').annotate(n=Count('id')).order_by('-n')]
    # Lo que más preguntan (30 días): la misma pregunta enmascarada, cuántas veces y cuántas personas
    frecuentes = list(Frase.objects.filter(creada__gte=hace30, accion='consultar', salud=False).exclude(clave='')
                      .values('clave').annotate(n=Count('id'), personas=Count('usuario', distinct=True), texto=Max('texto'),
                                                bien=Count('id', filter=Q(entendida=True))).order_by('-n')[:25])
    for g in frecuentes:
        g['sin'] = g['n'] - g['bien']
    no_entendio = Frase.objects.filter(creada__gte=hace30, entendida=False, salud=False).select_related('usuario')[:30]
    correcciones = []
    for c in Correccion.objects.all()[:30]:
        salud = 'medicamento' in ((c.propuesto or {}).get('tipo'), (c.guardado or {}).get('tipo'))
        correcciones.append({'frase': '🩺 Frase de salud (oculta)' if salud else (texto_seguro(c.usuario, c.frase)[0] if c.usuario else '—'),
                             'campos': c.campos, 'origen': c.origen, 'creada': c.creada})
    return {
        'ia': consumo_hoy(), 'uso': uso, 'tipos': tipos, 'frecuentes': frecuentes, 'no_entendio': no_entendio, 'correcciones': correcciones,
        'usuarios': usuarios, 'n_usuarios': U.objects.count(), 'nuevos7': U.objects.filter(creado__gte=hace7).count(),
        'activos7': len(activos7), 'activos_hoy': Frase.objects.filter(creada__date=hoy).values('usuario').distinct().count(),
        'con_avisos': Suscripcion.objects.filter(activa=True).values('usuario').distinct().count(),
        'llamadas': LlamadaIA.objects.select_related('usuario')[:30],
    }
