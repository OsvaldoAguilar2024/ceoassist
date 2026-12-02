"""Títulos guardados con la orden pegada ("Graba una cita médica") → sin ella ("Cita médica").
Solo toca el título; lo que la persona dijo sigue intacto en frase_original."""
from django.db import migrations


def limpiar(apps, schema_editor):
    from asistente.motor_frases import ORDEN, _limpiar_titulo
    from asistente.normalizar import sin_tildes
    Registro = apps.get_model('organizar', 'Registro')
    for r in Registro.objects.exclude(titulo=''):
        if not ORDEN.match(sin_tildes(r.titulo)):
            continue
        nuevo = _limpiar_titulo(r.titulo, [])
        if nuevo and nuevo != r.titulo and len(nuevo.split()) >= 1:
            r.titulo = nuevo[:160]
            r.save(update_fields=['titulo'])


class Migration(migrations.Migration):
    dependencies = [('organizar', '0005_frase_editar')]
    operations = [migrations.RunPython(limpiar, migrations.RunPython.noop)]
