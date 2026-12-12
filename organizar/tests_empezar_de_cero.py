from django.test import Client, TestCase

from cuentas.models import Usuario
from organizar.models import Bolsillo, Contacto, Cosa, Enlace, Lista, ItemLista, Registro, Viaje

URL = '/ceoassist/ajustes/empezar-de-cero'


def llenar(u):
    b = Bolsillo.objects.create(usuario=u, nombre='Mercado', presupuesto=100000)
    Registro.objects.create(usuario=u, tipo='pago', titulo='Luz', monto=50000, bolsillo=b)
    Registro.objects.create(usuario=u, tipo='tarea', titulo='Llamar')
    Contacto.objects.create(usuario=u, nombre='Mamá')
    Enlace.objects.create(usuario=u, url='https://x.co')
    Cosa.objects.create(usuario=u, nombre='llaves', lugar='cajón')
    li = Lista.objects.create(usuario=u, nombre='Mercado')
    ItemLista.objects.create(lista=li, nombre='arroz')
    Viaje.objects.create(usuario=u, destino='Cartagena')


class EmpezarDeCeroTests(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('a@x.co', 'clave-segura-1', nombre='Ana', moneda='USD')
        self.otro = Usuario.objects.create_user('b@x.co', 'clave-segura-2', nombre='Beto')
        llenar(self.u)
        llenar(self.otro)
        self.c = Client(HTTP_HOST='localhost', enforce_csrf_checks=True)
        self.c.force_login(self.u)

    def token(self):
        self.c.get(URL)
        return self.c.cookies['ceo_csrf'].value

    def post(self, **datos):
        datos['csrfmiddlewaretoken'] = self.token()
        return self.c.post(URL, datos)

    def test_requiere_sesion(self):
        r = Client(HTTP_HOST='localhost').get(URL)
        self.assertEqual(r.status_code, 302)
        self.assertIn('entrar', r['Location'])

    def test_paso_1_explica_y_no_borra(self):
        r = self.c.get(URL)
        self.assertContains(r, 'no se puede deshacer')
        r = self.post(paso='1')
        self.assertContains(r, 'BORRAR')
        self.assertEqual(self.u.registros.count(), 2)

    def test_sin_csrf_no_borra(self):
        r = self.c.post(URL, {'paso': '2', 'confirmo': 'BORRAR', 'clave': 'clave-segura-1'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.u.registros.count(), 2)

    def test_saltar_al_paso_2_sin_palabra_o_con_clave_mala(self):
        r = self.post(paso='2', confirmo='borrar', clave='clave-segura-1')
        self.assertContains(r, 'BORRAR, en mayúsculas')
        r = self.post(paso='2', confirmo='BORRAR', clave='mala')
        self.assertContains(r, 'contraseña no es correcta')
        r = self.post(paso='2', confirmo='BORRAR')
        self.assertContains(r, 'contraseña no es correcta')
        self.assertEqual(self.u.registros.count(), 2)

    def test_borra_solo_los_de_la_persona_y_conserva_la_cuenta(self):
        r = self.post(paso='2', confirmo='BORRAR', clave='clave-segura-1')
        self.assertEqual(r.status_code, 302)
        for rel in ['registros', 'contactos', 'enlaces', 'cosas', 'bolsillos', 'listas', 'viajes']:
            self.assertEqual(getattr(self.u, rel).count(), 0, rel)
        self.assertEqual(ItemLista.objects.filter(lista__usuario=self.u).count(), 0)
        # la otra persona queda intacta
        self.assertEqual(self.otro.registros.count(), 2)
        self.assertEqual(self.otro.contactos.count(), 1)
        self.assertEqual(self.otro.listas.count(), 1)
        self.assertEqual(ItemLista.objects.filter(lista__usuario=self.otro).count(), 1)
        # la cuenta, la sesión y los ajustes siguen
        self.u.refresh_from_db()
        self.assertEqual(self.u.moneda, 'USD')
        self.assertEqual(self.c.get('/ceoassist/ajustes/').status_code, 200)

    def test_ajustes_muestra_el_enlace(self):
        self.assertContains(self.c.get('/ceoassist/ajustes/'), 'Borrar todos mis datos')
