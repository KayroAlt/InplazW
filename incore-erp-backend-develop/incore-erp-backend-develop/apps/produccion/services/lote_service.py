from django.db import connection, transaction


SECUENCIA_REGISTRO_LOTE = "produccion_lote_ot_registro_seq"


def normalizar_formato_lote(lote):
    """Quita el prefijo comercial PED- del segundo componente del lote."""
    componentes = (lote or "").split()
    if len(componentes) == 3 and componentes[1].upper().startswith("PED-"):
        componentes[1] = componentes[1][4:]
        return " ".join(componentes)
    return lote


def _obtener_iniciales_ejecutiva(pedido_detalle):
    pedido = pedido_detalle.pedido
    cuenta = pedido.cuenta_comercial
    ejecutivo = getattr(cuenta, "ejecutivo_asignado", None)

    if ejecutivo is None or not ejecutivo.is_active:
        raise ValueError(
            "No se puede generar el lote: la cuenta comercial no tiene una ejecutiva activa asignada."
        )

    nombres = (ejecutivo.first_name or "").strip()
    apellidos = (ejecutivo.last_name or "").strip()
    if not nombres or not apellidos:
        raise ValueError(
            "No se puede generar el lote: la ejecutiva asignada debe tener nombre y apellido registrados."
        )

    return f"{nombres[0]}{apellidos[0]}".upper()


def reservar_lote_ot(pedido_detalle):
    """Reserva un registro no transaccional y compone el lote del pedido."""
    iniciales = _obtener_iniciales_ejecutiva(pedido_detalle)
    numero_pedido = (pedido_detalle.pedido.numero or "").strip()
    if not numero_pedido:
        raise ValueError("No se puede generar el lote: el pedido no tiene número asignado.")

    # PostgreSQL sequences son atómicas y no reutilizan valores tras rollback.
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval(%s::regclass)", [SECUENCIA_REGISTRO_LOTE])
        numero_registro = cursor.fetchone()[0]

    numero_pedido_lote = numero_pedido
    if numero_pedido_lote.upper().startswith("PED-"):
        numero_pedido_lote = numero_pedido_lote[4:]

    lote = f"{iniciales} {numero_pedido_lote} {numero_registro:04d}"
    return numero_registro, lote


def _leer_asignacion_lote(numero_registro, lote, origen):
    lote = normalizar_formato_lote(lote)
    if numero_registro is None and not lote:
        return None
    if numero_registro is None or not lote:
        raise ValueError(
            f"La asignación de lote de {origen} está incompleta; "
            "revise el registro antes de continuar."
        )
    return int(numero_registro), lote


@transaction.atomic
def asegurar_lote_pedido_detalle(pedido_detalle):
    """Devuelve y persiste el lote canónico de una línea de pedido.

    Prioriza PedidoDetalle. Si aún no existe, adopta una asignación coincidente
    de un borrador o de una OT. Solo reserva un registro cuando ninguna fuente
    tiene ya un lote.
    """
    from apps.comercial.models import PedidoDetalle
    from apps.produccion.models import BorradorRevisionFabricacion, OrdenProduccion

    pedido_detalle = (
        PedidoDetalle.objects.select_for_update(of=("self",))
        .select_related("pedido__cuenta_comercial__ejecutivo_asignado")
        .get(pk=pedido_detalle.pk)
    )
    ordenes = list(
        OrdenProduccion.objects.select_for_update()
        .filter(pedido_detalle=pedido_detalle)
        .order_by("id")
    )
    borrador = (
        BorradorRevisionFabricacion.objects.select_for_update()
        .filter(pedido_detalle=pedido_detalle)
        .first()
    )

    asignaciones = []
    canonica = _leer_asignacion_lote(
        pedido_detalle.numero_registro_lote,
        pedido_detalle.lote,
        f"PedidoDetalle {pedido_detalle.pk}",
    )
    if canonica:
        asignaciones.append(("PedidoDetalle", canonica))
    if borrador:
        asignacion_borrador = _leer_asignacion_lote(
            borrador.numero_registro_lote,
            borrador.lote,
            f"el borrador {borrador.pk}",
        )
        if asignacion_borrador:
            asignaciones.append(("borrador", asignacion_borrador))
    for orden in ordenes:
        asignacion_orden = _leer_asignacion_lote(
            orden.numero_registro_lote,
            orden.lote,
            f"la OT {orden.numero}",
        )
        if asignacion_orden:
            asignaciones.append((f"OT {orden.numero}", asignacion_orden))

    valores = {asignacion for _, asignacion in asignaciones}
    if len(valores) > 1:
        fuentes = ", ".join(origen for origen, _ in asignaciones)
        raise ValueError(
            f"El producto {pedido_detalle.pk} tiene lotes distintos en {fuentes}; "
            "se requiere conciliación antes de continuar."
        )

    if valores:
        numero_registro, lote = next(iter(valores))
    else:
        numero_registro, lote = reservar_lote_ot(pedido_detalle)

    if (
        pedido_detalle.numero_registro_lote != numero_registro
        or pedido_detalle.lote != lote
    ):
        pedido_detalle.numero_registro_lote = numero_registro
        pedido_detalle.lote = lote
        pedido_detalle.save(
            update_fields=["numero_registro_lote", "lote", "updated_at"]
        )

    if borrador:
        if (
            borrador.numero_registro_lote != numero_registro
            or normalizar_formato_lote(borrador.lote) != lote
        ):
            borrador.numero_registro_lote = numero_registro
            borrador.lote = lote
            borrador.save(update_fields=["numero_registro_lote", "lote", "updated_at"])

    for orden in ordenes:
        if (
            orden.numero_registro_lote != numero_registro
            or normalizar_formato_lote(orden.lote) != lote
        ):
            orden.numero_registro_lote = numero_registro
            orden.lote = lote
            orden.save(update_fields=["numero_registro_lote", "lote", "updated_at"])

    return numero_registro, lote


def obtener_lote_para_crear_ot(pedido_detalle):
    """Compatibilidad: devuelve la asignación canónica para crear una OT."""
    return asegurar_lote_pedido_detalle(pedido_detalle)
