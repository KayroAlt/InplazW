from django.contrib.auth.models import Group
from django.db import transaction
from django.utils import timezone

from apps.notificacion.services import crear_notificacion_unica
from apps.produccion.models import OrdenProduccion


def _notificar_grupo_almacenes(orden):
    grupo = Group.objects.filter(name="Almacenes").first()
    if not grupo:
        return False

    destinatarios = grupo.user_set.filter(is_active=True).distinct()
    if not destinatarios.exists():
        return False

    detalle = orden.pedido_detalle
    for usuario in destinatarios:
        crear_notificacion_unica(
            usuario=usuario,
            clave_evento=f"orden-produccion:{orden.id}:aceptada-comercial:almacenes:{usuario.id}",
            tipo="orden_trabajo_lista_homologacion",
            titulo="Orden de trabajo aceptada: iniciar homologación",
            mensaje=(
                f"La ejecutiva aceptó la orden {orden.numero}, correspondiente al "
                f"pedido {detalle.pedido.numero}. Puede iniciar la homologación del producto."
            ),
            prioridad="media",
            entidad_tipo="orden_produccion",
            entidad_id=orden.id,
        )
    return True


def _notificar_grupo_jefe_rechazo(orden, observaciones):
    grupo = Group.objects.filter(name="Jefe de Producción").first()
    if not grupo:
        return False

    destinatarios = grupo.user_set.filter(is_active=True).distinct()
    if not destinatarios.exists():
        return False

    for usuario in destinatarios:
        crear_notificacion_unica(
            usuario=usuario,
            clave_evento=(
                f"orden-produccion:{orden.id}:rechazada-comercial:jefe:{usuario.id}"
                f":{orden.fecha_revision_comercial:%Y%m%d%H%M%S%f}"
            ),
            tipo="orden_trabajo_rechazada_comercial",
            titulo="Orden de trabajo observada por Comercial",
            mensaje=(
                f"La orden {orden.numero} del pedido {orden.pedido_detalle.pedido.numero} "
                f"fue rechazada por Comercial. Observaciones: {observaciones}"
            ),
            prioridad="alta",
            entidad_tipo="orden_produccion",
            entidad_id=orden.id,
        )
    return True


@transaction.atomic
def revisar_orden_produccion_comercial(
    orden_produccion_id,
    usuario,
    decision,
    observaciones="",
):
    """Registra la aceptación o rechazo comercial de una OT individual."""
    orden = (
        OrdenProduccion.objects.select_for_update(of=("self",))
        .select_related("pedido_detalle__pedido")
        .get(id=orden_produccion_id)
    )

    if not orden.pedido_detalle_id:
        return {
            "exito": False,
            "mensaje": "Esta orden no está vinculada a un detalle de pedido y no puede revisarse desde este flujo.",
        }

    if orden.estado_revision_comercial != OrdenProduccion.EstadoRevisionComercial.PENDIENTE:
        return {
            "exito": False,
            "mensaje": "Esta orden de trabajo ya fue revisada comercialmente.",
            "estado_revision_comercial": orden.estado_revision_comercial,
        }

    decision = (decision or "").strip().lower()
    if decision not in ("aceptar", "rechazar"):
        return {
            "exito": False,
            "mensaje": "La decisión debe ser 'aceptar' o 'rechazar'.",
        }

    observaciones = (observaciones or "").strip()
    if decision == "rechazar" and not observaciones:
        return {
            "exito": False,
            "mensaje": "Debe indicar el motivo del rechazo de la orden de trabajo.",
        }

    orden.estado_revision_comercial = (
        OrdenProduccion.EstadoRevisionComercial.ACEPTADA
        if decision == "aceptar"
        else OrdenProduccion.EstadoRevisionComercial.RECHAZADA
    )
    orden.revisada_comercialmente_por = usuario
    orden.fecha_revision_comercial = timezone.now()
    orden.observaciones_revision_comercial = observaciones
    orden.save(update_fields=[
        "estado_revision_comercial",
        "revisada_comercialmente_por",
        "fecha_revision_comercial",
        "observaciones_revision_comercial",
        "updated_at",
    ])

    if decision == "aceptar":
        notificacion_almacenes = _notificar_grupo_almacenes(orden)
        mensaje = "Orden de trabajo aceptada. Se notificó a Almacenes para iniciar la homologación."
        notificacion_jefe = False
    else:
        notificacion_almacenes = False
        notificacion_jefe = _notificar_grupo_jefe_rechazo(orden, observaciones)
        mensaje = "Orden de trabajo rechazada. Se notificó al Jefe de Producción para su revisión."

    return {
        "exito": True,
        "mensaje": mensaje,
        "orden_produccion": orden.id,
        "numero_orden": orden.numero,
        "estado_revision_comercial": orden.estado_revision_comercial,
        "notificacion_almacenes_enviada": notificacion_almacenes,
        "notificacion_jefe_produccion_enviada": notificacion_jefe,
    }


@transaction.atomic
def reenviar_revision_comercial(orden_produccion_id, usuario):
    """Devuelve a Comercial una OT rechazada, cuando el Jefe de Producción ya la corrigió."""
    orden = (
        OrdenProduccion.objects.select_for_update(of=("self",))
        .select_related("pedido_detalle__pedido__cuenta_comercial__ejecutivo_asignado")
        .get(id=orden_produccion_id)
    )
    if orden.estado_revision_comercial != OrdenProduccion.EstadoRevisionComercial.RECHAZADA:
        return {"exito": False, "mensaje": "Solo se reenvían órdenes rechazadas por Comercial."}
    if orden.estado in (OrdenProduccion.Estado.CANCELADA, OrdenProduccion.Estado.COMPLETADA):
        return {"exito": False, "mensaje": "La orden de trabajo ya está cancelada o completada."}

    # El motivo del rechazo se conserva: Comercial lo ve al revisar de nuevo.
    orden.estado_revision_comercial = OrdenProduccion.EstadoRevisionComercial.PENDIENTE
    orden.save(update_fields=["estado_revision_comercial", "updated_at"])

    ejecutivo = orden.pedido_detalle.pedido.cuenta_comercial.ejecutivo_asignado
    if ejecutivo is not None and ejecutivo.is_active:
        crear_notificacion_unica(
            usuario=ejecutivo,
            clave_evento=(
                f"orden-produccion:{orden.id}:reenviada-comercial:{ejecutivo.id}"
                f":{timezone.now():%Y%m%d%H%M%S%f}"
            ),
            tipo="orden_trabajo_revision_comercial",
            titulo="Orden de trabajo corregida: revisar de nuevo",
            mensaje=(
                f"{usuario.get_full_name() or usuario.username} reenvió la orden {orden.numero} "
                f"del pedido {orden.pedido_detalle.pedido.numero}. Revísela y acéptela o rechácela."
            ),
            prioridad="media",
            entidad_tipo="orden_produccion",
            entidad_id=orden.id,
        )
    return {
        "exito": True,
        "mensaje": f"La orden {orden.numero} volvió a Comercial para su revisión.",
        "orden_produccion": orden.id,
        "estado_revision_comercial": orden.estado_revision_comercial,
    }
