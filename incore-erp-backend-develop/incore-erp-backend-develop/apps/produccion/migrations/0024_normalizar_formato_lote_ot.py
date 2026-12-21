from django.db import migrations


def quitar_prefijo_pedido(apps, schema_editor):
    for model_name in ("OrdenProduccion", "BorradorRevisionFabricacion"):
        model = apps.get_model("produccion", model_name)
        cambios = []
        for registro in model.objects.exclude(lote__isnull=True).exclude(lote="").iterator():
            componentes = registro.lote.split()
            if len(componentes) == 3 and componentes[1].upper().startswith("PED-"):
                componentes[1] = componentes[1][4:]
                registro.lote = " ".join(componentes)
                cambios.append(registro)
        if cambios:
            model.objects.bulk_update(cambios, ["lote"], batch_size=500)


class Migration(migrations.Migration):
    dependencies = [
        ("produccion", "0023_borradorrevisionfabricacion_lote_and_more"),
    ]

    operations = [
        migrations.RunPython(quitar_prefijo_pedido, migrations.RunPython.noop),
    ]
