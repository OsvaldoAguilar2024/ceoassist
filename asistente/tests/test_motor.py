"""Pruebas del motor de frases con "ahora" fijo: jueves 26 de noviembre de 2026, 2:30 p. m. (especificación v2)."""
from datetime import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase

from asistente.fechas import extraer
from asistente.motor_frases import analizar, entender
from asistente.normalizar import normalizar
from asistente.segmentar import segmentar

AHORA = datetime(2026, 11, 26, 14, 30)


def f(frase):
    return extraer(normalizar(frase)[0], AHORA).como_dict()


class Fechas(TestCase):
    CASOS = [
        ('hoy', {'fecha': '2026-11-26'}), ('mañana', {'fecha': '2026-11-27'}), ('pasado mañana', {'fecha': '2026-11-28'}),
        ('el sábado', {'fecha': '2026-11-28'}), ('el próximo lunes', {'fecha': '2026-11-30'}), ('el lunes que viene', {'fecha': '2026-11-30'}),
        ('el 25 de marzo', {'fecha': '2027-03-25'}), ('el 25', {'fecha': '2026-12-25'}),
        ('dentro de ocho días', {'fecha': '2026-12-03'}), ('en quince días', {'fecha': '2026-12-10'}),
        ('el jueves en quince días', {'fecha': '2026-12-10'}),
        ('a las 3 de la tarde', {'hora': '15:00'}), ('10 pm', {'hora': '22:00'}), ('7 y media de la noche', {'hora': '19:30'}),
        ('al mediodía', {'hora': '12:00'}),
        ('a primera hora', {'hora': '07:00', 'hora_aproximada': True}), ('a media mañana', {'hora': '10:00', 'hora_aproximada': True}),
        ('en la tarde', {'hora': '15:00', 'hora_aproximada': True}), ('en la noche', {'hora': '19:00', 'hora_aproximada': True}),
        ('todos los días', {'repeticion': 'FREQ=DAILY'}), ('todos los miércoles', {'repeticion': 'FREQ=WEEKLY;BYDAY=WE'}),
        ('los lunes y jueves', {'repeticion': 'FREQ=WEEKLY;BYDAY=MO,TH'}),
        ('el 15 de cada mes', {'repeticion': 'FREQ=MONTHLY;BYMONTHDAY=15', 'fecha': '2026-12-15'}),
        ('el primer lunes de cada mes', {'repeticion': 'FREQ=MONTHLY;BYDAY=1MO', 'fecha': '2026-12-07'}),
        ('el último viernes del mes', {'repeticion': 'FREQ=MONTHLY;BYDAY=-1FR', 'fecha': '2026-11-27'}),
        ('cada dos horas hoy', {'repeticion': 'FREQ=HOURLY;INTERVAL=2;UNTIL=20261126T235900'}),
        ('una semana antes', {'aviso_antes': 10080}), ('el día antes', {'aviso_antes': 1440}), ('con dos horas', {'aviso_antes': 120}),
        ('antes del jueves', {'fecha_limite': '2026-12-03'}), ('a más tardar el 30', {'fecha_limite': '2026-11-30'}),
        ('cuando me paguen la quincena', {'sin_fecha': '¿Qué día es eso?', 'fecha': None}),
        ('lunes 9 am', {'fecha': '2026-11-30', 'hora': '09:00'}),
        ('el 25 de diciembre a las 10 pm', {'fecha': '2026-12-25', 'hora': '22:00'}),
    ]

    def test_banco(self):
        fallas = []
        for frase, esperado in self.CASOS:
            r = f(frase)
            for k, v in esperado.items():
                if r.get(k) != v:
                    fallas.append(f'{frase!r}: {k} = {r.get(k)!r}, se esperaba {v!r}')
        self.assertEqual(fallas, [])

    def test_hora_sin_tarde_se_supone_pm(self):
        r = f('mañana a las 3')
        self.assertEqual((r['hora'], r['hora_supuesta']), ('15:00', True))

    def test_fechas_que_se_contradicen(self):
        self.assertTrue(f('reunión el martes 25')['dudas'])


class Frases(TestCase):
    def test_ejemplo_de_la_especificacion(self):
        partes = segmentar('recuérdame pagar la luz el 15 de cada mes por 180 mil y agenda odontólogo el martes a las 3 de la tarde')
        self.assertEqual(len(partes), 2)
        pago, cita = (analizar(p, AHORA) for p in partes)
        self.assertEqual((pago['tipo'], pago['repeticion'], pago['monto'], pago['titulo']), ('pago', 'FREQ=MONTHLY;BYMONTHDAY=15', 180000, 'Pagar la luz'))
        self.assertEqual((cita['tipo'], cita['fecha'], cita['hora']), ('cita', '2026-12-01', '15:00'))
        self.assertEqual(cita['titulo'], 'Odontólogo')

    def test_leche_y_pan_es_una_tarea(self):
        self.assertEqual(segmentar('comprar leche y pan'), ['comprar leche y pan'])

    def test_montos(self):
        for frase, monto in [('pagar 2 millones 300 mil del arriendo', 2300000), ('le debo $180.000 a Juan', 180000),
                             ('pagar la tarjeta por un millón', 1000000), ('cuota de ciento ochenta mil', 180000)]:
            self.assertEqual(analizar(frase, AHORA)['monto'], monto, frase)

    def test_cumpleanos_cada_ano(self):
        b = analizar('el cumpleaños de mi esposa es el 15 de febrero', AHORA)
        self.assertEqual((b['tipo'], b['repeticion'], b['fecha'], b['aviso_antes']), ('cumpleanos', 'FREQ=YEARLY', '2027-02-15', 10080))

    def test_salud_y_mascara(self):
        b = analizar('Llamar a Sofia al 300 456 7890 mañana', AHORA, contactos=[(1, ['Sofía', 'Sofia'])])
        self.assertNotIn('300', b['mascara'])
        self.assertIn('[PERSONA_1]', b['mascara'])
        self.assertTrue(analizar('cita con el psiquiatra el martes', AHORA)['salud'])

    def test_titulo_limpio(self):
        self.assertEqual(analizar('Recuérdame llamar a mi hermano el viernes', AHORA)['titulo'], 'Llamar a mi hermano')
        self.assertEqual(analizar('Reunión con el equipo de ventas el próximo lunes a las 9 am', AHORA)['titulo'], 'Reunión con el equipo de ventas')


class Consultas(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user('ana@ejemplo.com', 'clave-larga-123', nombre='Ana')

    def test_crear_y_consultar(self):
        from django.test import Client
        c = Client()
        c.force_login(self.u)
        r = c.post('/ceoassist/api/entender', {'texto': 'pagar la luz mañana por 180 mil'}, content_type='application/json').json()
        self.assertEqual(r['accion'], 'crear')
        b = r['borradores'][0]
        g = c.post('/ceoassist/api/guardar', {'borradores': [b], 'propuestos': [b]}, content_type='application/json').json()
        self.assertTrue(g['ok'])
        r = c.post('/ceoassist/api/entender', {'texto': '¿qué pagos tengo pendientes?'}, content_type='application/json').json()
        self.assertEqual(r['accion'], 'consultar')
        self.assertIn('$180.000', r['respuesta'])
        r = c.post('/ceoassist/api/entender', {'texto': '¿qué tengo mañana?'}, content_type='application/json').json()
        self.assertIn('Pagar la luz', r['respuesta'])

    def test_correccion_queda_registrada(self):
        from django.test import Client
        from organizar.models import Correccion
        c = Client()
        c.force_login(self.u)
        b = c.post('/ceoassist/api/entender', {'texto': 'reunión mañana a las 3'}, content_type='application/json').json()['borradores'][0]
        cambiado = dict(b, hora='09:00')
        c.post('/ceoassist/api/guardar', {'borradores': [cambiado], 'propuestos': [b]}, content_type='application/json')
        self.assertEqual(Correccion.objects.get().campos, 'hora')

    def test_paginas(self):
        from django.test import Client
        c = Client()
        self.assertEqual(c.get('/ceoassist/').status_code, 302)
        self.assertEqual(c.get('/ceoassist/entrar/').status_code, 200)
        c.force_login(self.u)
        for p in ['', 'agenda/', 'pagos/', 'cumpleanos/', 'bienestar/', 'tareas/', 'descubrimientos/', 'memoria/', 'ajustes/', 'registro/nuevo', 'contactos/nuevo', 'manifest.webmanifest', 'sw.js']:
            self.assertEqual(c.get('/ceoassist/' + p).status_code, 200, p)
