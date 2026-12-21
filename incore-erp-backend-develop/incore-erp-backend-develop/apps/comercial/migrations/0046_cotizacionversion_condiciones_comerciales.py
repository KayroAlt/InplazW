from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0045_evidencia_envio_cotizacion"),
    ]

    operations = [
        migrations.AddField(
            model_name="cotizacionversion",
            name="forma_pago",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="validez_dias",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="plazo_entrega_dias",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="tipo_dias",
            field=models.CharField(choices=[("calendario", "Calendario"), ("habiles", "Hábiles")], default="calendario", max_length=12),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="inicio_plazo",
            field=models.CharField(choices=[("confirmacion", "Desde confirmación"), ("anticipo", "Desde anticipo"), ("emision", "Desde emisión")], default="confirmacion", max_length=20),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="fecha_entrega_comprometida",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="tipo_lugar_entrega",
            field=models.CharField(choices=[("casa_matriz", "INPLAZ - Casa Matriz"), ("cliente", "Ubicación del cliente"), ("envio_interior", "Envío al interior"), ("sucursal", "Recojo en sucursal")], default="casa_matriz", max_length=30),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="departamento_destino",
            field=models.CharField(blank=True, choices=[("LP", "La Paz"), ("CB", "Cochabamba"), ("SC", "Santa Cruz"), ("OR", "Oruro"), ("PT", "Potosí"), ("CH", "Chuquisaca"), ("TJ", "Tarija"), ("BN", "Beni"), ("PD", "Pando")], default="", max_length=2),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="ciudad_destino",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="ubicacion_cliente",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="cotizaciones_versiones_entrega", to="comercial.ubicacioncuentacomercial"),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="sucursal_inplaz",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="cotizacionversion",
            name="observaciones_comerciales",
            field=models.TextField(blank=True, default=""),
        ),
    ]
