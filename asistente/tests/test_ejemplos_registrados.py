"""Regla: todo texto de ejemplo que la app le muestra a la persona tiene que funcionar tal cual.
1) Cada ejemplo registrado (ejemplos_registrados.py) pasa por el mismo camino que lo dictado y produce la acción que promete.
2) Cada ejemplo que aparece en una pantalla (barra, chips, frases de ayuda) está registrado: si agregas uno nuevo y no lo registras, falla."""
import glob
import html
import os
import re
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from asistente.motor_frases import entender
from organizar.forms import leer as leer_monto
from organizar.models import Bolsillo, ItemLista, Lista, Viaje

from .ejemplos_registrados import AHORA, CUADROS, MONTOS_DE_FORMULARIO, REGISTRO


def _norm(s):
    return ' '.join(html.unescape(s).replace('“', '').replace('”', '').replace('«', '').replace('»', '').split()).casefold().strip(' .')


@override_settings(GROQ_API_KEY='prueba')
class EjemplosRegistrados(TestCase):
    def setUp(self):
        for destino in ('motor.ia.json_de', 'motor.ia._groq', 'motor.saber.titulares', 'motor.saber.wikipedia'):
            p = mock.patch(destino, side_effect=RuntimeError('IA bloqueada'))
            p.start()
            self.addCleanup(p.stop)
        U = get_user_model()
        self.u = U.objects.create_user('normal', password='x12345678zz')
        self.limpio = U.objects.create_user('limpio', password='x12345678zz')
        self.mercado = Lista.objects.create(usuario=self.u, nombre='Mercado')
        self.regalos_l = Lista.objects.create(usuario=self.u, nombre='Regalos de Navidad')
        self.cenas = Bolsillo.objects.create(usuario=self.u, nombre='Cenas', presupuesto=1000000)
        self.regalos = Bolsillo.objects.create(usuario=self.u, nombre='Regalos', presupuesto=1000000)
        self.viaje = Viaje.objects.create(usuario=self.u, destino='Cartagena')

    # ---------- 1) cada ejemplo hace lo que promete ----------
    def test_cada_ejemplo_registrado_funciona_tal_cual(self):
        for e in REGISTRO:
            with self.subTest(seccion=e['seccion'], ejemplo=e['texto']):
                u = self.limpio if e['usuario'] == 'limpio' else self.u
                pista = e['pista'].format(regalos_l=self.regalos_l.pk)
                r = entender(u, e['texto'], AHORA, pista=pista)
                self.assertEqual(r['accion'], e['accion'], f'{e["texto"]}: {r}')
                x = e['esperado']
                if e['accion'] == 'crear':
                    b = r['borradores'][0]
                    self.assertFalse(b.get('pregunta'), f'{e["texto"]}: el ejemplo no debe dejar preguntas: {b.get("pregunta")}')
                    if 'tipo' in x:
                        self.assertEqual(b['tipo'], x['tipo'])
                    if 'titulo' in x:
                        self.assertIn(x['titulo'], b['titulo'].casefold())
                    if 'fecha' in x:
                        self.assertEqual(b['fecha'], x['fecha'])
                    if 'hora' in x:
                        self.assertEqual(b['hora'], x['hora'])
                    if 'monto' in x:
                        self.assertEqual(Decimal(str(b['monto'])), Decimal(x['monto']))
                    if 'rep' in x:
                        self.assertIn(x['rep'], b.get('repeticion') or '')
                    if 'bolsillo' in x:
                        self.assertEqual(b.get('bolsillo'), Bolsillo.objects.get(usuario=u, nombre=x['bolsillo']).id)
                elif e['accion'] == 'lista':
                    self.assertEqual(r['lista']['nombre'].casefold(), x['lista'].casefold())
                    self.assertEqual([i['nombre'].casefold() for i in r['items']], [i.casefold() for i in x['items']])
                elif e['accion'] == 'viaje':
                    v = r['viaje']
                    self.assertEqual(v['destino'], x['destino'])
                    self.assertEqual(v['ida'], x.get('ida'))
                    self.assertEqual(v['vuelta'], x.get('vuelta'))
                    self.assertEqual(v['presupuesto'], x.get('presupuesto'))
                elif e['accion'] == 'fondo':
                    self.assertEqual(r['fondo']['nombre'], x['nombre'])
                    self.assertEqual(r['fondo']['presupuesto'], x['presupuesto'])
                elif e['accion'] == 'menu':
                    self.assertEqual([(c['dia'], c['comida'], c['plato']) for c in r['menu']['casillas']], x['menu'])
                    self.assertTrue(all(c['semana'] == '2026-12-14' for c in r['menu']['casillas']))
                elif e['accion'] == 'consultar':
                    self.assertTrue(r.get('respuesta'))
                    self.assertFalse(r.get('sin_datos'), r)

    def test_los_cuadros_que_no_son_la_barra(self):
        self.client.force_login(self.u)
        for nombre, (texto, producto) in CUADROS.items():
            with self.subTest(cuadro=nombre):
                self.client.post('/ceoassist/mercado/lista/agregar', {'texto': texto})
                self.assertTrue(ItemLista.objects.filter(lista=self.mercado, nombre__icontains=producto).exists(), nombre)
        for texto, valor in MONTOS_DE_FORMULARIO.items():
            with self.subTest(monto=texto):
                self.assertEqual(leer_monto(texto), Decimal(valor))

    # ---------- 2) todo ejemplo que se ve en pantalla está registrado ----------
    def _visibles(self):
        """Los ejemplos tal como salen en las pantallas: barra (data-ejemplos), chips (data-ejemplo) y el contenido de las pantallas con ejemplos."""
        self.client.force_login(self.u)
        rutas = ['/', '/agenda/', '/tareas/', '/pagos/', '/cumpleanos/', '/bienestar/', '/memoria/', '/viajes/', f'/viajes/{self.viaje.pk}', '/finanzas/fondos/',
                 f'/finanzas/fondos/{self.regalos.pk}', '/finanzas/listas/', f'/finanzas/listas/{self.regalos_l.pk}', '/mercado/', '/mercado/lista/',
                 '/mercado/menu/', '/descubrimientos/', '/archivo/']
        plantillas, vistos = set(), {}
        for ruta in rutas:
            res = self.client.get('/ceoassist' + ruta)
            self.assertEqual(res.status_code, 200, ruta)
            plantillas.update(t.name for t in res.templates if t.name)
            doc = res.content.decode()
            for m in re.finditer(r'data-ejemplos="([^"]*)"', doc):
                for x in html.unescape(m.group(1)).split('|'):
                    if x.strip():
                        vistos.setdefault(_norm(x), f'barra de {ruta}')
            for m in re.finditer(r'data-ejemplo="([^"]*)"', doc):
                vistos.setdefault(_norm(m.group(1)), f'chip de {ruta}')
        return plantillas, vistos

    def test_todo_ejemplo_visible_esta_registrado(self):
        _, vistos = self._visibles()
        registrados = {_norm(e['texto']) for e in REGISTRO}
        faltan = {t: d for t, d in vistos.items() if t not in registrados}
        self.assertFalse(faltan, f'Ejemplos que se ven en pantalla y no están en ejemplos_registrados.py: {faltan}')

    def test_toda_plantilla_con_ejemplos_se_revisa(self):
        plantillas, _ = self._visibles()
        con_ejemplos = {os.path.relpath(p, os.path.join(settings.BASE_DIR, 'templates')) for p in glob.glob(os.path.join(settings.BASE_DIR, 'templates/**/*.html'), recursive=True)
                        if re.search(r'\{% block ejemplos %\}[^{]', open(p, encoding='utf-8').read())}
        self.assertFalse(con_ejemplos - plantillas, f'Plantillas con ejemplos que este test no abre: {con_ejemplos - plantillas}. Agrega su ruta a _visibles().')

    def test_frases_de_ayuda_entre_comillas_estan_registradas(self):
        """«Dime “…”», «Prueba: “…”», «por ejemplo “…”» en plantillas y respuestas: si tienen texto literal, están registradas."""
        patron = re.compile(r'(?:\b[Dd]ime|\b[Dd]icta|\b[Pp]rueba:?|por ejemplo,?|dímelo en Mi asistente:)\s*(?:por ejemplo,?\s*)?[“«]([^”»]+)[”»]')
        raiz = str(settings.BASE_DIR)
        archivos = glob.glob(raiz + '/templates/**/*.html', recursive=True) + glob.glob(raiz + '/asistente/*.py') + glob.glob(raiz + '/organizar/*.py')
        registrados = {_norm(e['texto']) for e in REGISTRO}
        faltan = {}
        for a in archivos:
            for m in patron.finditer(open(a, encoding='utf-8').read()):
                t = m.group(1)
                if any(c in t for c in '…{}') or t.startswith('http') or len(t.split()) < 3:
                    continue  # moldes con huecos («agrega … a la lista») y nombres sueltos («Regalos») no son frases para dictar
                if _norm(t) not in registrados:
                    faltan[t] = os.path.relpath(a, raiz)
        self.assertFalse(faltan, f'Frases de ayuda sin registrar en ejemplos_registrados.py: {faltan}')
