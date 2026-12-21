from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0047_seguimiento_ofertas_comerciales"),
    ]

    operations = [
        migrations.AddField(
            model_name="actividadcomercial",
            name="fecha_proxima",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="actividadcomercial",
            name="observaciones_privadas",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="actividadcomercial",
            name="cotizaciones_relacionadas",
            field=models.ManyToManyField(blank=True, related_name="actividades_comerciales", to="comercial.cotizacion"),
        ),
    ]
