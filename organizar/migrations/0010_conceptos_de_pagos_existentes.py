from django.db import migrations


def poner_conceptos(apps, schema_editor):
    from asistente.conceptos import por_palabras_clave
    Registro = apps.get_model('organizar', 'Registro')
    for r in Registro.objects.filter(tipo='pago', concepto=''):
        c = por_palabras_clave(r.titulo)
        if c:
            r.concepto = c
            r.save(update_fields=['concepto'])


class Migration(migrations.Migration):
    dependencies = [('organizar', '0009_finanzas')]
    operations = [migrations.RunPython(poner_conceptos, migrations.RunPython.noop)]
