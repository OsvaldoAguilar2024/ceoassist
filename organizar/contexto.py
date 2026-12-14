from django.conf import settings


def marca(request):
    return {'PREFIJO': settings.PREFIJO, 'VERSION': settings.VERSION_CODIGO, 'VERSION_APP': settings.VERSION_APP, 'NOMBRE_APP': 'MiAliada', 'TAGLINE_APP': 'Tu asistente inteligente'}
