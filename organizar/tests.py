from django.test import TestCase, Client

from cuentas.models import Usuario
from organizar.models import Registro


class FormularioRegistro(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('p@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def test_repetir_sin_fecha_muestra_error_y_no_falla(self):
        r = self.c.post('/ceoassist/registro/nuevo', {'tipo': 'pago', 'titulo': 'Luz', 'repeticion': 'FREQ=MONTHLY', 'aviso_antes': '0'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'primera fecha')
        self.assertFalse(Registro.objects.exists())

    def test_crear_y_editar(self):
        r = self.c.post('/ceoassist/registro/nuevo', {'tipo': 'pago', 'titulo': 'Luz', 'fecha': '2026-12-15', 'hora': '09:00',
                                                     'repeticion': 'FREQ=MONTHLY', 'aviso_antes': '1440', 'monto': '180000'})
        self.assertEqual(r.status_code, 302)
        x = Registro.objects.get(titulo='Luz')
        self.assertEqual((x.repeticion, x.todo_el_dia, x.usuario), ('FREQ=MONTHLY', False, self.u))
        self.c.post(f'/ceoassist/registro/{x.pk}', {'tipo': 'pago', 'titulo': 'Luz', 'fecha': '2026-12-16', 'repeticion': 'FREQ=MONTHLY', 'aviso_antes': '0'})
        x.refresh_from_db()
        self.assertTrue(x.todo_el_dia)

    def test_tarea_sin_fecha(self):
        r = self.c.post('/ceoassist/registro/nuevo', {'tipo': 'tarea', 'titulo': 'Llamar', 'aviso_antes': '0'})
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(Registro.objects.get().inicio)
