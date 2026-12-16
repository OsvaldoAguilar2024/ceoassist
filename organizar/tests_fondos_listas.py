"""Crear fondos y listas: por voz (con confirmación), con el «+» y desde las pantallas Fondos y Listas."""
from datetime import datetime, timezone as utc
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from asistente.motor_frases import entender
from organizar.models import Bolsillo, Lista

AHORA = datetime(2026, 12, 16, 15, 0, tzinfo=utc.utc)


class FondosListasPorVoz(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user('ana', password='x12345678zz')

    def test_crear_fondo_dictado_de_osvaldo(self):
        r = entender(self.u, 'Crea un nuevo fondo llamado gastos de la casa.', AHORA)
        self.assertEqual(r['accion'], 'fondo')
        self.assertEqual(r['fondo']['nombre'], 'Gastos de la casa')
        self.assertIsNone(r['fondo']['presupuesto'])

    def test_crear_fondo_con_monto(self):
        for frase, nombre, monto in [('crea un fondo de regalos con 1 millón', 'Regalos', '1000000'), ('nuevo bolsillo de viajes por 500 mil', 'Viajes', '500000'),
                                     ('Crea un fondo para vacaciones con presupuesto de 2.500.000', 'Vacaciones', '2500000')]:
            r = entender(self.u, frase, AHORA)
            self.assertEqual((r['accion'], r['fondo']['nombre'], r['fondo']['presupuesto']), ('fondo', nombre, monto), frase)

    def test_fondo_sin_nombre_pregunta(self):
        r = entender(self.u, 'crea un fondo', AHORA)
        self.assertEqual(r['accion'], 'consultar')
        self.assertIn('Cómo se llama', r['respuesta'])

    def test_pagar_de_un_fondo_no_crea_fondo(self):
        Bolsillo.objects.create(usuario=self.u, nombre='Cenas', presupuesto=1000000)
        r = entender(self.u, 'Pagar la cena de Navidad por 300 mil del fondo de cenas', AHORA)
        self.assertEqual(r['accion'], 'crear')

    def test_crear_lista(self):
        r = entender(self.u, 'Crea una lista de regalos de Navidad', AHORA)
        self.assertEqual((r['accion'], r['lista']['nombre'], r['items']), ('lista', 'Regalos de Navidad', []))
        r = entender(self.u, 'Crea una lista de compras', AHORA)
        self.assertEqual((r['accion'], r['lista']['nombre']), ('lista', 'Compras'))

    def test_api_fondo_crea_y_no_duplica(self):
        c = self.client
        c.force_login(self.u)
        r = c.post('/ceoassist/api/fondo', {'nombre': 'Gastos de la casa', 'presupuesto': '1.500.000'}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Bolsillo.objects.get(usuario=self.u).presupuesto, Decimal('1500000'))
        c.post('/ceoassist/api/fondo', {'nombre': 'gastos de la casa', 'presupuesto': '1'}, content_type='application/json')
        self.assertEqual(Bolsillo.objects.filter(usuario=self.u).count(), 1)
        self.assertEqual(c.post('/ceoassist/api/fondo', {'nombre': 'X', 'presupuesto': ''}, content_type='application/json').status_code, 400)

    def test_api_lista_crea_lista_vacia(self):
        self.client.force_login(self.u)
        r = self.client.post('/ceoassist/api/lista', {'nombre': 'Regalos de Navidad', 'items': []}, content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(Lista.objects.filter(usuario=self.u, nombre='Regalos de Navidad').exists())


class PantallasDeCreacion(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user('ana', password='x12345678zz')
        self.client.force_login(self.u)

    def test_botones_visibles_en_fondos_y_listas(self):
        self.assertContains(self.client.get('/ceoassist/finanzas/fondos/'), '/finanzas/fondos/nuevo')
        self.assertContains(self.client.get('/ceoassist/finanzas/listas/'), '/finanzas/listas/nueva')

    def test_mas_ofrece_nuevo_fondo_y_nueva_lista(self):
        for url in ('/pagos/', '/finanzas/fondos/', '/finanzas/listas/'):
            doc = self.client.get('/ceoassist' + url).content.decode()
            self.assertIn('Nuevo fondo', doc, url)
            self.assertIn('Nueva lista', doc, url)
            self.assertIn('Nuevo pago', doc, url)

    def test_pantallas_con_boton_volver_y_crean(self):
        d = self.client.get('/ceoassist/finanzas/fondos/nuevo').content.decode()
        self.assertIn('boton-volver', d)
        r = self.client.post('/ceoassist/finanzas/fondos/nuevo', {'nombre': 'Gastos de la casa', 'presupuesto': '800000'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Bolsillo.objects.filter(usuario=self.u, nombre='Gastos de la casa').exists())
        d = self.client.get('/ceoassist/finanzas/listas/nueva').content.decode()
        self.assertIn('boton-volver', d)
        r = self.client.post('/ceoassist/finanzas/listas/nueva', {'nombre': 'Regalos'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Lista.objects.filter(usuario=self.u, nombre='Regalos').exists())
