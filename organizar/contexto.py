from django.conf import settings


def marca(request):
    return {'PREFIJO': settings.PREFIJO, 'VERSION': settings.VERSION_CODIGO, 'NOMBRE_APP': 'MiAliada', 'TAGLINE_APP': 'Tu asistente inteligente'}
