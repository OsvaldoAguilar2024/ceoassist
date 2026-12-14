from django.test import Client, TestCase

from cuentas.models import Usuario


class GuiaInstalarTests(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('a@x.co', 'clave-segura-1', nombre='Ana')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def test_inicio_trae_la_guia_con_pasos_para_iphone_y_android(self):
        t = self.c.get('/ceoassist/').content.decode()
        self.assertIn('id="guiaInstalar"', t)
        self.assertIn('Añadir a pantalla de inicio', t)
        self.assertIn('Instalar app', t)
        self.assertIn('Activar avisos', t)
        self.assertIn('id="guiaCerrar"', t)

    def test_ajustes_siempre_trae_la_guia_sin_boton_de_cerrar(self):
        t = self.c.get('/ceoassist/ajustes/').content.decode()
        self.assertIn('id="guiaInstalar"', t)
        self.assertNotIn('id="guiaCerrar"', t)

    def test_crear_cuenta_avisa_que_se_instala(self):
        t = Client(HTTP_HOST='localhost').get('/ceoassist/crear-cuenta/').content.decode()
        self.assertIn('Añadir a pantalla de inicio', t)
