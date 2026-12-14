from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import Client, TestCase
from django.utils import timezone

from cuentas.models import Usuario
from organizar import calendarios, ics
from organizar.models import Calendario, Registro

BOG = ZoneInfo('America/Bogota')


def evento(uid, ini, extra='', fin=None, resumen='Cita'):
    return f'BEGIN:VEVENT\r\nUID:{uid}\r\nSUMMARY:{resumen}\r\nDTSTART{ini}\r\n' + (f'DTEND{fin}\r\n' if fin else '') + extra + 'END:VEVENT\r\n'


def calendario(*eventos):
    return 'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//x//\r\n' + ''.join(eventos) + 'END:VCALENDAR\r\n'


DESDE = datetime(2026, 12, 1, tzinfo=BOG)
HASTA = datetime(2027, 3, 1, tzinfo=BOG)


class LectorIcs(TestCase):
    def citas(self, *ev):
        return ics.citas_entre(calendario(*ev), BOG, DESDE, HASTA)

    def test_hora_con_zona_y_utc(self):
        c = self.citas(evento('a', ';TZID=America/New_York:20261210T150000'), evento('b', ':20261211T200000Z'))
        self.assertEqual(c[0]['inicio'], datetime(2026, 12, 10, 15, 0, tzinfo=BOG))  # en diciembre Nueva York y Bogotá van igual
        self.assertEqual(c[1]['inicio'], datetime(2026, 12, 11, 15, 0, tzinfo=BOG))
        self.assertFalse(c[0]['todo_el_dia'])
        c = self.citas(evento('m', ';TZID=Europe/Madrid:20261210T150000'))
        self.assertEqual(c[0]['inicio'], datetime(2026, 12, 10, 9, 0, tzinfo=BOG))

    def test_zona_de_windows_y_sin_zona(self):
        c = self.citas(evento('a', ';TZID=SA Pacific Standard Time:20261210T090000'), evento('b', ':20261210T100000'))
        self.assertEqual([x['inicio'].hour for x in c], [9, 10])

    def test_todo_el_dia_y_varios_dias(self):
        c = self.citas(evento('a', ';VALUE=DATE:20261215', fin=';VALUE=DATE:20261218'))
        self.assertEqual(len(c), 3)
        self.assertTrue(all(x['todo_el_dia'] for x in c))
        self.assertEqual(len({x['clave'] for x in c}), 3)

    def test_se_repite_con_excepciones(self):
        c = self.citas(evento('r', ';TZID=America/Bogota:20261207T080000', 'RRULE:FREQ=WEEKLY;COUNT=4\r\nEXDATE;TZID=America/Bogota:20261214T080000\r\n'))
        self.assertEqual([x['inicio'].day for x in c], [7, 21, 28])

    def test_una_vez_cambiada_y_cancelada(self):
        base = evento('r', ';TZID=America/Bogota:20261207T080000', 'RRULE:FREQ=WEEKLY;COUNT=3\r\n')
        movida = evento('r', ';TZID=America/Bogota:20261214T110000', 'RECURRENCE-ID;TZID=America/Bogota:20261214T080000\r\n', resumen='Movida')
        cancelada = evento('r', ';TZID=America/Bogota:20261221T080000', 'RECURRENCE-ID;TZID=America/Bogota:20261221T080000\r\nSTATUS:CANCELLED\r\n')
        c = self.citas(base, movida, cancelada)
        self.assertEqual([(x['inicio'].day, x['inicio'].hour, x['titulo']) for x in c], [(7, 8, 'Cita'), (14, 11, 'Movida')])

    def test_repite_con_until_en_utc_y_todo_el_dia(self):
        c = self.citas(evento('r', ';TZID=America/Bogota:20261207T080000', 'RRULE:FREQ=DAILY;UNTIL=20261210T130000Z\r\n'),
                       evento('s', ';VALUE=DATE:20261224', 'RRULE:FREQ=YEARLY;UNTIL=20271231T000000Z\r\n'))
        self.assertEqual(sum(1 for x in c if x['clave'].startswith('r|')), 4)  # 7, 8, 9 y 10 (el UNTIL en UTC cae justo a las 8 a. m. de Bogotá)
        self.assertEqual(sum(1 for x in c if x['clave'].startswith('s|')), 1)

    def test_texto_escapado_y_lineas_largas(self):
        c = self.citas('BEGIN:VEVENT\r\nUID:z\r\nSUMMARY:Dentista\\, Dra. Ana\r\nDESCRIPTION:Trae la orden\\nde la EPS\r\n  y cédula\r\nLOCATION:Calle 1\r\nDTSTART:20261210T150000Z\r\nBEGIN:VALARM\r\nTRIGGER:-PT15M\r\nEND:VALARM\r\nEND:VEVENT\r\n')
        self.assertEqual(c[0]['titulo'], 'Dentista, Dra. Ana')
        self.assertIn('Lugar: Calle 1', c[0]['nota'])
        self.assertIn('de la EPS y cédula', c[0]['nota'])

    def test_fuera_de_la_ventana_y_basura(self):
        self.assertEqual(self.citas(evento('a', ':20250101T100000Z')), [])
        with self.assertRaises(ics.IcsInvalido):
            ics.citas_entre('<html>no soy un calendario</html>', BOG, DESDE, HASTA)


class EnlaceYDescarga(TestCase):
    def test_webcal_y_rechazos(self):
        self.assertEqual(calendarios.limpiar_url(' webcal://p01-caldav.icloud.com/published/2/abc '), 'https://p01-caldav.icloud.com/published/2/abc')
        for malo in ('ftp://x.com/a.ics', 'file:///etc/passwd', 'https://u:p@x.com/a.ics', 'https://x.com:8080/a.ics', 'hola', ''):
            with self.assertRaises(calendarios.CalendarioError, msg=malo):
                calendarios.limpiar_url(malo)

    def test_no_se_conecta_a_direcciones_internas(self):
        for url in ('http://localhost/a.ics', 'http://127.0.0.1/a.ics', 'http://10.0.0.5/a.ics', 'http://169.254.169.254/latest/meta-data',
                    'http://[::1]/a.ics', 'http://192.168.1.1/a.ics', 'http://[::ffff:127.0.0.1]/a.ics'):
            with mock.patch('organizar.calendarios.socket.create_connection') as conectar:
                with self.assertRaises(calendarios.CalendarioError, msg=url):
                    calendarios.descargar(url)
                conectar.assert_not_called()

    def test_redireccion_a_direccion_interna_se_bloquea(self):
        class Resp:
            status = 302
            def getheader(self, n): return 'http://127.0.0.1/secreto'
        class Conn:
            def close(self): pass
        llamadas = []
        def abrir(url):
            llamadas.append(url)
            return Conn(), Resp()
        with mock.patch('organizar.calendarios._abrir', side_effect=abrir), mock.patch('organizar.calendarios.limpiar_url', wraps=calendarios.limpiar_url):
            # el primer salto es "público"; el segundo debe pasar por _abrir real, que bloquea; aquí comprobamos que se vuelve a validar
            with self.assertRaises(calendarios.CalendarioError):
                calendarios.descargar('https://ejemplo.com/a.ics')
        self.assertGreaterEqual(len(llamadas), 1)

    def test_tope_de_tamano(self):
        class Resp:
            status = 200
            def getheader(self, n): return None
            def read(self, n): return b'x' * n
        class Conn:
            def close(self): pass
        with mock.patch('organizar.calendarios._abrir', return_value=(Conn(), Resp())):
            with self.assertRaisesMessage(calendarios.CalendarioError, 'grande'):
                calendarios.descargar('https://ejemplo.com/a.ics')


class EnlacesDeGoogle(TestCase):
    PUB = 'https://calendar.google.com/calendar/ical/osvaldo%40gmail.com/public/basic.ics'

    def conv(self, t):
        return calendarios.limpiar_url(t, convertir=True)

    def test_direccion_html_de_google_pasa_a_ics_publico(self):
        for t in ('https://calendar.google.com/calendar/embed?src=osvaldo%40gmail.com&ctz=America%2FBogota',
                  'https://calendar.google.com/calendar/embed?src=osvaldo@gmail.com',
                  'https://calendar.google.com/calendar/u/0/embed?height=600&src=osvaldo%40gmail.com&color=%23039BE5',
                  '<iframe src="https://calendar.google.com/calendar/embed?src=osvaldo%40gmail.com&amp;ctz=America%2FBogota" style="border:0"></iframe>'):
            self.assertEqual(self.conv(t), (self.PUB, True), t)

    def test_enlace_de_agregar_cid(self):
        import base64
        cid = base64.b64encode(b'osvaldo@gmail.com').decode().rstrip('=')
        self.assertEqual(self.conv(f'https://calendar.google.com/calendar/u/0?cid={cid}'), (self.PUB, True))

    def test_direccion_secreta_y_otros_no_se_tocan(self):
        s = 'https://calendar.google.com/calendar/ical/osvaldo%40gmail.com/private-abc123/basic.ics'
        self.assertEqual(self.conv(s), (s, False))
        self.assertEqual(self.conv('webcal://p01-caldav.icloud.com/published/2/abc'), ('https://p01-caldav.icloud.com/published/2/abc', False))
        o = 'https://otro.com/calendar/embed?src=x'
        self.assertEqual(self.conv(o), (o, False))

    def test_pagina_web_no_ical_da_mensaje_claro(self):
        cal = Calendario(usuario=Usuario.objects.create_user('g@x.co', 'x12345678zz'), nombre='x', url_cifrada='', huella='h')
        with self.assertRaises(calendarios.CalendarioError) as e:
            calendarios._importar(cal, '<!DOCTYPE html><html><body>Hola</body></html>')
        self.assertIn('página web', str(e.exception))
        with self.assertRaises(calendarios.CalendarioError) as e:
            calendarios._importar(cal, 'cualquier cosa')
        self.assertIn('no es de un calendario', str(e.exception))

    def test_publico_que_no_existe_explica_la_secreta(self):
        u = Usuario.objects.create_user('g2@x.co', 'x12345678zz')
        with mock.patch('organizar.calendarios.descargar', side_effect=calendarios.EnlaceNoFunciona('404')):
            with self.assertRaises(calendarios.CalendarioError) as e:
                calendarios.conectar(u, 'x', 'https://calendar.google.com/calendar/embed?src=osvaldo%40gmail.com')
        self.assertIn('Dirección secreta en formato iCal', str(e.exception))
        self.assertFalse(Calendario.objects.exists())
        # un enlace que no vino de la página de Google conserva el mensaje normal
        with mock.patch('organizar.calendarios.descargar', side_effect=calendarios.EnlaceNoFunciona('404 normal')):
            with self.assertRaises(calendarios.CalendarioError) as e:
                calendarios.conectar(u, 'x', 'https://ejemplo.com/a.ics')
        self.assertEqual(str(e.exception), '404 normal')


class Sincronizacion(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('c@x.co', 'x12345678zz')
        self.u.zona_horaria = 'America/Bogota'
        self.u.save()
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)
        ahora = timezone.now().astimezone(BOG)
        self.f1 = (ahora + timedelta(days=3)).strftime('%Y%m%d')
        self.f2 = (ahora + timedelta(days=5)).strftime('%Y%m%d')

    def con(self, texto):
        return mock.patch('organizar.calendarios.descargar', return_value=texto)

    def conectar(self, texto):
        with self.con(texto):
            return calendarios.conectar(self.u, 'Mi Google', 'webcal://calendar.google.com/ical/secreto123/basic.ics')

    def test_conecta_trae_y_no_duplica(self):
        texto = calendario(evento('a@g', f';TZID=America/Bogota:{self.f1}T090000'), evento('b@g', f';VALUE=DATE:{self.f2}'))
        cal, _ = self.conectar(texto)
        self.assertEqual(Registro.objects.filter(calendario=cal, origen='externo', tipo='cita').count(), 2)
        with self.con(texto):
            calendarios.sincronizar(cal)
            calendarios.sincronizar(cal)
        self.assertEqual(Registro.objects.filter(calendario=cal).count(), 2)
        r = Registro.objects.get(calendario=cal, titulo='Cita', todo_el_dia=False)
        self.assertEqual((r.aviso_antes, r.usuario), (60, self.u))

    def test_actualiza_y_borra_lo_que_cambia_en_el_origen(self):
        cal, _ = self.conectar(calendario(evento('a@g', f';TZID=America/Bogota:{self.f1}T090000'), evento('b@g', f':{self.f2}T150000Z')))
        with self.con(calendario(evento('a@g', f';TZID=America/Bogota:{self.f1}T100000', resumen='Cambiada'))):
            ok, _ = calendarios.sincronizar(cal)
        self.assertTrue(ok)
        rs = Registro.objects.filter(calendario=cal)
        self.assertEqual([(r.titulo, timezone.localtime(r.inicio, BOG).hour) for r in rs], [('Cambiada', 10)])

    def test_marcar_hecho_se_conserva_al_sincronizar(self):
        texto = calendario(evento('a@g', f';TZID=America/Bogota:{self.f1}T090000'))
        cal, _ = self.conectar(texto)
        Registro.objects.filter(calendario=cal).update(hecho_en=timezone.now())
        with self.con(texto):
            calendarios.sincronizar(cal)
        self.assertIsNotNone(Registro.objects.get(calendario=cal).hecho_en)

    def test_error_se_guarda_sin_el_enlace(self):
        cal, _ = self.conectar(calendario())
        with mock.patch('organizar.calendarios.descargar', side_effect=calendarios.CalendarioError('No pude abrir el enlace.')):
            ok, m = calendarios.sincronizar(cal)
        cal.refresh_from_db()
        self.assertFalse(ok)
        self.assertEqual(cal.ultimo_error, 'No pude abrir el enlace.')
        self.assertNotIn('secreto123', cal.ultimo_error)

    def test_enlace_cifrado_y_no_repetido(self):
        cal, _ = self.conectar(calendario())
        self.assertNotIn('secreto123', cal.url_cifrada)
        self.assertEqual(calendarios.descifrar(cal), 'https://calendar.google.com/ical/secreto123/basic.ics')
        with self.con(calendario()):
            with self.assertRaisesMessage(calendarios.CalendarioError, 'ya está conectado'):
                calendarios.conectar(self.u, 'Otra vez', 'https://calendar.google.com/ical/secreto123/basic.ics')

    def test_si_falla_no_queda_guardado(self):
        with mock.patch('organizar.calendarios.descargar', side_effect=calendarios.CalendarioError('No pude abrir el enlace.')):
            with self.assertRaises(calendarios.CalendarioError):
                calendarios.conectar(self.u, 'x', 'https://ejemplo.com/a.ics')
        self.assertFalse(Calendario.objects.exists())
        with self.con('<html></html>'):
            with self.assertRaisesMessage(calendarios.CalendarioError, 'página web'):
                calendarios.conectar(self.u, 'x', 'https://ejemplo.com/a.ics')
        self.assertFalse(Calendario.objects.exists())

    def test_pendientes_cada_30_minutos(self):
        cal, _ = self.conectar(calendario())
        self.assertEqual(calendarios.pendientes(), [])
        Calendario.objects.filter(pk=cal.pk).update(ultimo_intento=timezone.now() - timedelta(minutes=31))
        with self.con(calendario()):
            self.assertEqual(calendarios.sincronizar_pendientes(), 1)
            self.assertEqual(calendarios.sincronizar_pendientes(), 0)

    # ---- pantallas ----
    def test_ajustes_no_muestra_el_enlace(self):
        self.conectar(calendario(evento('a@g', f';TZID=America/Bogota:{self.f1}T090000')))
        r = self.c.get('/ceoassist/ajustes/')
        self.assertContains(r, 'Mi Google')
        self.assertContains(r, 'calendar.google.com')
        self.assertNotContains(r, 'secreto123')

    def test_agregar_desde_ajustes_y_quitar(self):
        with self.con(calendario(evento('a@g', f';TZID=America/Bogota:{self.f1}T090000'))):
            r = self.c.post('/ceoassist/ajustes/calendarios/agregar', {'nombre': 'Casa', 'enlace': 'https://calendar.google.com/ical/s3/basic.ics'}, follow=True)
        self.assertContains(r, 'quedó conectado')
        cal = Calendario.objects.get()
        self.assertEqual(Registro.objects.filter(calendario=cal).count(), 1)
        self.c.post(f'/ceoassist/ajustes/calendarios/{cal.pk}/quitar')
        self.assertFalse(Registro.objects.exists())
        self.assertFalse(Calendario.objects.exists())

    def test_agregar_enlace_malo_muestra_mensaje(self):
        r = self.c.post('/ceoassist/ajustes/calendarios/agregar', {'nombre': 'x', 'enlace': 'http://127.0.0.1/a.ics'}, follow=True)
        self.assertContains(r, 'no se puede usar')
        self.assertFalse(Calendario.objects.exists())

    def test_el_mensaje_sale_dentro_de_la_tarjeta_de_calendarios(self):
        r = self.c.post('/ceoassist/ajustes/calendarios/agregar', {'nombre': 'x', 'enlace': 'hola'}, follow=True)
        html = r.content.decode()
        self.assertEqual(html.count('Eso no parece un enlace de calendario'), 1)  # una sola vez, no arriba de la página
        self.assertGreater(html.index('Eso no parece un enlace de calendario'), html.index('id="calendarios"'))
        self.assertIn('Guardando…', html)

    def test_otra_persona_no_toca_mi_calendario(self):
        cal, _ = self.conectar(calendario())
        otro = Client(HTTP_HOST='localhost')
        otro.force_login(Usuario.objects.create_user('o@x.co', 'x12345678zz'))
        self.assertEqual(otro.post(f'/ceoassist/ajustes/calendarios/{cal.pk}/quitar').status_code, 404)
        self.assertEqual(otro.post(f'/ceoassist/ajustes/calendarios/{cal.pk}/sincronizar').status_code, 404)

    def test_cita_importada_es_solo_lectura(self):
        self.conectar(calendario(evento('a@g', f';TZID=America/Bogota:{self.f1}T090000', resumen='Dentista')))
        r = Registro.objects.get()
        d = self.c.get(f'/ceoassist/registro/{r.pk}')
        self.assertContains(d, 'solo se puede ver')
        self.c.post(f'/ceoassist/registro/{r.pk}', {'tipo': 'cita', 'titulo': 'Hackeada', 'aviso_antes': '0'})
        self.c.post(f'/ceoassist/registro/{r.pk}/borrar')
        r.refresh_from_db()
        self.assertEqual(r.titulo, 'Dentista')
        a = self.c.get('/ceoassist/agenda/?vista=semana')
        self.assertContains(a, 'De mi calendario')
        self.assertNotContains(a, 'Traer citas de mi calendario')

    def test_agenda_ofrece_traer_citas_si_no_hay_calendario(self):
        self.assertContains(self.c.get('/ceoassist/agenda/'), 'Traer citas de mi calendario')
