from datetime import date, datetime
import warnings

from django.db import migrations


def _snapshot(version):
    fields = (
        "forma_pago", "validez_dias", "plazo_entrega_dias", "tipo_dias",
        "inicio_plazo", "fecha_entrega_comprometida", "tipo_lugar_entrega",
        "departamento_destino", "ciudad_destino", "ubicacion_cliente_id",
        "sucursal_inplaz", "observaciones_comerciales", "venta_por",
    )
    result = {}
    for name in fields:
        value = getattr(version, name)
        if isinstance(value, (date, datetime)):
            value = value.isoformat()
        result[name] = value
    return result


def backfill_order_history_and_permissions(apps, schema_editor):
    Pedido = apps.get_model("comercial", "Pedido")
    PedidoDetalle = apps.get_model("comercial", "PedidoDetalle")
    PedidoVersionAceptada = apps.get_model("comercial", "PedidoVersionAceptada")
    RevisionTecnicaOferta = apps.get_model("comercial", "RevisionTecnicaOferta")
    RevisionTecnicaProducto = apps.get_model("comercial", "RevisionTecnicaProducto")
    Comunicacion = apps.get_model("comercial", "Comunicacion")
    CotizacionVersion = apps.get_model("comercial", "CotizacionVersion")
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    db = schema_editor.connection.alias

    duplicados = list(
        Pedido.objects.using(db)
        .values("cotizacion_version__cotizacion_id")
        .order_by()
        .annotate(total=__import__("django.db.models", fromlist=["Count"]).Count("id"))
        .filter(total__gt=1)
    )
    if duplicados:
        raise RuntimeError(
            "No se puede garantizar un pedido por cotización: existen cotizaciones con pedidos duplicados. "
            f"Revisar IDs: {duplicados}"
        )

    versiones_aceptadas_sin_pedido = list(
        CotizacionVersion.objects.using(db)
        .filter(estado="aceptada", pedidos__isnull=True)
        .values_list("id", flat=True)
    )
    if versiones_aceptadas_sin_pedido:
        warnings.warn(
            "Se conservan sin asociar a un pedido las versiones aceptadas sin pedido "
            f"(sin generar datos): {versiones_aceptadas_sin_pedido}",
            RuntimeWarning,
        )

    for pedido in Pedido.objects.using(db).select_related(
        "cotizacion_version__cotizacion"
    ).order_by("id").iterator():
        version = pedido.cotizacion_version
        if version.estado != "aceptada":
            raise RuntimeError(
                f"El pedido {pedido.pk} apunta a una versión no aceptada ({version.estado}); "
                "revisar antes de crear el historial."
            )
        pedido.cotizacion_id = version.cotizacion_id
        pedido.save(using=db, update_fields=["cotizacion"])
        comunicacion = Comunicacion.objects.using(db).filter(
            cotizacion_version_id=version.pk,
            evento_oferta="aceptacion",
        ).order_by("-created_at", "-id").first()
        registro, _ = PedidoVersionAceptada.objects.using(db).get_or_create(
            cotizacion_version_id=version.pk,
            defaults={
                "pedido_id": pedido.pk,
                "comunicacion_aceptacion_id": comunicacion.pk if comunicacion else None,
                "moneda": version.moneda,
                "precio_total": version.precio_total,
                "condiciones_comerciales": _snapshot(version),
                "vigente": True,
            },
        )
        PedidoDetalle.objects.using(db).filter(
            pedido_id=pedido.pk,
            version_aceptada_id__isnull=True,
        ).update(version_aceptada_id=registro.pk)

        # Draft orders accepted before this feature are queued for a real
        # technical assessment. Existing finalized/in-production orders are
        # grandfathered and receive no fabricated outcome.
        if pedido.estado == "borrador":
            revision, _ = RevisionTecnicaOferta.objects.using(db).get_or_create(
                pedido_version_aceptada_id=registro.pk,
                defaults={"estado": "pendiente"},
            )
            RevisionTecnicaProducto.objects.using(db).bulk_create([
                RevisionTecnicaProducto(revision_id=revision.pk, pedido_detalle_id=detalle.pk)
                for detalle in PedidoDetalle.objects.using(db).filter(
                    pedido_id=pedido.pk,
                    version_aceptada_id=registro.pk,
                )
            ], ignore_conflicts=True)

    # Normalize the one authorized legacy value found in the configured DB.
    Pedido.objects.using(db).filter(estado="en_proceso").update(estado="en_produccion")

    group_model = Group.objects.using(db)
    permission_model = Permission.objects.using(db)
    ct_model = ContentType.objects.using(db)
    perms_by_model = {
        "pedido": {
            "approve_pedido_comercial": "Puede aprobar comercialmente un pedido",
            "enable_pedido_produccion": "Puede habilitar un pedido para producción",
        },
        "pedidoversionaceptada": {
            "view_pedidoversionaceptada": "Can view pedido version aceptada",
        },
        "revisiontecnicaoferta": {
            "view_revisiontecnicaoferta": "Can view revision tecnica oferta",
            "evaluate_revisiontecnicaoferta": "Puede evaluar técnicamente productos de una oferta",
        },
        "revisiontecnicaproducto": {
            "view_revisiontecnicaproducto": "Can view revision tecnica producto",
        },
    }
    content_types = {}
    for model_name, perms in perms_by_model.items():
        content_types[model_name], _ = ct_model.get_or_create(
            app_label="comercial",
            model=model_name,
        )
        for codename, name in perms.items():
            permission_model.get_or_create(
                content_type=content_types[model_name],
                codename=codename,
                defaults={"name": name},
            )

    comercial, _ = group_model.get_or_create(name="Ejecutivo Comercial")
    jefe, _ = group_model.get_or_create(name="Jefe de Producción")
    names_by_group = {
        comercial: {
            "approve_pedido_comercial",
            "view_pedidoversionaceptada",
            "view_revisiontecnicaoferta",
            "view_revisiontecnicaproducto",
        },
        jefe: {
            "enable_pedido_produccion",
            "view_pedidoversionaceptada",
            "view_revisiontecnicaoferta",
            "evaluate_revisiontecnicaoferta",
            "view_revisiontecnicaproducto",
        },
    }
    for group, codenames in names_by_group.items():
        ids = permission_model.filter(codename__in=codenames).values_list("pk", flat=True)
        group.permissions.add(*ids)


def reverse_backfill(apps, schema_editor):
    db = schema_editor.connection.alias
    # The forward normalization is intentionally irreversible: after deployment
    # new orders may legitimately reach en_produccion.
    return None


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0055_alter_pedido_options_and_more"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(backfill_order_history_and_permissions, reverse_backfill),
    ]
