import json
from datetime import date, datetime
from unittest import mock

from django.test import Client, TestCase
from django.utils import timezone

from asistente.motor_frases import entender
from cuentas.models import Usuario

from . import menu as srv
from .models import ItemLista, Lista, MenuCasilla

MIERCOLES = datetime(2026, 12, 16, 9, 0)  # semana del 14 al 18
LUNES_14 = date(2026, 12, 14)
LUNES_21 = date(2026, 12, 21)


def voz(u, frase, cuando=MIERCOLES):
    return entender(u, frase, ahora=timezone.make_aware(cuando, timezone.get_current_timezone()))


class MenuPorVoz(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('a', password='x')

    def casillas(self, frase, cuando=MIERCOLES):
        r = voz(self.u, frase, cuando)
        self.assertEqual(r['accion'], 'menu', (frase, r))
        return [(c['semana'], c['dia'], c['comida'], c['plato']) for c in r['menu']['casillas']]

    def test_dia_y_plato_va_al_almuerzo(self):
        # el miércoles dice "el viernes": es de esta semana
        self.assertEqual(self.casillas('El viernes pollo con arroz'), [('2026-12-14', 4, 'almuerzo', 'Pollo con arroz')])

    def test_dia_que_ya_paso_es_de_la_proxima_semana(self):
        self.assertEqual(self.casillas('El lunes pollo con arroz'), [('2026-12-21', 0, 'almuerzo', 'Pollo con arroz')])

    def test_comida_dicha_de_varias_formas(self):
        self.assertEqual(self.casillas('el jueves de desayuno arepa con huevo')[0][1:], (3, 'desayuno', 'Arepa con huevo'))
        self.assertEqual(self.casillas('el desayuno del jueves es arepa')[0][1:], (3, 'desayuno', 'Arepa'))
        self.assertEqual(self.casillas('cenamos pasta el jueves')[0][1:], (3, 'comida', 'Pasta'))

    def test_varias_casillas_en_una_frase(self):
        r = self.casillas('el lunes desayuno arepa, almuerzo pollo y comida sopa')
        self.assertEqual([(x[2], x[3]) for x in r], [('desayuno', 'Arepa'), ('almuerzo', 'Pollo'), ('comida', 'Sopa')])
        r = self.casillas('el jueves pescado y el viernes lentejas')
        self.assertEqual([(x[1], x[3]) for x in r], [(3, 'Pescado'), (4, 'Lentejas')])

    def test_al_almuerzo_en_el_chat(self):
        self.assertEqual(self.casillas('El miércoles al almuerzo, pollo con arroz y tajadas de plátano.'),
                         [('2026-12-14', 2, 'almuerzo', 'Pollo con arroz y tajadas de plátano')])
        self.assertEqual(self.casillas('el jueves a la cena sopa de verduras')[0][1:], (3, 'comida', 'Sopa de verduras'))

    def test_almuerzo_con_persona_u_hora_es_cita(self):
        for f in ['el miércoles almuerzo con Andrés a las 12', 'el jueves almuerzo con Andrés', 'el viernes a la cena con mamá']:
            self.assertNotEqual(voz(self.u, f)['accion'], 'menu', f)

    def test_otras_cosas_del_lunes_no_son_menu(self):
        for f in ['el lunes pago el recibo de la luz', 'el martes tengo cita con el médico', 'el lunes gracias', 'el viernes llamar a Pedro',
                  '¿qué tengo el lunes?', 'el lunes pasa la reunión al jueves']:
            self.assertNotEqual(voz(self.u, f)['accion'], 'menu', f)

    def test_sabado_y_domingo(self):
        self.assertEqual(self.casillas('El sábado en el almuerzo sancocho'), [('2026-12-14', 5, 'almuerzo', 'Sancocho')])
        self.assertEqual(self.casillas('el domingo cena pizza')[0][1:], (6, 'comida', 'Pizza'))
        self.assertEqual(self.casillas('el domingo de desayuno arepa con huevo')[0][1:], (6, 'desayuno', 'Arepa con huevo'))

    def test_fin_de_semana_llena_sabado_y_domingo(self):
        r = self.casillas('el fin de semana pizza')
        self.assertEqual([(x[1], x[3]) for x in r], [(5, 'Pizza'), (6, 'Pizza')])

    def test_en_fin_de_semana_la_semana_sigue_siendo_la_actual(self):
        sab = datetime(2026, 12, 19, 9, 0)
        self.assertEqual(self.casillas('El domingo pasta', sab)[0][:2], ('2026-12-14', 6))
        self.assertEqual(self.casillas('El lunes pollo con arroz', sab)[0][:2], ('2026-12-21', 0))
        self.assertEqual(self.casillas('El domingo pasta', datetime(2026, 12, 20, 9, 0))[0][:2], ('2026-12-14', 6))
        self.assertEqual(self.casillas('El sábado pasta', datetime(2026, 12, 20, 9, 0))[0][:2], ('2026-12-21', 5))  # ya pasó: el próximo

    def test_otras_cosas_del_sabado_no_son_menu(self):
        for f in ['el sábado tengo cita', 'el domingo llamar a mamá', 'el sábado viaje a Cali']:
            self.assertNotEqual(voz(self.u, f)['accion'], 'menu', f)

    def test_dice_lo_que_hay_si_cambia(self):
        srv.poner(self.u, LUNES_14, 4, 'almuerzo', 'Sopa')
        r = voz(self.u, 'el viernes pollo con arroz')
        self.assertIn('hoy dice «Sopa»', r['respuesta'])


class MenuPantalla(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('a', password='x')
        self.otra = Usuario.objects.create_user('b', password='x')
        self.c = Client()
        self.c.force_login(self.u)

    def test_confirmar_llena_la_casilla_y_es_privado(self):
        r = self.c.post('/ceoassist/api/menu', json.dumps({'dicho': 'El lunes pollo con arroz', 'casillas': [
            {'semana': '2026-12-21', 'dia': 0, 'comida': 'almuerzo', 'plato': 'Pollo con arroz'}]}), content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(srv.casillas(self.u, LUNES_21), {(0, 'almuerzo'): 'Pollo con arroz'})
        self.assertEqual(srv.casillas(self.otra, LUNES_21), {})
        h = self.c.get('/ceoassist/mercado/menu/?semana=2026-12-21')
        self.assertContains(h, 'Pollo con arroz')
        self.assertContains(h, 'Semana del 21 al 27 de diciembre')
        self.assertContains(h, 'Dijiste')
        self.assertContains(h, 'Generar lista de mercado desde el menú')
        self.assertContains(h, 'boton-volver')
        o = Client()
        o.force_login(self.otra)
        self.assertNotContains(o.get('/ceoassist/mercado/menu/?semana=2026-12-21'), 'Pollo con arroz')

    def test_editar_y_vaciar_casilla(self):
        self.c.post('/ceoassist/mercado/menu/casilla', {'semana': '2026-12-21', 'dia': 1, 'comida': 'desayuno', 'plato': 'Huevos'})
        self.assertEqual(MenuCasilla.objects.get(usuario=self.u).plato, 'Huevos')
        self.c.post('/ceoassist/mercado/menu/casilla', {'semana': '2026-12-21', 'dia': 1, 'comida': 'desayuno', 'plato': ' '})
        self.assertFalse(MenuCasilla.objects.exists())

    def test_semana_por_defecto_va_de_lunes_a_domingo(self):
        self.assertEqual(srv.leer_semana(None, date(2026, 12, 19)), LUNES_14)
        self.assertEqual(srv.leer_semana(None, date(2026, 12, 20)), LUNES_14)
        self.assertEqual(srv.leer_semana(None, date(2026, 12, 16)), LUNES_14)

    def test_generar_lista_sin_repetir(self):
        srv.poner(self.u, LUNES_21, 0, 'almuerzo', 'Pollo con arroz')
        srv.poner(self.u, LUNES_21, 1, 'almuerzo', 'Arroz con huevo')
        srv.poner(self.u, LUNES_21, 2, 'almuerzo', 'Comer afuera')
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        ItemLista.objects.create(lista=l, nombre='leche')
        r = self.c.post('/ceoassist/mercado/menu/lista', {'semana': '2026-12-21'})
        self.assertRedirects(r, '/ceoassist/mercado/lista/', fetch_redirect_response=False)
        self.assertEqual(sorted(i.nombre for i in l.items.all()), ['Arroz', 'Huevo', 'Pollo', 'leche'])
        self.assertEqual(l.items.get(nombre='Arroz').cantidad, '2 comidas')
        self.assertEqual(l.items.get(nombre='Pollo').cantidad, '1 comida')
        self.assertEqual({i.semana for i in l.items.exclude(nombre='leche')}, {LUNES_21})  # semana que viene: queda con su lunes
        self.c.post('/ceoassist/mercado/menu/lista', {'semana': '2026-12-21'})
        self.assertEqual(l.items.count(), 4)

    def test_pantalla_con_sabado_y_domingo_y_lista(self):
        srv.poner(self.u, LUNES_21, 5, 'almuerzo', 'Sancocho')
        srv.poner(self.u, LUNES_21, 6, 'comida', 'Pizza')
        self.assertEqual(srv.poner(self.u, LUNES_21, 7, 'comida', 'Nada'), '')
        h = self.c.get('/ceoassist/mercado/menu/?semana=2026-12-21&dia=6')
        self.assertContains(h, 'Semana del 21 al 27 de diciembre')
        self.assertContains(h, 'SÁB')
        self.assertContains(h, 'Domingo 27')
        self.assertContains(h, 'Sancocho')
        self.assertContains(h, 'de 21 comidas')
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        self.c.post('/ceoassist/mercado/menu/lista', {'semana': '2026-12-21'})
        self.assertIn('Pizza', {i.nombre for i in l.items.all()})
        self.assertIn('Cilantro', {i.nombre for i in l.items.all()})

    def test_generar_sin_menu_avisa(self):
        r = self.c.post('/ceoassist/mercado/menu/lista', {'semana': '2026-12-21'}, follow=True)
        self.assertContains(r, 'Primero anota')
        self.assertFalse(Lista.objects.exists())

    def test_ingredientes(self):
        self.assertEqual(srv.ingredientes('Pollo con arroz'), ['Pollo', 'Arroz'])
        self.assertEqual(srv.ingredientes('Sancocho')[:2], ['Pollo', 'Papa'])
        self.assertEqual(srv.ingredientes('Sobras'), [])


class MenuListaSinRepetidos(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('r', password='x')

    def test_caso_de_la_captura(self):
        srv.poner(self.u, LUNES_21, 0, 'almuerzo', 'Arroz con pollo')
        srv.poner(self.u, LUNES_21, 1, 'almuerzo', 'Arroz con huevo')
        srv.poner(self.u, LUNES_21, 2, 'almuerzo', 'Calentado')
        srv.poner(self.u, LUNES_21, 3, 'almuerzo', 'Pasta')
        l, nuevos, _ = srv.generar_lista(self.u, LUNES_21)
        nombres = [i.nombre for i in l.items.all()]
        self.assertEqual(len(nombres), len({srv._canon(n) for n in nombres}))
        self.assertEqual(l.items.get(nombre='Arroz').cantidad, '3 comidas')
        self.assertEqual(l.items.get(nombre='Salsa de tomate').cantidad, '1 comida')
        self.assertEqual(l.items.filter(nombre__istartswith='huevo').count(), 1)

    def test_singular_plural_y_tildes_y_a_mano(self):
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        ItemLista.objects.create(lista=l, nombre='plátanos', semana=LUNES_21, cantidad='2 kilos')
        srv.poner(self.u, LUNES_21, 0, 'almuerzo', 'Platano con queso')
        l, nuevos, _ = srv.generar_lista(self.u, LUNES_21)
        self.assertEqual(nuevos, ['Queso'])
        self.assertEqual(l.items.get(nombre='plátanos').cantidad, '2 kilos')  # lo escrito a mano no se pisa

    def test_regenerar_solo_agrega_lo_nuevo_y_actualiza_la_nota(self):
        srv.poner(self.u, LUNES_21, 0, 'almuerzo', 'Arroz con pollo')
        l, _, _ = srv.generar_lista(self.u, LUNES_21)
        srv.poner(self.u, LUNES_21, 1, 'almuerzo', 'Arroz con lentejas')
        l, nuevos, _ = srv.generar_lista(self.u, LUNES_21)
        self.assertEqual(nuevos, ['Lentejas'])
        self.assertEqual(l.items.get(nombre='Arroz').cantidad, '2 comidas')
        self.assertEqual(l.items.count(), 3)
