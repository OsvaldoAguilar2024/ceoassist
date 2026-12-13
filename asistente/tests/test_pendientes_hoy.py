""""Dime qué tengo pendiente": primero lo de hoy y corto; lo atrasado en una línea; al final se ofrece otro día."""
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase

from asistente.motor_frases import entender
from organizar.models import Registro

BOG = ZoneInfo('America/Bogota')
AHORA = datetime(2026, 12, 13, 15, 12, tzinfo=BOG)


class PendientesSoloHoy(TestCase):
    def setUp(self):
        reloj = mock.patch('django.utils.timezone.now', return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)
        self.u = get_user_model().objects.create_user('p@x.co', 'x12345678zz')
        # Medicamentos de la noche todos los días desde el 7 de diciembre (nunca marcados)
        Registro.objects.create(usuario=self.u, tipo='medicamento', titulo='Medicamentos para la noche, atorvastatina, seretide, betaloc y aspirina',
                                inicio=datetime(2026, 12, 7, 20, 0, tzinfo=BOG), repeticion='FREQ=DAILY')

    def test_atrasados_en_una_linea(self):
        r = entender(self.u, 'Dime que tengo pendiente.', AHORA)
        self.assertEqual(r['accion'], 'consultar')
        txt = r['respuesta']
        self.assertEqual(txt.count('atorvastatina'), 1, txt)
        self.assertIn('6 días atrasados, desde el lunes 7 de diciembre', txt)
        self.assertIn('Para hoy:', txt)
        self.assertTrue(txt.endswith('¿Quieres saber lo de mañana o lo atrasado?'), txt)
        self.assertLess(len(txt), 330, txt)
        self.assertLessEqual(len(r['items']), 1)

    def test_pedir_lo_atrasado_agrupa(self):
        r = entender(self.u, 'lo atrasado', AHORA)
        self.assertEqual(r['accion'], 'consultar')
        self.assertEqual(r['respuesta'].count('atorvastatina'), 1, r['respuesta'])
        self.assertEqual(len(r['items']), 1)

    def test_pedir_mañana(self):
        r = entender(self.u, 'lo de mañana', AHORA)
        self.assertEqual(r['accion'], 'consultar')
        self.assertIn('atorvastatina', r['respuesta'])

    def test_muchas_cosas_atrasadas_solo_cuenta(self):
        for i in range(3):
            Registro.objects.create(usuario=self.u, tipo='pago', titulo=f'Pagar servicio {i}', inicio=datetime(2026, 12, 8 + i, 0, 0, tzinfo=BOG), todo_el_dia=True)
        r = entender(self.u, 'qué tengo pendiente', AHORA)
        self.assertIn('cosas atrasadas, la más antigua desde', r['respuesta'])
        self.assertNotIn('Pagar servicio 0', r['respuesta'])
