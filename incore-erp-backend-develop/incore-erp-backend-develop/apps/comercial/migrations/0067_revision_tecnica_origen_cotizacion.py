from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("comercial", "0066_cotizaciondetalle_peso_unitario_kg")]

    operations = [
        migrations.AlterField(
            model_name="revisiontecnicaoferta",
            name="pedido_version_aceptada",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="revision_tecnica", to="comercial.pedidoversionaceptada",
            ),
        ),
        migrations.AddField(
            model_name="revisiontecnicaoferta",
            name="cotizacion_version",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="revision_tecnica", to="comercial.cotizacionversion",
            ),
        ),
        migrations.AddConstraint(
            model_name="revisiontecnicaoferta",
            constraint=models.CheckConstraint(
                condition=(Q(cotizacion_version__isnull=False, pedido_version_aceptada__isnull=True)
                           | Q(cotizacion_version__isnull=True, pedido_version_aceptada__isnull=False)),
                name="ck_revision_tecnica_un_solo_origen",
            ),
        ),
        migrations.RemoveConstraint(model_name="revisiontecnicaproducto", name="uq_revision_tecnica_detalle"),
        migrations.AlterField(
            model_name="revisiontecnicaproducto",
            name="pedido_detalle",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="evaluaciones_tecnicas", to="comercial.pedidodetalle",
            ),
        ),
        migrations.AddField(
            model_name="revisiontecnicaproducto",
            name="cotizacion_detalle",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="evaluaciones_tecnicas", to="comercial.cotizaciondetalle",
            ),
        ),
        migrations.AddConstraint(
            model_name="revisiontecnicaproducto",
            constraint=models.UniqueConstraint(
                condition=Q(cotizacion_detalle__isnull=False),
                fields=("revision", "cotizacion_detalle"),
                name="uq_revision_tecnica_cotizacion_detalle",
            ),
        ),
        migrations.AddConstraint(
            model_name="revisiontecnicaproducto",
            constraint=models.UniqueConstraint(
                condition=Q(pedido_detalle__isnull=False),
                fields=("revision", "pedido_detalle"),
                name="uq_revision_tecnica_pedido_detalle",
            ),
        ),
        migrations.AddConstraint(
            model_name="revisiontecnicaproducto",
            constraint=models.CheckConstraint(
                condition=(Q(cotizacion_detalle__isnull=False, pedido_detalle__isnull=True)
                           | Q(cotizacion_detalle__isnull=True, pedido_detalle__isnull=False)),
                name="ck_revision_producto_un_solo_detalle",
            ),
        ),
    ]
