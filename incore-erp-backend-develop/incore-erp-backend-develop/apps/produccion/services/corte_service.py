"""
Corte a medida: el pedido indica el ancho final de una bobina y eso agrega Refilado a su ruta.

Supuestos por confirmar con la planta, reunidos aquí para cambiarlos en un solo lugar:
- Solo se cortan bobinas y el ancho final es menor que el de la bobina extruida.
- Se define por producto del pedido y vale para todos sus ID, hasta que uno tenga ruta creada.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from apps.comercial.models import PedidoDetalle
from apps.produccion.models import OrdenProduccion, OrdenRuta, PlanDetalle
from apps.produccion.services import programacion_service as prog
from apps.produccion.services.pedidos_ids_service import NOMBRES_FASE, _fuente_tecnica
from apps.viabilidad.services import refilado_service as refilado


class CorteError(ValueError):
    """Regla de negocio incumplida; el mensaje se muestra al usuario."""


@transaction.atomic
def definir_corte(detalle: PedidoDetalle, ancho: Decimal | None) -> PedidoDetalle:
    """Marca el corte a medida con su ancho final en cm; None lo quita."""
    detalle = PedidoDetalle.objects.select_for_update(of=("self",)).get(pk=detalle.pk)
    if detalle.ancho_corte == ancho:
        return detalle
    if detalle.version_aceptada_id and not detalle.version_aceptada.vigente:
        raise CorteError("El producto pertenece a una versión sustituida del pedido.")
    # Crear la ruta bloquea la orden: así no se decide con un ancho que está cambiando.
    ordenes = list(
        OrdenProduccion.objects.select_for_update().filter(pedido_detalle=detalle)
        .exclude(estado=OrdenProduccion.Estado.CANCELADA)
    )
    con_ruta = (
        OrdenRuta.objects.filter(orden_produccion__in=ordenes).exclude(estado=OrdenRuta.Estado.CANCELADA)
        .select_related("orden_produccion").first()
    )
    if con_ruta:
        raise CorteError(f"El ID {con_ruta.orden_produccion.numero} ya tiene ruta: el corte se define antes de crearla.")
    if ancho is None:
        linea = next(
            (
                fila for fila in PlanDetalle.objects.filter(
                    orden_produccion__in=ordenes, plan_produccion__estado__in=prog.ESTADOS_ABIERTOS,
                ).select_related("orden_produccion", "plan_produccion__area_produccion")
                if fila.plan_produccion.area_produccion_id
                and prog.coincide_area(fila.plan_produccion.area_produccion.nombre, NOMBRES_FASE[refilado.PROCESO])
            ),
            None,
        )
        if linea:
            raise CorteError(
                f"El ID {linea.orden_produccion.numero} está en el cronograma {linea.plan_produccion.numero} de Refilado: "
                "quítelo de ahí primero."
            )
    else:
        bobina = refilado.ancho_bobina(_fuente_tecnica(detalle))
        if bobina is None:
            raise CorteError("Solo se cortan a medida las bobinas.")
        if ancho >= bobina:
            raise CorteError(f"El ancho final debe ser menor que el de la bobina ({bobina.normalize():f} cm).")
    detalle.ancho_corte = ancho
    detalle.save(update_fields=["ancho_corte", "updated_at"])
    return detalle
