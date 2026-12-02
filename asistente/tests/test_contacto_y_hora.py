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


class ContactoVariantes(Base):
    """Frases sin comas, con celulares escritos de muchas formas (lo que se escribe de afán en el celular)."""
    CASOS = [
        ('Guarda Gonzalo Plomero 314-218-1020', 'Gonzalo', '314 218 1020', 'Plomero'),
        ('guarda a Pedro pintor 3001234567', 'Pedro', '300 123 4567', 'Pintor'),
        ('anota el número de Luis electricista 310 555 11 22', 'Luis', '310 555 1122', 'Electricista'),
        ('Guarda a Pedro, plomero, 3001234567', 'Pedro', '300 123 4567', 'Plomero'),
        ('guardame a María Gómez 321.456.7890', 'María Gómez', '321 456 7890', ''),
        ('agrega a Carlos mecánico +57 315 222 3344', 'Carlos', '315 222 3344', 'Mecánico'),
        ('guarda plomero Gonzalo 314 218 1020', 'Gonzalo', '314 218 1020', 'Plomero'),
        ('apunta a Juan (314) 218-1020', 'Juan', '314 218 1020', ''),
        ('guarda el celular de Rosa 3182223344 vende empanadas', 'Rosa', '318 222 3344', 'Vende empanadas'),
        ('graba a don Jairo albañil 300-111-2233', 'Jairo', '300 111 2233', 'Albañil'),
        ('guarda Sandra 3112223344', 'Sandra', '311 222 3344', ''),
        ('GUARDA GONZALO PLOMERO 3142181020', 'GONZALO', '314 218 1020', ''),
        ('Anota a Laura la contadora 320 111 22 33', 'Laura', '320 111 2233', ''),
        ('guarda a Andrés, trabaja en pintura, 3105551122', 'Andrés', '310 555 1122', 'Trabaja en pintura'),
    ]

    def test_variantes(self):
        for frase, nombre, tel, nota in self.CASOS:
            with self.subTest(frase=frase):
                r = entender(self.u, frase, AHORA)
                b = r['borradores'][0]
                self.assertEqual((b['tipo'], b['telefono']), ('contacto', tel), b)
                self.assertEqual(b['nombre'].lower(), nombre.lower())
                if nota:
                    self.assertIn(nota.lower(), b['nota'].lower())

    def test_no_son_contactos(self):
        for f in ('guarda la placa ABC123', 'guarda el pasaporte 123456789', 'anota la cuenta 3001234567', 'guarda mi celular 3001234567',
                  'guarda 3.000.000 de pesos', 'anota el radicado 3001234567 de la DIAN'):
            self.assertNotEqual(entender(self.u, f, AHORA)['borradores'][0].get('tipo'), 'contacto', f)

    def test_botones_de_tipo(self):
        r = self.c.post('/ceoassist/api/entender', json.dumps({'texto': 'Gonzalo Plomero 314-218-1020', 'tipo': 'contacto'}), content_type='application/json').json()
        b = r['borradores'][0]
        self.assertEqual((b['tipo'], b['nombre'], b['telefono']), ('contacto', 'Gonzalo', '314 218 1020'))
        r = self.c.post('/ceoassist/api/entender', json.dumps({'texto': 'llamar a Gonzalo mañana a las 9', 'tipo': 'cita'}), content_type='application/json').json()
        self.assertEqual(r['borradores'][0]['tipo'], 'cita')
        r = self.c.post('/ceoassist/api/entender', json.dumps({'texto': 'x', 'tipo': 'basura'}), content_type='application/json').json()
        self.assertEqual(r['accion'], 'no_entendido')
