"""Segunda pasada: títulos guardados con cortesías o "para de" ("Favor, me agendas una cita para de odontología" → "Cita de odontología").
Solo cambia el título y solo si el resultado no queda vacío; la frase original queda intacta."""
from django.db import migrations


def limpiar(apps, schema_editor):
    from asistente.motor_frases import ORDEN, PARA_DE, _limpiar_titulo
    from asistente.normalizar import sin_tildes
    Registro = apps.get_model('organizar', 'Registro')
    for r in Registro.objects.exclude(titulo=''):
        base = sin_tildes(r.titulo)
        if not (ORDEN.match(base) or PARA_DE.search(base)):
            continue
        nuevo = _limpiar_titulo(r.titulo, [])
        if nuevo and nuevo != r.titulo:
            r.titulo = nuevo[:160]
            r.save(update_fields=['titulo'])


class Migration(migrations.Migration):
    dependencies = [('organizar', '0006_limpiar_titulos_con_orden')]
    operations = [migrations.RunPython(limpiar, migrations.RunPython.noop)]
