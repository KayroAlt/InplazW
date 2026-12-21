from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0046_cotizacionversion_condiciones_comerciales"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="actividadcomercial",
            name="cotizacion_version",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="actividades", to="comercial.cotizacionversion"),
        ),
        migrations.AddField(
            model_name="comunicacion",
            name="cotizacion_version",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="comunicaciones", to="comercial.cotizacionversion"),
        ),
        migrations.AddField(
            model_name="comunicacion",
            name="evento_oferta",
            field=models.CharField(blank=True, choices=[("", "Sin evento de oferta"), ("envio", "Envío de oferta"), ("seguimiento", "Seguimiento"), ("aceptacion", "Aceptación"), ("rechazo", "Rechazo"), ("cierre", "Cierre")], default="", max_length=20),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="creado_por",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="versiones_cotizacion_creadas", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="evidenciaenviocotizacion",
            name="comunicacion",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="evidencias", to="comercial.comunicacion"),
        ),
        migrations.AddField(
            model_name="evidenciaenviocotizacion",
            name="tipo_evento",
            field=models.CharField(choices=[("envio", "Envío"), ("seguimiento", "Seguimiento"), ("aceptacion", "Aceptación"), ("rechazo", "Rechazo")], default="envio", max_length=20),
        ),
    ]
