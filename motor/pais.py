"""El país de cada persona sale de su zona horaria en Ajustes (cada zona de la lista es un país): de ahí la moneda y las noticias."""
PAISES = {
    # zona: (país, código, moneda, nombre de la moneda, idioma de Google Noticias)
    'America/Bogota': ('Colombia', 'CO', 'COP', 'pesos colombianos', 'es-419'),
    'America/Mexico_City': ('México', 'MX', 'MXN', 'pesos mexicanos', 'es-419'),
    'America/Lima': ('Perú', 'PE', 'PEN', 'soles', 'es-419'),
    'America/Panama': ('Panamá', 'PA', 'USD', 'dólares', 'es-419'),
    'America/Guayaquil': ('Ecuador', 'EC', 'USD', 'dólares', 'es-419'),
    'America/Caracas': ('Venezuela', 'VE', 'VES', 'bolívares', 'es-419'),
    'America/Santiago': ('Chile', 'CL', 'CLP', 'pesos chilenos', 'es-419'),
    'America/Argentina/Buenos_Aires': ('Argentina', 'AR', 'ARS', 'pesos argentinos', 'es-419'),
    'America/New_York': ('Estados Unidos', 'US', 'USD', 'dólares', 'es-419'),
    'America/Los_Angeles': ('Estados Unidos', 'US', 'USD', 'dólares', 'es-419'),
    'Europe/Madrid': ('España', 'ES', 'EUR', 'euros', 'es'),
}


class Pais:
    def __init__(self, zona):
        self.nombre, self.codigo, self.moneda, self.moneda_nombre, self.hl = PAISES.get(zona or '', PAISES['America/Bogota'])

    @property
    def noticias(self):
        """Parámetros de Google Noticias para ese país."""
        return f'hl={self.hl}&gl={self.codigo}&ceid={self.codigo}:{self.hl}'


def de(usuario):
    return Pais(getattr(usuario, 'zona_horaria', '') or 'America/Bogota')
