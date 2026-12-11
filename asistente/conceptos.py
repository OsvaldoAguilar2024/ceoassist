"""Concepto de gasto de un pago ("pagar el agua" → servicios públicos). Primero lo que la persona ya corrigió antes,
después palabras clave; la IA solo es respaldo (ver respaldo.concepto_con_ia). Sin base de datos, se prueba suelto."""
import re

from .normalizar import sin_tildes

# clave: (nombre, emoji, palabras clave). El orden importa: gana la primera categoría que coincida.
CONCEPTOS = {
    'salud': ('Salud', '🩺', r'medic\w*|doctor\w*|eps\b|prepagada|droguer\w*|farmacia|odontolog\w*|dentist\w*|laboratorio|examen(?:es)?|terapia|psicolog\w*|optica|gafas|'
                              r'cirug\w*|hospital|clinica|consulta|fisioterap\w*|vacuna|medicina\w*|pastilla\w*|salud'),
    'servicios': ('Servicios públicos', '💡', r'agua|acueducto|luz|energia|electricidad|gas|aseo|alcantarillado|internet|wifi|fibra|telefon\w*|celular|plan de datos|datos moviles|'
                                              r'claro|movistar|tigo|etb|directv|television|tv cable|servicios publicos|servicios'),
    'vivienda': ('Vivienda', '🏠', r'arriendo|alquiler|administracion|predial|hipoteca|casa|apartamento|apto|conjunto|inmobiliaria|seguro de hogar|reparacion\w*|plomer\w*'),
    'restaurantes': ('Restaurantes', '🍽️', r'restaurante\w*|almuerzo|desayuno|cena|onces|corrientazo|pizza|pizzeria|hamburguesa|sushi|asadero|parrilla|cafeteria|domicilio|rappi|comidas? rapidas?'),
    'mercado': ('Mercado y comida', '🛒', r'panaderia|mercado|supermercado|exito|d1|ara\b|olimpica|jumbo|carulla|plaza de mercado|market|comida|frutas|verduras|carne'),
    'transporte': ('Transporte', '🚗', r'gasolina|tanqueada|combustible|soat|tecnomecanica|parqueadero|peaje\w*|uber|taxi|didi|cabify|transmilenio|bus|metro|impuesto vehicular|'
                                       r'carro|moto|vehiculo|seguro del carro|mecanico|llantas|aceite|lavada'),
    'educacion': ('Educación', '🎓', r'matricula|colegio|universidad|jardin|escuela|curso|diplomado|maestria|especializacion|clases?|libros?|utiles|uniformes?|pension (?:del |de la )?(?:colegio|universidad|jardin)|pension escolar|ruta escolar'),
    'deudas': ('Deudas y tarjetas', '💳', r'tarjeta\w*|credito|prestamo|deuda\w*|banco|libranza|cooperativa|cuota del carro|cuota de la moto|visa|mastercard|davivienda|bancolombia|nequi|daviplata|sistecredito'),
    'suscripciones': ('Suscripciones', '📺', r'netflix|spotify|disney|hbo|max\b|amazon prime|prime video|youtube|apple|icloud|google one|suscripcion\w*|membresia|gimnasio|gym|chatgpt|claude|dropbox|canva|office|zoom'),
    'ocio': ('Regalos y ocio', '🎁', r'regalo\w*|cumpleanos|navidad|cine|viaje\w*|vacaciones|hotel|paseo|fiesta|concierto|boleta\w*|salida|bar\b|licor|flores|detalle'),
    'otros': ('Otros', '📌', ''),
}
CLAVES = list(CONCEPTOS)
OPCIONES = [(k, f'{v[1]} {v[0]}') for k, v in CONCEPTOS.items()]
_PATRONES = [(k, re.compile(r'\b(?:' + v[2] + r')\b')) for k, v in CONCEPTOS.items() if v[2]]

VACIAS = set('el la los las un una unos unas de del al a en por para con y o mi mis tu su sus que se me le lo pagar pagarle pagale paga pago abonar abono consignar '
             'recuerdame recordarme pagos factura recibo cuota cuotas mes mensual hoy manana proximo proxima'.split())


def nombre(clave):
    return CONCEPTOS.get(clave, CONCEPTOS['otros'])[0]


def emoji(clave):
    # Sin emojis en pantalla: la app usa solo los colores de la paleta MiAliada (los emojis traen colores propios)
    return ''


def palabras(titulo):
    """Lo que dice de qué es el pago, sin tildes ni palabras de relleno: "Pagar el agua" → ['agua']."""
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', sin_tildes((titulo or '').lower()))
    return [w for w in t.split() if w not in VACIAS and not w.isdigit() and len(w) > 1]


def por_palabras_clave(titulo):
    """El concepto por palabras clave, o '' si ninguna coincide."""
    t = ' '.join(re.sub(r'[^a-z0-9ñ ]+', ' ', sin_tildes((titulo or '').lower())).split())
    for clave, patron in _PATRONES:
        if patron.search(t):
            return clave
    return ''


def aprendido(titulo, reglas):
    """reglas = [(clave, concepto)] que la persona corrigió antes. La más específica (más palabras) gana."""
    pals = set(palabras(titulo))
    mejor, largo = '', 0
    for clave, concepto in reglas:
        k = set(clave.split())
        if k and k <= pals and len(k) > largo and concepto in CONCEPTOS:
            mejor, largo = concepto, len(k)
    return mejor


def clave_de(titulo):
    """La huella de un título para recordar la corrección: sus palabras con sentido (máx. 4)."""
    return ' '.join(palabras(titulo)[:4])


def inferir(titulo, reglas=()):
    """Aprendido de la persona → palabras clave. '' si no se sabe (ahí puede entrar la IA de respaldo)."""
    return aprendido(titulo, reglas) or por_palabras_clave(titulo)
