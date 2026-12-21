import apps.comercial.models
import apps.comercial.storage
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0036_cuenta_crm_ubicaciones"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DocumentoCuentaComercial",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo", models.CharField(choices=[("contrato", "Contrato"), ("orden_compra", "Orden de compra"), ("licitacion", "Licitación"), ("otro", "Otro")], max_length=20)),
                ("referencia", models.CharField(blank=True, default="", max_length=200)),
                ("vigencia_hasta", models.DateField(blank=True, null=True)),
                ("activo", models.BooleanField(default=True)),
                ("archivo", models.FileField(storage=apps.comercial.storage.AlmacenPrivadoCRM(), upload_to=apps.comercial.models.documento_cuenta_upload_path)),
                ("nombre_archivo", models.CharField(max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("cuenta_comercial", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="documentos", to="comercial.cuentacomercial")),
                ("creado_por", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="documentos_cuentas_comerciales", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "documento_cuenta_comercial",
                "ordering": ["-created_at", "id"],
                "verbose_name": "Documento de cuenta comercial",
                "verbose_name_plural": "Documentos de cuentas comerciales",
            },
        ),
        migrations.CreateModel(
            name="HistorialCuentaComercial",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("accion", models.CharField(max_length=100)),
                ("detalle", models.TextField(blank=True, default="")),
                ("fecha", models.DateTimeField(auto_now_add=True)),
                ("cuenta_comercial", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="historial_crm", to="comercial.cuentacomercial")),
                ("usuario", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="historial_cuentas_comerciales", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "historial_cuenta_comercial",
                "ordering": ["-fecha", "-id"],
                "verbose_name": "Evento de historial de cuenta comercial",
                "verbose_name_plural": "Historial de cuentas comerciales",
            },
        ),
    ]
