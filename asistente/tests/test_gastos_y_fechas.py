"""Fechas de gastos hechos y consultas de gastos con total.
Caso real (Andrés, 8 dic 2026): "Domingo 6 de diciembre gasté 120 mil…" quedó "lunes 6 de diciembre de 2027" y
"cuánto gasté ayer en restaurantes" respondía sin montos, sin sumar y mezclando citas de la agenda."""
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase

from asistente import fechas as fechas_mod
from asistente.motor_frases import analizar, entender
from organizar.models import Registro

BOG = ZoneInfo('America/Bogota')
HOY = datetime(2026, 12, 8, 10, 50)  # martes


def pago(frase):
    b = analizar(frase, HOY, [], ())
    assert b['tipo'] == 'pago' and b['estado'] == 'pagado', (frase, b['tipo'], b.get('estado'))
    return b


class FechasDeGastosHechos(TestCase):
    def test_domingo_6_de_diciembre_es_2026_y_es_domingo(self):
        b = pago('Domingo 6 de diciembre gasté 120 mil en Restaurante La Herencia')
        self.assertEqual(b['fecha'], '2026-12-06')
        self.assertEqual(date.fromisoformat(b['fecha']).weekday(), 6)
        self.assertEqual(b['monto'], 120000)
        self.assertEqual(b['dudas'], [])
        self.assertNotIn('2027', b['resumen'] if 'resumen' in b else '')

    def test_domingo_pasado_no_es_futuro(self):
        b = pago('el domingo pasado gasté 120 en el restaurante')
        self.assertEqual(b['fecha'], '2026-12-06')
        self.assertEqual(b['monto'], 120000)
        self.assertTrue(any('120.000' in d for d in b['dudas']))  # se avisa que se entendió 120 mil

    def test_relativas_se_calculan_con_la_fecha_de_hoy(self):
        casos = {'gasté 50 mil ayer en taxi': '2026-12-07', 'gasté 50 mil anteayer en taxi': '2026-12-06', 'gasté 50 mil hoy en taxi': '2026-12-08',
                 'gasté 30 mil el lunes en el almuerzo': '2026-12-07', 'gasté 30 mil el martes en el almuerzo': '2026-12-01',
                 'gasté 30 mil el viernes en el almuerzo': '2026-12-04', 'gasté 20 mil el 3 de diciembre en taxi': '2026-12-03',
                 'gasté 20 mil el 6 de diciembre en taxi': '2026-12-06', 'gasté 20 mil el 20 de diciembre en taxi': '2025-12-20',
                 'gasté 20 mil el 28 en taxi': '2026-11-28', 'gasté 20 mil hace 3 días en taxi': '2026-12-05',
                 'gasté 20 mil el sábado pasado en taxi': '2026-12-05', 'pagué 85 mil de la luz el 15 de noviembre': '2026-11-15'}
        for frase, esperado in casos.items():
            self.assertEqual(pago(frase)['fecha'], esperado, frase)

    def test_un_gasto_hecho_nunca_queda_en_el_futuro(self):
        for frase in ('gasté 20 mil el 6 de diciembre de 2027 en taxi', 'gasté 20 mil mañana en taxi', 'gasté 20 mil el domingo que viene en taxi'):
            b = pago(frase)
            self.assertLessEqual(b['fecha'], '2026-12-08', frase)

    def test_dia_de_la_semana_que_no_coincide_avisa_y_propone_las_dos(self):
        b = pago('lunes 6 de diciembre gasté 120 mil en el restaurante')
        self.assertEqual(b['fecha'], '2026-12-06')
        self.assertEqual(len(b['dudas']), 1)
        self.assertIn('cae domingo', b['dudas'][0])
        self.assertIn('lunes 6 de diciembre de 2021', b['dudas'][0])  # la otra opción: el último año en que fue lunes

    def test_extraer_pasado_y_futuro(self):
        # Para algo por venir el comportamiento de siempre: la próxima vez que llega esa fecha
        self.assertEqual(fechas_mod.extraer('reunion el 6 de diciembre', HOY).fecha, date(2027, 12, 6))
        self.assertEqual(fechas_mod.extraer('reunion el domingo', HOY).fecha, date(2026, 12, 13))
        self.assertEqual(fechas_mod.extraer('reunion el domingo pasado', HOY).fecha, date(2026, 12, 6))
        self.assertEqual(fechas_mod.extraer('reunion el 6 de diciembre', HOY, pasado=True).fecha, date(2026, 12, 6))
        self.assertEqual(fechas_mod.extraer('el 29 de febrero', datetime(2028, 3, 1), pasado=True).fecha, date(2028, 2, 29))


class ConsultaDeGastos(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user('a@x.co', 'x12345678zz')
        self.u.zona_horaria = 'America/Bogota'
        self.u.save()

    def gasto(self, titulo, monto, fecha, concepto='', tipo='pago', hecho=True):
        d = datetime.combine(fecha, datetime.min.time(), tzinfo=BOG)
        return Registro.objects.create(usuario=self.u, tipo=tipo, titulo=titulo, monto=monto, inicio=d, todo_el_dia=True, concepto=concepto,
                                       hecho_en=d if hecho else None)

    def pregunta(self, frase):
        return entender(self.u, frase, ahora=datetime(2026, 12, 8, 10, 50, tzinfo=BOG))

    def test_ayer_en_restaurantes_suma_en_codigo_y_lista_cada_gasto(self):
        ayer = date(2026, 12, 7)
        self.gasto('Almuerzo con Ángela', 60000, ayer)
        self.gasto('Sushi', Decimal('85500'), ayer)
        self.gasto('Taxi', 15000, ayer)                          # otro tema: no entra
        self.gasto('Restaurante La Herencia', 120000, date(2026, 12, 6))  # otro día: no entra
        self.gasto('Cena', 40000, ayer, hecho=False)             # por pagar: no es gasto hecho
        Registro.objects.create(usuario=self.u, tipo='cita', titulo='Cita con Ángela para almorzar en el restaurante vegetariano',
                                inicio=datetime(2026, 12, 7, 12, 0, tzinfo=BOG))  # una cita no es un gasto
        r = self.pregunta('Dime cuánto gasté ayer en restaurantes')
        self.assertEqual(r['accion'], 'consultar')
        self.assertEqual([x['titulo'] for x in r['items']], ['Almuerzo con Ángela', 'Sushi'])
        self.assertEqual(r['total']['valor'], '145500.00')
        self.assertEqual(r['total']['texto'], '$145.500')
        self.assertEqual(r['total']['n'], 2)
        self.assertIn('$145.500', r['respuesta'])
        self.assertTrue(r['respuesta'].startswith('Ayer gastaste'))
        self.assertTrue(all(x['monto_texto'] for x in r['items']))

    def test_sin_filtro_da_desglose_por_concepto(self):
        self.gasto('Luz', 80000, date(2026, 12, 3), 'servicios')
        self.gasto('Mercado', 200000, date(2026, 12, 5), 'mercado')
        self.gasto('Viaje', 999, date(2026, 11, 20), 'ocio')   # mes pasado
        r = self.pregunta('¿cuánto he gastado este mes?')
        self.assertEqual(r['total']['texto'], '$280.000')
        self.assertEqual([d['nombre'] for d in r['desglose']], ['Mercado y comida', 'Servicios públicos'])

    def test_periodos(self):
        self.gasto('Taxi', 10000, date(2026, 12, 6))
        self.gasto('Taxi', 20000, date(2026, 12, 1))
        self.gasto('Taxi', 30000, date(2026, 11, 30))
        self.gasto('Taxi', 40000, date(2026, 11, 10))
        self.gasto('Taxi', 5000, date(2026, 12, 7))
        casos = {'cuánto gasté el domingo': '$10.000', 'cuánto gasté el domingo 6 de diciembre': '$10.000', 'cuánto gasté esta semana': '$5.000',
                 'cuánto gasté la semana pasada': '$60.000', 'cuánto gasté en noviembre': '$70.000', 'cuánto gasté el mes pasado': '$70.000',
                 'cuánto gasté este mes': '$35.000', 'cuánto gasté en los últimos 30 días': '$105.000'}
        for frase, total in casos.items():
            self.assertEqual(self.pregunta(frase).get('total', {}).get('texto'), total, frase)

    def test_nada_registrado(self):
        r = self.pregunta('cuánto gasté ayer en restaurantes')
        self.assertIn('No encuentro gastos en restaurantes', r['respuesta'])
        self.assertNotIn('total', r)

    def test_gasto_sin_monto_no_se_suma_y_se_avisa(self):
        self.gasto('Sushi', 50000, date(2026, 12, 7))
        self.gasto('Almuerzo', None, date(2026, 12, 7))
        r = self.pregunta('cuánto gasté ayer en restaurantes')
        self.assertEqual(r['total']['texto'], '$50.000')
        self.assertIn('no tiene monto', r['respuesta'])

    def test_la_agenda_sigue_igual(self):
        self.gasto('Arriendo', 1500000, date(2026, 12, 15), hecho=False)
        r = self.pregunta('¿cuánto debo este mes?')
        self.assertNotIn('sello', r)


class GuardarGastoHecho(TestCase):
    def test_un_gasto_pagado_con_fecha_futura_se_guarda_con_la_de_hoy(self):
        import json
        from django.test import Client
        from django.utils import timezone
        u = get_user_model().objects.create_user('g@x.co', 'x12345678zz')
        c = Client(HTTP_HOST='localhost')
        c.force_login(u)
        b = {'accion': 'crear', 'tipo': 'pago', 'estado': 'pagado', 'titulo': 'Restaurante', 'fecha': '2027-12-06', 'monto': 120000, 'dudas': []}
        c.post('/ceoassist/api/guardar', data=json.dumps({'borradores': [b]}), content_type='application/json')
        r = Registro.objects.get(usuario=u)
        self.assertLessEqual(timezone.localtime(r.inicio, BOG).date(), timezone.localtime(timezone.now(), BOG).date())
        self.assertIsNotNone(r.hecho_en)
