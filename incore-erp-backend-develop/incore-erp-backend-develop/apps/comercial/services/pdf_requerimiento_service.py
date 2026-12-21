####################################
# ARCHIVO DONDE SE OBTIENEN LOS DATOS
####################################

from apps.comercial.models import (
    SolicitudComercial,
    EspecificacionProductoSolicitado,
    EspecificacionBolsaSolicitada,
    EspecificacionBobinaSolicitada,
    CotizacionDetalle,
)


def obtener_datos_pdf_requerimiento(solicitud_id):

    solicitud = SolicitudComercial.objects.select_related(
        "cuenta_comercial"
    ).get(id=solicitud_id)

    # ==========================================================
    # ESPECIFICACIÓN DIRECTA DEL REQUERIMIENTO
    # ==========================================================

    especificacion_producto = (
        EspecificacionProductoSolicitado.objects
        .filter(solicitud_comercial=solicitud)
        .prefetch_related("variantes_color")
        .first()
    )

    especificacion_bolsa = None
    especificacion_bobina = None

    if especificacion_producto:
        especificacion_bolsa = (
            EspecificacionBolsaSolicitada.objects
            .filter(
                especificacion_producto_solicitado=especificacion_producto
            )
            .first()
        )

        especificacion_bobina = (
            EspecificacionBobinaSolicitada.objects
            .filter(
                especificacion_producto_solicitado=especificacion_producto
            )
            .first()
        )

    # ==========================================================
    # DETALLE DE COTIZACIÓN
    # ==========================================================

    detalles_cotizacion = (
        CotizacionDetalle.objects
        .filter(
            cotizacion_version__cotizacion__solicitud_comercial=solicitud,
        )
        .select_related(
            "cotizacion_version__cotizacion",
            "producto_version__producto__categoria",
            "producto_version__especificacion_bolsa",
            "producto_version__especificacion_bobina",
            "especificacion_producto_solicitado_version",
        )
        .order_by(
            "cotizacion_version__cotizacion_id",
            "cotizacion_version__version",
            "id",
        )
    )

    detalle_cotizacion = detalles_cotizacion.first()

    # ==========================================================
    # PRODUCTO COTIZADO
    # ==========================================================

    producto_version = None

    if detalle_cotizacion:
        producto_version = detalle_cotizacion.producto_version

    # ==========================================================
    # SI ES PRODUCTO EXISTENTE DEL CATÁLOGO
    # OBTENER SUS ESPECIFICACIONES
    # ==========================================================

    if producto_version:

        especificacion_bolsa = getattr(
            producto_version,
            "especificacion_bolsa",
            None,
        )

        especificacion_bobina = getattr(
            producto_version,
            "especificacion_bobina",
            None,
        )

    # ==========================================================
    # COTIZACIÓN, VERSIÓN Y PEDIDO
    # ==========================================================

    cotizacion = None
    cotizacion_version = None
    pedido = None

    if detalle_cotizacion:

        cotizacion_version = detalle_cotizacion.cotizacion_version

        cotizacion = cotizacion_version.cotizacion

        pedido = cotizacion_version.pedidos.first()

    # ==========================================================
    # RESULTADO
    # ==========================================================

    return {
        "solicitud": solicitud,
        "especificacion_producto": especificacion_producto,
        "especificacion_bolsa": especificacion_bolsa,
        "especificacion_bobina": especificacion_bobina,
        "producto_version": producto_version,
        "detalles_cotizacion": detalles_cotizacion,
        "cotizacion": cotizacion,
        "cotizacion_version": cotizacion_version,
        "pedido": pedido,
    }

# ---------------------------------------------------------------------------
# PDF para un producto específico de un pedido (flujo de generación individual
# de órdenes de producción). Se conserva la función anterior por compatibilidad.
# ---------------------------------------------------------------------------
def obtener_datos_pdf_requerimiento_pedido_detalle(pedido_detalle_id):
    """
    Construye el contexto del requerimiento desde un PedidoDetalle vigente.

    La fuente técnica prioritaria es la versión aceptada por el cliente; solo
    se recurre a la versión de catálogo para detalles históricos/compatibles
    que no tengan snapshot técnico asociado.
    """
    from django.core.exceptions import ValidationError
    from django.shortcuts import get_object_or_404
    from apps.comercial.models import PedidoDetalle

    detalle = get_object_or_404(
        PedidoDetalle.objects.select_related(
            "pedido__cuenta_comercial",
            "version_aceptada__cotizacion_version__cotizacion__solicitud_comercial__cuenta_comercial",
            "especificacion_producto_solicitado_version__categoria_producto",
            "producto_version__producto__categoria",
        ).prefetch_related(
            "especificacion_producto_solicitado_version__especificacion_bolsa_version",
            "especificacion_producto_solicitado_version__especificacion_bobina_version",
            "ordenes_produccion",
        ),
        pk=pedido_detalle_id,
    )

    pedido = detalle.pedido
    orden_produccion = (
        detalle.ordenes_produccion
        .select_related(
            "parametros_extrusion",
            "parametros_flexografia",
            "parametros_confeccion",
        )
        .order_by("id")
        .first()
    )
    borrador_revision = getattr(detalle, "borrador_revision_fabricacion", None)
    lote_pdf = (
        getattr(detalle, "lote", None)
        or getattr(orden_produccion, "lote", None)
        or getattr(borrador_revision, "lote", None)
    )

    estados_permitidos = {
        pedido.Estado.CONFIRMADO,
        pedido.Estado.HABILITADO_PRODUCCION,
    }

    if pedido.estado not in estados_permitidos:
        raise ValidationError(
            "El pedido debe estar confirmado para consultar el requerimiento."
        )

    version_aceptada = detalle.version_aceptada
    if not version_aceptada or not version_aceptada.vigente:
        raise ValidationError(
            "El producto no pertenece a una versión aceptada vigente del pedido."
        )

    cotizacion_version = version_aceptada.cotizacion_version
    cotizacion = cotizacion_version.cotizacion
    solicitud = cotizacion.solicitud_comercial

    # El snapshot de la oferta aceptada prevalece sobre datos mutables del catálogo.
    especificacion = detalle.especificacion_producto_solicitado_version
    producto_version = detalle.producto_version
    bolsa = None
    bobina = None

    if especificacion:
        bolsa = especificacion.especificacion_bolsa_version.order_by("id").first()
        bobina = especificacion.especificacion_bobina_version.order_by("id").first()

    # Compatibilidad para detalles antiguos que no tengan snapshot técnico.
    if not especificacion and producto_version:
        bolsa = getattr(producto_version, "especificacion_bolsa", None)
        bobina = getattr(producto_version, "especificacion_bobina", None)

    detalle_cotizacion = cotizacion_version.detalles.filter(
        especificacion_producto_solicitado_version_id=(
            detalle.especificacion_producto_solicitado_version_id
        ),
        producto_version_id=detalle.producto_version_id,
    ).first()
    if not detalle_cotizacion:
        # En versiones antiguas puede estar vinculado solo uno de los dos campos.
        detalle_cotizacion = cotizacion_version.detalles.filter(
            especificacion_producto_solicitado_version_id=(
                detalle.especificacion_producto_solicitado_version_id
            )
        ).first() if detalle.especificacion_producto_solicitado_version_id else None
        if not detalle_cotizacion and detalle.producto_version_id:
            detalle_cotizacion = cotizacion_version.detalles.filter(
                producto_version_id=detalle.producto_version_id
            ).first()

    unidad = (detalle.unidad_comercial or "").strip().lower()
    cantidad_kg = detalle.peso_kg
    if unidad in {"kg", "kilo", "kilos"}:
        cantidad_kg = detalle.cantidad

    return {
        "solicitud": solicitud,
        "especificacion_producto": especificacion,
        "especificacion_bolsa": bolsa,
        "especificacion_bobina": bobina,
        "producto_version": producto_version,
        "detalles_cotizacion": cotizacion_version.detalles.all(),
        "detalle_cotizacion": detalle_cotizacion,
        "cotizacion": cotizacion,
        "cotizacion_version": cotizacion_version,
        "pedido": pedido,
        "pedido_detalle": detalle,
        "orden_produccion": orden_produccion,
        "lote_pdf": lote_pdf,
        "cantidad_kg_pdf": cantidad_kg,
        "peso_unitario_kg_pdf": (
            str(detalle_cotizacion.peso_unitario_kg)
            if detalle_cotizacion
            and detalle_cotizacion.peso_unitario_kg is not None
            else None
        ),
        "cantidad_solicitada_pdf": detalle.cantidad,
        "unidad_comercial_pdf": detalle.unidad_comercial,
        "fecha_emision_pdf": pedido.fecha_pedido,
    }
