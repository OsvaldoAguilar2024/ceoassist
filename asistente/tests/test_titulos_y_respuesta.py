"""El título que se guarda no conserva la orden ("Graba una cita médica" → "Cita médica") y la respuesta a "¿cuándo es…?" suena natural."""
from datetime import datetime
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from asistente.motor_frases import analizar, entender
from .test_banco_preguntas import AHORA, BOG, _bloquear_internet

TITULOS = [
    # Frases reales (la esposa de Osvaldo, dictado y cortesías)
    ('Favor, me agendas una cita para de odontología mañana a las 11', 'cita', 'Cita de odontología'),
    ('Por favor agéndame una cita para odontología el viernes', 'cita', 'Cita de odontología'),
    ('Hola, quisiera que me anotes una cita con el dentista el lunes a las 9', 'cita', 'Cita con el dentista'),
    ('Necesito agendar una cita médica para el jueves', 'cita', 'Cita médica'),
    ('Favor me ayudas a anotar una reunión con Pedro mañana', 'cita', 'Reunión con Pedro'),
    ('Me agendas una cita para control con el cardiólogo el martes', 'cita', 'Cita de control con el cardiólogo'),
    ('Gracias, programa una llamada con Juan mañana a las 3', 'cita', 'Llamada con Juan'),
    ('Quiero pagar el arriendo el 5', 'pago', 'Pagar el arriendo'),
    ('Graba una cita médica para el próximo viernes', 'cita', 'Cita médica'),
    ('graba cita médica el viernes a la 1', 'cita', 'Cita médica'),
    ('grábame una cita con el dentista el lunes', 'cita', 'Cita con el dentista'),
    ('guarda una reunión con Pedro mañana', 'cita', 'Reunión con Pedro'),
    ('agéndame una cita con el médico el jueves', 'cita', 'Cita con el médico'),
    ('registra una cita con el dentista el lunes', 'cita', 'Cita con el dentista'),
    ('pon una cita con Laura mañana', 'cita', 'Cita con Laura'),
    ('anota mi cita con el cardiólogo el martes', 'cita', 'Cita con el cardiólogo'),
    ('anota que tengo que llamar al contador', 'tarea', 'Llamar al contador'),
    ('crea una tarea llamar a Juan', 'tarea', 'Llamar a Juan'),
    ('apunta pagar la luz el 15', 'pago', 'Pagar la luz'),
    ('recuérdame que debo pagar el arriendo el 5', 'pago', 'Pagar el arriendo'),
    ('graba un pago de la tarjeta el 20', 'pago', 'Pago de la tarjeta'),
    ('grábame un recordatorio para tomar losartán a las 8', 'medicamento', 'Tomar losartán'),
]


class TitulosSinOrden(TestCase):
    def test_titulos(self):
        ahora = datetime(2026, 12, 2, 10, 0)
        for frase, tipo, titulo in TITULOS:
            b = analizar(frase, ahora)
            self.assertEqual((b['tipo'], b['titulo']), (tipo, titulo), frase)


class RespuestaNatural(TestCase):
    def setUp(self):
        from organizar.models import Registro
        self.Registro = Registro
        reloj = mock.patch('django.utils.timezone.now', return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)
        for p in _bloquear_internet():
            p.start()
            self.addCleanup(p.stop)
        self.u = get_user_model().objects.create_user('nat@x.co', 'x12345678zz')
        Registro.objects.create(usuario=self.u, tipo='cita', titulo='Cita médica', inicio=datetime(2026, 12, 4, 13, 0, tzinfo=BOG))

    def test_respuestas(self):
        for frase in ('¿Cuándo es mi próxima cita médica?', 'cuándo es mi cita médica'):
            r = entender(self.u, frase, AHORA)
            self.assertEqual(r['respuesta'], 'Tu cita médica es el viernes 4 de diciembre a la 1:00 p. m.', frase)
        self.Registro.objects.create(usuario=self.u, tipo='cita', titulo='Cita de odontología', inicio=datetime(2026, 12, 3, 11, 0, tzinfo=BOG))
        r = entender(self.u, 'Dime cuál es mi próxima cita de odontología.', AHORA)
        self.assertEqual(r['respuesta'], 'Tu próxima cita de odontología es el jueves 3 de diciembre a las 11:00 a. m.')
        r = entender(self.u, '¿Cuál es mi próxima cita?', AHORA)  # la más cercana es la de odontología (jueves)
        self.assertEqual(r['respuesta'], 'Tu próxima cita de odontología es el jueves 3 de diciembre a las 11:00 a. m.')


class FormularioSinPersonas(TestCase):
    def test_no_hay_lista_de_contactos_y_el_vinculo_se_conserva(self):
        from django.urls import reverse
        from organizar.models import Contacto, Registro
        u = get_user_model().objects.create_user('f@x.co', 'x12345678zz')
        c = Contacto.objects.create(usuario=u, nombre='Arturo')
        Contacto.objects.create(usuario=u, nombre='One Software')
        r = Registro.objects.create(usuario=u, tipo='cita', titulo='Cita con Arturo', inicio=datetime(2026, 12, 4, 13, 0, tzinfo=BOG))
        r.personas.add(c)
        self.client.force_login(u)
        html = self.client.get(reverse('registro', args=[r.pk])).content.decode()
        self.assertNotIn('One Software', html)
        self.assertNotIn('name="personas"', html)
        self.assertEqual(html.count('class="casilla"'), 1)  # solo "Avisar en el celular"
        resp = self.client.post(reverse('registro', args=[r.pk]), {'tipo': 'cita', 'titulo': 'Cita con Arturo', 'fecha': '2026-12-05', 'hora': '10:00', 'aviso_antes': 60, 'avisar': 'on'})
        self.assertEqual(resp.status_code, 302)
        r.refresh_from_db()
        self.assertEqual(list(r.personas.all()), [c])  # editar no desvincula a nadie


class MigracionTitulos(TestCase):
    def test_limpia_solo_los_que_tienen_orden(self):
        import importlib
        from django.apps import apps
        from organizar.models import Registro
        u = get_user_model().objects.create_user('m@x.co', 'x12345678zz')
        a = Registro.objects.create(usuario=u, tipo='cita', titulo='Graba una cita médica', frase_original='Graba una cita médica para el próximo viernes')
        b = Registro.objects.create(usuario=u, tipo='cita', titulo='Cita con el dentista')
        c = Registro.objects.create(usuario=u, tipo='tarea', titulo='Llamar al contador')
        importlib.import_module('organizar.migrations.0006_limpiar_titulos_con_orden').limpiar(apps, None)
        d = Registro.objects.create(usuario=u, tipo='cita', titulo='Favor, me agendas una cita para de odontología', frase_original='Favor, me agendas una cita para de odontología')
        e = Registro.objects.create(usuario=u, tipo='tarea', titulo='Favor')
        importlib.import_module('organizar.migrations.0007_limpiar_titulos_cortesias').limpiar(apps, None)
        for x in (a, b, c, d, e):
            x.refresh_from_db()
        self.assertEqual((d.titulo, e.titulo), ('Cita de odontología', 'Favor'))  # nunca deja un título vacío
        self.assertEqual((a.titulo, b.titulo, c.titulo), ('Cita médica', 'Cita con el dentista', 'Llamar al contador'))
        self.assertEqual(a.frase_original, 'Graba una cita médica para el próximo viernes')
