"""La pantalla donde está la persona es una pista: «agrega arroz» en Mercado son productos de esa lista; en el Asistente (sin pista) todo sigue como antes."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from asistente.motor_frases import entender
from organizar.models import Bolsillo, ItemLista, Lista

from .ejemplos_registrados import AHORA


@override_settings(GROQ_API_KEY='prueba')
class PistaDePantalla(TestCase):
    def setUp(self):
        for destino in ('motor.ia.json_de', 'motor.ia._groq', 'motor.saber.titulares', 'motor.saber.wikipedia'):
            p = mock.patch(destino, side_effect=RuntimeError('IA bloqueada'))
            p.start()
            self.addCleanup(p.stop)
        self.u = get_user_model().objects.create_user('p', password='x12345678zz')
        self.mercado = Lista.objects.create(usuario=self.u, nombre='Mercado')
        self.otra = Lista.objects.create(usuario=self.u, nombre='Regalos')
        self.fondo = Bolsillo.objects.create(usuario=self.u, nombre='Regalos', presupuesto=1000000)

    def ent(self, frase, pista=''):
        return entender(self.u, frase, AHORA, pista=pista)

    def test_agrega_arroz_en_mercado_va_a_la_lista_sin_preguntar(self):
        for frase, items in [('agrega arroz', ['arroz']), ('Agrega arroz y huevos', ['arroz', 'huevos']), ('compra leche', ['leche']), ('arroz y huevos', ['arroz', 'huevos'])]:
            r = self.ent(frase, 'mercado')
            self.assertEqual(r['accion'], 'lista', frase)
            self.assertEqual(r['lista']['id'], self.mercado.id)
            self.assertEqual([i['nombre'].casefold() for i in r['items']], items, frase)
            self.assertNotIn('opciones', r)

    def test_agrega_arroz_en_asistente_sigue_como_hoy(self):
        r = self.ent('agrega arroz')
        self.assertNotEqual(r['accion'], 'lista')

    def test_en_otra_lista_va_a_esa_lista(self):
        r = self.ent('agrega pan', f'lista:{self.otra.pk}')
        self.assertEqual((r['accion'], r['lista']['id']), ('lista', self.otra.id))

    def test_lo_explicito_gana_a_la_pista(self):
        r = self.ent('agrega pan a la lista de regalos', 'mercado')
        self.assertEqual(r['lista']['id'], self.otra.id)

    def test_lo_claramente_de_otro_tipo_sigue_su_camino(self):
        r = self.ent('Dentista mañana a las 3 p. m.', 'mercado')
        self.assertEqual((r['accion'], r['borradores'][0]['tipo']), ('crear', 'cita'))
        r = self.ent('Pagar la luz el 25 por 80 mil', 'mercado')
        self.assertEqual(r['borradores'][0]['tipo'], 'pago')
        r = self.ent('Llamar a mi hermano el viernes a las 5 pm', 'mercado')
        self.assertEqual(r['borradores'][0]['tipo'], 'tarea')
        r = self.ent('qué hay en la lista del mercado', 'mercado')
        self.assertEqual(r['accion'], 'consultar')

    def test_mercado_sin_lista_se_crea_al_confirmar(self):
        self.mercado.delete()
        r = self.ent('agrega arroz', 'mercado')
        self.assertEqual((r['accion'], r['lista']['id'], r['lista']['nombre']), ('lista', None, 'Mercado'))

    def test_menu_semanal_acepta_cualquier_plato(self):
        r = self.ent('el lunes bandeja de frijoles con aguacate', 'menu')
        self.assertEqual(r['accion'], 'menu')
        self.assertEqual(r['menu']['casillas'][0]['dia'], 0)

    def test_medicamentos_tomar_x_es_medicamento(self):
        r = self.ent('tomar enalapril todos los días a las 8', 'medicamentos')
        self.assertEqual(r['borradores'][0]['tipo'], 'medicamento')
        r = self.ent('Pagar la luz el 25 por 80 mil', 'medicamentos')
        self.assertEqual(r['borradores'][0]['tipo'], 'pago')

    def test_fondo_un_pago_es_de_ese_fondo(self):
        r = self.ent('Pagar el regalo de la profesora por 50 mil', f'fondo:{self.fondo.pk}')
        self.assertEqual(r['borradores'][0]['bolsillo'], self.fondo.id)

    def test_viajes_basta_el_destino_y_la_fecha(self):
        r = self.ent('a Cartagena el 20 de diciembre', 'viajes')
        self.assertEqual((r['accion'], r['viaje']['destino']), ('viaje', 'Cartagena'))
        self.assertNotEqual(self.ent('a Cartagena el 20 de diciembre')['accion'], 'viaje')

    def test_campo_propio_de_la_lista_ignora_el_verbo(self):
        self.client.force_login(self.u)
        self.client.post('/ceoassist/mercado/lista/agregar', {'texto': 'agrega arroz y huevos'})
        self.assertEqual(sorted(ItemLista.objects.filter(lista=self.mercado).values_list('nombre', flat=True)), ['Arroz', 'Huevos'])
