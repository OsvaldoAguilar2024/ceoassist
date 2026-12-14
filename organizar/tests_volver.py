from django.test import TestCase
from django.urls import reverse

from cuentas.models import Usuario
from .models import Lista


class BotonVolverTests(TestCase):
    def test_lista_usa_el_boton_volver_grande(self):
        u = Usuario.objects.create_user('v@x.co', 'x12345678zz', nombre='Vera')
        l = Lista.objects.create(usuario=u, nombre='Regalos')
        self.client.force_login(u)
        r = self.client.get(reverse('lista', args=[l.pk]))
        self.assertContains(r, 'class="boton-volver"')
        self.assertNotContains(r, '‹ Mis listas')
