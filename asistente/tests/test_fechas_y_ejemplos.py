"""1) Un día guardado "todo el día" se ve el MISMO día (sin desfase de un día por zona horaria), de noche también y en varias zonas.
2) Cada pantalla muestra ejemplos de cómo hablarle en la barra, y cada ejemplo se entiende bien (si da Enter vacío se usa uno)."""
import json
import re
from datetime import datetime, timezone as utc
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from asistente.motor_frases import entender
from organizar.agenda import ocurrencias, rango_dias
from organizar.models import Registro

ZONAS = ['America/Bogota', 'America/Mexico_City', 'America/Lima', 'America/Argentina/Buenos_Aires', 'Europe/Madrid']
# Un domingo 6 de junio de 2027: el día de Amparito
FRASES = [
    ('el cumpleaños de Amparito el 6 de junio', 'cumpleanos', '2027-06-06'),
    ('pagar la tarjeta de crédito el 6 de junio', 'pago', '2027-06-06'),
    ('paga el arriendo el 6 de junio por 2 millones', 'pago', '2027-06-06'),
    ('reunión con Carlos el 6 de junio', 'cita', '2027-06-06'),
]


@override_settings(GROQ_API_KEY='prueba')
class SinDesfaseDeDia(TestCase):
    def setUp(self):
        for destino in ('motor.ia.json_de', 'motor.ia._groq'):
            p = mock.patch(destino, side_effect=RuntimeError('IA bloqueada'))
            p.start()
            self.addCleanup(p.stop)

    def _probar(self, zona, ahora_utc):
        u = get_user_model().objects.create_user(f'{zona.replace("/", "_")}{ahora_utc.hour}@x.co', 'x12345678zz')
        u.zona_horaria = zona
        u.save()
        self.client.force_login(u)
        for frase, tipo, esperado in FRASES:
            r = entender(u, frase, ahora_utc)
            b = r['borradores'][0]
            self.assertEqual(b['fecha'], esperado, f'{zona} · {frase}')
            res = self.client.post('/ceoassist/api/guardar', json.dumps({'borradores': [b]}), content_type='application/json')
            self.assertEqual(res.status_code, 200, res.content)
        reg = Registro.objects.filter(usuario=u)
        self.assertEqual(reg.count(), len(FRASES))
        ini, fin = rango_dias(u, datetime(2027, 5, 30).date(), 20)
        vistos = {x['fecha'].isoformat() for x in ocurrencias(u, ini, fin)}
        self.assertEqual(vistos, {'2027-06-06'}, f'{zona}: el día se corrió')
        for x in ocurrencias(u, ini, fin):
            self.assertIn('domingo 6 de junio', x['fecha_texto'], zona)

    def test_en_cada_zona_a_cualquier_hora(self):
        # 3:30 a. m. UTC es la noche anterior en América y la madrugada en España: los casos donde el día se suele correr
        for zona in ZONAS:
            for hora in (3, 12, 23):
                with self.subTest(zona=zona, hora=hora):
                    self._probar(zona, datetime(2027, 5, 30, hora, 30, tzinfo=utc.utc))

    def test_la_lista_dice_el_mismo_dia(self):
        u = get_user_model().objects.create_user('lista@x.co', 'x12345678zz')
        self.client.force_login(u)
        b = entender(u, 'el cumpleaños de Amparito el 6 de junio', datetime(2026, 12, 3, 3, 30, tzinfo=utc.utc))['borradores'][0]
        self.client.post('/ceoassist/api/guardar', json.dumps({'borradores': [b]}), content_type='application/json')
        html = self.client.get('/ceoassist/cumpleanos/').content.decode()
        self.assertIn('Domingo 6 de junio de 2027', html)
        self.assertNotIn('7 de junio', html)


@override_settings(GROQ_API_KEY='prueba')
class EjemplosEnLaBarra(TestCase):
    PANTALLAS = {'/': None, '/agenda/': {'cita', 'tarea'}, '/tareas/': {'tarea', 'cita', 'pago'}, '/pagos/': {'pago'}, '/cumpleanos/': {'cumpleanos'},
                 '/bienestar/': {'medicamento'}, '/memoria/': {'dato', 'contacto'}}

    def setUp(self):
        for destino in ('motor.ia.json_de', 'motor.ia._groq', 'motor.saber.titulares', 'motor.saber.wikipedia'):
            p = mock.patch(destino, side_effect=RuntimeError('IA bloqueada'))
            p.start()
            self.addCleanup(p.stop)
        self.u = get_user_model().objects.create_user('ej@x.co', 'x12345678zz')
        self.client.force_login(self.u)

    def _ejemplos(self, ruta):
        html = self.client.get('/ceoassist' + ruta).content.decode()
        m = re.search(r'id="frase"[^>]*data-ejemplos="([^"]*)"', html)
        self.assertIsNotNone(m, f'{ruta} no tiene ejemplos en la barra')
        return [e for e in m.group(1).replace('&amp;', '&').split('|') if e]

    def test_cada_pantalla_muestra_ejemplos_cortos(self):
        for ruta in self.PANTALLAS:
            with self.subTest(ruta=ruta):
                ejs = self._ejemplos(ruta)
                self.assertGreaterEqual(len(ejs), 2, ruta)
                for e in ejs:
                    # Con letra grande no deben cortarse: el primero, sobre todo
                    self.assertLessEqual(len(e), 36, e)

    def test_cada_ejemplo_se_entiende_y_es_del_tipo_de_su_pantalla(self):
        ahora = datetime(2026, 11, 26, 19, 30, tzinfo=utc.utc)
        for ruta, tipos in self.PANTALLAS.items():
            for e in self._ejemplos(ruta):
                with self.subTest(ruta=ruta, ejemplo=e):
                    r = entender(self.u, e, ahora)
                    self.assertEqual(r['accion'], 'crear', f'{e}: {r}')
                    b = r['borradores'][0]
                    if r['accion'] == 'consultar' and r.get('existente'):
                        continue
                    if tipos:
                        self.assertIn(b['tipo'], tipos, f'{e} → {b["tipo"]}')
                    self.assertTrue(b['titulo'] and not re.match(r'^(pagar|llamar)\w*$', b['titulo'].lower()), b['titulo'])
                    # Sin pregunta pendiente: el ejemplo lleva todo lo que hace falta
                    self.assertFalse(b.get('pregunta'), f'{e}: pregunta {b.get("pregunta")}')

    def test_descubrir_no_usa_ejemplo_por_defecto(self):
        html = self.client.get('/ceoassist/descubrimientos/').content.decode()
        self.assertNotIn('data-ejemplos="Pega', html)
