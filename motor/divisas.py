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


def _tasa(base, moneda):
    return float(_json(f'https://open.er-api.com/v6/latest/{base}')['rates'][moneda])


def _cifra(v, moneda):
    """Con punto de miles y coma decimal; el euro con su símbolo."""
    return pesos(v) if moneda != 'EUR' else f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.') + ' €'


def responder(pregunta, pais=None):
    """Devuelve el texto si la pregunta es por el precio del dólar o del euro (en la moneda del país de la persona); si no, None."""
    from .pais import Pais
    pais = pais or Pais('America/Bogota')
    t = sin_tildes(pregunta.lower())
    if not PRECIO.match(t):
        return None
    base = 'USD' if DOLAR.search(t) else 'EUR' if EURO.search(t) else None
    if not base:
        return None
    if base == pais.moneda:
        if base == 'EUR':
            return f'En {pais.nombre} la moneda es el euro. Un euro está alrededor de {_cifra(_tasa("EUR", "USD"), "USD").replace("$", "US$")} dólares (tasa de referencia de hoy).'
        return f'En {pais.nombre} la moneda es el dólar. Un dólar está alrededor de {_cifra(_tasa("USD", "EUR"), "EUR")} (tasa de referencia de hoy).'
    if base == 'USD' and pais.moneda == 'COP':
        return trm()
    nombre = 'El dólar' if base == 'USD' else 'El euro'
    return (f'{nombre} está alrededor de {_cifra(_tasa(base, pais.moneda), pais.moneda)} {pais.moneda_nombre} (tasa de referencia internacional de hoy, '
            f'{pais.nombre}). En casas de cambio y bancos varía un poco.')
