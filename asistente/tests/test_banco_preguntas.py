"""Banco de frases habladas (sin "¿?"): lo que se pregunta sobre lo propio se CONSULTA y nunca crea un registro,
y lo que es una orden crea. Ahora fijo: jueves 26 de noviembre de 2026, 2:30 p. m. (Bogotá)."""
from datetime import datetime
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase

from asistente.motor_frases import entender
from asistente.normalizar import sin_tildes

BOG = ZoneInfo('America/Bogota')
AHORA = datetime(2026, 11, 26, 14, 30, tzinfo=BOG)

# (frase, [textos que debe traer la respuesta])
CONSULTAS = [
    # Hoy
    ('qué tengo hoy', ['junta']), ('qué tengo para hoy', ['junta']), ('tengo algo hoy', ['junta']), ('hoy tengo algo', ['junta']),
    ('hay algo hoy', ['junta']), ('qué hay para hoy', ['junta']), ('mi agenda de hoy', ['junta']), ('cómo está mi día', ['junta']),
    ('qué me toca hoy', ['junta']), ('tengo citas hoy', ['junta']), ('tengo reuniones hoy', ['junta']), ('mi día', ['junta']),
    ('hoy qué tengo', ['junta']), ('oye qué tengo hoy', ['junta']), ('dime qué tengo hoy', ['junta']), ('me puedes decir qué tengo hoy', ['junta']),
    ('debo pagar algo hoy', ['no tienes pagos']), ('hoy debo pagar algo', ['no tienes pagos']), ('tengo pagos hoy', ['no tienes pagos']),
    ('hay pagos hoy', ['no tienes pagos']), ('tengo que pagar algo hoy', ['no tienes pagos']),
    # Mañana
    ('qué tengo mañana', ['dentista', 'luz']), ('mañana qué tengo', ['dentista']), ('tengo algo mañana', ['dentista']),
    ('mañana tengo algo', ['dentista']), ('hay algo mañana', ['dentista']), ('qué hay mañana', ['dentista']), ('mi agenda de mañana', ['dentista']),
    ('qué me toca mañana', ['dentista']), ('tengo citas mañana', ['dentista']), ('mañana tengo citas', ['dentista']),
    ('mañana debo pagar algo', ['luz', '180.000']), ('debo pagar algo mañana', ['luz']), ('tengo que pagar algo mañana', ['luz']),
    ('tengo pagos mañana', ['luz']), ('mañana hay pagos', ['luz']), ('hay algo que pagar mañana', ['luz']), ('qué pagos tengo mañana', ['luz']),
    ('qué debo pagar mañana', ['luz']), ('mañana vence algo', ['luz']), ('qué vence mañana', ['luz']), ('oye mañana debo pagar algo', ['luz']),
    ('y mañana qué tengo', ['dentista']), ('qué tengo pasado mañana', ['laura']), ('hay algo pasado mañana', ['laura']),
    # Semana y mes
    ('qué tengo esta semana', ['dentista', 'equipo']), ('esta semana qué tengo', ['dentista']), ('tengo algo esta semana', ['dentista']),
    ('qué hay esta semana', ['dentista']), ('mi agenda de la semana', ['dentista']), ('resumen de la semana', ['dentista']),
    ('debo pagar algo esta semana', ['luz']), ('esta semana debo pagar algo', ['luz']), ('qué pagos tengo esta semana', ['luz']),
    ('tengo citas esta semana', ['dentista']), ('qué reuniones tengo esta semana', ['equipo']), ('qué tengo este mes', ['dentista']),
    ('qué pagos tengo este mes', ['luz']), ('cuánto debo este mes', ['270.000']), ('cuánto tengo que pagar este mes', ['270.000']),
    ('cuánto debo esta semana', ['180.000']), ('cuánto tengo que pagar esta semana', ['180.000']), ('cuánto debo pagar mañana', ['180.000']),
    ('cuánto debo', ['luz']), ('cuánto tengo que pagar', ['luz']),
    # Días concretos
    ('qué tengo el viernes', ['dentista']), ('el viernes qué tengo', ['dentista']), ('tengo citas el viernes', ['dentista']),
    ('tengo algo el viernes', ['dentista']), ('hay algo el viernes', ['dentista']), ('debo pagar algo el viernes', ['luz']),
    ('qué tengo el lunes', ['equipo']), ('tengo algo el lunes', ['equipo']), ('qué tengo el próximo lunes', ['equipo']),
    ('qué tengo el 30 de noviembre', ['equipo']), ('qué tengo el sábado', ['laura']), ('tengo algo el sábado', ['laura']),
    ('qué tengo el 15 de diciembre', ['tarjeta']), ('debo pagar algo el 15 de diciembre', ['tarjeta']),
    # Pagos y vencidos
    ('qué pagos tengo', ['luz', 'tarjeta']), ('mis pagos', ['luz']), ('qué debo pagar', ['luz']), ('qué tengo que pagar', ['luz']),
    ('debo pagar algo', ['luz']), ('tengo pagos pendientes', ['internet']), ('qué pagos están vencidos', ['internet']),
    ('qué pagos tengo vencidos', ['internet']), ('tengo pagos vencidos', ['internet']), ('tengo algo vencido', ['internet']),
    ('qué se me pasó pagar', ['internet']), ('qué me falta por pagar', ['internet']), ('qué me falta pagar', ['internet']),
    ('qué tengo atrasado', ['internet']), ('hay algo vencido', ['internet']), ('qué facturas tengo', ['luz']),
    # Medicamentos (se responden con lo guardado; no salen a la IA)
    ('qué medicamentos tomo hoy', ['losart']), ('qué pastillas me toca tomar hoy', ['losart']), ('tengo que tomar algo hoy', ['losart']),
    ('qué remedios tengo hoy', ['losart']), ('qué medicamentos tengo mañana', ['no tienes']),
    # Pendientes
    ('qué me falta hacer', ['contador']), ('qué me falta', ['contador']), ('qué pendientes tengo', ['contador']), ('tengo pendientes', ['contador']),
    ('mis pendientes', ['contador']), ('qué tareas tengo', ['contador']), ('qué tengo por hacer', ['contador']), ('hay algo pendiente', ['contador']),
    # Cumpleaños
    ('qué cumpleaños vienen', ['laura']), ('quién cumple años esta semana', ['laura']), ('quién cumple esta semana', ['laura']),
    ('hay algún cumpleaños esta semana', ['laura']), ('tengo algún cumpleaños esta semana', ['laura']), ('cuándo cumple Laura', ['28']),
    ('cuándo es el cumpleaños de Laura', ['28']), ('qué cumpleaños hay este mes', ['laura']), ('quién cumple mañana', ['no tienes']),
    # Cuándo / a qué hora
    ('cuándo es el dentista', ['dentista', 'mañana']), ('cuándo es la cita con el dentista', ['dentista']), ('cuándo es mi cita con el dentista', ['dentista']),
    ('cuándo tengo el dentista', ['dentista']), ('a qué hora es el dentista', ['10']), ('a qué hora es la junta', ['4']),
    ('cuándo es la junta', ['junta']), ('cuándo es la reunión con el equipo', ['equipo']), ('cuándo vence la luz', ['luz']),
    ('Mañana debo pagar algo?', ['luz']), ('¿Qué tengo hoy?', ['junta']), ('¿Tengo algo el viernes?', ['dentista']),
    ('cuándo pago la tarjeta', ['tarjeta']), ('cuándo es el pago de la tarjeta', ['tarjeta']), ('a qué hora es la reunión del lunes', ['equipo']),
]

# Órdenes: deben crear algo y no consultar
ORDENES = [
    'recuérdame pagar la luz mañana', 'pagar la luz el 15 por 180 mil', 'tengo que llamar al contador', 'debo pagar la tarjeta el 20',
    'cita con el dentista el jueves a las 3', 'el cumpleaños de mi mamá es el 15 de febrero', 'agenda reunión con Pedro el lunes a las 9',
    'llamar a Juan mañana', 'tengo cita con el médico el viernes a las 10', 'pagar el arriendo el 5 de cada mes', 'hay que renovar el soat el 3 de diciembre',
    'me toca pagar la luz el 15', 'anota que debo 50 mil a Pedro', 'tengo reunión con el banco mañana a las 8', 'pagar la tarjeta el 25 por 1 millón',
    'recuérdame llamar al médico', 'mañana pagar el internet', 'hay que llevar el carro al taller el sábado', 'tengo que pagar el predial antes del 30',
    'debo llamar a mi hermana el domingo', 'reunión con el equipo el próximo lunes a las 9 am', 'comprar regalo para Laura el viernes',
]


def _bloquear_internet():
    """Si una pregunta de lo propio se fuera a internet o a la IA, la prueba lo notaría: aquí nada sale."""
    return (mock.patch('motor.saber.titulares', side_effect=AssertionError('salió a Noticias')), mock.patch('motor.ia._groq', side_effect=AssertionError('salió a la IA')),
            mock.patch('motor.saber.wikipedia', side_effect=AssertionError('salió a Wikipedia')))


class BancoDePreguntas(TestCase):
    def setUp(self):
        reloj = mock.patch('django.utils.timezone.now', return_value=AHORA)  # el "hoy" de la prueba es el del banco, no el real
        reloj.start()
        self.addCleanup(reloj.stop)
        from organizar.models import Registro
        U = get_user_model()
        self.u = U.objects.create_user('banco@x.co', 'x12345678zz')

        def r(tipo, titulo, dia, hora=None, monto=None, **kw):
            inicio = datetime(2026, 11, 1, 0, 0, tzinfo=BOG).replace(month=dia[0], day=dia[1], hour=hora[0] if hora else 0, minute=hora[1] if hora else 0)
            Registro.objects.create(usuario=self.u, tipo=tipo, titulo=titulo, inicio=inicio, todo_el_dia=hora is None, monto=Decimal(monto) if monto else None, **kw)
        r('pago', 'Pagar la luz', (11, 27), monto='180000')
        r('pago', 'Pagar la tarjeta', (12, 15), monto='1000000')
        r('pago', 'Pagar el internet', (11, 24), monto='90000')
        r('cita', 'Cita con el dentista', (11, 27), (10, 0))
        r('cita', 'Junta directiva', (11, 26), (16, 0))
        r('cita', 'Reunión con el equipo', (11, 30), (9, 0))
        r('cumpleanos', 'Cumpleaños de Laura', (11, 28))
        Registro.objects.create(usuario=self.u, tipo='tarea', titulo='Llamar al contador')
        r('medicamento', 'Tomar losartán', (11, 26), (20, 0))

    def test_preguntas_se_consultan(self):
        fallas = []
        patches = _bloquear_internet()
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        for frase, esperado in CONSULTAS:
            try:
                r = entender(self.u, frase, AHORA)
            except AssertionError as e:
                fallas.append((frase, str(e)))
                continue
            texto = sin_tildes((r.get('respuesta') or '').lower())
            if r['accion'] != 'consultar':
                fallas.append((frase, f"creó algo: {r['accion']} {[b.get('tipo') for b in r.get('borradores') or []]}"))
            elif not all(sin_tildes(e.lower()) in texto for e in esperado):
                fallas.append((frase, f'respondió: {texto[:110]}'))
        pct = 100 * (len(CONSULTAS) - len(fallas)) / len(CONSULTAS)
        print(f'\nBanco de preguntas: {len(CONSULTAS) - len(fallas)}/{len(CONSULTAS)} ({pct:.0f}%)')
        for f in fallas:
            print('  ✗', f)
        self.assertEqual(fallas, [])

    def test_con_muletillas_sigue_siendo_pregunta(self):
        """La misma pregunta con "oye", "dime", "por favor"… sigue consultando y nunca crea nada."""
        for p in _bloquear_internet():
            p.start()
            self.addCleanup(p.stop)
        fallas = []
        for frase, esperado in CONSULTAS:
            if frase.startswith(('oye', 'dime', 'me puedes')):
                continue
            for pref, suf in (('oye ', ''), ('dime ', ''), ('por favor ', ''), ('', ' por favor'), ('quisiera saber ', '')):
                f = pref + frase + suf
                try:
                    r = entender(self.u, f, AHORA)
                except AssertionError as e:
                    fallas.append((f, str(e)))
                    continue
                if r['accion'] != 'consultar':
                    fallas.append((f, r['accion']))
        total = (len(CONSULTAS)) * 5
        print(f'\nCon muletillas: {total - len(fallas)}/{total}')
        for f in fallas[:30]:
            print('  ✗', f)
        self.assertEqual(fallas, [])

    def test_ordenes_se_guardan(self):
        fallas = []
        for frase in ORDENES:
            r = entender(self.u, frase, AHORA)
            if r['accion'] != 'crear':
                fallas.append((frase, r['accion']))
        print(f'\nBanco de órdenes: {len(ORDENES) - len(fallas)}/{len(ORDENES)}')
        for f in fallas:
            print('  ✗', f)
        self.assertEqual(fallas, [])
