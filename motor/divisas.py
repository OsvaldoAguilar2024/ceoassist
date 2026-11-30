"""Dólar y euro en Colombia con cifras oficiales, sin IA: la TRM de la Superintendencia Financiera (datos.gov.co) y, para el
euro, una tasa de referencia. Así "¿a cuánto está el dólar?" no depende de titulares, que pueden ser de otro país."""
import json
import re
import urllib.request
from datetime import date

from asistente.normalizar import sin_tildes

DOLAR = re.compile(r'\b(dolar|dolares|trm|tasa representativa|usd)\b')
EURO = re.compile(r'\b(euro|euros|eur)\b')
# Preguntas por el precio, no por noticias ("¿por qué sube el dólar?" sigue yendo a Noticias)
PRECIO = re.compile(r'^(?!.*\b(por que|porque|para que|que paso|noticias?|va a|subira|bajara|pronostico|proyeccion)\b)')
TRM_URL = 'https://www.datos.gov.co/resource/32sa-8pi3.json?$order=vigenciadesde%20DESC&$limit=2'
EUR_URL = 'https://open.er-api.com/v6/latest/EUR'
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']


def _json(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'CEOAssistant/1.0 (https://ceoassist.oatech.com.co)', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode('utf-8'))


def pesos(v):
    """4123.456 -> '$4.123,46' (como se escribe en Colombia)."""
    entero, dec = f'{v:,.2f}'.split('.')
    return '$' + entero.replace(',', '.') + ',' + dec


def _dia(texto):
    d = date.fromisoformat(texto[:10])
    return f'{d.day} de {MESES[d.month - 1]}'


def trm():
    filas = _json(TRM_URL)
    hoy = float(filas[0]['valor'])
    txt = f'La TRM oficial está en {pesos(hoy)} pesos por dólar, vigente desde el {_dia(filas[0]["vigenciadesde"])}'
    if len(filas) > 1:
        antes = float(filas[1]['valor'])
        dif = hoy - antes
        if abs(dif) >= 0.01:
            txt += f'. {"Subió" if dif > 0 else "Bajó"} {pesos(abs(dif))} frente a la anterior ({pesos(antes)})'
    return txt + '. Es el valor oficial de la Superintendencia Financiera; en casas de cambio y bancos varía un poco.'


def euro():
    j = _json(EUR_URL)
    v = float(j['rates']['COP'])
    return f'El euro está alrededor de {pesos(v)} pesos colombianos (tasa de referencia internacional de hoy). En casas de cambio y bancos varía un poco.'


def responder(pregunta):
    """Devuelve el texto si la pregunta es por el precio del dólar o del euro; si no, None."""
    t = sin_tildes(pregunta.lower())
    if not PRECIO.match(t):
        return None
    if DOLAR.search(t):
        return trm()
    if EURO.search(t):
        return euro()
    return None
