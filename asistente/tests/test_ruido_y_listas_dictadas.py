"""Dictado de Andrés (9 dic 2026): la lista de regalos se arma como lista, y el ruido no se guarda."""
from unittest import mock

from asistente.motor_frases import entender

from .test_banco_preguntas import AHORA, BancoDePreguntas, _bloquear_internet

RUIDO = [
    'Gracias', 'Recuerdan eso', 'Recuérdame', 'Desempacarla y ponerlo', 'Muchas gracias',
    'Personas Reyes, M. R. R. R. R. R.', 'Maestro Jair, Dio, Juanita, Mami, Juanita, Yawa', 'Juanita Juanita Juanita',
]
SIGUEN_BIEN = [
    ('Recuérdame pagar la luz mañana', 'crear'), ('Gracias, recuérdame llamar a Pedro mañana', 'crear'),
    ('Agrega leche y pan a la lista del mercado', 'lista'), ('qué tengo hoy', 'consultar'), ('Recuérdame llamar al contador', 'crear'),
]


class RuidoDelDictado(BancoDePreguntas):
    def setUp(self):
        super().setUp()
        for p in _bloquear_internet():
            p.start()
            self.addCleanup(p.stop)

    def test_ruido_no_se_guarda_ni_pide_confirmar(self):
        for frase in RUIDO:
            r = entender(self.u, frase, AHORA)
            self.assertEqual(r['accion'], 'no_entendido', frase)
            self.assertTrue(r.get('ruido'), frase)
            self.assertNotIn('borradores', r, frase)
            self.assertIn('ruido', r['respuesta'])

    def test_frases_normales_siguen_igual(self):
        for frase, accion in SIGUEN_BIEN:
            self.assertEqual(entender(self.u, frase, AHORA)['accion'], accion, frase)

    def test_ruido_entre_ordenes_se_descarta_y_lo_demas_queda(self):
        r = entender(self.u, 'Recuérdame pagar la luz mañana. Gracias', AHORA)
        self.assertEqual(r['accion'], 'crear')
        self.assertEqual(len(r['borradores']), 1)


class ListaDictada(BancoDePreguntas):
    def test_dictado_completo_crea_lista_con_personas(self):
        r = entender(self.u, 'Lista de personas para regalo de Navidad. Falta mamá, falta Roxana y falta detallito, profesoras de yoga', AHORA)
        self.assertEqual(r['accion'], 'lista')
        self.assertEqual([i['nombre'] for i in r['items']], ['Mamá', 'Roxana', 'Detallito', 'Profesoras de yoga'])
        self.assertEqual(r['lista']['nombre'], 'Regalos Navidad')
        self.assertIsNone(r['lista']['id'])

    def test_usa_la_lista_que_ya_existe(self):
        from organizar.models import Lista
        l = Lista.objects.create(usuario=self.u, nombre='Regalos Navidad')
        r = entender(self.u, 'Lista de personas para regalo de Navidad: falta mamá, falta Roxana', AHORA)
        self.assertEqual(r['accion'], 'lista')
        self.assertEqual(r['lista']['id'], l.id)
        self.assertEqual(len(r['items']), 2)

    def test_personas_en_otro_dictado_van_a_la_lista(self):
        from organizar.models import Lista
        l = Lista.objects.create(usuario=self.u, nombre='Regalos Navidad')
        r = entender(self.u, 'Falta mamá, falta Roxana y falta detallito, profesoras de yoga', AHORA)
        self.assertEqual(r['accion'], 'lista')
        self.assertEqual(r['lista']['id'], l.id)
        self.assertEqual(len(r['items']), 4)

    def test_solo_el_nombre_pregunta_que_va(self):
        r = entender(self.u, 'Lista de personas para regalo de Navidad', AHORA)
        self.assertEqual(r['accion'], 'consultar')
        self.assertIn('Regalos Navidad', r['respuesta'])

    def test_falta_con_verbo_sigue_siendo_tarea(self):
        r = entender(self.u, 'Falta pagar la luz y falta llamar al contador', AHORA)
        self.assertNotEqual(r['accion'], 'lista')


class AgregarConLaListaPrimero(BancoDePreguntas):
    """Osvaldo (16 dic 2026): «Agrega a la lista de mercado leche, comida de gato y queso.» salía como tarea."""
    FRASES = [
        'Agrega a la lista de mercado leche, comida de gato y queso.',
        'Agrega a la lista de mercado leche, comida de gato y queso',
        'agrega a la lista del mercado leche, comida de gato y queso',
        'Añade a mi lista de mercado leche, comida de gato y queso.',
        'Pon en la lista de mercado: leche, comida de gato y queso',
        'Mete a la lista de Mercado leche, comida de gato y queso',
        'Por favor agrega a la lista mercado leche, comida de gato y queso',
    ]

    def setUp(self):
        super().setUp()
        for p in _bloquear_internet():
            p.start()
            self.addCleanup(p.stop)
        from organizar.models import Lista
        self.mercado = Lista.objects.create(usuario=self.u, nombre='Mercado')

    def test_variantes_agregan_los_tres_productos_a_mercado(self):
        for frase in self.FRASES:
            r = entender(self.u, frase, AHORA)
            self.assertEqual(r['accion'], 'lista', frase)
            self.assertEqual(r['lista']['id'], self.mercado.id, frase)
            self.assertEqual([i['nombre'] for i in r['items']], ['Leche', 'Comida de gato', 'Queso'], frase)

    def test_si_la_lista_no_existe_ofrece_crearla(self):
        self.mercado.delete()
        r = entender(self.u, 'Agrega a la lista de mercado leche, comida de gato y queso.', AHORA)
        self.assertEqual(r['accion'], 'lista')
        self.assertIsNone(r['lista']['id'])
        self.assertEqual(r['lista']['nombre'], 'Mercado')
        self.assertEqual(len(r['items']), 3)

    def test_pendientes_sigue_siendo_tarea(self):
        r = entender(self.u, 'Anota en mi lista de pendientes llamar al contador', AHORA)
        self.assertNotEqual(r['accion'], 'lista')
