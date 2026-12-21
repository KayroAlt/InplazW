from django.db import migrations, models
from django.conf import settings
import django.db.models.deletion


def backfill_acceptance_events(apps, schema_editor):
    Communication = apps.get_model("comercial", "Comunicacion")
    Version = apps.get_model("comercial", "CotizacionVersion")
    Evidence = apps.get_model("comercial", "EvidenciaEnvioCotizacion")
    Order = apps.get_model("comercial", "Pedido")
    db = schema_editor.connection.alias

    already_recorded = set(
        Communication.objects.using(db)
        .filter(evento_oferta="aceptacion", cotizacion_version__isnull=False)
        .values_list("cotizacion_version_id", flat=True)
    )
    evidence_by_version = {}
    for evidence in Evidence.objects.using(db).filter(tipo_evento="aceptacion").order_by("created_at", "id"):
        evidence_by_version[evidence.cotizacion_version_id] = evidence
    orders_by_version = {}
    for order in Order.objects.using(db).order_by("created_at", "id"):
        orders_by_version.setdefault(order.cotizacion_version_id, order)

    for version in Version.objects.using(db).filter(estado="aceptada").select_related("cotizacion"):
        if version.pk in already_recorded:
            continue
        evidence = evidence_by_version.get(version.pk)
        order = orders_by_version.get(version.pk)
        if not evidence and not order:
            # No source event exists from which a defensible historical date
            # can be reconstructed. Leave the legacy status untouched.
            continue
        historical_date = evidence.created_at if evidence else order.created_at
        communication = Communication.objects.using(db).create(
            solicitud_comercial_id=version.cotizacion.solicitud_comercial_id,
            cotizacion_version_id=version.pk,
            evento_oferta="aceptacion",
            usuario_id=evidence.usuario_id if evidence else None,
            tipo="otro",
            medio=evidence.medio if evidence else "otro",
            direccion="entrante",
            asunto=f"Aceptación histórica de cotización {version.cotizacion.numero} V{version.version}",
            contenido=(
                evidence.detalle if evidence
                else "Aceptación histórica reconstruida desde el pedido asociado."
            ),
        )
        Communication.objects.using(db).filter(pk=communication.pk).update(created_at=historical_date)


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0053_comunicacion_motivo_rechazo"),
    ]

    operations = [
        migrations.AlterField(
            model_name="comunicacion",
            name="usuario",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="comunicaciones_comerciales",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(backfill_acceptance_events, migrations.RunPython.noop),
    ]
