from django.db import migrations, models


def copiar_venta_por_existente(apps, schema_editor):
    CotizacionDetalle = apps.get_model("comercial", "CotizacionDetalle")
    PedidoDetalle = apps.get_model("comercial", "PedidoDetalle")

    for detalle in CotizacionDetalle.objects.select_related(
        "cotizacion_version"
    ).iterator():
        CotizacionDetalle.objects.filter(pk=detalle.pk).update(
            venta_por=detalle.cotizacion_version.venta_por
        )

    for detalle in PedidoDetalle.objects.select_related(
        "version_aceptada__cotizacion_version",
        "pedido__cotizacion_version",
    ).iterator():
        version = (
            detalle.version_aceptada.cotizacion_version
            if detalle.version_aceptada_id
            else detalle.pedido.cotizacion_version
        )
        lineas = version.detalles
        if detalle.especificacion_producto_solicitado_version_id:
            linea = lineas.filter(
                especificacion_producto_solicitado_version_id=(
                    detalle.especificacion_producto_solicitado_version_id
                )
            ).first()
        else:
            linea = lineas.filter(
                producto_version_id=detalle.producto_version_id
            ).first()
        valor = linea.venta_por if linea else version.venta_por
        PedidoDetalle.objects.filter(pk=detalle.pk).update(venta_por=valor)


class Migration(migrations.Migration):
    dependencies = [("comercial", "0067_revision_tecnica_origen_cotizacion")]

    operations = [
        migrations.AddField(
            model_name="cotizaciondetalle",
            name="venta_por",
            field=models.CharField(
                choices=[("bolsa", "Bolsa"), ("kilo", "Kilo"), ("bobina", "bobina")],
                default="bolsa",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="pedidodetalle",
            name="venta_por",
            field=models.CharField(
                choices=[("bolsa", "Bolsa"), ("kilo", "Kilo"), ("bobina", "bobina")],
                default="bolsa",
                max_length=20,
            ),
        ),
        migrations.RunPython(copiar_venta_por_existente, migrations.RunPython.noop),
    ]
