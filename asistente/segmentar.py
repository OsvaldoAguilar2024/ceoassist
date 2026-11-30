"""Partir frases compuestas: solo antes de un verbo de intención ("leche y pan" sigue siendo una sola tarea)."""
import re

from .normalizar import sin_tildes

VERBO = (r'(?:recuerdame|recordarme|agenda|agendame|anota|anotame|apunta|guarda|guardame|pon|ponme|programa|'
         r'pagar|paga|llamar|llama|comprar|compra|enviar|envia|mandar|manda|revisar|recoger|llevar|tengo que|tengo|debo|hay que|'
         r'cita|reunion|el cumpleanos|cumpleanos|tomar|no me dejes olvidar|no olvides|me recuerdas)\b')
CONECTOR = re.compile(r'(?:,\s*|\s+)(?:y tambien|y ademas|ademas|ah y|y luego|y despues|tambien|y)\s+(?=' + VERBO + ')')
CONECTOR_PUNTO = re.compile(r'[.;]\s+(?=\S)')


def segmentar(frase):
    """Devuelve las partes de la frase original (con sus tildes)."""
    base = sin_tildes(frase)
    cortes = [0]
    for m in CONECTOR_PUNTO.finditer(base):
        cortes.append(m.end())
    for m in CONECTOR.finditer(base):
        if m.start() > 0:
            cortes.append(m.start())
            cortes.append(m.end())
    cortes = sorted(set(cortes))
    partes, i = [], 0
    puntos = cortes + [len(frase)]
    # Los cortes vienen en pares (inicio del conector, fin del conector): lo de en medio se descarta
    trozos = []
    for a, b in zip(puntos, puntos[1:]):
        trozos.append((a, b))
    for a, b in trozos:
        t = frase[a:b]
        if CONECTOR.fullmatch(' ' + sin_tildes(t).strip() + ' ') or not t.strip(' ,.;'):
            continue
        if re.fullmatch(r'\s*(?:,\s*)?(?:y tambien|y ademas|ademas|ah y|y luego|y despues|tambien|y)\s*', sin_tildes(t)):
            continue
        partes.append(t.strip(' ,;.'))
    return [p for p in partes if p] or [frase.strip()]
