from django.db import migrations


def normalizar_caras_impresion(apps, schema_editor):
    modelos = (
        apps.get_model("comercial", "EspecificacionProductoSolicitado"),
        apps.get_model("comercial", "EspecificacionProductoSolicitadoVersion"),
        apps.get_model("productos", "ProductoVersion"),
    )
    for modelo in modelos:
        modelo.objects.filter(cara_impresion__in=("anverso", "reverso")).update(
            cara_impresion="una_cara"
        )
        modelo.objects.filter(cara_impresion="ambas").update(
            cara_impresion="dos_caras"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0033_alter_especificacionproductosolicitado_cara_impresion_and_more"),
        ("productos", "0008_alter_productoversion_cara_impresion"),
    ]

    operations = [
        migrations.RunPython(normalizar_caras_impresion, migrations.RunPython.noop),
    ]
