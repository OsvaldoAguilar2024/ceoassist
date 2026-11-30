from django.conf import settings


def marca(request):
    return {'PREFIJO': settings.PREFIJO, 'VERSION': settings.VERSION_CODIGO, 'NOMBRE_APP': 'CEO Assistant'}
