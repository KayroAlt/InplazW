from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0021_parametrosextrusionot_ancho_desdoblado_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="parametrosflexografiaot",
            name="cantidad_colores",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
