from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("productos", "0015_alter_producto_unidad_medida"),
    ]

    operations = [
        migrations.AddField(
            model_name="especificacionbobina",
            name="configuracion_pelicula",
            field=models.CharField(
                blank=True,
                choices=[
                    ("tubular", "Tubular"),
                    ("corte_lateral", "Corte lateral"),
                    ("corte_separacion", "Corte/separación"),
                ],
                default="tubular",
                max_length=30,
            ),
        ),
    ]
