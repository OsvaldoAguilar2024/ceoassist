"""Cierre de compra: la factura del mercado contra la lista de mercado abierta."""
import json
from unittest import mock

from django.test import Client, TestCase, override_settings

from cuentas.models import Usuario
from motor import cierre
from organizar.models import ItemLista, Lista

TIRILLA = ('TIPO: compra\nTOTAL: 131900\nCOMERCIO: Éxito\nCATEGORIA: mercado\nFECHA: 2026-12-09\n'
           'PRODUCTOS: Pollo entero Pimpollo, ARROZ DIANA, Lenteja, Papas pastusas, Galletas Festival, Jugo Hit de mora\n\nEs una factura de Éxito.')


class Nombres(TestCase):
    def test_coincidencia_tolerante(self):
        for item, prod in [('Pollo', 'Pollo entero Pimpollo'), ('Lentejas', 'Lenteja'), ('Papa', 'Papas pastusas'), ('Limón', 'LIMONES'),
                           ('Arroz', 'ARROZ DIANA 1 KG'), ('Leche', 'Leche entera Alpina'), ('Huevos', 'Huevo AA x30')]:
            self.assertTrue(cierre.coincide(item, prod), (item, prod))
        for item, prod in [('Pollo', 'Pollo'.replace('Pollo', 'Pescado')), ('Leche', 'Lentejas'), ('Papa', 'Papaya'), ('', 'Arroz')]:
            self.assertFalse(cierre.coincide(item, prod), (item, prod))

    def test_tres_bloques_sin_ia(self):
        items = [(1, 'Pollo'), (2, 'Arroz'), (3, 'Lentejas'), (4, 'Pescado'), (5, 'Cebolla'), (6, 'Papa')]
        r = cierre.comparar(items, ['Pollo entero Pimpollo', 'ARROZ DIANA', 'Lenteja', 'Papas pastusas', 'Galletas Festival'], usar_ia=False)
        self.assertEqual([x['nombre'] for x in r['compro']], ['Pollo', 'Arroz', 'Lentejas', 'Papa'])
        self.assertEqual([x['nombre'] for x in r['no_compro']], ['Pescado', 'Cebolla'])
        self.assertEqual(r['de_mas'], ['Galletas Festival'])

    def test_ia_solo_empareja_lo_que_el_codigo_no_pudo(self):
        with mock.patch('motor.cierre._ia', return_value=[(0, 0)]) as ia:
            r = cierre.comparar([(1, 'Arroz'), (2, 'Jugo de mora')], ['Arroz Diana', 'Mora Hit', 'Galletas'])
        self.assertEqual(ia.call_args[0], (['Jugo de mora'], ['Mora Hit', 'Galletas']))
        self.assertEqual([x['nombre'] for x in r['compro']], ['Arroz', 'Jugo de mora'])
        self.assertEqual(r['de_mas'], ['Galletas'])

    def test_si_la_ia_falla_no_pasa_nada(self):
        with mock.patch('motor.ia.json_de', side_effect=RuntimeError('x')):
            r = cierre.comparar([(1, 'Jugo de mora')], ['Mora Hit', 'Galletas'])
        self.assertEqual(len(r['no_compro']), 1)


class Pantalla(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('c@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)
        self.l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        self.items = {n: ItemLista.objects.create(lista=self.l, nombre=n) for n in ['Pollo', 'Arroz', 'Lentejas', 'Pescado']}

    def leer(self, contenido):
        r = {'choices': [{'message': {'content': contenido}}], 'usage': {'total_tokens': 50}}
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.leer._modelo', return_value='m'), mock.patch('motor.ia._pedir', return_value=r), \
                mock.patch('motor.cierre._ia', return_value=[]):
            return self.c.post('/ceoassist/api/leer', data=b'\xff\xd8' + b'0' * 2000, content_type='image/jpeg').json()

    def test_con_lista_abierta_la_foto_trae_el_cierre(self):
        j = self.leer(TIRILLA)
        self.assertEqual(j['clase'], 'cierre')
        c = j['cierre']
        self.assertEqual((c['lista_id'], [x['nombre'] for x in c['compro']], [x['nombre'] for x in c['no_compro']]), (self.l.pk, ['Pollo', 'Arroz', 'Lentejas'], ['Pescado']))
        self.assertEqual(c['de_mas'], ['Papas pastusas', 'Galletas Festival', 'Jugo Hit de mora'])
        self.assertEqual(j['gasto']['monto'], 131900)  # el gasto sigue disponible para guardarse
        self.assertEqual(ItemLista.objects.filter(comprado=True).count(), 0)  # nada se marca hasta confirmar

    def test_sin_lista_abierta_todo_sigue_igual(self):
        self.l.items.update(comprado=True)
        self.assertEqual(self.leer(TIRILLA)['clase'], 'compra')
        self.assertIsNone(self.leer(TIRILLA)['cierre'])

    def test_un_restaurante_no_se_compara_con_el_mercado(self):
        j = self.leer('TIPO: compra\nTOTAL: 85000\nCOMERCIO: Crepes\nCATEGORIA: restaurante\nPRODUCTOS: Pollo, Arroz\n\nCuenta.')
        self.assertIsNone(j['cierre'])

    def cerrar(self, **d):
        return self.c.post('/ceoassist/api/mercado/cerrar', data=json.dumps({'lista_id': self.l.pk, **d}), content_type='application/json')

    def test_confirmar_marca_y_deja_lo_de_mas(self):
        it = self.items
        r = self.cerrar(comprados=[it['Pollo'].pk, it['Arroz'].pk], no_comprados=[it['Lentejas'].pk, it['Pescado'].pk], de_mas=['Galletas'])
        self.assertEqual(r.json()['quedan'], 2)
        self.assertEqual(sorted(ItemLista.objects.filter(comprado=True).values_list('nombre', flat=True)), ['Arroz', 'Galletas', 'Pollo'])

    def test_guardar_para_la_proxima_semana_pasa_lo_que_falto(self):
        from datetime import timedelta
        from organizar import views_mercado as vm
        it = self.items
        r = self.cerrar(comprados=[it['Pollo'].pk, it['Arroz'].pk, it['Lentejas'].pk], no_comprados=[it['Pescado'].pk], de_mas=['Galletas'], proxima=True)
        self.assertEqual(r.json()['quedan'], 1)
        sig = vm._lunes(self.u) + timedelta(days=7)
        self.assertEqual(list(self.l.items.filter(semana=sig).values_list('nombre', 'comprado')), [('Pescado', False)])

    def test_lo_de_otra_semana_no_cuenta_como_abierto(self):
        from datetime import timedelta
        from organizar import views_mercado as vm
        self.l.items.update(semana=vm._lunes(self.u) + timedelta(days=7))
        self.assertEqual(self.leer(TIRILLA)['clase'], 'compra')

    def test_no_toca_la_lista_de_otra_persona(self):
        otra = Lista.objects.create(usuario=Usuario.objects.create_user('o@x.co', 'x12345678zz'), nombre='Mercado')
        r = self.c.post('/ceoassist/api/mercado/cerrar', data=json.dumps({'lista_id': otra.pk}), content_type='application/json')
        self.assertEqual(r.status_code, 404)


class TirillaLarga(Pantalla):
    def inventada(self):
        raros = ['Taladro', 'Perforadora', 'Amoladora', 'Pulidora', 'Lijadora', 'Cepillo', 'Escoba', 'Gaseosa', 'Galletas', 'Pan']
        return 'TIPO: compra\nTOTAL: 131900\nCOMERCIO: Almacén\nCATEGORIA: mercado\nPRODUCTOS: Pollo, ' + ', '.join(f'{r} {i}' for i in range(20) for r in raros) + '\n\nLectura.'

    def test_lista_inventada_enorme_no_guarda_nada(self):
        j = self.leer(self.inventada())
        self.assertIn('dos fotos', j['error'])

    def test_repetidos_se_descartan_y_42_reales_pasan(self):
        from motor import factura
        reales = ', '.join(f'Producto{chr(97 + i // 26)}{chr(97 + i % 26)}' for i in range(42))
        p, s = factura.lista_productos({'PRODUCTOS': reales})
        self.assertEqual((len(p), s), (42, False))
        p, s = factura.lista_productos({'PRODUCTOS': ', '.join(['Pollo', 'pollo', 'Arroz'] * 8)})
        self.assertEqual((len(p), s), (2, True))

    def test_respuesta_cortada_a_mitad_de_lista_es_sospechosa(self):
        from motor import factura
        lista = ', '.join(f'Cosa{chr(97 + i)}x' for i in range(20))
        self.assertTrue(factura.lista_productos({'PRODUCTOS': lista}, cortada=True)[1])
        self.assertFalse(factura.lista_productos({'PRODUCTOS': lista}, cortada=False)[1])

    def test_segunda_foto_junta_productos_y_compara_una_vez(self):
        r = self.c.post('/ceoassist/api/mercado/comparar', data=json.dumps({'productos': ['Pollo entero', 'pollo entero', 'Arroz Diana', 'Galletas']}), content_type='application/json')
        c = r.json()['cierre']
        self.assertEqual([x['nombre'] for x in c['compro']], ['Pollo', 'Arroz'])
        self.assertEqual(c['de_mas'], ['Galletas'])

    def test_parte_devuelve_productos_y_total(self):
        r = {'choices': [{'message': {'content': 'TIPO: compra\nTOTAL: 88000\nPRODUCTOS: Lentejas, Pescado fresco\n\nAbajo.'}}], 'usage': {}}
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.leer._modelo', return_value='m'), mock.patch('motor.ia._pedir', return_value=r):
            j = self.c.post('/ceoassist/api/leer?parte=1', data=b'\xff\xd8' + b'0' * 2000, content_type='image/jpeg').json()
        self.assertEqual((j['total'], j['productos']), (88000, ['Lentejas', 'Pescado fresco']))


class Franjas(Pantalla):
    def juntar(self, **d):
        return self.c.post('/ceoassist/api/tirilla/juntar', data=json.dumps(d), content_type='application/json')

    def test_validar_items_contra_total_items(self):
        from motor import factura
        self.assertEqual(factura.validar_items({'ITEMS': '41'}, ['x'] * 12), (False, 41))
        self.assertEqual(factura.validar_items({'ITEMS': '41'}, ['x'] * 38), (True, 41))
        self.assertEqual(factura.validar_items({'ITEMS': '41'}, ['x'] * 200), (False, 41))
        self.assertEqual(factura.validar_items({}, ['x'] * 200), (True, 0))

    def test_juntar_franjas_con_traslape_arma_el_cierre(self):
        r = self.juntar(control={'COMERCIO': 'Almacén', 'CATEGORIA': 'mercado', 'ITEMS': '5', 'TOTAL': '332757'},
                        productos=['Pollo entero', 'Arroz Diana', 'Arroz diana', 'Lentejas', 'Galletas', 'Papel Scott'])
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j['clase'], 'cierre')
        self.assertEqual(j['gasto']['monto'], 332757)
        self.assertEqual([x['nombre'] for x in j['cierre']['compro']], ['Pollo', 'Arroz', 'Lentejas'])
        self.assertEqual(j['cierre']['de_mas'], ['Galletas', 'Papel Scott'])

    def test_juntar_incompleta_ofrece_lo_leido_con_aviso(self):
        r = self.juntar(control={'COMERCIO': 'Almacén', 'ITEMS': '41', 'TOTAL': '332757'}, productos=['Pollo', 'Arroz', 'Lentejas', 'Papa'] * 3)
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j['parcial'], {'leidos': 4, 'esperados': 41})
        self.assertEqual(j['clase'], 'cierre')

    def test_juntar_casi_nada_si_da_guia(self):
        r = self.juntar(control={'ITEMS': '41'}, productos=['Pollo', 'Arroz'])
        self.assertEqual(r.status_code, 422)
        self.assertIn('de los 41', r.json()['error'])
        self.assertIn('Estírala', r.json()['error'])

    def test_juntar_completa_no_trae_aviso(self):
        r = self.juntar(control={'ITEMS': '5', 'TOTAL': '1000'}, productos=['Pollo', 'Arroz', 'Lentejas', 'Papa', 'Sal'])
        self.assertIsNone(r.json()['parcial'])

    def test_juntar_inventada_se_descarta(self):
        r = self.juntar(control={'ITEMS': '42'}, productos=[f'Cosa{i}' for i in range(200)])
        self.assertEqual(r.status_code, 422)

    def test_franja_devuelve_control_y_pide_solo_lineas(self):
        r = {'choices': [{'message': {'content': 'TIPO: compra\nCOMERCIO: Almacén\nITEMS: 41\nTOTAL: 332757\nPRODUCTOS: Lentejas, Pescado\n\nOK'}}], 'usage': {}}
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.leer._modelo', return_value='m'), mock.patch('motor.ia._pedir', return_value=r) as pedir:
            j = self.c.post('/ceoassist/api/leer?franja=1', data=b'\xff\xd8' + b'0' * 2000, content_type='image/jpeg').json()
        self.assertIn('UN PEDAZO', pedir.call_args[0][2].decode())
        self.assertEqual((j['control']['ITEMS'], j['total']), ('41', 332757))

    def test_una_foto_con_pocos_items_pide_franjas(self):
        lista = ', '.join(f'Producto{chr(97 + i)}' for i in range(10))
        j = self.leer(f'TIPO: compra\nTOTAL: 332757\nCATEGORIA: mercado\nITEMS: 41\nPRODUCTOS: {lista}\n\nLectura.')
        self.assertTrue(j['franjas'])


class FranjasConCierre(Pantalla):
    def test_tirilla_sin_encabezado_se_cruza_con_la_lista(self):
        r = self.c.post('/ceoassist/api/tirilla/juntar', data=json.dumps({'control': {'ITEMS': '5', 'TOTAL': '332757'}, 'productos': ['Pollo entero', 'Arroz Diana', 'Lentejas', 'Galletas', 'Papel Scott']}), content_type='application/json')
        j = r.json()
        self.assertEqual(j['clase'], 'cierre')
        self.assertEqual(j['gasto']['concepto'], 'mercado')
        self.assertEqual(j['gasto']['monto'], 332757)
        self.assertEqual([x['nombre'] for x in j['cierre']['compro']], ['Pollo', 'Arroz', 'Lentejas'])

    def test_si_nada_coincide_con_la_lista_sigue_siendo_factura_simple(self):
        r = self.c.post('/ceoassist/api/tirilla/juntar', data=json.dumps({'control': {'TOTAL': '50000'}, 'productos': ['Tornillos', 'Martillo', 'Cinta']}), content_type='application/json')
        self.assertIsNone(r.json()['cierre'])
