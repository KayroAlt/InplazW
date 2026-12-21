
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.produccion.models import (
    Dosificacion,
    DosificacionDetalle,
)
from apps.inventario.models import (
    Inventario,
    MovimientoInventario,
)


@transaction.atomic
def entregar_dosificacion(*, dosificacion_id, usuario):
    """
    Entrega una dosificación a producción.

    Descuenta el inventario una sola vez y registra
    un movimiento de salida por cada material.
    """

    dosificacion = (
        Dosificacion.objects
        .select_for_update()
        .select_related("orden_produccion")
        .get(id=dosificacion_id)
    )

    if dosificacion.estado == Dosificacion.Estado.ENTREGADA:
        raise ValidationError("La dosificación ya fue entregada.")

    if dosificacion.estado not in [
        Dosificacion.Estado.PENDIENTE,
        Dosificacion.Estado.PREPARADA,
    ]:
        raise ValidationError(
            "La dosificación no se encuentra en un estado válido para ser entregada."
        )

    materiales = list(
        DosificacionDetalle.objects
        .filter(dosificacion=dosificacion)
        .select_related(
            "materia_prima",
            "pintura",
            "disolvente",
            "tesa",
        )
    )

    if not materiales:
        raise ValidationError(
            "La dosificación no tiene materiales registrados."
        )

    for detalle in materiales:
        cantidad = Decimal(detalle.cantidad)

        if cantidad <= 0:
            raise ValidationError(
                f"La cantidad del material del detalle "
                f"{detalle.id} debe ser mayor que 0."
            )

        inventario = _obtener_inventario(
            detalle=detalle,
            unidad_medida=detalle.unidad_medida,
        )

        if inventario is None:
            raise ValidationError(
                _mensaje_inventario_no_encontrado(detalle)
            )

        if inventario.estado == Inventario.Estado.BLOQUEADO:
            raise ValidationError(
                f"El inventario del material "
                f"'{_nombre_material(detalle)}' está bloqueado."
            )

        if inventario.cantidad < cantidad:
            raise ValidationError(
                _mensaje_stock_insuficiente(
                    detalle=detalle,
                    inventario=inventario,
                )
            )

        # Descontar inventario al entregar la dosificación.
        inventario.cantidad -= cantidad

        if inventario.cantidad <= 0:
            inventario.cantidad = Decimal("0")
            inventario.estado = Inventario.Estado.AGOTADO
        else:
            inventario.estado = Inventario.Estado.DISPONIBLE

        inventario.save(
            update_fields=[
                "cantidad",
                "estado",
                "updated_at",
            ]
        )

        # Registrar la salida de inventario.
        MovimientoInventario.objects.create(
            inventario=inventario,
            usuario=usuario,
            cantidad=cantidad,
            fecha=timezone.now(),
            tipo_movimiento="salida",
            motivo=(
                f"Entrega de dosificación #{dosificacion.id} "
                f"para orden de producción "
                f"{dosificacion.orden_produccion.numero}"
            ),
            observaciones=detalle.observaciones,
        )

    dosificacion.estado = Dosificacion.Estado.ENTREGADA
    dosificacion.save(
        update_fields=["estado", "updated_at"]
    )

    return dosificacion


def _obtener_inventario(*, detalle, unidad_medida):
    """
    Busca el inventario del material correspondiente,
    excluyendo registros de otros tipos de materiales.
    """

    filtros = {
        "unidad_medida": unidad_medida,
        "producto__isnull": True,
    }

    if detalle.materia_prima_id:
        filtros.update({
            "materia_prima_id": detalle.materia_prima_id,
            "pintura__isnull": True,
            "disolvente__isnull": True,
            "tesa__isnull": True,
        })

    elif detalle.pintura_id:
        filtros.update({
            "pintura_id": detalle.pintura_id,
            "materia_prima__isnull": True,
            "disolvente__isnull": True,
            "tesa__isnull": True,
        })

    elif detalle.disolvente_id:
        filtros.update({
            "disolvente_id": detalle.disolvente_id,
            "materia_prima__isnull": True,
            "pintura__isnull": True,
            "tesa__isnull": True,
        })

    elif detalle.tesa_id:
        filtros.update({
            "tesa_id": detalle.tesa_id,
            "materia_prima__isnull": True,
            "pintura__isnull": True,
            "disolvente__isnull": True,
        })

    else:
        raise ValidationError(
            f"El detalle de dosificación {detalle.id} "
            "no tiene material asignado."
        )

    return (
        Inventario.objects
        .select_for_update()
        .filter(**filtros)
        .order_by("id")
        .first()
    )


def _nombre_material(detalle):
    if detalle.materia_prima_id:
        return detalle.materia_prima.nombre

    if detalle.pintura_id:
        return detalle.pintura.nombre

    if detalle.disolvente_id:
        return detalle.disolvente.nombre

    if detalle.tesa_id:
        return detalle.tesa.nombre

    return "material desconocido"


def _mensaje_inventario_no_encontrado(detalle):
    return (
        f"No existe inventario disponible para el material "
        f"'{_nombre_material(detalle)}' con unidad de medida "
        f"'{detalle.unidad_medida}'."
    )


def _mensaje_stock_insuficiente(*, detalle, inventario):
    return (
        f"Stock insuficiente para '{_nombre_material(detalle)}'. "
        f"Stock disponible: {inventario.cantidad} "
        f"{inventario.unidad_medida}. "
        f"Cantidad solicitada: {detalle.cantidad} "
        f"{detalle.unidad_medida}."
    )
