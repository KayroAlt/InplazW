from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0058_alter_cuentacomercial_numero_documento"),
    ]

    operations = [
        migrations.AlterField(
            model_name="comunicacion",
            name="evento_oferta",
            field=models.CharField(
                blank=True,
                choices=[
                    ("", "Sin evento de oferta"),
                    ("envio", "Envío de oferta"),
                    ("seguimiento", "Seguimiento"),
                    ("negociacion", "Respuesta de negociación"),
                    ("aceptacion", "Aceptación"),
                    ("rechazo", "Rechazo"),
                    ("cierre", "Cierre"),
                ],
                default="",
                max_length=20,
            ),
        ),
    ]
