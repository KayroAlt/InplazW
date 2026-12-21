from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0048_actividad_seguimiento_oferta"),
    ]

    operations = [
        migrations.AlterField(
            model_name="solicitudcomercial",
            name="estado",
            field=models.CharField(
                choices=[
                    ("recibida", "Recibida"),
                    ("en_negociacion", "En negociación"),
                    ("en_viabilidad", "En viabilidad"),
                    ("aprobada", "Aprobada"),
                    ("confirmada", "Confirmada"),
                    ("rechazada", "Rechazada"),
                    ("convertida", "Convertida"),
                    ("cancelada", "Cancelada"),
                ],
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name="evidenciaenviocotizacion",
            name="tipo_evidencia",
            field=models.CharField(
                blank=True,
                choices=[
                    ("deposito", "Depósito"),
                    ("contrato", "Contrato"),
                    ("licitacion", "Licitación"),
                    ("orden_compra", "Orden de compra"),
                    ("email", "Correo"),
                    ("whatsapp", "WhatsApp"),
                    ("otro", "Otro"),
                ],
                default="",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="pedido",
            name="codigo_erp",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="pedido",
            name="anticipo_recibido",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=12),
        ),
        migrations.AddField(
            model_name="pedido",
            name="dias_credito",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="pedido",
            name="referencia_comprobante",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="pedido",
            name="fecha_vencimiento_contrato",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="pedido",
            name="documento_cuenta",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="pedidos",
                to="comercial.documentocuentacomercial",
            ),
        ),
    ]
