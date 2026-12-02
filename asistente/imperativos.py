"""Órdenes en segunda persona ("paga la tarjeta", "llámame al contador", "tómate la vitamina") → infinitivo ("pagar", "llamar", "tomar").
Así el título queda "Pagar la tarjeta" y la intención se decide por el verbo, como si hubiera dicho "pagar". Sin IA, solo reglas.
No incluye verbos que son órdenes a la app (pon, guarda, anota, agenda, recuerda…) ni los que cambian lo guardado (cancela, pasa, mueve)."""
import re

from .normalizar import sin_tildes

_AR = ('pagar llamar comprar llevar tomar renovar enviar mandar revisar sacar entregar buscar firmar limpiar arreglar terminar preparar organizar '
       'confirmar preguntar cotizar cargar descargar tramitar solicitar abonar consignar depositar regar apagar felicitar cuadrar').split()
_ER_IR = ('recoger traer pedir escribir imprimir devolver transferir cerrar hacer').split()
# Formas irregulares de la orden (tú): infinitivo
_IRREGULAR = {'renueva': 'renovar', 'renuevas': 'renovar', 'cuadra': 'cuadrar', 'pide': 'pedir', 'trae': 'traer', 'devuelve': 'devolver', 'transfiere': 'transferir', 'cierra': 'cerrar', 'riega': 'regar', 'haz': 'hacer',
              'recoge': 'recoger', 'escribe': 'escribir', 'imprime': 'imprimir', 'envia': 'enviar', 'reenvia': 'reenviar'}
_CLITICOS = ('melo', 'mela', 'telo', 'tela', 'selo', 'sela', 'me', 'te', 'lo', 'la', 'le', 'se', 'nos', 'les', 'los', 'las')


def _tabla():
    t = {}
    for v in _AR:
        s = sin_tildes(v)[:-2]
        t[s + 'a'] = v
        t[s + 'as'] = v
    for v in _ER_IR:
        s = sin_tildes(v)[:-2]
        t[s + 'e'] = v
        t[s + 'es'] = v
    t.update(_IRREGULAR)
    t['envias'] = 'enviar'
    t['pides'] = 'pedir'
    return t


TABLA = _tabla()
SIGUE_NOMBRE = {'de', 'del'}  # "compra de casa", "toma de presión": ahí es un sustantivo, no una orden


def infinitivo(palabra):
    """'paga' / 'págame' / 'tómate' → 'pagar' / 'pagar' / 'tomar'. None si no es una orden conocida."""
    p = sin_tildes((palabra or '').lower()).strip(' ,.;:¡!')
    if not p:
        return None
    if p in TABLA:
        return TABLA[p]
    for c in _CLITICOS:
        if p.endswith(c) and p[:-len(c)] in TABLA:
            return TABLA[p[:-len(c)]]
    for c in _CLITICOS:  # dos pronombres seguidos: "pagamelo"
        if p.endswith(c):
            r = p[:-len(c)]
            for c2 in _CLITICOS:
                if r.endswith(c2) and r[:-len(c2)] in TABLA:
                    return TABLA[r[:-len(c2)]]
    return None


def orden_a_infinitivo(texto):
    """Cambia SOLO la primera palabra de `texto` si es una orden conocida seguida de su objeto ("paga la luz" → "pagar la luz")."""
    partes = texto.split(None, 1)
    if len(partes) < 2:
        return texto
    inf = infinitivo(partes[0])
    sig = sin_tildes(partes[1].split()[0].lower())
    if not inf or sig in SIGUE_NOMBRE:
        return texto
    return inf + ' ' + partes[1]
