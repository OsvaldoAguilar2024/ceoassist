"""Léeme esto con una factura: solo el comprobante de algo ya pagado propone gasto; el resto solo se lee."""
from datetime import date
from unittest import mock

from django.test import Client, TestCase, override_settings

from cuentas.models import Usuario
from motor import factura
from organizar.models import Registro

TIRILLA = ('TIPO: compra\nTOTAL: 131.900\nCOMERCIO: Jumbo\nCATEGORIA: mercado\nFECHA: 2026-12-09\nPRODUCTOS: Rúcula, Queso Parmesano, Leche\n\n'
           'Es una factura de Jumbo. El total de la compra es de 131.900 pesos.')


class Separar(TestCase):
    def test_lineas_de_control_salen_del_texto_leido(self):
        c, t = factura.separar(TIRILLA)
        self.assertEqual((c['TIPO'], c['TOTAL'], c['COMERCIO']), ('compra', '131.900', 'Jumbo'))
        self.assertTrue(t.startswith('Es una factura de Jumbo'))
        self.assertEqual(factura.separar('Es una carta de la EPS.'), ({}, 'Es una carta de la EPS.'))

    def test_monto(self):
        for v, n in [('131.900', 131900), ('$ 131,900', 131900), ('131900', 131900), ('131.900,00', 131900), ('42650.00', 42650)]:
            self.assertEqual(factura.monto(v), n, v)
        for v in ['', 'abc', '0', '9999999999']:
            self.assertIsNone(factura.monto(v), v)

    def test_fecha_creible(self):
        hoy = date(2026, 12, 10)
        self.assertEqual(factura.fecha('2026-12-09', hoy), date(2026, 12, 9))
        self.assertIsNone(factura.fecha('2026-12-20', hoy))  # futura
        self.assertIsNone(factura.fecha('2019-01-01', hoy))  # muy vieja
        self.assertIsNone(factura.fecha('', hoy))


class LeerFactura(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('f@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def leer(self, contenido):
        respuesta = {'choices': [{'message': {'content': contenido}}], 'usage': {'total_tokens': 50}}
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.leer._modelo', return_value='m'), mock.patch('motor.ia._pedir', return_value=respuesta):
            return self.c.post('/ceoassist/api/leer', data=b'\xff\xd8' + b'0' * 2000, content_type='image/jpeg').json()

    def test_tirilla_de_mercado_propone_gasto_en_mercado(self):
        j = self.leer(TIRILLA)
        self.assertNotIn('TIPO', j['texto'])
        g = j['gasto']
        self.assertEqual((g['titulo'], g['monto'], g['concepto'], g['fecha']), ('Jumbo', 131900, 'mercado', '2026-12-09'))
        self.assertEqual(g['monto_texto'], '$131.900')
        self.assertEqual(j['lista']['lista']['nombre'], 'Mercado')  # «Guardar como lista» sigue como botón aparte
        self.assertEqual(Registro.objects.count(), 0)  # la pantalla es quien lo guarda (así vale la detección de duplicados)

    def test_restaurante_va_a_restaurantes_y_lo_demas_a_otros(self):
        g = self.leer('TIPO: compra\nTOTAL: 85000\nCOMERCIO: Crepes y Waffles\nCATEGORIA: restaurante\n\nEs una cuenta de restaurante.')['gasto']
        self.assertEqual(g['concepto'], 'restaurantes')
        g = self.leer('TIPO: compra\nTOTAL: 30000\nCOMERCIO: Papelería Nueva\nCATEGORIA: otro\n\nEs una factura de una papelería.')['gasto']
        self.assertEqual(g['concepto'], 'otros')

    def test_lo_aprendido_de_la_persona_gana_a_la_categoria(self):
        from organizar import finanzas
        finanzas.aprender(self.u, 'Jumbo', 'ocio')
        self.assertEqual(self.leer(TIRILLA)['gasto']['concepto'], 'ocio')

    def test_etiqueta_carta_medicamento_y_cobro_solo_se_leen(self):
        for c in ['TIPO: otro\n\nEs una carta de la EPS.', 'TIPO: medicamento\n\nEs acetaminofén 500 mg.',
                  'TIPO: cobro\nTOTAL: 180000\n\nEs una factura de la luz. Total a pagar 180.000.', 'Es una factura sin líneas de control. Total 50.000.',
                  'TIPO: compra\nTOTAL: ilegible\n\nEs una tirilla borrosa.']:
            self.assertIsNone(self.leer(c)['gasto'], c)

    def test_deshacer_y_cambiar_concepto(self):
        r = Registro.objects.create(usuario=self.u, tipo='pago', titulo='Jumbo', monto=131900, concepto='mercado')
        otro = Usuario.objects.create_user('o@x.co', 'x12345678zz')
        ajeno = Registro.objects.create(usuario=otro, tipo='pago', titulo='Ajeno', monto=1000)
        j = self.c.post('/ceoassist/api/gasto/concepto', data={'id': r.id, 'concepto': 'restaurantes'}, content_type='application/json').json()
        self.assertEqual(j['nombre'], 'Restaurantes')
        r.refresh_from_db()
        self.assertEqual(r.concepto, 'restaurantes')
        self.assertEqual(self.c.post('/ceoassist/api/gasto/deshacer', data={'id': ajeno.id}, content_type='application/json').status_code, 404)
        self.assertEqual(self.c.post('/ceoassist/api/gasto/deshacer', data={'id': r.id}, content_type='application/json').status_code, 200)
        self.assertFalse(Registro.objects.filter(pk=r.id).exists())

    def test_guardar_como_gasto_pagado_respeta_duplicados(self):
        b = {'tipo': 'pago', 'titulo': 'Jumbo', 'monto': 131900, 'estado': 'pagado', 'concepto': 'mercado', 'origen': 'ia'}
        post = lambda x: self.c.post('/ceoassist/api/guardar', data={'borradores': [x], 'propuestos': [dict(x)]}, content_type='application/json').json()
        j = post(b)
        self.assertEqual(len(j['guardados']), 1)
        r = Registro.objects.get()
        self.assertTrue(r.hecho_en and r.concepto == 'mercado')
        self.assertEqual(post(b)['omitidos'], ['Jumbo'])  # mismo monto hace un momento: pregunta, no duplica
        self.assertEqual(len(post({**b, 'es_otro_gasto': True})['guardados']), 1)
