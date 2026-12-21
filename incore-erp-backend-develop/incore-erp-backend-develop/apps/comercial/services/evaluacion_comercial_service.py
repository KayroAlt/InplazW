from django.db import transaction
from django.utils import timezone

from apps.comercial.models import (
    SolicitudComercial,
    EspecificacionProductoSolicitado,
    EspecificacionProductoSolicitadoVersion,
)
from apps.viabilidad.models import EvaluacionComercial


@transaction.atomic
def crear_evaluacion_comercial(
    especificacion_producto_version_id,
    usuario,
    resultado,
    observaciones="",
    fecha=None,
):
    """
    Registra la evaluación comercial de una versión de especificación
    y permite que posteriormente pase a viabilidad.
    """

    especificacion_version = EspecificacionProductoSolicitadoVersion.objects.select_related(
        "especificacion_producto_solicitado__solicitud_comercial"
    ).get(id=especificacion_producto_version_id)

    especificacion = especificacion_version.especificacion_producto_solicitado
    solicitud = especificacion.solicitud_comercial

    evaluacion = EvaluacionComercial.objects.create(
        especificacion_producto_solicitado_version=especificacion_version,
        usuario=usuario,
        resultado=resultado,
        fecha=fecha or timezone.now(),
        observaciones=observaciones,
    )

    if resultado.lower() in ["aprobado", "aprobada", "viable"]:
        solicitud.estado = SolicitudComercial.Estado.EN_VIABILIDAD
    elif resultado.lower() in ["rechazado", "rechazada", "no_viable"]:
        solicitud.estado = SolicitudComercial.Estado.RECHAZADA

    solicitud.save(update_fields=["estado", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Evaluación comercial registrada correctamente",
        "evaluacion_comercial": evaluacion.id,
        "solicitud_comercial": solicitud.id,
        "especificacion_producto_version": especificacion_version.id,
        "resultado": evaluacion.resultado,
        "estado_solicitud": solicitud.estado,
    }
