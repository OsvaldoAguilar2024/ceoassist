from datetime import timedelta

from django.test import TestCase
from django.urls import reverse

from cuentas.models import Usuario
from .models import ItemLista, Lista
from .views import _hoy


class MercadoTests(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('m@x.co', 'x12345678zz', nombre='Mara')
        self.client.force_login(self.u)

    def test_entrada_y_botones_volver(self):
        r = self.client.get(reverse('mercado'))
        self.assertContains(r, 'Menú semanal')
        self.assertContains(r, 'Lista de mercado')
        self.assertContains(r, 'class="boton-volver"')
        self.assertContains(self.client.get(reverse('mercado_lista')), 'class="boton-volver"')
        self.assertContains(self.client.get(reverse('mercado_menu')), 'class="boton-volver"')

    def test_agregar_dictado_usa_la_lista_mercado_existente(self):
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        self.client.post(reverse('mercado_agregar'), {'texto': 'leche, huevos y 2 kilos de arroz'})
        self.assertEqual(Lista.objects.filter(usuario=self.u).count(), 1)
        self.assertEqual(sorted(l.items.values_list('nombre', flat=True)), ['Arroz', 'Huevos', 'Leche'])
        r = self.client.get(reverse('mercado_lista'))
        self.assertContains(r, 'Huevos')
        self.assertNotContains(r, 'precio')

    def test_guardar_proxima_semana_copia_pendientes(self):
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        ItemLista.objects.create(lista=l, nombre='Pollo')
        ItemLista.objects.create(lista=l, nombre='Arroz', comprado=True)
        self.client.post(reverse('mercado_guardar'))
        self.client.post(reverse('mercado_guardar'))  # repetir no duplica
        hoy = _hoy(self.u)
        sig = hoy - timedelta(days=hoy.weekday()) + timedelta(days=7)
        self.assertEqual(list(l.items.filter(semana=sig).values_list('nombre', flat=True)), ['Pollo'])

    def test_listas_muestra_mercado_primero_y_su_detalle_redirige(self):
        Lista.objects.create(usuario=self.u, nombre='Regalos')
        l = Lista.objects.create(usuario=self.u, nombre='Mercado')
        r = self.client.get(reverse('listas'))
        self.assertLess(r.content.decode().index('Mercado'), r.content.decode().index('Regalos'))
        self.assertRedirects(self.client.get(reverse('lista', args=[l.pk])), reverse('mercado_lista'))


class MercadoEnInicioTests(TestCase):
    def test_mercado_ocupa_el_lugar_de_viajes_y_viajes_va_al_final(self):
        u = Usuario.objects.create_user('i@x.co', 'x12345678zz', nombre='Ines')
        self.client.force_login(u)
        h = self.client.get(reverse('inicio')).content.decode()
        h = h[h.index('rejilla-tareas'):]
        orden = [h.index(t) for t in ('<b>Mis finanzas', '<b>Mercado', '<b>Medicamentos', '<b>Mis viajes')]
        self.assertEqual(orden, sorted(orden))
