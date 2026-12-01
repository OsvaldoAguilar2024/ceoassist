"""Una cita con hora nunca queda sin día ("esta tarde", "esta noche", "hoy"...), y al editar algo guardado la fecha se ve en el campo."""
from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from asistente.motor_frases import analizar
from organizar.models import Registro

BOG = ZoneInfo('America/Bogota')


class FechaPorDefecto(TestCase):
    def prueba(self, frase, h, m, fecha, hora=None):
        b = analizar(frase, datetime(2026, 11, 26, h, m), [], ())
        self.assertEqual(b['fecha'], fecha, frase)
        if hora:
            self.assertEqual(b['hora'], hora, frase)

    def test_esta_tarde_y_similares(self):
        f = 'Agrega una reunión esta tarde a Sesmen 5PM con One Software'
        self.prueba(f, 14, 13, '2026-11-26', '17:00')
        self.prueba(f, 19, 13, '2026-11-27', '17:00')  # ya pasó la hora: mañana
        self.prueba('reunión esta noche a las 8', 14, 0, '2026-11-26', '20:00')
        self.prueba('cena esta noche a las 8', 21, 0, '2026-11-27')
        self.prueba('llamar al banco esta mañana a las 10', 8, 0, '2026-11-26', '10:00')
        self.prueba('reunión hoy a las 4', 9, 0, '2026-11-26', '16:00')
        self.prueba('reunión mañana a las 9', 19, 0, '2026-11-27', '09:00')
        self.prueba('reunión pasado mañana a las 9', 19, 0, '2026-11-28', '09:00')

    def test_cita_sin_dia_se_pone_hoy_o_manana(self):
        b = analizar('cita con el dentista a las 5', datetime(2026, 11, 26, 10, 0), [], ())
        self.assertEqual(b['fecha'], '2026-11-26')
        b = analizar('cita con el dentista a las 5', datetime(2026, 11, 26, 19, 0), [], ())
        self.assertEqual(b['fecha'], '2026-11-27')
        b = analizar('cita con el dentista', datetime(2026, 11, 26, 19, 0), [], ())
        self.assertTrue(b['fecha'])


class FechaAlEditar(TestCase):
    def test_el_campo_fecha_lleva_formato_iso(self):
        """iPhone: un <input type=date> solo muestra el valor si viene como AAAA-MM-DD (no 27/11/2026)."""
        u = get_user_model().objects.create_user('ed@x.co', 'x12345678zz')
        r = Registro.objects.create(usuario=u, tipo='cita', titulo='Reunión', inicio=datetime(2026, 11, 27, 17, 0, tzinfo=BOG), todo_el_dia=False)
        c = Client()
        c.force_login(u)
        html = c.get(f'/registro/{r.pk}').content.decode() if False else None
        from django.urls import reverse
        html = c.get(reverse('registro', args=[r.pk])).content.decode()
        self.assertIn('value="2026-11-27"', html)
        self.assertIn('value="17:00"', html)
