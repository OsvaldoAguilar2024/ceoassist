import json
from unittest import mock

from django.test import Client, TestCase, override_settings

from cuentas.models import Usuario
from motor import analitica


@override_settings(POSTHOG_KEY='phc_prueba', POSTHOG_HOST='https://ph.test')
class Analitica(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('secreto@correo.co', 'x12345678zz', nombre='Anabela')
        self.c = Client(HTTP_HOST='localhost')
        self.c.force_login(self.u)
        p = mock.patch.object(analitica, '_enviar', side_effect=lambda cuerpo: self.enviados.append(cuerpo))
        self.enviados = []
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(analitica, '_cola')
        q.start().submit.side_effect = lambda f, *a: f(*a)
        self.addCleanup(q.stop)

    def nombres(self):
        return [e['event'] for e in self.enviados]

    def test_pantalla_y_nada_personal(self):
        self.c.get('/ceoassist/')
        self.assertIn('pantalla_abierta', self.nombres())
        todo = json.dumps(self.enviados)
        for secreto in ('secreto@correo.co', 'Anabela', 'x12345678zz'):
            self.assertNotIn(secreto, todo)
        e = self.enviados[0]
        self.assertEqual(e['properties']['version_app'], analitica.settings.VERSION_APP)
        self.assertNotEqual(e['distinct_id'], str(self.u.pk))

    def test_guardar_gasto_no_manda_el_texto(self):
        r = self.c.post('/ceoassist/api/guardar', json.dumps({'borradores': [{'tipo': 'pago', 'titulo': 'Medicina de mamá', 'monto': 90000, 'fecha': '2026-12-20'}]}), content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertIn('dictado_guardado', self.nombres())
        self.assertIn('gasto_guardado', self.nombres())
        todo = json.dumps(self.enviados)
        self.assertNotIn('Medicina', todo)
        self.assertNotIn('90000', todo)

    def test_instalacion_y_nombres_ajenos(self):
        self.c.post('/ceoassist/api/evento', json.dumps({'nombre': 'instalacion'}), content_type='application/json')
        self.c.post('/ceoassist/api/evento', json.dumps({'nombre': 'otra_cosa'}), content_type='application/json')
        self.assertEqual(self.nombres(), ['instalacion'])

    def test_sin_clave_no_envia_nada(self):
        with override_settings(POSTHOG_KEY=''):
            self.c.get('/ceoassist/')
        self.assertEqual(self.enviados, [])


class SentryLimpio(TestCase):
    def test_limpia_cuerpo_usuario_y_variables(self):
        e = {'request': {'data': {'texto': 'gasté 90000'}, 'cookies': 'x', 'headers': {'a': 'b'}, 'url': 'https://x/y'}, 'user': {'email': 'a@b.co'},
             'breadcrumbs': [1], 'exception': {'values': [{'value': 'falló con ana@x.co', 'stacktrace': {'frames': [{'vars': {'t': 'dictado'}}]}}]}}
        s = analitica.limpiar_evento(e)
        t = json.dumps(s)
        for malo in ('gasté', 'a@b.co', 'ana@x.co', 'dictado'):
            self.assertNotIn(malo, t)


class ProbarSentry(TestCase):
    def test_solo_equipo_y_responde_estado(self):
        u = Usuario.objects.create_user('a@x.co', 'x12345678zz')
        c = Client(HTTP_HOST='localhost')
        c.force_login(u)
        self.assertEqual(c.get('/ceoassist/equipo/probar-sentry').status_code, 302)
        u.is_staff = True
        u.save()
        r = c.get('/ceoassist/equipo/probar-sentry')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()['sentry_activo'])
