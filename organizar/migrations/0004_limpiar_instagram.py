from django.db import migrations


def limpiar(apps, schema_editor):
    """Los enlaces de Instagram/Facebook que se guardaron con el texto de "inicia sesión" quedan con un título del enlace."""
    from organizar.opengraph import sin_sesion
    Enlace = apps.get_model('organizar', 'Enlace')
    for e in Enlace.objects.filter(url__iregex=r'instagram\.com|facebook\.com|fb\.com|threads\.net'):
        d = {'titulo': e.titulo, 'descripcion': e.descripcion, 'imagen': e.imagen, 'sitio': e.sitio}
        if sin_sesion(e.url, d):
            e.titulo, e.descripcion, e.imagen, e.sitio = d['titulo'], d['descripcion'], d['imagen'], d['sitio']
            if e.categoria == 'restaurante' and not e.lugar and not e.nota:
                e.categoria = 'video' if d['titulo'].startswith('Reel') else 'otro'
            e.save()


class Migration(migrations.Migration):
    dependencies = [('organizar', '0003_frases')]
    operations = [migrations.RunPython(limpiar, migrations.RunPython.noop)]
