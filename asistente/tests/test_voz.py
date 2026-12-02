"""La voz por internet no puede devolver el texto de apoyo (la lista de contactos) en vez de lo que dijo la persona,
y "incluye el cumpleaños de Amparito 6 de junio" se entiende bien."""
from datetime import datetime
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from asistente.motor_frases import analizar
from motor.transcribir import revisar

PISTA = 'Recordatorios, citas, pagos y tareas en español de Colombia. Personas: Amparito, One, Sesmen.'

ECOS = ['Personas, Amparito, One, Sosmen.', 'Personas: Amparito, One, Sesmen', 'Amparito, One, Sesmen.',
        'Recordatorios, citas, pagos y tareas en español de Colombia.', 'Subtítulos por la comunidad de Amara.org', 'Gracias por ver el video.']
BUENAS = ['Incluye el cumpleaños de Amparito, 6 de junio.', 'Qué tengo mañana', 'Recuérdame pagar la luz el 15', 'Cita con Amparito el viernes a las 3',
          'Citas', '¿Cuándo es el cumpleaños de Amparito?']


class EcoDelTextoDeApoyo(TestCase):
    def test_ecos_se_descartan(self):
        for t in ECOS:
            self.assertEqual(revisar(t, PISTA)[1], 'eco', t)

    def test_frases_reales_pasan(self):
        for t in BUENAS:
            self.assertEqual(revisar(t, PISTA), (t, 'ok'), t)

    def test_dudoso_se_muestra_para_confirmar(self):
        self.assertEqual(revisar('Amparito, One', PISTA), ('Amparito, One', 'dudoso'))
        self.assertEqual(revisar('Recordatorios Amparito dentista martes', PISTA)[1], 'dudoso')

    def test_endpoint_descarta_eco_y_audio_vacio(self):
        u = get_user_model().objects.create_user('v@x.co', 'x12345678zz')
        from organizar.models import Contacto
        for n in ('Amparito', 'One Software', 'Sesmen'):
            Contacto.objects.create(usuario=u, nombre=n)
        c = Client(HTTP_HOST='localhost')
        c.force_login(u)
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.transcribir.transcribir', return_value='Personas, Amparito, One, Sosmen.'):
            r = c.post('/ceoassist/api/escuchar', data=b'0' * 9000, content_type='audio/webm')
            self.assertEqual((r.status_code, r.json()['texto']), (422, ''))  # antes: devolvía la lista como si la hubiera dicho
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.transcribir.transcribir', side_effect=AssertionError('no debía llamarse')):
            r = c.post('/ceoassist/api/escuchar', data=b'0' * 1500, content_type='audio/webm')
            self.assertEqual(r.status_code, 422)  # audio casi vacío: ni se manda a Whisper
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.transcribir.transcribir', return_value='Incluye el cumpleaños de Amparito, 6 de junio.'):
            r = c.post('/ceoassist/api/escuchar', data=b'0' * 9000, content_type='audio/webm')
            self.assertEqual((r.status_code, r.json()['texto'], r.json()['dudoso']), (200, 'Incluye el cumpleaños de Amparito, 6 de junio.', False))


class CumpleanosAmparito(TestCase):
    def test_incluye_el_cumpleanos(self):
        ahora = datetime(2026, 12, 2, 10, 0)
        for frase in ('Incluye el cumpleaños de Amparito, 6 de junio.', 'incluye el cumpleaños de Amparito 6 de junio', 'añade el cumpleaños de Amparito el 6 de junio'):
            b = analizar(frase, ahora, contactos=[(1, ['Amparito'])])
            self.assertEqual((b['accion'], b['tipo'], b['titulo'], b['fecha'], b['repeticion'], b['personas']),
                             ('crear', 'cumpleanos', 'Cumpleaños de Amparito', '2027-06-06', 'FREQ=YEARLY', [1]), frase)
        b = analizar('incluye el cumpleaños de Amparito 6 de junio', ahora)  # Amparito aún no es contacto: se crea al guardar
        self.assertEqual((b['tipo'], b['titulo'], b['fecha']), ('cumpleanos', 'Cumpleaños de Amparito', '2027-06-06'))
