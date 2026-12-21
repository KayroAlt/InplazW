from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("produccion", "0026_colorparametroflexografiaot"),
    ]

    operations = [
        migrations.AlterField(
            model_name="ordenproduccion",
            name="numero_registro_lote",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
    ]
