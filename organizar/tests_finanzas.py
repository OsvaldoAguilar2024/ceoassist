import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest import mock

from django.test import Client, TestCase
from django.utils import timezone

from asistente import conceptos
from asistente.dinero import formato
from asistente.motor_frases import entender
from cuentas.models import Usuario

from . import finanzas
from .models import Bolsillo, ItemLista, Lista, ReglaConcepto, Registro, zona


class Dinero(TestCase):
    def test_formatos_por_moneda(self):
        self.assertEqual(formato(1250000, 'COP'), '$1.250.000')
        self.assertEqual(formato(1250000), '$1.250.000')
        self.assertEqual(formato(Decimal('1250.5'), 'USD'), 'US$1,250.50')
        self.assertEqual(formato(Decimal('1250.5'), 'EUR'), '1.250,50 €')
        self.assertEqual(formato(None, 'COP'), '')


class Conceptos(TestCase):
    def test_palabras_clave(self):
        casos = {'Pagar el agua': 'servicios', 'Pagar la luz': 'servicios', 'Cuota del médico': 'salud', 'Pagar la tarjeta': 'deudas',
                 'Pagar el arriendo': 'vivienda', 'Pagar Netflix': 'suscripciones', 'Mercado de la semana': 'mercado', 'Pagar el SOAT': 'transporte',
                 'Pagar la matrícula del colegio': 'educacion', 'Regalo de mamá': 'ocio'}
        for t, c in casos.items():
            self.assertEqual(conceptos.inferir(t), c, t)
        self.assertEqual(conceptos.inferir('Pagarle a Laura'), '')

    def test_lo_aprendido_gana(self):
        self.assertEqual(conceptos.inferir('Pagar el gas', [('gas', 'vivienda')]), 'vivienda')
        self.assertEqual(conceptos.inferir('Pagar el gas'), 'servicios')


class Base(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('f@x.co', 'x12345678zz', nombre='Fer')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def pago(self, titulo, monto, dias=1, hecho=False, **k):
        hoy = timezone.localtime(timezone.now(), zona(self.u)).date()
        r = Registro.objects.create(usuario=self.u, tipo='pago', titulo=titulo, monto=monto, todo_el_dia=True,
                                    inicio=datetime.combine(hoy + timedelta(days=dias), time(0, 0), tzinfo=zona(self.u)), **k)
        if hecho:
            r.hecho_en = timezone.now()
            r.save()
        return r

    def post_json(self, url, datos):
        return self.c.post('/ceoassist' + url, json.dumps(datos), content_type='application/json')


class ConceptoEnPagos(Base):
    def test_el_borrador_trae_concepto(self):
        r = entender(self.u, 'Recuérdame pagar el agua mañana por 60 mil')
        b = r['borradores'][0]
        self.assertEqual((b['tipo'], b['concepto']), ('pago', 'servicios'))
        self.assertEqual(r['bolsillos'], [])
        self.assertEqual(len(r['conceptos']), 11)
        r = entender(self.u, 'Recuérdame pagar la cuota del médico el 20')
        self.assertEqual(r['borradores'][0]['concepto'], 'salud')

    def test_corregir_se_aprende(self):
        b = entender(self.u, 'Recuérdame pagar la cuota del club el 20 por 200 mil')['borradores'][0]
        self.assertEqual(b['concepto'], 'otros')
        mod = dict(b, concepto='ocio')
        r = self.post_json('/api/guardar', {'borradores': [mod], 'propuestos': [b]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Registro.objects.get().concepto, 'ocio')
        self.assertTrue(ReglaConcepto.objects.filter(usuario=self.u, concepto='ocio').exists())
        nuevo = entender(self.u, 'Recuérdame pagar la cuota del club el 25')['borradores'][0]
        self.assertEqual(nuevo['concepto'], 'ocio')

    def test_ia_solo_si_no_hay_palabra_clave(self):
        with mock.patch('asistente.respaldo.concepto_con_ia', return_value='ocio') as ia:
            entender(self.u, 'Recuérdame pagar el agua mañana por 60 mil')
            ia.assert_not_called()
            b = entender(self.u, 'Recuérdame pagar la cuota del club el 20')['borradores'][0]
            ia.assert_called_once()
            self.assertEqual(b['concepto'], 'ocio')

    def test_cambiar_con_un_toque(self):
        r = self.pago('Pagar el gas', 50000)
        self.c.post(f'/ceoassist/finanzas/pagos/{r.pk}/concepto', {'concepto': 'vivienda'})
        r.refresh_from_db()
        self.assertEqual(r.concepto, 'vivienda')
        self.assertTrue(ReglaConcepto.objects.filter(usuario=self.u, clave='gas', concepto='vivienda').exists())

    def test_formulario_infiere_y_aprende(self):
        self.c.post('/ceoassist/registro/nuevo', {'tipo': 'pago', 'titulo': 'Pagar el agua', 'fecha': '2026-12-15', 'aviso_antes': '0', 'monto': '60000'})
        self.assertEqual(Registro.objects.get().concepto, 'servicios')


class Tablero(Base):
    def test_pagado_y_pendiente_por_concepto(self):
        hoy = timezone.localtime(timezone.now(), zona(self.u)).date()
        primero = hoy.replace(day=1)
        for t, m, hecho in (('Pagar el agua', 60000, True), ('Pagar la luz', 100000, False), ('Pagar la cuota del médico', 40000, True)):
            r = self.pago(t, m, dias=0, hecho=hecho)
            r.inicio = datetime.combine(primero + timedelta(days=2), time(0, 0), tzinfo=zona(self.u))
            r.save()
        t = finanzas.tablero_mes(self.u, primero)
        f = {x['clave']: x for x in t['filas']}
        self.assertEqual((f['servicios']['pagado'], f['servicios']['pendiente']), (60000, 100000))
        self.assertEqual((f['salud']['pagado'], f['salud']['pendiente']), (40000, 0))
        self.assertEqual((t['pagado'], t['pendiente']), (100000, 100000))
        self.assertEqual(t['pct_pagado'], 50)
        r = self.c.get('/ceoassist/finanzas/?mes=' + primero.strftime('%Y-%m'))
        self.assertContains(r, 'Servicios públicos')
        self.assertContains(r, '$100.000')

    def test_pagina_con_pestanas(self):
        for url in ('/finanzas/', '/finanzas/fondos/', '/finanzas/listas/', '/pagos/'):
            r = self.c.get('/ceoassist' + url, follow=True)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, 'Fondos')
            self.assertContains(r, 'Listas')


class Bolsillos(Base):
    def setUp(self):
        super().setUp()
        self.b = Bolsillo.objects.create(usuario=self.u, nombre='Regalos', presupuesto=1000000)

    def test_gastado_disponible_y_avisos(self):
        self.pago('Regalo de mamá', 700000, bolsillo=self.b, hecho=True)
        self.pago('Regalo pendiente', 500000, bolsillo=self.b)
        self.assertEqual((self.b.gastado, self.b.disponible, self.b.porcentaje, self.b.por_pagar), (700000, 300000, 70, 500000))
        with mock.patch('organizar.avisos.enviar') as env:
            self.assertEqual(finanzas.revisar_bolsillo(self.b), '')
            r = self.pago('Regalo de papá', 150000, bolsillo=self.b, hecho=True)
            self.assertIn('85 %', finanzas.revisar_bolsillo(self.b))
            self.assertEqual(finanzas.revisar_bolsillo(self.b), '')  # solo avisa una vez
            self.pago('Regalo de Ana', 200000, bolsillo=self.b, hecho=True)
            self.assertIn('Se acabó', finanzas.revisar_bolsillo(self.b))
            self.assertEqual(env.call_count, 2)
            self.assertEqual(self.b.estado, 'agotado')

    def test_marcar_hecho_avisa(self):
        r = self.pago('Regalo grande', 850000, bolsillo=self.b)
        res = self.post_json('/api/hecho', {'id': r.pk})
        self.assertIn('85 %', res.json()['aviso'])
        self.post_json('/api/hecho', {'id': r.pk, 'deshacer': True})
        self.b.refresh_from_db()
        self.assertFalse(self.b.aviso_80)

    def test_pago_por_voz_con_bolsillo(self):
        b = entender(self.u, 'Recuérdame pagar el regalo de mamá mañana por 150 mil del fondo de regalos')['borradores'][0]
        self.assertEqual(b['bolsillo'], self.b.pk)
        self.assertEqual(b['titulo'], 'Pagar el regalo de mamá')
        self.assertEqual(b['concepto'], 'ocio')
        self.post_json('/api/guardar', {'borradores': [b], 'propuestos': [b]})
        r = Registro.objects.get()
        self.assertEqual((r.bolsillo, r.monto), (self.b, 150000))

    def test_gasto_de_restaurante_entra_al_fondo_restaurante(self):
        f = Bolsillo.objects.create(usuario=self.u, nombre='Restaurante', presupuesto=500000)
        b = entender(self.u, 'Gasté 80 mil en almuerzo en Crepes')['borradores'][0]
        self.assertEqual((b['concepto'], b['bolsillo']), ('restaurantes', f.pk))
        # una factura leída llega sin fondo: se guarda con el concepto y debe caer en el fondo
        self.post_json('/api/guardar', {'borradores': [{'tipo': 'pago', 'titulo': 'Factura Crepes', 'monto': 120000, 'concepto': 'restaurantes', 'estado': 'pagado'}],
                                         'propuestos': [{'tipo': 'pago', 'titulo': 'Factura Crepes', 'monto': 120000, 'concepto': 'restaurantes', 'estado': 'pagado'}]})
        self.assertEqual(f.gastado, 120000)
        # Cambiar concepto en un gasto suelto también lo lleva al fondo
        r = self.pago('Cena con amigos', 60000, hecho=True)
        self.post_json('/api/gasto/concepto', {'id': r.pk, 'concepto': 'restaurantes'})
        r.refresh_from_db()
        self.assertEqual(r.bolsillo, f)

    def test_concepto_sin_fondo_o_ambiguo_no_asigna(self):
        self.assertIsNone(finanzas.bolsillo_por_concepto(self.u, 'restaurantes'))
        Bolsillo.objects.create(usuario=self.u, nombre='Restaurantes', presupuesto=1)
        Bolsillo.objects.create(usuario=self.u, nombre='Restaurante', presupuesto=1)
        self.assertIsNone(finanzas.bolsillo_por_concepto(self.u, 'restaurantes'))

    def test_consulta_por_voz(self):
        self.pago('Regalo', 300000, bolsillo=self.b, hecho=True)
        r = entender(self.u, '¿Cuánto llevo gastado en regalos?')
        self.assertIn('$300.000', r['respuesta'])
        self.assertIn('$700.000', r['respuesta'])

    def test_anotar_gasto_y_pantallas(self):
        r = self.c.post(f'/ceoassist/finanzas/fondos/{self.b.pk}/gasto', {'titulo': 'Regalo de Laura', 'monto': '1.250.000'}, follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Se acabó el presupuesto')
        self.assertEqual(self.b.gastado, 1250000)
        self.assertContains(self.c.get('/ceoassist/finanzas/fondos/'), 'Regalos')
        self.assertContains(self.c.get(f'/ceoassist/finanzas/fondos/{self.b.pk}'), 'Regalo de Laura')

    def test_crear_y_no_ver_ajenos(self):
        self.c.post('/ceoassist/finanzas/fondos/nuevo', {'nombre': 'Cenas', 'presupuesto': '500000'})
        self.assertTrue(Bolsillo.objects.filter(usuario=self.u, nombre='Cenas').exists())
        otro = Usuario.objects.create_user('o@x.co', 'x12345678zz')
        ajeno = Bolsillo.objects.create(usuario=otro, nombre='Secreto', presupuesto=1)
        self.assertEqual(self.c.get(f'/ceoassist/finanzas/fondos/{ajeno.pk}').status_code, 404)

    def test_pago_desde_formulario_con_bolsillo(self):
        self.c.post('/ceoassist/registro/nuevo', {'tipo': 'pago', 'titulo': 'Regalo', 'fecha': '2026-12-20', 'aviso_antes': '0', 'monto': '90000.50', 'bolsillo': self.b.pk})
        r = Registro.objects.get()
        self.assertEqual((r.bolsillo, r.monto), (self.b, Decimal('90000.50')))


class Listas(Base):
    def test_agregar_por_voz_a_lista_nueva_y_existente(self):
        r = entender(self.u, 'Agrega leche y pan a la lista del mercado')
        self.assertEqual(r['accion'], 'lista')
        self.assertEqual(r['lista'], {'id': None, 'nombre': 'Mercado'})
        self.assertEqual([i['nombre'] for i in r['items']], ['Leche', 'Pan'])
        self.post_json('/api/lista', {'lista_id': r['lista']['id'], 'nombre': r['lista']['nombre'], 'items': r['items']})
        l = Lista.objects.get()
        self.assertEqual((l.nombre, l.items.count()), ('Mercado', 2))
        r = entender(self.u, 'Anota 2 kilos de arroz en la lista de mercado')
        self.assertEqual(r['lista']['id'], l.pk)
        self.assertEqual(r['items'], [{'nombre': 'Arroz', 'cantidad': '2 kilos'}])
        self.post_json('/api/lista', {'lista_id': r['lista']['id'], 'nombre': r['lista']['nombre'], 'items': r['items']})
        self.assertEqual(l.items.count(), 3)

    def test_lista_de_pendientes_sigue_siendo_tarea(self):
        r = entender(self.u, 'Anota llamar al contador en mi lista de pendientes')
        self.assertNotEqual(r['accion'], 'lista')

    def test_que_hay_en_la_lista(self):
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        ItemLista.objects.create(lista=l, nombre='Leche')
        ItemLista.objects.create(lista=l, nombre='Pan', comprado=True)
        r = entender(self.u, '¿Qué hay en la lista del mercado?')
        self.assertIn('Leche', r['respuesta'])
        self.assertNotIn('Pan', r['respuesta'])

    def test_pantallas_marcar_con_bolsillo(self):
        b = Bolsillo.objects.create(usuario=self.u, nombre='Navidad', presupuesto=100000)
        r = self.c.post('/ceoassist/finanzas/listas/nueva', {'nombre': 'Regalos de Navidad', 'bolsillo': b.pk})
        l = Lista.objects.get()
        self.assertEqual(r.status_code, 302)
        self.c.post(f'/ceoassist/finanzas/listas/{l.pk}', {'nombre': 'Bufanda', 'cantidad': '1'})
        i = ItemLista.objects.get()
        self.assertContains(self.c.get(f'/ceoassist/finanzas/listas/{l.pk}'), 'Bufanda')
        self.c.post(f'/ceoassist/finanzas/items/{i.pk}', {'accion': 'alternar'})
        i.refresh_from_db()
        self.assertTrue(i.comprado)
        self.assertContains(self.c.get('/ceoassist/finanzas/listas/'), 'Regalos de Navidad')
        self.c.post(f'/ceoassist/finanzas/items/{i.pk}', {'accion': 'borrar'})
        self.assertEqual(ItemLista.objects.count(), 0)

    def test_valor_de_productos_no_se_ve_pero_se_conserva(self):
        b = Bolsillo.objects.create(usuario=self.u, nombre='Navidad', presupuesto=100000)
        l = Lista.objects.create(usuario=self.u, nombre='Regalos', bolsillo=b)
        i = ItemLista.objects.create(lista=l, nombre='Bufanda', valor=85123, comprado=True)
        for url in (f'/ceoassist/finanzas/listas/{l.pk}', '/ceoassist/finanzas/listas/'):
            r = self.c.get(url)
            self.assertNotContains(r, '85.123')
            self.assertNotContains(r, '85123')
            self.assertNotContains(r, 'Valor')
        # el formulario ya no pide valor y la acción 'valor' no cambia nada
        self.c.post(f'/ceoassist/finanzas/listas/{l.pk}', {'nombre': 'Gorro', 'cantidad': '1', 'valor': '5000'})
        self.assertIsNone(ItemLista.objects.get(nombre='Gorro').valor)
        self.c.post(f'/ceoassist/finanzas/items/{i.pk}', {'accion': 'valor', 'valor': '1'})
        i.refresh_from_db()
        self.assertEqual(i.valor, 85123)


class Moneda(Base):
    def test_se_define_en_ajustes_y_cambia_el_formato(self):
        r = self.c.post('/ceoassist/ajustes/', {'nombre': 'Fer', 'trato': '', 'celular': '', 'zona_horaria': 'America/Bogota', 'moneda': 'USD'})
        self.assertEqual(r.status_code, 302)
        self.u.refresh_from_db()
        self.assertEqual(self.u.moneda, 'USD')
        self.pago('Pagar el agua', Decimal('60.50'))
        self.assertContains(self.c.get('/ceoassist/finanzas/'), 'US$60.50')
        b = entender(self.u, 'Recuérdame pagar el agua mañana por 60 mil')['borradores'][0]
        self.assertIn('US$60,000.00', b['resumen'])

    def test_pesos_por_defecto(self):
        self.assertEqual(self.u.moneda, 'COP')
        b = entender(self.u, 'Recuérdame pagar el agua mañana por 60 mil')['borradores'][0]
        self.assertIn('$60.000', b['resumen'])


class GastoHechoOPorPagar(Base):
    def borrador(self, frase):
        return entender(self.u, frase)['borradores'][0]

    def test_gasto_hecho_queda_pagado_hoy(self):
        for frase in ('Gasté 120000 en el restaurante', 'Me costó 120 mil el restaurante', 'Compré mercado por $120.000'):
            b = self.borrador(frase)
            self.assertEqual((b['tipo'], b['estado'], b['monto']), ('pago', 'pagado', 120000), frase)
            self.assertFalse(b.get('pregunta'), frase)
            self.assertIsNone(b['repeticion'])
            self.assertTrue(b['resumen'].startswith('Pagado'), b['resumen'])
        self.assertEqual(self.borrador('Gasté 120000 en el restaurante')['titulo'], 'Restaurante')
        self.assertEqual(self.borrador('Gasté 120000 en el restaurante')['concepto'], 'restaurantes')

    def test_futuro_o_fecha_es_por_pagar(self):
        for frase in ('Recuérdame pagar la luz el 15', 'Tengo que pagar el arriendo el 1 por 1500000', 'Pagar la tarjeta mañana', 'Netflix 30000 mensual'):
            self.assertEqual(self.borrador(frase)['estado'], 'por_pagar', frase)

    def test_ambiguo_pregunta_y_asume_pagado(self):
        b = self.borrador('Restaurante 120000')
        self.assertEqual((b['tipo'], b['estado'], b['monto'], b['estado_dudoso']), ('pago', 'pagado', 120000, True))
        self.assertIn('pagaste', b['pregunta'])

    def test_ayer(self):
        b = self.borrador('Pagué la luz ayer 85000')
        self.assertEqual((b['estado'], b['titulo']), ('pagado', 'Pago de la luz'))
        hoy = timezone.localtime(timezone.now(), zona(self.u)).date()
        self.assertEqual(b['fecha'], (hoy - timedelta(days=1)).isoformat())

    def test_guardar_pagado_cuenta_en_bolsillo_y_avisa(self):
        bol = Bolsillo.objects.create(usuario=self.u, nombre='Cenas', presupuesto=Decimal('130000'))
        b = self.borrador('Gasté 120000 en el restaurante')
        b['bolsillo'] = bol.pk
        r = self.post_json('/api/guardar', {'borradores': [b], 'propuestos': [b]})
        self.assertEqual(r.status_code, 200, r.content)
        reg = Registro.objects.get()
        self.assertIsNotNone(reg.hecho_en)
        self.assertFalse(reg.avisar)
        self.assertEqual(reg.aviso_antes, 0)
        self.assertEqual(Bolsillo.objects.get().gastado, Decimal('120000'))
        self.assertTrue(r.json()['avisos'])  # ya va en el 92 %
        tab = finanzas.tablero_mes(self.u, timezone.localtime(timezone.now(), zona(self.u)).date().replace(day=1))
        self.assertEqual((tab['pagado'], tab['pendiente']), (Decimal('120000'), Decimal(0)))

    def test_por_pagar_no_cuenta_hasta_pagarlo_con_monto_real(self):
        bol = Bolsillo.objects.create(usuario=self.u, nombre='Casa', presupuesto=Decimal('500000'))
        r = self.pago('Pagar la luz', 85000, dias=3, bolsillo=bol)
        self.assertEqual(bol.gastado, 0)
        self.assertEqual(bol.por_pagar, Decimal('85000'))
        self.assertEqual(self.post_json('/api/hecho', {'id': r.pk, 'monto': '91000'}).status_code, 200)
        r.refresh_from_db()
        self.assertEqual(r.monto, Decimal('91000'))
        self.assertEqual(Bolsillo.objects.get().gastado, Decimal('91000'))


class DictadoDelCelular(Base):
    def test_variantes_de_pague_son_gasto_hecho(self):
        # el dictado del iPhone transcribe "pagué" como "pagé", "page" o "pague"
        for frase in ('Pagé 120 mil en Restaurante Continental', 'Pagué 120 mil en Restaurante Continental', 'page 120 mil en Restaurante Continental',
                      'pague 120 mil en Restaurante Continental', 'Gaste 120 mil en Restaurante Continental', 'Me cobraron 120 mil en Restaurante Continental'):
            b = entender(self.u, frase)['borradores'][0]
            self.assertEqual((b['tipo'], b['estado'], b['monto']), ('pago', 'pagado', 120000), frase)
            self.assertFalse(b.get('pregunta'), frase)  # nunca "¿Para qué día es el pago?"
            self.assertTrue(b['titulo'].startswith('Restaurante') or b['titulo'] == 'Restaurante Continental', (frase, b['titulo']))

    def test_monto_sin_pista_no_pide_el_dia(self):
        for frase in ('Continental 120 mil', 'Pedro 50 mil', 'Restaurante 120000'):
            b = entender(self.u, frase)['borradores'][0]
            self.assertEqual((b['tipo'], b['estado']), ('pago', 'pagado'), frase)
            self.assertIn('pagaste', b['pregunta'], frase)

    def test_tareas_y_futuro_no_cambian(self):
        self.assertEqual(entender(self.u, 'Llamar a Pedro 50 mil')['borradores'][0]['tipo'], 'tarea')
        self.assertEqual(entender(self.u, 'Pagar 120 mil a Pedro')['borradores'][0]['estado'], 'por_pagar')


class ListaPorVozSeparaProductos(Base):
    def nombres(self, frase):
        r = entender(self.u, frase)
        self.assertEqual(r['accion'], 'lista', frase)
        return [(i['nombre'], i['cantidad']) for i in r['items']], r

    def test_comas_y_conectores(self):
        for frase in ('Agrega huevos, tomate, arroz y lechuga a la lista del mercado', 'Agrega huevos; tomate, arroz e lechuga a la lista del mercado',
                      'Agrega huevos tomate arroz y lechuga a la lista del mercado', 'Agrega huevos tomate arroz más lechuga a la lista del mercado'):
            n, _ = self.nombres(frase)
            self.assertEqual([x[0] for x in n], ['Huevos', 'Tomate', 'Arroz', 'Lechuga'], frase)

    def test_dictado_sin_comas_avisa_para_revisar(self):
        _, r = self.nombres('Agrega huevos tomate arroz y lechuga a la lista del mercado')
        self.assertTrue(r['revisar'])
        _, r = self.nombres('Agrega huevos, tomate y arroz a la lista del mercado')
        self.assertFalse(r['revisar'])  # con comas no hay duda

    def test_cantidades_y_productos_compuestos(self):
        n, _ = self.nombres('Agrega 2 kilos de arroz, papel higiénico, leche entera y arroz con leche a la lista del mercado')
        self.assertEqual(n, [('Arroz', '2 kilos'), ('Papel higiénico', ''), ('Leche entera', ''), ('Arroz con leche', '')])
        n, _ = self.nombres('Agrega los huevos, el tomate y dos kilos de papa a la lista del mercado')
        self.assertEqual(n, [('Huevos', ''), ('Tomate', ''), ('Papa', '2 kilos')])
        n, _ = self.nombres('Agrega papel higiénico y crema dental a la lista del mercado')
        self.assertEqual([x[0] for x in n], ['Papel higiénico', 'Crema dental'])


class ElegirBolsilloDelGasto(Base):
    def setUp(self):
        super().setUp()
        self.reg = Bolsillo.objects.create(usuario=self.u, nombre='Regalos', presupuesto=Decimal('300000'))
        self.cen = Bolsillo.objects.create(usuario=self.u, nombre='Cenas', presupuesto=Decimal('200000'))

    def b(self, frase):
        return entender(self.u, frase)

    def test_lo_dijo_con_distintas_formas(self):
        for frase, esperado in (('Gasté 50 mil del fondo de regalos en la florería', self.reg), ('Gasté 50 mil del fondo regalos en la florería', self.reg),
                                ('Pagué 90 mil con el fondo de cenas en Continental', self.cen), ('Pagué 90 mil al fondo de cenas en Continental', self.cen)):
            r = self.b(frase)
            self.assertEqual(r['borradores'][0]['bolsillo'], esperado.pk, frase)
            self.assertNotIn('fondo', r['borradores'][0]['titulo'].lower(), frase)

    def test_el_nombre_solo_si_es_claro(self):
        self.assertEqual(self.b('Gasté 80 mil en un regalo para mamá')['borradores'][0]['bolsillo'], self.reg.pk)
        self.assertEqual(self.b('Cena 120000 en Continental')['borradores'][0]['bolsillo'], self.cen.pk)

    def test_con_duda_no_preselecciona_y_ofrece_la_lista(self):
        r = self.b('Gasté 60 mil en la droguería')
        self.assertNotIn('bolsillo', r['borradores'][0])
        self.assertEqual([x['nombre'] for x in r['bolsillos']], ['Cenas', 'Regalos'])
        r = self.b('Gasté 60 mil en regalo y cena')  # coincide con dos: que la persona elija
        self.assertNotIn('bolsillo', r['borradores'][0])

    def test_sin_bolsillos_no_hay_lista(self):
        Bolsillo.objects.all().delete()
        self.assertEqual(self.b('Gasté 60 mil en la droguería')['bolsillos'], [])


class FormularioManualDePago(Base):
    def datos(self, **k):
        d = {'tipo': 'pago', 'titulo': 'Restaurante Continental', 'estado': 'pagado', 'aviso_antes': 0, 'monto': '120.000', 'concepto': '', 'repeticion': ''}
        d.update(k)
        return d

    def test_ya_lo_pague_queda_hecho_hoy_sin_avisos_y_descuenta(self):
        bol = Bolsillo.objects.create(usuario=self.u, nombre='Cenas', presupuesto=Decimal('130000'))
        r = self.c.post('/ceoassist/registro/nuevo', self.datos(bolsillo=bol.pk, hora='10:00', repeticion='FREQ=MONTHLY', aviso_antes=60, avisar='on', fecha='', fecha_limite='2030-01-01'))
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        reg = Registro.objects.get()
        hoy = timezone.localtime(timezone.now(), zona(self.u)).date()
        self.assertIsNotNone(reg.hecho_en)
        self.assertEqual((reg.repeticion, reg.aviso_antes, reg.avisar, reg.monto, reg.fecha_limite), ('', 0, False, Decimal('120000'), None))
        self.assertEqual(timezone.localtime(reg.inicio, zona(self.u)).date(), hoy)
        self.assertTrue(reg.todo_el_dia)
        self.assertEqual(Bolsillo.objects.get().gastado, Decimal('120000'))

    def test_por_pagar_sigue_igual(self):
        r = self.c.post('/ceoassist/registro/nuevo', self.datos(estado='por_pagar', fecha='2030-05-01', aviso_antes=1440, avisar='on'))
        self.assertEqual(r.status_code, 302)
        reg = Registro.objects.get()
        self.assertIsNone(reg.hecho_en)
        self.assertEqual(reg.aviso_antes, 1440)

    def test_al_editar_muestra_y_cambia_el_estado(self):
        reg = self.pago('Luz', 85000, dias=0, hecho=True)
        r = self.c.get(f'/ceoassist/registro/{reg.pk}')
        self.assertContains(r, '<option value="pagado" selected>')
        self.assertContains(r, 'value="85.000"')  # el monto con formato, no 85000.00
        self.assertNotContains(r, '85000.00')
        r = self.c.post(f'/ceoassist/registro/{reg.pk}', self.datos(titulo='Luz', estado='por_pagar', fecha='2030-05-01', monto='85.000', aviso_antes=1440))
        self.assertEqual(r.status_code, 302)
        reg.refresh_from_db()
        self.assertIsNone(reg.hecho_en)

    def test_monto_malo_avisa(self):
        r = self.c.post('/ceoassist/registro/nuevo', self.datos(monto='mucho'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Escribe solo el monto')


class IconoDeInicio(Base):
    def test_todas_las_pantallas_tienen_la_casa_menos_el_inicio(self):
        for url in ('/pagos/', '/finanzas/fondos/', '/finanzas/listas/', '/agenda/', '/tareas/', '/registro/nuevo', '/ajustes/', '/memoria/', '/bienestar/', '/descubrimientos/', '/cumpleanos/'):
            r = self.c.get('/ceoassist' + url)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, 'data-casa', msg_prefix=url)
            self.assertContains(r, 'class="aliada-boton"', msg_prefix=url)  # el botón de volver es la imagen de Aliada
            self.assertContains(r, '>MiAliada</span>', msg_prefix=url)  # la cabecera dice MiAliada en todas
        self.assertNotContains(self.c.get('/ceoassist/'), 'data-casa')


class BotonesUnificados(Base):
    def test_agregar_es_siempre_el_mismo_boton_con_mas(self):
        import re
        for url in ('/', '/agenda/', '/tareas/', '/pagos/', '/bienestar/', '/cumpleanos/', '/memoria/', '/descubrimientos/', '/finanzas/fondos/', '/finanzas/listas/'):
            html = self.c.get('/ceoassist' + url).content.decode()
            self.assertNotRegex(html, r'>\s*\+ (Agregar|Nuevo|Tarea|Medicamento|Pegar enlace|Nuevo pago)', url)  # nada de "+" escrito a mano ni enlaces de texto
            for a in re.findall(r'<(?:a|button)[^>]*class="([^"]*boton-agregar[^"]*)"', html):
                self.assertIn('boton ', a + ' ', url)

    def test_formularios_guardan_con_el_mismo_boton(self):
        html = self.c.get('/ceoassist/registro/nuevo').content.decode()
        self.assertIn('class="boton boton-guardar"', html)
        self.assertIn('class="boton-claro">Cancelar', html)

    def test_agregar_lleva_tipo_fecha_y_volver(self):
        html = self.c.get('/ceoassist/pagos/').content.decode()
        self.assertRegex(html, r'registro/nuevo\?tipo=pago&amp;volver=')


class RutaVieja(Base):
    def test_bolsillos_redirige_a_fondos(self):
        r = self.c.get('/ceoassist/finanzas/bolsillos/')
        self.assertEqual((r.status_code, r['Location']), (301, '/ceoassist/finanzas/fondos/'))
        r = self.c.get('/ceoassist/finanzas/bolsillos/7')
        self.assertEqual((r.status_code, r['Location']), (301, '/ceoassist/finanzas/fondos/7'))
