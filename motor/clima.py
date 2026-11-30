"""El clima con el pronóstico real (Open-Meteo, sin clave ni IA). Copiado de nucleo/programa.py de AcompañApp."""
import json
import logging
import urllib.request

from django.core.cache import cache

log = logging.getLogger('ceo.clima')

CIUDADES = {
    'bogota': ('Bogotá', 4.711, -74.072), 'chia': ('Chía', 4.862, -74.033), 'zipaquira': ('Zipaquirá', 5.022, -74.004),
    'facatativa': ('Facatativá', 4.813, -74.354), 'soacha': ('Soacha', 4.579, -74.217), 'medellin': ('Medellín', 6.244, -75.581),
    'cali': ('Cali', 3.452, -76.532), 'barranquilla': ('Barranquilla', 10.964, -74.796), 'cartagena': ('Cartagena', 10.391, -75.479),
    'santa_marta': ('Santa Marta', 11.241, -74.199), 'bucaramanga': ('Bucaramanga', 7.119, -73.122), 'cucuta': ('Cúcuta', 7.893, -72.508),
    'pereira': ('Pereira', 4.813, -75.696), 'manizales': ('Manizales', 5.069, -75.517), 'armenia': ('Armenia', 4.534, -75.681),
    'ibague': ('Ibagué', 4.438, -75.232), 'villavicencio': ('Villavicencio', 4.142, -73.627), 'tunja': ('Tunja', 5.535, -73.367),
    'neiva': ('Neiva', 2.927, -75.282), 'pasto': ('Pasto', 1.213, -77.281), 'popayan': ('Popayán', 2.444, -76.614),
    'monteria': ('Montería', 8.748, -75.881), 'valledupar': ('Valledupar', 10.463, -73.253), 'sincelejo': ('Sincelejo', 9.304, -75.397),
    'girardot': ('Girardot', 4.303, -74.803), 'melgar': ('Melgar', 4.204, -74.641),
    'ciudad_de_mexico': ('Ciudad de México', 19.433, -99.133), 'lima': ('Lima', -12.046, -77.043), 'panama': ('Panamá', 8.983, -79.517),
    'quito': ('Quito', -0.180, -78.468), 'santiago': ('Santiago', -33.449, -70.669), 'buenos_aires': ('Buenos Aires', -34.604, -58.382),
    'madrid': ('Madrid', 40.417, -3.704), 'miami': ('Miami', 25.762, -80.192), 'nueva_york': ('Nueva York', 40.713, -74.006),
}
ZONA_CIUDAD = {'America/Bogota': 'bogota', 'America/Mexico_City': 'ciudad_de_mexico', 'America/Lima': 'lima', 'America/Panama': 'panama',
               'America/Guayaquil': 'quito', 'America/Santiago': 'santiago', 'America/Argentina/Buenos_Aires': 'buenos_aires',
               'Europe/Madrid': 'madrid', 'America/New_York': 'nueva_york', 'America/Caracas': 'bogota'}


def _leer_json(url, timeout=6):
    req = urllib.request.Request(url, headers={'User-Agent': 'CEOAssistant/1.0 (https://ceoassist.oatech.com.co)', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def _cielo(codigo):
    for codigos, txt in CODIGOS:
        if codigo in codigos:
            return txt
    return 'variable'


def clima(ciudad, cuando='manana'):
    c = CIUDADES.get(ciudad) or CIUDADES['bogota']
    clave = f'clima-{ciudad}-{cuando}'
    j = cache.get(clave)
    if j is None:
        try:
            j = _leer_json(f'https://api.open-meteo.com/v1/forecast?latitude={c[1]}&longitude={c[2]}&current=temperature_2m,weather_code'
                           '&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=America%2FBogota&forecast_days=2')
            cache.set(clave, j, 30 * 60)
        except Exception as e:
            log.info('Sin clima: %s', e)
            cache.set(clave, {}, 10 * 60)
            return None
    if not j or 'daily' not in j:
        return None
    try:
        d = j['daily']
        i = 1 if cuando == 'noche' else 0
        maxi, mini = round(d['temperature_2m_max'][i]), round(d['temperature_2m_min'][i])
        lluvia = d['precipitation_probability_max'][i] or 0
        cielo = _cielo(d['weather_code'][i])
        if cuando == 'noche':
            texto = f'Para mañana en {c[0]} se espera un día {cielo}, con máxima de {maxi} grados y mínima de {mini}.'
        else:
            ahora = round(j['current']['temperature_2m'])
            texto = f'En {c[0]} el día está {_cielo(j["current"]["weather_code"])}, con {ahora} grados ahora. La máxima será de {maxi} y la mínima de {mini}.'
        if lluvia >= 60:
            texto += ' Es muy probable que llueva: si sales, lleva paraguas.'
        elif lluvia >= 35:
            texto += ' Puede que llueva un poco: mejor ten el paraguas a mano.'
        if mini <= 10 and cuando != 'tarde':
            texto += ' Va a hacer frío: abrígate bien.'
        corto = f'{maxi}° / {mini}°' + (' · lluvia' if lluvia >= 35 else '')
        return {'texto': texto, 'corto': corto}
    except (KeyError, IndexError, TypeError):
        return None
