from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("comercial", "0028_cotizacionversion_venta_por"),
    ]

    operations = [
        migrations.AddField(
            model_name="cotizaciondetalle",
            name="unidad_comercial",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.AddField(
            model_name="cotizaciondetalle",
            name="peso_kg",
            field=models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="pedidodetalle",
            name="unidad_comercial",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.AddField(
            model_name="pedidodetalle",
            name="peso_kg",
            field=models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True),
        ),
    ]
