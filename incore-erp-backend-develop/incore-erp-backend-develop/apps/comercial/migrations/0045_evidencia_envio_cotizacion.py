from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import apps.comercial.storage


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0044_remove_especificacionbobinasolicitada_ancho_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EvidenciaEnvioCotizacion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("medio", models.CharField(choices=[("telefono", "Teléfono"), ("email", "Correo electrónico"), ("whatsapp", "WhatsApp"), ("presencial", "Presencial"), ("videollamada", "Videollamada"), ("otro", "Otro")], max_length=30)),
                ("detalle", models.TextField()),
                ("archivo", models.FileField(blank=True, null=True, storage=apps.comercial.storage.AlmacenPrivadoCRM(), upload_to="comercial/evidencias_envio/")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("cotizacion_version", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="evidencias_envio", to="comercial.cotizacionversion")),
                ("usuario", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="evidencias_envio_cotizacion", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "evidencia_envio_cotizacion"},
        ),
    ]
