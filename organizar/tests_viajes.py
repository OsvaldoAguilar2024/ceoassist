import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

from django.test import Client, TestCase
from django.utils import timezone

from asistente.motor_frases import entender
from cuentas.models import Usuario

from . import viajes as srv
from .models import Registro, Viaje

HOY = datetime(2026, 12, 10, 9, 0)


def voz(u, frase):
    return entender(u, frase, ahora=timezone.make_aware(HOY, timezone.get_current_timezone()))


class ViajesPorVoz(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('a', password='x')

    def viaje(self, frase):
        r = entender(self.u, frase)
        self.assertEqual(r['accion'], 'viaje', (frase, r))
        return r['viaje']

    def test_destino_y_fecha(self):
        with mock.patch('django.utils.timezone.now', return_value=timezone.make_aware(HOY)):
            v = self.viaje('Quiero viajar a Cartagena el 20 de diciembre')
        self.assertEqual((v['destino'], v['ida'], v['vuelta']), ('Cartagena', '2026-12-20', None))

    def test_rango_y_presupuesto(self):
        with mock.patch('django.utils.timezone.now', return_value=timezone.make_aware(HOY)):
            v = self.viaje('Viaje a Madrid del 5 al 12 de marzo, presupuesto 8 millones')
        self.assertEqual((v['destino'], v['ida'], v['vuelta'], v['presupuesto']), ('Madrid', '2027-03-05', '2027-03-12', '8000000'))

    def test_destino_de_dos_palabras_sin_fecha(self):
        v = self.viaje('vamos a viajar a Buenos Aires con presupuesto de 12.000.000')
        self.assertEqual((v['destino'], v['ida'], v['presupuesto']), ('Buenos Aires', None, '12000000'))

    def test_no_son_viajes(self):
        for f in ['Pagar el tiquete del viaje a Madrid por 2 millones', '¿Cuándo es mi viaje a Madrid?', 'Cuándo viajo a Madrid', 'Recuérdame comprar maleta para el viaje a Cali',
                  'Llamar a mi hermano el viernes', 'Tengo cita con el dentista mañana']:
            self.assertNotEqual(entender(self.u, f).get('accion'), 'viaje', f)


class ViajesApp(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('b', password='x')
        self.c = Client()
        self.c.force_login(self.u)
        self.hoy = srv.hoy_de(self.u)

    def test_crear_pone_salida_y_regreso_en_la_agenda(self):
        v = srv.crear(self.u, 'Roma', self.hoy + timedelta(days=100), self.hoy + timedelta(days=110), Decimal(5000000))
        self.assertEqual(sorted(v.registros.values_list('titulo', flat=True)), ['Regreso de Roma', 'Salida a Roma'])
        v.ida = self.hoy + timedelta(days=90)
        v.vuelta = None
        v.save()
        srv.sincronizar_fechas(v)
        self.assertEqual(list(v.registros.values_list('titulo', flat=True)), ['Salida a Roma'])
        self.assertEqual(v.registros.get().inicio.date(), v.ida)

    def test_lista_sugerida_con_fechas_y_sin_repetir(self):
        v = srv.crear(self.u, 'Roma', self.hoy + timedelta(days=100))
        n = srv.agregar_sugeridas(v, 'exterior')
        self.assertEqual(n, len(srv.EXTERIOR))
        visa = v.registros.get(titulo__startswith='Tramitar la visa')
        self.assertEqual(timezone.localtime(visa.inicio, visa.usuario and __import__('organizar.models', fromlist=['zona']).zona(self.u)).date(), self.hoy + timedelta(days=25))
        self.assertEqual(srv.agregar_sugeridas(v, 'exterior'), 0)

    def test_viaje_cercano_deja_para_hoy_lo_que_ya_paso(self):
        v = srv.crear(self.u, 'Cali', self.hoy + timedelta(days=3))
        srv.agregar_sugeridas(v, 'nacional')
        r = v.registros.get(titulo='Comprar los tiquetes')
        self.assertEqual(timezone.localtime(r.inicio, __import__('organizar.models', fromlist=['zona']).zona(self.u)).date(), self.hoy)

    def test_sin_fecha_los_pendientes_quedan_sin_fecha(self):
        v = srv.crear(self.u, 'Miami')
        srv.agregar_sugeridas(v, 'nacional')
        self.assertFalse(v.registros.exclude(inicio=None).exists())

    def test_presupuesto_cuenta_pagos_hechos_y_por_pagar(self):
        v = srv.crear(self.u, 'Roma', presupuesto=Decimal(1000))
        a = srv.agregar_pendiente(v, 'Tiquete', None, Decimal(600), pago=True)
        srv.agregar_pendiente(v, 'Hotel', None, Decimal(300), pago=True)
        a.hecho_en = timezone.now()
        a.save()
        self.assertEqual((v.gastado, v.por_pagar, v.porcentaje, v.estado), (600, 300, 60, 'bien'))

    def test_pantallas_y_crear_desde_formulario(self):
        r = self.c.post('/ceoassist/viajes/', {'destino': 'Lima', 'ida': (self.hoy + timedelta(days=30)).isoformat(), 'vuelta': '', 'presupuesto': '4.000.000'})
        self.assertEqual(r.status_code, 302)
        v = Viaje.objects.get()
        self.assertEqual(v.presupuesto, 4000000)
        self.assertEqual(self.c.get('/ceoassist/viajes/').status_code, 200)
        self.assertContains(self.c.get('/ceoassist/viajes/'), 'Lima')
        self.c.post(f'/ceoassist/viajes/{v.pk}/sugeridas', {'clase': 'exterior'})
        self.c.post(f'/ceoassist/viajes/{v.pk}/agregar', {'titulo': 'Hotel', 'monto': '1.500.000', 'fecha': ''})
        p = self.c.get(f'/ceoassist/viajes/{v.pk}')
        self.assertContains(p, 'Tramitar la visa')
        self.assertContains(p, 'Hotel')
        self.assertEqual(v.registros.get(titulo='Hotel').tipo, 'pago')
        self.assertEqual(self.c.get('/ceoassist/').status_code, 200)

    def test_regreso_antes_de_salida_se_rechaza(self):
        r = self.c.post('/ceoassist/viajes/', {'destino': 'Lima', 'ida': '2027-02-10', 'vuelta': '2027-02-01'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Viaje.objects.exists())

    def test_borrar_quita_pendientes_y_conserva_pagos_hechos(self):
        v = srv.crear(self.u, 'Lima', self.hoy + timedelta(days=30))
        pago = srv.agregar_pendiente(v, 'Tiquete', None, Decimal(900), pago=True)
        pago.hecho_en = timezone.now()
        pago.save()
        srv.agregar_pendiente(v, 'Visa')
        self.c.post(f'/ceoassist/viajes/{v.pk}/accion', {'accion': 'borrar'})
        self.assertFalse(Viaje.objects.exists())
        self.assertEqual(list(Registro.objects.filter(usuario=self.u).values_list('titulo', flat=True)), ['Tiquete'])

    def test_otro_usuario_no_ve_mi_viaje(self):
        v = srv.crear(self.u, 'Lima')
        otro = Client()
        otro.force_login(Usuario.objects.create_user('c', password='x'))
        self.assertEqual(otro.get(f'/ceoassist/viajes/{v.pk}').status_code, 404)
        self.assertEqual(otro.post('/ceoassist/api/viaje', json.dumps({'destino': 'X'}), content_type='application/json').status_code, 200)
        self.assertEqual(Viaje.objects.filter(usuario=self.u).count(), 1)

    def test_api_viaje_crea_con_lista(self):
        r = self.c.post('/ceoassist/api/viaje', json.dumps({'destino': 'Cartagena', 'ida': (self.hoy + timedelta(days=20)).isoformat(), 'vuelta': None, 'presupuesto': '3000000', 'sugeridas': 'nacional'}),
                        content_type='application/json')
        self.assertEqual(r.status_code, 200)
        v = Viaje.objects.get()
        self.assertEqual(v.registros.count(), 1 + len(srv.NACIONAL))
