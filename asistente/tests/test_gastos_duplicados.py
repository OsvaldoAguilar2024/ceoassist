"""Dictar el mismo gasto varias veces: se avisa antes de guardarlo de nuevo, y el título queda corto."""
import json
from datetime import datetime

from django.test import Client, TestCase
from django.utils import timezone

from asistente.estado_pago import acortar_titulo
from asistente.motor_frases import entender
from cuentas.models import Usuario
from organizar.models import Registro


class GastosDuplicados(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('dup@x.co', 'x12345678zz')
        self.ahora = timezone.now()

    def _gasto(self, monto, **kw):
        return Registro.objects.create(usuario=self.u, tipo='pago', titulo='Restaurante', monto=monto, hecho_en=self.ahora, **kw)

    def test_mismo_monto_reciente_avisa(self):
        self._gasto(90000)
        r = entender(self.u, 'gasté 90000 en el restaurante', self.ahora)
        d = r['borradores'][0].get('duplicado')
        self.assertTrue(d)
        self.assertEqual(d['titulo'], 'Restaurante')

    def test_monto_distinto_no_avisa(self):
        self._gasto(90000)
        r = entender(self.u, 'gasté 120000 en el restaurante', self.ahora)
        self.assertFalse(r['borradores'][0].get('duplicado'))

    def test_guardar_no_duplica_sin_confirmar_y_si_confirma(self):
        self._gasto(90000)
        c = Client(); c.force_login(self.u)
        b = entender(self.u, 'gasté 90000 en el restaurante', self.ahora)['borradores'][0]
        r = c.post('/ceoassist/api/guardar', json.dumps({'borradores': [b], 'propuestos': [b]}), content_type='application/json').json()
        self.assertEqual(Registro.objects.filter(usuario=self.u, tipo='pago').count(), 1)
        self.assertTrue(r['omitidos'])
        b['es_otro_gasto'] = True
        c.post('/ceoassist/api/guardar', json.dumps({'borradores': [b], 'propuestos': [b]}), content_type='application/json')
        self.assertEqual(Registro.objects.filter(usuario=self.u, tipo='pago').count(), 2)

    def test_titulo_largo_se_acorta_en_palabra_completa(self):
        t = acortar_titulo('Bolsillo de escenas súmale el pago de pesos en el vegetariano de la esquina de mi casa')
        self.assertLessEqual(len(t), 48)
        self.assertFalse(t.endswith((' de', ' en', ' la')))
        self.assertEqual(acortar_titulo('Restaurante Continental'), 'Restaurante Continental')
