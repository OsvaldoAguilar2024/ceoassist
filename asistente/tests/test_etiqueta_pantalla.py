"""Preguntas con el nombre de la pantalla pegado al inicio ("Personas, ¿cuándo es mi próxima cita médica?") se consultan, no se guardan."""
from unittest import mock

from asistente.motor_frases import entender, quitar_etiqueta
from asistente.normalizar import sin_tildes

from .test_banco_preguntas import AHORA, BancoDePreguntas, _bloquear_internet

PREGUNTAS = [
    ('Personas, ¿Cuándo es mi próxima cita médica?', 'dentista'),
    ('Personas, cuándo es mi próxima cita', 'dentista'),
    ('Personas, ¿qué tengo hoy?', 'junta'),
    ('Pendientes, qué tengo mañana', 'dentista'),
    ('Mi memoria, ¿cuándo es el cumpleaños de Laura?', 'laura'),
    ('Pagos: ¿cuánto debo este mes?', '270.000'),
    ('Agenda, qué me toca hoy', 'junta'),
    ('Mi bienestar, ¿cuándo tomo el losartán?', 'losart'),
    ('¿Cuándo es mi próxima cita médica?', 'dentista'),
]


class EtiquetaDePantalla(BancoDePreguntas):
    def test_quitar_etiqueta(self):
        self.assertEqual(quitar_etiqueta('Personas, ¿Cuándo es mi próxima cita médica?'), '¿Cuándo es mi próxima cita médica?')
        self.assertEqual(quitar_etiqueta('Pagos: cuánto debo'), 'cuánto debo')
        self.assertEqual(quitar_etiqueta('Personas, Laura'), 'Personas, Laura')  # una sola palabra: no se toca
        self.assertEqual(quitar_etiqueta('Citas con Pedro mañana'), 'Citas con Pedro mañana')  # sin coma: no es etiqueta

    def test_preguntas_con_etiqueta_se_responden(self):
        for p in _bloquear_internet():
            p.start()
            self.addCleanup(p.stop)
        for frase, esperado in PREGUNTAS:
            r = entender(self.u, frase, AHORA)
            self.assertEqual(r['accion'], 'consultar', frase)
            self.assertIn(esperado, sin_tildes((r.get('respuesta') or '').lower()), frase)

    def test_ordenes_con_etiqueta_siguen_creando(self):
        r = entender(self.u, 'Pagos, pagar el arriendo el 5 de cada mes', AHORA)
        self.assertEqual(r['accion'], 'crear')
        self.assertEqual(r['borradores'][0]['tipo'], 'pago')
        self.assertNotIn('Pagos', r['borradores'][0]['titulo'])
