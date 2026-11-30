"""Mide el acierto REAL sobre frases nuevas (ver banco_nuevo.py). Imprime cuántas aciertan por bloque y cuáles fallan.
Acierta = acción, tipo y campos (fecha, hora, monto, repetición, aviso) correctos. "Sin IA" = además no necesitó llamar a la IA."""
import re
from collections import defaultdict
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from asistente.motor_frases import _contactos, analizar, entender
from asistente.normalizar import sin_tildes
from asistente.segmentar import segmentar

from .banco_nuevo import DESARROLLO, FRESCO, SELLADO
from .test_prefiltro import AHORA, preparar


def evaluar(caso, r, mascaras):
    """Devuelve el motivo del fallo o None."""
    if r['accion'] != caso['a']:
        return f"acción {r['accion']}" + (f" ({[b.get('tipo') for b in r.get('borradores') or []]})" if r.get('borradores') else '')
    if caso['a'] == 'consultar':
        texto = sin_tildes((r.get('respuesta') or '').lower())
        faltan = [s for s in caso.get('s', []) if sin_tildes(s.lower()) not in texto]
        return f'respondió: {texto[:90]}' if faltan else None
    bs = r.get('borradores') or []
    if 'n' in caso:
        return f'{len(bs)} borradores' if len(bs) < caso['n'] else None
    if not bs:
        return 'sin borradores'
    b = bs[0]
    if caso.get('t') and b.get('tipo') != caso['t']:
        return f"tipo {b.get('tipo')}"
    for k, v in (caso.get('c') or {}).items():
        if k == 'rep':
            if v not in (b.get('repeticion') or ''):
                return f"repetición {b.get('repeticion')}"
        elif k == 'aviso':
            if b.get('aviso_antes') != v:
                return f"aviso {b.get('aviso_antes')}"
        elif k == 'monto':
            if int(float(b.get('monto') or 0)) != v:
                return f"monto {b.get('monto')}"
        elif b.get(k) != v:
            return f"{k} {b.get(k)} (esperado {v})"
    for p in caso.get('p', []):
        if any(sin_tildes(p.lower()) in sin_tildes(m.lower()) for m in mascaras):
            return f'fuga: "{p}" en lo que sale a la IA'
    return None


@override_settings(GROQ_API_KEY='prueba')
class BancoNuevo(TestCase):
    def setUp(self):
        reloj = mock.patch('django.utils.timezone.now', return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)
        self.u = get_user_model().objects.create_user('nuevo@x.co', 'x12345678zz')
        preparar(self.u)
        self.ia = []

        def bloqueada(*a, **k):
            self.ia.append(a)
            raise RuntimeError('IA bloqueada en la prueba')
        for destino in ('motor.ia.json_de', 'motor.ia._groq', 'motor.saber.titulares', 'motor.saber.wikipedia'):
            p = mock.patch(destino, side_effect=bloqueada)
            p.start()
            self.addCleanup(p.stop)

    def _medir(self, nombre, casos):
        por_bloque = defaultdict(lambda: [0, 0, 0])
        fallas = []
        for c in casos:
            antes = len(self.ia)
            try:
                r = entender(self.u, c['f'], AHORA)
                masc = [analizar(p, AHORA.replace(tzinfo=None), _contactos(self.u), ())['mascara'] for p in segmentar(c['f'])]
                motivo = evaluar(c, r, masc)
            except Exception as e:
                motivo = f'error {e!r}'
            usa_ia = len(self.ia) > antes
            s = por_bloque[c['bloque']]
            s[0] += 1
            if not motivo:
                s[1] += 1
                if not usa_ia:
                    s[2] += 1
            else:
                fallas.append((c['bloque'], c['f'], motivo))
        t = [sum(v[i] for v in por_bloque.values()) for i in range(3)]
        print(f'\n===== {nombre}: {t[1]}/{t[0]} correctas ({100 * t[1] / t[0]:.0f}%), {t[2]} sin IA ({100 * t[2] / t[0]:.0f}%) =====')
        for b, v in por_bloque.items():
            print(f'  {b:11s} {v[1]}/{v[0]} ({100 * v[1] // v[0]}%)')
        for f in fallas:
            print('   ✗', f)
        return t, fallas

    def test_desarrollo(self):
        t, fallas = self._medir('DESARROLLO', DESARROLLO)
        self.assertGreaterEqual(t[1] / t[0], 0.95)

    def test_sellado(self):
        t, fallas = self._medir('SELLADO', SELLADO)
        self.assertGreaterEqual(t[1] / t[0], 0.9)

    def test_fresco(self):
        t, fallas = self._medir('FRESCO', FRESCO)
        self.assertGreaterEqual(t[1] / t[0], 0.9)
