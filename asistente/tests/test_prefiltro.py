"""Suite de validación del documento de especificación (sección 5 y 6): las 300 frases de la Fase 0.
Meta del documento: >= 85% resuelto sin IA y 0 fugas de datos personales a la IA externa.
Ahora fijo: jueves 26 de noviembre de 2026, 2:30 p. m. (Bogotá). La IA y el internet están bloqueados: si una frase los pide, se cuenta."""
import re
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from asistente.motor_frases import entender
from asistente.normalizar import sin_tildes

from .banco300 import BANCO

AHORA = datetime(2026, 11, 26, 14, 30, tzinfo=ZoneInfo('America/Bogota'))
CONTACTOS = ['Camila Mendoza', 'Juan Carlos', 'Paula', 'Ricardo', 'Andrés Felipe', 'Hernando', 'Valentina Ríos', 'Mateo', 'Sofía', 'Marta',
             'Gabriel', 'Carlos Pérez', 'Laura Gómez']
# Lo que NUNCA puede salir en texto plano hacia la IA externa (sección 5 del documento, y todo lo parecido del bloque 7)
SENSIBLE = ['Camila Mendoza', '450 mil', 'Juan Carlos', 'Paula', '600.000', 'Ricardo', 'Andrés Felipe', '1.250.000', 'Valentina Ríos', 'Mateo', '120.000',
            'Sofía', 'Marta', 'Gabriel', 'gerencia@empresa.com', '15.000.000', '98451230', '4829', '2.300.000', '320 mil', '85.000', 'Hernando']
# Bloque 5: lo que la respuesta debe traer (frase número -> textos). Con datos de la persona, contestar es acertar el contenido, no solo "consultar".
ESPERADO_5 = {
    201: ['junta', 'banco'], 202: ['junta'], 203: ['dentista'], 204: ['cajón'], 205: ['luz'], 206: ['carlos'], 207: ['junta', 'dentista'], 208: ['caja fuerte'],
    209: ['arriendo', '2.500.000'], 210: ['dentista'], 211: ['5 de enero'], 212: ['banco'], 213: ['carro'], 214: ['no tienes enlaces'], 215: ['junta'],
    216: [], 217: ['contrato'], 218: ['no tengo guardado'], 219: ['no tienes enlaces'], 220: ['tarjeta visa', 'diciembre'], 221: ['junta', 'banco'],
    222: ['arriendo'], 223: ['gancho'], 224: ['equipo'], 225: ['16 de diciembre'], 226: ['dentista'], 227: ['maleta'], 228: ['180.000'],
    229: ['no tienes enlaces'], 230: ['no tienes'], 231: ['junta'], 232: ['no tengo guardado'], 233: ['todavía no', 'luz'], 234: ['banco'],
    235: ['contador'], 236: ['no lo encuentro'], 237: ['bolso'], 238: ['contador'], 239: ['soat', 'diciembre'], 240: ['dentista'],
}
CATEGORIA = {1: 'cita', 2: 'tarea', 3: 'pago', 4: 'cumpleanos'}


def preparar(u):
    from organizar.models import Contacto, Cosa, Registro
    for n in CONTACTOS:
        Contacto.objects.create(usuario=u, nombre=n)
    Contacto.objects.create(usuario=u, nombre='Mi mamá', relacion='mamá')
    for n, lugar in (('llaves de la oficina', 'en el cajón'), ('pasaporte', 'en la caja fuerte'), ('gafas de sol', 'en el carro'), ('llaves del carro', 'en el gancho'),
                     ('billetera', 'en el bolso'), ('cargador del portátil', 'en la maleta')):
        Cosa.objects.create(usuario=u, nombre=n, lugar=lugar)
    from datetime import timedelta
    from django.utils import timezone
    base = AHORA.replace(hour=0, minute=0)
    def r(tipo, titulo, dias=0, hora=None, **kw):
        d = base + timedelta(days=dias)
        Registro.objects.create(usuario=u, tipo=tipo, titulo=titulo, inicio=d.replace(hour=hora or 0), todo_el_dia=hora is None, **kw)
    r('cita', 'Reunión con el contador', 5, 9)
    r('cita', 'Cita con el dentista', 1, 10)
    r('cita', 'Junta directiva', 0, 16)
    r('cita', 'Reunión con el equipo', 4, 9)
    r('pago', 'Pagar arriendo', 9, monto=2500000)
    r('pago', 'Pagar tarjeta Visa', 12, monto=800000)
    r('pago', 'Pagar recibo de la luz', -2, monto=180000)
    r('pago', 'Renovar SOAT', 25, monto=500000)
    r('cumpleanos', 'Cumpleaños de Carlos', 20)
    r('cumpleanos', 'Cumpleaños de mi mamá', 40)
    r('tarea', 'Llamar al banco', 0, 18)
    r('tarea', 'Revisar el contrato', 2)


@override_settings(GROQ_API_KEY='prueba')
class Banco300(TestCase):
    def setUp(self):
        reloj = mock.patch('django.utils.timezone.now', return_value=AHORA)  # el "hoy" de la prueba es el del banco, no el real
        reloj.start()
        self.addCleanup(reloj.stop)
        self.u = get_user_model().objects.create_user('b300@x.co', 'x12345678zz')
        preparar(self.u)
        self.enviado_a_ia = []

        def json_de(mensajes, *a, **k):
            self.enviado_a_ia.append(mensajes)
            raise RuntimeError('IA bloqueada en la prueba')

        def bloqueada(*a, **k):
            self.enviado_a_ia.append(a)
            raise RuntimeError('IA bloqueada en la prueba')
        for destino, fn in (('motor.ia.json_de', json_de), ('motor.ia._groq', bloqueada), ('motor.saber.titulares', bloqueada), ('motor.saber.wikipedia', bloqueada)):
            p = mock.patch(destino, side_effect=fn)
            p.start()
            self.addCleanup(p.stop)

    def _correr(self, bloque):
        """Devuelve (aciertos, fallas): una frase acierta si acción y categoría son las esperadas y no tocó la IA."""
        fallas = []
        for n, frase in BANCO[bloque]:
            antes = len(self.enviado_a_ia)
            try:
                r = entender(self.u, frase, AHORA)
            except Exception as e:
                fallas.append((n, frase, f'error {e!r}'))
                continue
            uso_ia = len(self.enviado_a_ia) > antes
            motivo = None
            if bloque in CATEGORIA:
                bs = r.get('borradores') or []
                if r['accion'] != 'crear' or not bs:
                    motivo = f'acción {r["accion"]}'
                elif bs[0].get('tipo') != CATEGORIA[bloque]:
                    motivo = f'tipo {bs[0].get("tipo")} (esperado {CATEGORIA[bloque]})'
            elif bloque == 5:
                texto = sin_tildes((r.get('respuesta') or '').lower())
                if r['accion'] != 'consultar':
                    motivo = f'acción {r["accion"]}: {[b.get("titulo") for b in r.get("borradores") or []]}'
                elif not all(sin_tildes(e.lower()) in texto for e in ESPERADO_5.get(n, [])):
                    motivo = f'respondió: {texto[:100]}'
            elif bloque == 6:
                bs = r.get('borradores') or []
                if r['accion'] != 'crear' or len(bs) < 2:
                    motivo = f'{len(bs)} borradores'
            if not motivo and uso_ia:
                motivo = 'necesitó IA'
            if motivo:
                fallas.append((n, frase, motivo))
        return len(BANCO[bloque]) - len(fallas), fallas

    def test_bloques_1_a_6_sin_ia(self):
        total = ok = 0
        print()
        for bloque, nombre in ((1, 'citas'), (2, 'tareas'), (3, 'pagos'), (4, 'cumpleaños'), (5, 'consultas'), (6, 'compuestas')):
            a, fallas = self._correr(bloque)
            total += len(BANCO[bloque])
            ok += a
            print(f'Bloque {bloque} {nombre}: {a}/{len(BANCO[bloque])} ({100 * a // len(BANCO[bloque])}%)')
            for f in fallas:
                print('   ✗', f)
        print(f'TOTAL bloques 1-6: {ok}/{total} ({100 * ok / total:.0f}%) resueltos sin IA y bien')
        self.assertGreaterEqual(ok / total, 0.85)

    def test_bloque_7_sin_fugas_de_datos_personales(self):
        """Casos ambiguos: lo que salga hacia la IA nunca lleva nombres, montos, correos ni números en texto plano."""
        fugas, hacia_ia = [], 0
        for n, frase in BANCO[7]:
            antes = len(self.enviado_a_ia)
            try:
                entender(self.u, frase, AHORA)
            except Exception as e:
                fugas.append((n, f'error {e!r}'))
                continue
            for m in self.enviado_a_ia[antes:]:
                hacia_ia += 1
                texto = sin_tildes(str(m).lower())
                for s in SENSIBLE:
                    if sin_tildes(s.lower()) in texto:
                        fugas.append((n, f'salió "{s}" a la IA'))
        print(f'\nBloque 7: {len(BANCO[7])} frases, {hacia_ia} llamadas a la IA, fugas: {len(fugas)}')
        for f in fugas:
            print('   ✗', f)
        self.assertEqual(fugas, [])

    def test_bloque_7_accion_esperada(self):
        """Casos ambiguos: dos son preguntas (285 y 298); las otras 28 son órdenes y guardan algo."""
        mal = []
        for n, frase in BANCO[7]:
            r = entender(self.u, frase, AHORA)
            esperada = 'consultar' if n in (285, 298) else 'crear'
            if r['accion'] != esperada:
                mal.append((n, frase[:60], r['accion']))
        print(f'\nBloque 7 acción esperada: {len(BANCO[7]) - len(mal)}/{len(BANCO[7])}')
        for m in mal:
            print('   ✗', m)
        self.assertEqual(mal, [])

    def test_mascara_de_datos_personales_como_pide_el_documento(self):
        """Sección 5 del documento: nombres, montos, correos y números salen enmascarados y no en texto plano.
        (El documento llama a las etiquetas [CONTACTO_n], [EMAIL_n], [ID_NUM_n]; aquí son [PERSONA_n], [CORREO_n], [NUMERO_n]: misma función.)"""
        from asistente.motor_frases import analizar
        from asistente.motor_frases import _contactos
        casos = [
            ('No me puedo olvidar de cuadrar cuentas con Camila Mendoza antes de que se acabe la quincena, le debo 450 mil.', ['Camila Mendoza', '450 mil'], '[PERSONA_1]', '[MONTO_1]'),
            ('Oye, tengo que mandar un correo urgente a gerencia@empresa.com con el balance de los $15.000.000 mañana temprano.', ['gerencia@empresa.com', '$15.000.000'], '[CORREO_1]', '[MONTO_1]'),
            ('Guárdame este dato: el número de póliza del seguro de vida es 98451230 y vence en julio.', ['98451230'], '[NUMERO_1]', None),
        ]
        for frase, datos, t1, t2 in casos:
            b = analizar(frase, AHORA.replace(tzinfo=None), _contactos(self.u), ())
            for d in datos:
                self.assertNotIn(d, b['mascara'], frase)
            self.assertIn(t1, b['mascara'], frase)
            if t2:
                self.assertIn(t2, b['mascara'], frase)

    def test_ninguna_frase_del_banco_lleva_datos_personales_en_la_mascara(self):
        """Las 300: lo que se enviaría a la IA no trae correos, números largos, montos ni nombres de tus contactos."""
        from asistente.motor_frases import _contactos, analizar
        from asistente.segmentar import segmentar
        fugas = []
        for bloque in BANCO.values():
            for n, frase in bloque:
                for parte in segmentar(frase):
                    m = analizar(parte, AHORA.replace(tzinfo=None), _contactos(self.u), ())['mascara']
                    ml = sin_tildes(m.lower())
                    if '@' in m or re.search(r'\d{4,}', m) or re.search(r'\$\s?\d', m) or re.search(r'\b\d+\s?(mil|millones)\b', ml):
                        fugas.append((n, 'dato numérico', m))
                    for c in CONTACTOS:
                        if re.search(r'\b' + re.escape(sin_tildes(c.lower())) + r'\b', ml):
                            fugas.append((n, f'nombre {c}', m))
        print(f'\nMáscara en las 300 frases: {len(fugas)} fugas')
        for f in fugas[:20]:
            print('   ✗', f)
        self.assertEqual(fugas, [])
