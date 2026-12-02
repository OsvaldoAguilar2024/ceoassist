"""Contacto rápido (nombre, celular y nota) y la pregunta de día y hora cuando el recordatorio no la trae."""
import json
from datetime import datetime, timezone as utc

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from asistente.motor_frases import entender
from organizar.models import Contacto, Registro

AHORA = datetime(2026, 12, 2, 20, 30, tzinfo=utc.utc)  # 3:30 p. m. en Bogotá


class Base(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user('c@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def guardar(self, b):
        return self.c.post('/ceoassist/api/guardar', json.dumps({'borradores': [b], 'propuestos': [b]}), content_type='application/json')


class ContactoRapido(Base):
    def test_voz_saca_nombre_telefono_y_nota(self):
        b = entender(self.u, 'Guarda a Pedro Gómez, el pintor que conocí hoy, 300 123 4567', AHORA)['borradores'][0]
        self.assertEqual((b['tipo'], b['nombre'], b['telefono']), ('contacto', 'Pedro Gómez', '300 123 4567'))
        self.assertIn('intor', b['nota'])
        self.assertFalse(Contacto.objects.exists(), 'no se guarda sin el «Sí, guardar»')

    def test_no_confunde_datos_propios_ni_recordatorios(self):
        for f in ('mi celular es 3001234567', 'recuérdame llamar a Pedro 3001234567 mañana', 'guarda la cuenta 123456789'):
            self.assertNotEqual(entender(self.u, f, AHORA)['borradores'][0].get('tipo'), 'contacto', f)

    def test_guardar_queda_por_clasificar_y_no_se_duplica(self):
        b = entender(self.u, 'conocí a Luis para un trabajo de plomería, celular 310 555 1234', AHORA)['borradores'][0]
        self.assertEqual(self.guardar(b).status_code, 200)
        c = Contacto.objects.get()
        self.assertTrue(c.por_clasificar)
        self.assertEqual((c.nombre, c.telefono), ('Luis', '310 555 1234'))
        self.guardar(b)
        self.assertEqual(Contacto.objects.count(), 1)

    def test_pasar_a_contacto_normal(self):
        c = Contacto.objects.create(usuario=self.u, nombre='Luis', telefono='310 555 1234', por_clasificar=True)
        self.assertContains(self.c.get('/ceoassist/memoria/'), 'Por clasificar')
        self.assertContains(self.c.get(f'/ceoassist/contactos/{c.pk}'), 'Pasar a contactos normales')
        self.c.post(f'/ceoassist/contactos/{c.pk}/clasificar')
        c.refresh_from_db()
        self.assertFalse(c.por_clasificar)

    def test_formulario_rapido(self):
        self.assertEqual(self.c.get('/ceoassist/contactos/rapido').status_code, 200)
        self.c.post('/ceoassist/contactos/rapido', {'nombre': 'Marta', 'telefono': '3201112233', 'notas': 'vende pintura'})
        self.assertTrue(Contacto.objects.get().por_clasificar)


class PreguntaHora(Base):
    def test_sin_dia_ni_hora_pregunta_cuando_y_a_que_hora(self):
        b = entender(self.u, 'recuérdame cancelar Airbnb', AHORA)['borradores'][0]
        self.assertEqual(b['pregunta'], '¿Cuándo y a qué hora te recuerdo?')
        self.assertTrue(b['pide_dia'] and b['hora_obligatoria'])
        self.assertTrue(b['opciones_hora'])

    def test_hoy_sin_hora_pregunta_la_hora(self):
        b = entender(self.u, 'recuérdame llamar al contador hoy', AHORA)['borradores'][0]
        self.assertEqual(b['pregunta'], '¿A qué hora te recuerdo?')
        self.assertTrue(b['hora_obligatoria'])
        self.assertTrue(all(o['hora'] for o in b['opciones_hora']))

    def test_si_ya_trae_dia_y_hora_no_pregunta(self):
        b = entender(self.u, 'recuérdame llamar al contador mañana a las 3 pm', AHORA)['borradores'][0]
        self.assertFalse(b.get('pregunta') or b.get('opciones_hora'))

    def test_tarea_suelta_sin_recuerdame_no_pregunta(self):
        self.assertFalse(entender(self.u, 'comprar pan', AHORA)['borradores'][0].get('opciones_hora'))

    def test_opcion_elegida_se_guarda_con_aviso(self):
        b = entender(self.u, 'recuérdame cancelar Airbnb', AHORA)['borradores'][0]
        o = b['opciones_hora'][0]
        b.update(fecha=o['fecha'], hora=o['hora'])
        self.assertEqual(self.guardar(b).status_code, 200)
        r = Registro.objects.get()
        self.assertFalse(r.todo_el_dia)
        self.assertIsNotNone(r.inicio)
