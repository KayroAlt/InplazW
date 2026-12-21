from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("productos", "0011_producto_estado"),
    ]

    operations = [
        migrations.AddField(
            model_name="presentacionproducto",
            name="paquetes_por_jaba",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="presentacionproducto",
            name="jabas_por_bulto",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
