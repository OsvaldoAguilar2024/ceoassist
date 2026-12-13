"""«Recordar hacer landing page…» es un pendiente, no un gasto: «page» (inglés) no es «pagué» mal dictado."""
from datetime import datetime

from django.test import SimpleTestCase

from asistente.motor_frases import analizar

AHORA = datetime(2026, 12, 12, 20, 0)


class RecordarNoEsGasto(SimpleTestCase):
    def tipo(self, frase):
        b = analizar(frase, AHORA, [], ())
        return b['tipo'], b.get('estado')

    def test_pendientes_con_page_en_ingles(self):
        for f in ['Recordar hacer landing page para los lotes pequeños.', 'Recuérdame hacer la landing page',
                  'Recordar renovar el dominio de la web page', 'Recordar revisar la home page']:
            tipo, estado = self.tipo(f)
            self.assertEqual(tipo, 'tarea', f)
            self.assertIsNone(estado, f)

    def test_recordar_sin_monto_ni_pago_es_tarea(self):
        for f in ['Recordar llamar al contador', 'Recordar enviar la propuesta']:
            self.assertEqual(self.tipo(f)[0], 'tarea', f)

    def test_recordar_pagar_sigue_siendo_pago_por_pagar(self):
        self.assertEqual(self.tipo('Recordar pagar la luz'), ('pago', 'por_pagar'))

    def test_pague_mal_dictado_sigue_siendo_gasto(self):
        self.assertEqual(self.tipo('Pagé en el restaurante 50 mil'), ('pago', 'pagado'))
        self.assertEqual(self.tipo('pagué 80 mil'), ('pago', 'pagado'))
