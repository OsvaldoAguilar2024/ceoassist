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

    def test_la_foto_dice_que_parece_para_pedir_confirmacion(self):
        self.assertEqual(self.leer(TIRILLA)['clase'], 'compra')
        self.assertEqual(self.leer('TIPO: cobro\nTOTAL: 90000\nCOMERCIO: Enel\n\nEs una factura de la luz.')['clase'], 'cobro')
        self.assertEqual(self.leer('TIPO: lugar\n\nEs un restaurante en Instagram.')['clase'], 'lugar')
        self.assertEqual(self.leer('TIPO: medicamento\n\nEs acetaminofén de 500 mg.')['clase'], 'medicamento')
        self.assertEqual(self.leer('TIPO: otro\n\nEs una carta de un amigo.')['clase'], 'otro')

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
                  'TIPO: lista\n\nEs una lista de mercado. Leche, pan.']:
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


class Cobros(LeerFactura):
    def test_factura_por_pagar_propone_recordar_o_ya_pagada(self):
        j = self.leer('TIPO: cobro\nTOTAL: 180.000\nCOMERCIO: Enel\nFECHA_LIMITE: 2099-01-01\n\nEs una factura de la luz. Total a pagar 180.000.')
        self.assertNotIn('FECHA_LIMITE', j['texto'])
        self.assertEqual(Registro.objects.count(), 0)  # no se guarda sola
        g = j['gasto']
        self.assertEqual((g['tipo'], g['titulo'], g['monto'], g['concepto']), ('cobro', 'Pagar Enel', 180000, 'servicios'))
        self.assertEqual(g['fecha_limite'], '')  # tan lejana no es creíble
        j = self.leer('TIPO: cobro\nTOTAL: 90000\nCOMERCIO: Vanti Gas Natural\nFECHA_LIMITE: ' + date.today().isoformat() + '\n\nEs una factura del gas.')
        self.assertEqual(j['gasto']['fecha_limite'], date.today().isoformat())
        self.assertEqual(j['gasto']['concepto'], 'servicios')

    def test_cobro_sin_nada_legible_solo_se_lee(self):
        self.assertIsNone(self.leer('TIPO: cobro\n\nEs una factura borrosa.')['gasto'])

    def test_recordar_guarda_pago_por_pagar_con_fecha_limite(self):
        b = {'tipo': 'pago', 'titulo': 'Pagar Enel', 'monto': 180000, 'fecha': '2026-12-20', 'fecha_limite': '2026-12-20', 'aviso_antes': 1440, 'concepto': 'servicios', 'origen': 'ia', 'es_otro_gasto': True}
        self.c.post('/ceoassist/api/guardar', data={'borradores': [b], 'propuestos': [dict(b)]}, content_type='application/json')
        r = Registro.objects.get()
        self.assertIsNone(r.hecho_en)
        self.assertEqual((r.concepto, str(r.fecha_limite), r.inicio.date().isoformat()), ('servicios', '2026-12-20', '2026-12-20'))


class FacturaConDuda(TestCase):
    """La IA no siempre escribe bien la línea TIPO: ante una factura nunca se queda sin ofrecer nada."""
    leer = LeerFactura.leer
    setUp = LeerFactura.setUp
    TEXTO = 'Es una factura de restaurante. Es una factura de venta de la Pizzeria Restaurante Salerno, con NIT 800.223.245-7. La mesa es la M4. El total es 131.900 pesos.'

    def test_tipo_venta_o_restaurante_es_compra(self):
        for t in ('venta', 'restaurante', 'factura de venta'):
            g = self.leer(f'TIPO: {t}\nTOTAL: 131900\nCOMERCIO: Salerno\n\n{self.TEXTO}')['gasto']
            self.assertEqual((g['tipo'], g['monto'], g['concepto']), ('compra', 131900, 'restaurantes'), t)

    def test_sin_linea_tipo_pregunta_las_dos_opciones(self):
        g = self.leer(self.TEXTO)['gasto']
        self.assertEqual(g['tipo'], 'duda')
        self.assertEqual(g['concepto'], 'restaurantes')

    def test_tipo_otro_pero_texto_de_factura_pregunta(self):
        self.assertEqual(self.leer('TIPO: otro\n\n' + self.TEXTO)['gasto']['tipo'], 'duda')

    def test_factura_sin_lineas_de_control_tambien_pregunta(self):
        self.assertEqual(self.leer('Es una factura sin líneas de control. Total 50.000.')['gasto']['tipo'], 'duda')

    def test_compra_sin_total_pregunta_y_pide_el_total(self):
        g = self.leer('TIPO: compra\nTOTAL:\nCOMERCIO: Salerno\nCATEGORIA: restaurante\n\n' + self.TEXTO)['gasto']
        self.assertEqual((g['tipo'], g['monto'], g['monto_texto']), ('duda', None, ''))

    def test_una_carta_o_lista_no_ofrece_gasto(self):
        self.assertIsNone(self.leer('TIPO: otro\n\nEs una carta de la EPS sobre tu cita.')['gasto'])
        self.assertIsNone(self.leer('TIPO: lista\n\nEs una lista de mercado. Leche, pan.')['gasto'])
