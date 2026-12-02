"""Mide el acierto del banco de frases de uso diario (ver banco_uso_diario.py): acción, tipo, título limpio, fecha, hora, monto, repetición,
y que lo que ya existe se reconozca. Imprime el porcentaje y cada fallo."""
from collections import defaultdict
from datetime import date, datetime
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from asistente.motor_frases import entender
from asistente.normalizar import sin_tildes

from .banco_uso_diario import BANCO, SELLADO
from .test_prefiltro import AHORA, preparar


def evaluar(caso, r):
    if r['accion'] != caso['a']:
        extra = ''
        if r.get('borradores'):
            extra = f" ({[(b.get('tipo'), b.get('titulo')) for b in r['borradores']]})"
        return f"acción {r['accion']}{extra}"
    if caso['a'] in ('consultar', 'editar'):
        texto = sin_tildes((r.get('respuesta') or '').lower())
        faltan = [s for s in caso.get('s', []) if sin_tildes(s.lower()) not in texto]
        return f'respondió: {texto[:110]}' if faltan else None
    bs = r.get('borradores') or []
    if not bs:
        return 'sin borradores'
    b = bs[0]
    if caso.get('t') and b.get('tipo') != caso['t']:
        return f"tipo {b.get('tipo')} · título {b.get('titulo')!r}"
    for k, v in (caso.get('c') or {}).items():
        if k == 'rep':
            if v not in (b.get('repeticion') or ''):
                return f"repetición {b.get('repeticion')}"
        elif k == 'monto':
            if int(float(b.get('monto') or 0)) != v:
                return f"monto {b.get('monto')}"
        elif b.get(k) != v:
            return f"{k} {b.get(k)!r} (esperado {v!r})"
    return None


@override_settings(GROQ_API_KEY='prueba')
class BancoUsoDiario(TestCase):
    def setUp(self):
        reloj = mock.patch('django.utils.timezone.now', return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)
        self.u = get_user_model().objects.create_user('diario@x.co', 'x12345678zz')
        preparar(self.u)
        from organizar.models import Contacto, Registro
        from zoneinfo import ZoneInfo
        amp = Contacto.objects.create(usuario=self.u, nombre='Amparito', cumpleanos=date(1980, 6, 6))
        r = Registro.objects.create(usuario=self.u, tipo='cumpleanos', titulo='Cumpleaños de Amparito', repeticion='FREQ=YEARLY', todo_el_dia=True,
                                    inicio=datetime(2027, 6, 6, tzinfo=ZoneInfo('America/Bogota')))
        r.personas.add(amp)
        self.ia = []

        def bloqueada(*a, **k):
            self.ia.append(a)
            raise RuntimeError('IA bloqueada en la prueba')
        for destino in ('motor.ia.json_de', 'motor.ia._groq', 'motor.saber.titulares', 'motor.saber.wikipedia'):
            p = mock.patch(destino, side_effect=bloqueada)
            p.start()
            self.addCleanup(p.stop)

    def _medir(self, nombre, banco):
        por_bloque = defaultdict(lambda: [0, 0])
        fallas = []
        for c in banco:
            try:
                motivo = evaluar(c, entender(self.u, c['f'], AHORA))
            except Exception as e:
                motivo = f'error {e!r}'
            por_bloque[c['bloque']][0] += 1
            if motivo:
                fallas.append((c['bloque'], c['f'], motivo))
            else:
                por_bloque[c['bloque']][1] += 1
        total, bien = len(banco), sum(v[1] for v in por_bloque.values())
        print(f'\n===== {nombre}: {bien}/{total} ({100 * bien / total:.0f}%) =====')
        for b, v in por_bloque.items():
            print(f'  {b:12s} {v[1]}/{v[0]} ({100 * v[1] // v[0]}%)')
        for f in fallas:
            print('   ✗', f)
        return bien / total

    def test_banco(self):
        self.assertGreaterEqual(self._medir('USO DIARIO', BANCO), 0.97)

    def test_sellado(self):
        self.assertGreaterEqual(self._medir('SELLADO (sin ajustar)', SELLADO), 0.9)
