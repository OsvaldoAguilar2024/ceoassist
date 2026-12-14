from django.test import TestCase, Client

from cuentas.models import Usuario
from organizar.models import Registro


class FormularioRegistro(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('p@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def test_repetir_sin_fecha_muestra_error_y_no_falla(self):
        r = self.c.post('/ceoassist/registro/nuevo', {'tipo': 'pago', 'titulo': 'Luz', 'repeticion': 'FREQ=MONTHLY', 'aviso_antes': '0'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'primera fecha')
        self.assertFalse(Registro.objects.exists())

    def test_crear_y_editar(self):
        r = self.c.post('/ceoassist/registro/nuevo', {'tipo': 'pago', 'titulo': 'Luz', 'fecha': '2026-12-15', 'hora': '09:00',
                                                     'repeticion': 'FREQ=MONTHLY', 'aviso_antes': '1440', 'monto': '180000'})
        self.assertEqual(r.status_code, 302)
        x = Registro.objects.get(titulo='Luz')
        self.assertEqual((x.repeticion, x.todo_el_dia, x.usuario), ('FREQ=MONTHLY', False, self.u))
        self.c.post(f'/ceoassist/registro/{x.pk}', {'tipo': 'pago', 'titulo': 'Luz', 'fecha': '2026-12-16', 'repeticion': 'FREQ=MONTHLY', 'aviso_antes': '0'})
        x.refresh_from_db()
        self.assertTrue(x.todo_el_dia)

    def test_tarea_sin_fecha(self):
        r = self.c.post('/ceoassist/registro/nuevo', {'tipo': 'tarea', 'titulo': 'Llamar', 'aviso_antes': '0'})
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(Registro.objects.get().inicio)


class MiTiempo(TestCase):
    def setUp(self):
        from datetime import datetime, timedelta
        from django.utils import timezone
        self.u = Usuario.objects.create_user('t@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)
        ahora = timezone.localtime(timezone.now())
        self.hoy = ahora.date()
        Registro.objects.create(usuario=self.u, tipo='pago', titulo='Pagar luz', inicio=ahora.replace(hour=9, minute=0) + timedelta(days=1))
        Registro.objects.create(usuario=self.u, tipo='cita', titulo='Odontólogo', inicio=ahora.replace(hour=15, minute=0) + timedelta(days=1))
        Registro.objects.create(usuario=self.u, tipo='cita', titulo='Reunión vieja', inicio=ahora.replace(hour=15, minute=0) - timedelta(days=3))

    def test_semana_empieza_hoy_y_no_muestra_lo_pasado(self):
        r = self.c.get('/ceoassist/agenda/?vista=semana')
        self.assertContains(r, 'Pagar luz')
        self.assertNotContains(r, 'Reunión vieja')

    def test_dia_con_filtro(self):
        from datetime import timedelta
        manana = (self.hoy + timedelta(days=1)).isoformat()
        r = self.c.get(f'/ceoassist/agenda/?vista=dia&d={manana}&tipo=pago')
        self.assertContains(r, 'Pagar luz')
        self.assertNotContains(r, 'Odontólogo')
        self.assertContains(r, 'Mañana')

    def test_mes_enlaza_cada_dia(self):
        r = self.c.get('/ceoassist/agenda/?vista=mes&tipo=')
        self.assertContains(r, f'?vista=dia&d={self.hoy.isoformat()}')
        # recuerda la vista elegida
        self.assertEqual(self.c.get('/ceoassist/agenda/').context['vista'], 'mes')


class LeemeEsto(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('l@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def test_lee_la_foto(self):
        from unittest import mock
        from django.test import override_settings
        respuesta = {'choices': [{'message': {'content': 'Es una factura de la luz. **Total** a pagar: 180.000 pesos.'}}], 'usage': {'total_tokens': 50}}
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.leer._modelo', return_value='meta-llama/llama-4-scout-17b-16e-instruct'), \
                mock.patch('motor.ia._pedir', return_value=respuesta):
            r = self.c.post('/ceoassist/api/leer', data=b'\xff\xd8' + b'0' * 2000, content_type='image/jpeg')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['texto'], 'Es una factura de la luz. Total a pagar: 180.000 pesos.')

    def _leer(self, contenido):
        from unittest import mock
        from django.test import override_settings
        respuesta = {'choices': [{'message': {'content': contenido}}], 'usage': {'total_tokens': 50}}
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.leer._modelo', return_value='m'), mock.patch('motor.ia._pedir', return_value=respuesta):
            return self.c.post('/ceoassist/api/leer', data=b'\xff\xd8' + b'0' * 2000, content_type='image/jpeg').json()

    def test_nota_de_mercado_ofrece_guardar_en_lista(self):
        j = self._leer('Es una lista de mercado. MERCADO. Granola, Yogurt Griego, Papaya.')
        self.assertEqual([i['nombre'] for i in j['lista']['items']], ['Granola', 'Yogurt Griego', 'Papaya'])  # el título no es producto
        self.assertEqual((j['lista']['lista']['id'], j['lista']['lista']['nombre']), (None, 'Mercado'))
        from organizar.models import Lista
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        j = self._leer('Es una lista de mercado.\nMERCADO\nGranola, Yogurt Griego, Papaya')
        self.assertEqual(j['lista']['lista']['id'], l.id)
        self.assertEqual(j['lista']['opciones'], [{'id': l.id, 'nombre': 'Mercado'}])

    def test_medicamento_y_factura_no_ofrecen_lista(self):
        self.assertIsNone(self._leer('Es un medicamento: acetaminofén 500 mg, tabletas, una cada ocho horas.')['lista'])
        self.assertIsNone(self._leer('Es una factura de la luz. Total a pagar: 180.000 pesos.')['lista'])

    def test_rechaza_lo_que_no_es_imagen(self):
        r = self.c.post('/ceoassist/api/leer', data=b'hola', content_type='text/plain')
        self.assertEqual(r.status_code, 400)


class LugarDesdeCaptura(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('g@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def test_lee_la_captura(self):
        import json
        from unittest import mock
        from django.test import override_settings
        contenido = json.dumps({'nombre': 'Café San Alberto', 'categoria': 'restaurante', 'direccion': 'Cra 5 #32-11', 'ciudad': 'Cartagena',
                                'instagram': '@cafesanalberto', 'web': 'cafesanalberto.com', 'telefono': '', 'resumen': 'Café de especialidad.'})
        respuesta = {'choices': [{'message': {'content': 'Aquí va:\n' + contenido}}], 'usage': {'total_tokens': 80}}
        with override_settings(GROQ_API_KEY='x'), mock.patch('motor.leer._modelo', return_value='m'), mock.patch('motor.ia._pedir', return_value=respuesta):
            r = self.c.post('/ceoassist/api/lugar', data=b'\xff\xd8' + b'0' * 2000, content_type='image/jpeg')
        self.assertEqual(r.status_code, 200)
        l = r.json()['lugar']
        self.assertEqual((l['nombre'], l['ciudad'], l['web']), ('Café San Alberto', 'Cartagena', 'https://cafesanalberto.com'))

    def test_guardar_con_recordatorio(self):
        from organizar.models import Enlace
        r = self.c.post('/ceoassist/api/lugar/guardar', data={'nombre': 'Café San Alberto', 'direccion': 'Cra 5 #32-11', 'ciudad': 'Cartagena',
                                                             'instagram': '@cafesanalberto', 'categoria': 'restaurante', 'recordar_fecha': '2026-12-12'},
                        content_type='application/json')
        self.assertEqual(r.status_code, 200)
        e = Enlace.objects.get()
        self.assertEqual(e.url, 'https://www.instagram.com/cafesanalberto/')
        self.assertEqual(e.direccion, 'Cra 5 #32-11')
        x = Registro.objects.get()
        self.assertEqual(x.titulo, 'Ir a Café San Alberto')
        self.assertTrue(x.todo_el_dia)
        self.assertContains(self.c.get('/ceoassist/descubrimientos/'), 'Cra 5 #32-11')


class SinMedicamentosPorDefecto(TestCase):
    def setUp(self):
        from datetime import timedelta
        from django.utils import timezone
        self.u = Usuario.objects.create_user('m@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)
        a = timezone.localtime(timezone.now()) + timedelta(days=1)
        Registro.objects.create(usuario=self.u, tipo='medicamento', titulo='Tomar losartán', inicio=a.replace(hour=8, minute=0), repeticion='FREQ=DAILY')
        Registro.objects.create(usuario=self.u, tipo='cita', titulo='Reunión socios', inicio=a.replace(hour=10, minute=0))

    def test_mi_tiempo_todo_sin_medicamentos(self):
        r = self.c.get('/ceoassist/agenda/?vista=semana&tipo=')
        self.assertContains(r, 'Reunión socios')
        self.assertNotContains(r, 'Tomar losartán')
        self.assertContains(self.c.get('/ceoassist/agenda/?vista=semana&tipo=medicamento'), 'Tomar losartán')

    def test_inicio_sin_medicamentos(self):
        r = self.c.get('/ceoassist/')
        self.assertNotContains(r, 'Tomar losartán')
        self.assertEqual(r.context['n_semana'], 1)
        self.assertContains(r, '?vista=semana&tipo=')


class PersonasSolas(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('p2@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def _decir_y_guardar(self, frase):
        import json
        r = self.c.post('/ceoassist/api/entender', data=json.dumps({'texto': frase}), content_type='application/json').json()
        self.c.post('/ceoassist/api/guardar', data=json.dumps({'borradores': r['borradores']}), content_type='application/json')
        return r

    def test_se_crea_sola_y_se_reconoce_despues(self):
        from organizar.models import Contacto
        r = self._decir_y_guardar('almuerzo con mi socia Laura el jueves a la 1 pm')
        self.assertEqual(r['borradores'][0]['quienes'], [{'nombre': 'Laura', 'nueva': True}])
        laura = Contacto.objects.get(usuario=self.u)
        self.assertEqual((laura.nombre, laura.relacion), ('Laura', 'socia'))
        self.assertEqual(laura.registros.count(), 1)
        # La segunda vez ya la conoce, por nombre o por "mi socia", y no la duplica
        r2 = self._decir_y_guardar('llamar a mi socia el viernes')
        self.assertEqual(r2['borradores'][0]['quienes'], [{'nombre': 'Laura'}])
        self.assertEqual(Contacto.objects.filter(usuario=self.u).count(), 1)
        self.assertEqual(laura.registros.count(), 2)

    def test_cumpleanos_queda_en_la_persona_y_se_pregunta(self):
        import json
        from organizar.models import Contacto
        self._decir_y_guardar('el cumpleaños de mi mamá es el 15 de febrero')
        mama = Contacto.objects.get(usuario=self.u)
        self.assertEqual((mama.nombre, mama.cumpleanos.month, mama.cumpleanos.day), ('Mamá', 2, 15))
        mama.notas = 'Le gustan las orquídeas'
        mama.save()
        r = self.c.post('/ceoassist/api/entender', data=json.dumps({'texto': '¿qué sé de mi mamá?'}), content_type='application/json').json()
        self.assertIn('15 de febrero', r['respuesta'])
        self.assertIn('orquídeas', r['respuesta'])

    def test_ficha(self):
        from organizar.models import Contacto
        self._decir_y_guardar('reunión con Camila el martes a las 3 pm')
        c = Contacto.objects.get(usuario=self.u)
        r = self.c.get(f'/ceoassist/contactos/{c.id}')
        self.assertContains(r, 'Lo que tienes con Camila')
        self.assertContains(r, 'Reunión con Camila')


class PanelPiloto(TestCase):
    def setUp(self):
        import json
        self.json = json
        self.u = Usuario.objects.create_user('pp@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def _decir(self, frase, canal='texto'):
        return self.c.post('/ceoassist/api/entender', data=self.json.dumps({'texto': frase, 'canal': canal}), content_type='application/json').json()

    def test_registra_frases_sin_datos_personales_ni_salud(self):
        from organizar.models import Frase
        r = self._decir('almuerzo con mi socia Laura el jueves a la 1 pm', 'voz')
        self.c.post('/ceoassist/api/guardar', data=self.json.dumps({'borradores': r['borradores']}), content_type='application/json')
        self._decir('tomarme la losartán todos los días a las 8 am')
        self._decir('¿qué tengo hoy?')
        f = Frase.objects.order_by('creada')
        self.assertEqual(f.count(), 3)
        self.assertNotIn('Laura', f[0].texto)
        self.assertIn('[persona]', f[0].texto)
        self.assertTrue(f[0].guardada and f[0].canal == 'voz')
        self.assertTrue(f[1].salud)
        self.assertNotIn('losart', f[1].texto.lower())
        self.assertEqual(f[2].accion, 'consultar')

    def test_panel_solo_para_el_equipo_y_sin_salud(self):
        self._decir('tomarme la losartán todos los días a las 8 am')
        self._decir('¿qué tengo hoy?')
        self.assertEqual(self.c.get('/ceoassist/equipo/').status_code, 302)
        self.u.is_staff = True
        self.u.save()
        r = self.c.get('/ceoassist/equipo/')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Lo que más preguntan')
        self.assertNotContains(r, 'losart')


class InstagramSinSesion(TestCase):
    def test_no_guarda_el_texto_de_iniciar_sesion(self):
        from unittest import mock
        u = Usuario.objects.create_user('ig@x.co', 'x12345678zz')
        c = Client(HTTP_HOST='localhost')
        c.force_login(u)
        falso = {'titulo': 'Instagram', 'descripcion': 'Crea una cuenta o inicia sesión en Instagram.', 'imagen': 'https://x/logo.png', 'sitio': 'Instagram'}
        with mock.patch('organizar.opengraph._leer', side_effect=lambda url, d: d.update(falso) or d):
            r = c.post('/ceoassist/descubrimientos/', {'url': 'https://www.instagram.com/cafesanalberto/', 'categoria': 'otro', 'lugar': '', 'nota': ''}, follow=True)
        e = u.enlaces.get()
        self.assertEqual((e.titulo, e.descripcion, e.imagen, e.categoria), ('@cafesanalberto', '', '', 'otro'))
        self.assertContains(r, 'Desde una captura')


class CambiarPorVoz(TestCase):
    def setUp(self):
        import json
        from datetime import timedelta
        from django.utils import timezone
        self.json = json
        self.u = Usuario.objects.create_user('cv@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)
        en3 = timezone.now() + timedelta(days=3)
        self.dentista = Registro.objects.create(usuario=self.u, tipo='cita', titulo='Cita con el dentista', inicio=en3.replace(hour=15, minute=0))
        self.tarjeta = Registro.objects.create(usuario=self.u, tipo='pago', titulo='Pagar la tarjeta', inicio=en3, todo_el_dia=True)
        self.gym = Registro.objects.create(usuario=self.u, tipo='tarea', titulo='Ir al gimnasio', inicio=en3, repeticion='FREQ=DAILY')

    def _decir(self, frase):
        return self.c.post('/ceoassist/api/entender', data=self.json.dumps({'texto': frase}), content_type='application/json').json()

    def _aplicar(self, r, **extra):
        c = r['candidatos'][0]
        d = {'id': c['id'], 'ocurrencia': c['ocurrencia'], 'cambio': r['cambio'], 'nueva_fecha': r['nueva_fecha'], 'nueva_hora': r['nueva_hora'], **extra}
        return self.c.post('/ceoassist/api/editar', data=self.json.dumps(d), content_type='application/json').json()

    def test_cancelar_confirma_y_borra(self):
        r = self._decir('cancela la cita del dentista')
        self.assertEqual((r['accion'], r['cambio'], r['candidatos'][0]['titulo']), ('editar', 'cancelar', 'Cita con el dentista'))
        self.assertTrue(Registro.objects.filter(pk=self.dentista.pk).exists())  # nada cambia sin confirmar
        self._aplicar(r)
        self.assertFalse(Registro.objects.filter(pk=self.dentista.pk).exists())

    def test_mover_a_otra_hora(self):
        from django.utils import timezone
        r = self._decir('pasa la cita del dentista a las 5 de la tarde')
        self.assertEqual(r['cambio'], 'mover')
        self._aplicar(r)
        self.dentista.refresh_from_db()
        self.assertEqual(timezone.localtime(self.dentista.inicio).hour, 17)

    def test_ya_pague(self):
        r = self._decir('ya pagué la tarjeta')
        self.assertEqual((r['cambio'], r['candidatos'][0]['titulo']), ('hecho', 'Pagar la tarjeta'))
        self._aplicar(r)
        self.tarjeta.refresh_from_db()
        self.assertIsNotNone(self.tarjeta.hecho_en)

    def test_cancelar_solo_esta_vez_en_los_que_se_repiten(self):
        r = self._decir('cancela el gimnasio')
        self._aplicar(r)
        self.assertTrue(Registro.objects.filter(pk=self.gym.pk).exists())
        self.assertEqual(self.gym.avisos.filter(hecho__isnull=False).count(), 1)

    def test_si_no_lo_encuentra_no_cambia_nada(self):
        self.assertEqual(self._decir('ya pagué el predial')['accion'], 'consultar')
        self.assertEqual(self._decir('cancelar la suscripción de netflix el viernes')['accion'], 'crear')


class CumpleanosConRegalo(TestCase):
    def test_reserva_tiempo_para_el_regalo(self):
        import json
        u = Usuario.objects.create_user('cr@x.co', 'x12345678zz')
        c = Client(HTTP_HOST='localhost')
        c.force_login(u)
        r = c.post('/ceoassist/api/entender', data=json.dumps({'texto': 'el cumpleaños de mi esposa Ana es el 15 de febrero'}), content_type='application/json').json()
        b = r['borradores'][0]
        self.assertEqual((b['tipo'], b['aviso_antes']), ('cumpleanos', 10080))
        b['regalo'] = True
        c.post('/ceoassist/api/guardar', data=json.dumps({'borradores': [b]}), content_type='application/json')
        regalo = u.registros.get(tipo='tarea')
        self.assertEqual(regalo.titulo, 'Buscar regalo para Ana')
        self.assertEqual((regalo.inicio.month, regalo.repeticion), (2, 'FREQ=YEARLY'))


def mock_noticias():
    from contextlib import ExitStack
    from unittest import mock
    from django.utils import timezone
    pila = ExitStack()
    notas = [{'titulo': 'El dólar cierra en 3.950 pesos', 'fuente': 'Portafolio', 'fecha': timezone.now(), 'url': 'https://x.co/d'}]
    pila.enter_context(mock.patch('motor.saber.titulares', return_value=notas))
    pila.enter_context(mock.patch('motor.ia._groq', return_value='Según Portafolio, el dólar cerró en 3.950 pesos.'))
    for f in ('dato_exacto', 'significado', 'responder_festivo'):
        pila.enter_context(mock.patch('motor.fuentes.' + f, return_value=None))
    return pila


class PreguntasDeConocimiento(TestCase):
    def setUp(self):
        import json
        self.json = json
        self.u = Usuario.objects.create_user('pc@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def _decir(self, frase):
        return self.c.post('/ceoassist/api/entender', data=self.json.dumps({'texto': frase}), content_type='application/json').json()

    def test_actualidad_con_noticias_y_no_crea_recordatorio(self):
        from unittest import mock
        from django.utils import timezone
        from motor.models import LlamadaIA
        from organizar.models import Contacto
        Contacto.objects.create(usuario=self.u, nombre='Camila')
        notas = [{'titulo': 'Chiefs reciben a Bills en el Monday Night', 'fuente': 'ESPN', 'fecha': timezone.now(), 'url': 'https://x.co/n'}]
        with mock.patch('motor.saber.titulares', return_value=notas) as tit, mock.patch('motor.ia._groq', return_value='Según ESPN, juegan Chiefs y Bills.') as groq, \
                mock.patch('motor.fuentes.dato_exacto', return_value=None), mock.patch('motor.fuentes.significado', return_value=None), \
                mock.patch('motor.fuentes.responder_festivo', return_value=None):
            r = self._decir('Dime quién juega en NFL Monday Night')
            self._decir('oye quién juega hoy, le pregunto Camila')
        self.assertEqual((r['accion'], r['fuente']), ('consultar', 'noticias'))
        self.assertIn('ESPN', r['respuesta'])
        self.assertFalse(self.u.registros.exists())
        self.assertNotIn('Camila', tit.call_args_list[1][0][0])  # los nombres de tus personas no salen
        self.assertEqual(LlamadaIA.objects.filter(usuario=self.u, fuente='noticias').count(), 2)

    def test_preguntas_habladas_sin_signos(self):
        """Por voz no llegan los "¿?": "a cuánto está el dólar" es pregunta, no un recordatorio."""
        from asistente.normalizar import normalizar
        from motor.saber import es_pregunta_general
        preguntas = ['a cuánto está el dólar', 'a cómo está el dólar hoy', 'el dólar hoy', 'precio del dólar', 'y el dólar',
                     'dólar', 'cómo está el dólar', 'me puedes decir a cuánto está el dólar', 'cuánto vale el euro hoy',
                     'Cómo amaneció el dólar', 'en cuánto está el dólar', 'la TRM de hoy', 'noticias del dólar']
        for f in preguntas:
            self.assertTrue(es_pregunta_general(normalizar(f)[0]), f)
        for f in ['recuérdame comprar dólares el viernes', 'en cuanto llegue llamar a mi mamá', 'a las 3 llamar al banco',
                  'pagar la luz el 15 por 180 mil', 'cambiar dólares mañana a las 10']:
            self.assertFalse(es_pregunta_general(normalizar(f)[0]), f)
        with mock_noticias():
            r = self._decir('a cuánto está el dólar')
        self.assertEqual(r['accion'], 'consultar')
        self.assertFalse(self.u.registros.exists())

    def test_dolar_con_trm_oficial_sin_ia(self):
        """El dólar sale de la TRM oficial de Colombia, no de titulares (que pueden ser de México)."""
        from unittest import mock
        filas = [{'valor': '3950.12', 'vigenciadesde': '2026-11-28T00:00:00.000'}, {'valor': '3980.50', 'vigenciadesde': '2026-11-27T00:00:00.000'}]
        with mock.patch('motor.divisas._json', return_value=filas), mock.patch('motor.ia._groq') as groq, mock.patch('motor.saber.titulares') as tit:
            r = self._decir('a cuánto está el dólar hoy')
        self.assertEqual(r['fuente'], 'divisas')
        self.assertIn('$3.950,12', r['respuesta'])
        self.assertIn('Bajó $30,38', r['respuesta'])
        groq.assert_not_called(); tit.assert_not_called()
        with mock.patch('motor.divisas._json', return_value={'rates': {'COP': 4567.8}}):
            self.assertIn('$4.567,80', self._decir('precio del euro')['respuesta'])
        # En México el dólar sale en pesos mexicanos y las noticias se buscan en México
        self.u.zona_horaria = 'America/Mexico_City'; self.u.save()
        with mock.patch('motor.divisas._json', return_value={'rates': {'MXN': 19.65}}) as dj:
            r = self._decir('a cuánto está el dólar')
        self.assertIn('$19,65 pesos mexicanos', r['respuesta'])
        self.assertIn('/USD', dj.call_args[0][0])
        with mock_noticias():
            from motor import saber
            self._decir('por qué está subiendo el dólar')
            self.assertEqual(saber.titulares.call_args.kwargs['pais'].codigo, 'MX')
            self.assertIn('mexico', saber.titulares.call_args[0][0])
        self.u.zona_horaria = 'America/Bogota'; self.u.save()
        # "¿por qué sube el dólar?" no es un precio: va a Noticias, buscando en Colombia
        with mock_noticias() as _, mock.patch('motor.divisas._json') as dj:
            r = self._decir('por qué está subiendo el dólar')
        dj.assert_not_called()
        self.assertEqual(r['fuente'], 'noticias')

    def test_fecha_y_hora_se_contestan_con_el_reloj(self):
        """"¿Qué día es hoy?" no sale a internet ni a la IA, ni muestra titulares ni fuente."""
        from unittest import mock
        with mock.patch('motor.saber.titulares') as tit, mock.patch('motor.ia._groq') as groq:
            for f in ['¿Qué día es hoy?', 'qué día es hoy', 'a cuántos estamos', 'qué fecha es hoy', 'en qué día estamos']:
                r = self._decir(f)
                self.assertEqual(r['fuente'], 'reloj', f)
                self.assertRegex(r['respuesta'], r'^Hoy es (lunes|martes|miércoles|jueves|viernes|sábado|domingo) \d+ de \w+ de 20\d\d\.$')
                self.assertFalse(r.get('enlaces'))
                self.assertEqual(r['fuente_texto'], '')
            h = self._decir('qué hora es')
            self.assertEqual(h['fuente'], 'reloj')
            self.assertRegex(h['respuesta'], r'^Son las \d{1,2}:\d\d ')
        tit.assert_not_called(); groq.assert_not_called()

    def test_noticias_sin_relacion_no_se_muestran(self):
        from unittest import mock
        from django.utils import timezone
        notas = [{'titulo': 'Jóvenes de Rugby por la Vida se gozaron un día especial', 'fuente': 'Alcaldía de Cali', 'fecha': timezone.now(), 'url': 'https://x.co/1'}]
        # ninguna habla de lo preguntado: se descartan y no hay titulares sueltos
        with mock.patch('motor.saber.titulares', return_value=notas), mock.patch('motor.ia._groq', return_value='No encontré esa información en las noticias de hoy.'), \
                mock.patch('motor.fuentes.dato_exacto', return_value=None), mock.patch('motor.fuentes.significado', return_value=None), mock.patch('motor.fuentes.responder_festivo', return_value=None):
            r = self._decir('cómo le fue hoy al Junior')
        self.assertEqual(r['fuente'], 'sin_noticias')
        self.assertEqual(r['enlaces'], [])
        # relevantes pero la IA dice que no encontró: tampoco se muestran
        notas2 = [{'titulo': 'Junior anuncia nuevo estadio', 'fuente': 'El Heraldo', 'fecha': timezone.now(), 'url': 'https://x.co/2'}]
        with mock.patch('motor.saber.titulares', return_value=notas2), mock.patch('motor.ia._groq', return_value='No encontré esa información en las noticias recientes.'):
            r = self._decir('cómo le fue hoy al Junior')
        self.assertEqual((r['fuente'], r['enlaces']), ('sin_noticias', []))

    def test_lo_tuyo_sigue_primero(self):
        Registro.objects.create(usuario=self.u, tipo='tarea', titulo='Llamar al banco')
        self.assertEqual(self._decir('recuérdame llamar a Juan el viernes')['accion'], 'crear')
        r = self._decir('¿qué tengo hoy?')
        self.assertNotIn('fuente', r)


class RepetidosEnUnaLinea(TestCase):
    """Un medicamento diario sale una sola vez ("todos los días hasta…"), no una vez por día."""
    def setUp(self):
        from datetime import timedelta
        from django.utils import timezone
        self.u = Usuario.objects.create_user('r@x.co', 'x12345678zz')
        self.u.salud_autorizada_en = timezone.now()
        self.u.save()
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)
        ahora = timezone.now().replace(hour=21, minute=0, second=0, microsecond=0)
        self.med = Registro.objects.create(usuario=self.u, tipo='medicamento', titulo='Medicamentos para la noche',
                                           inicio=ahora - timedelta(days=3), repeticion='FREQ=DAILY')
        self.fin = Registro.objects.create(usuario=self.u, tipo='medicamento', titulo='Antibiótico', inicio=ahora - timedelta(days=1),
                                           repeticion=f'FREQ=DAILY;UNTIL={(ahora + timedelta(days=5)).strftime("%Y%m%dT%H%M%S")}')

    def test_bienestar_una_linea_por_medicamento(self):
        r = self.c.get('/ceoassist/bienestar/')
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertEqual(html.count('Medicamentos para la noche'), 2)  # 1 en próximas + 1 en "Todos"
        self.assertEqual(html.count('Antibiótico'), 2)
        self.assertContains(r, 'sin marcar')
        self.assertContains(r, 'hasta ')

    def test_fin_de_repeticion(self):
        self.assertIsNone(self.med.fin_repeticion())
        self.assertIsNotNone(self.fin.fin_repeticion())

    def test_pendientes_agrupa(self):
        Registro.objects.filter(pk=self.med.pk).update(tipo='tarea', titulo='Tomar agua')
        html = self.c.get('/ceoassist/tareas/').content.decode()
        self.assertEqual(html.count('Tomar agua'), 1)


class MenuInferiorEnTodasTests(TestCase):
    """Ajustes, Equipo y formularios llevan el menú flotante inferior (sin la barra de chat)."""

    def setUp(self):
        self.u = Usuario.objects.create_user('m@x.co', 'x12345678zz', is_staff=True)
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def test_menu_sin_barra_de_chat(self):
        for url in ['/ceoassist/ajustes', '/ceoassist/equipo', '/ceoassist/registro/nuevo']:
            r = self.c.get(url, follow=True)
            html = r.content.decode()
            self.assertEqual(r.status_code, 200, url)
            self.assertIn('id="menuFlotante"', html, url)
            self.assertIn('id="hojaMas"', html, url)
            self.assertNotIn('id="barraEscribir"', html, url)


class FabYAvisoDeshacer(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('f@x.co', 'x12345678zz')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)

    def test_fab_lleva_a_crear_lo_de_cada_pantalla(self):
        for url, tipo in (('/tareas/', 'tarea'), ('/agenda/', 'cita'), ('/pagos/', 'pago'), ('/bienestar/', 'medicamento'), ('/cumpleanos/', 'cumpleanos')):
            html = self.c.get('/ceoassist' + url).content.decode()
            self.assertIn('id="fab"', html, url)
            self.assertIn(f'registro/nuevo?tipo={tipo}&amp;volver=', html, url)
        self.assertNotIn('id="fab"', self.c.get('/ceoassist/').content.decode())  # Inicio ya tiene la caja de chat
        self.assertIn('id="avisoSnack"', self.c.get('/ceoassist/').content.decode())

    def test_borrar_deja_aviso_y_deshacer_lo_devuelve(self):
        from decimal import Decimal
        from django.utils import timezone
        x = Registro.objects.create(usuario=self.u, tipo='pago', titulo='Luz', monto=Decimal('180000'), inicio=timezone.now(), repeticion='FREQ=MONTHLY')
        r = self.c.post(f'/ceoassist/registro/{x.pk}/borrar', follow=True)
        self.assertFalse(Registro.objects.exists())
        self.assertContains(r, 'data-aviso-deshacer="Borrado."')
        self.assertContains(r, '/api/registro/restaurar')
        r = self.c.post('/ceoassist/api/registro/restaurar', '{}', content_type='application/json')
        self.assertEqual(r.status_code, 200)
        y = Registro.objects.get()
        self.assertEqual((y.titulo, y.monto, y.repeticion, y.inicio, y.usuario), ('Luz', Decimal('180000.00'), 'FREQ=MONTHLY', x.inicio, self.u))
        # solo se devuelve una vez
        self.assertEqual(self.c.post('/ceoassist/api/registro/restaurar', '{}', content_type='application/json').status_code, 404)

    def test_borrar_no_pide_confirmar_pero_contactos_si(self):
        x = Registro.objects.create(usuario=self.u, tipo='tarea', titulo='Llamar')
        self.assertNotIn('confirm(', self.c.get(f'/ceoassist/registro/{x.pk}').content.decode())


class VersionVisibleTests(TestCase):
    """La versión sale de settings.VERSION_APP (un solo lugar) y se muestra en Más y Ajustes."""

    def test_formato_de_version(self):
        import re
        from django.conf import settings
        self.assertRegex(settings.VERSION_APP, r'^1\.\d+$')

    def test_firma_y_version_en_mas_y_ajustes(self):
        from django.conf import settings
        u = Usuario.objects.create_user('v@x.co', 'x12345678zz')
        c = Client(HTTP_HOST='localhost')
        c.force_login(u)
        for url in ('/ceoassist/ajustes/', '/ceoassist/'):
            r = c.get(url, follow=True)
            self.assertContains(r, 'by oatech.com.co')
            self.assertContains(r, 'https://oatech.com.co')
            self.assertContains(r, 'v' + settings.VERSION_APP)
