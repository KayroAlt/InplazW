"""
Servicio para aprobación de jefe de producción.

Permite al jefe de producción aprobar planificaciones y modificar
máquinas seleccionadas antes de iniciar la producción.
"""

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.conf import settings

from apps.produccion.models import (
    OrdenProduccion,
    ProduccionOperacion,
)
from apps.recursos.models import Equipo
from apps.viabilidad.models import ResultadoViabilidad


@transaction.atomic
def aprobar_planificacion_jefe(orden_produccion_id, usuario, observaciones=""):
    """
    Aprueba la planificación de producción.
    
    Args:
        orden_produccion_id: ID de la OrdenProduccion
        usuario: Usuario que aprueba (jefe de producción)
        observaciones: Observaciones de la aprobación
    
    Returns:
        dict: Resultado de la aprobación
    """
    orden = OrdenProduccion.objects.select_for_update().get(id=orden_produccion_id)
    
    if orden.estado != OrdenProduccion.Estado.PLANIFICADA:
        return {
            "exito": False,
            "mensaje": "Solo se pueden aprobar órdenes en estado planificada"
        }
    
    # Validar que tenga ruta configurada
    if not orden.rutas.exists():
        return {
            "exito": False,
            "mensaje": "La orden no tiene ruta de producción configurada"
        }

    operaciones = ProduccionOperacion.objects.filter(orden_ruta__orden_produccion=orden)
    if not operaciones.exists():
        return {"exito": False, "mensaje": "La ruta no tiene operaciones para revisar."}
    if operaciones.exclude(
        resultado_viabilidad__evaluacion_proceso__evaluacion_viabilidad=orden.evaluacion_viabilidad,
        resultado_viabilidad__resultado="viable",
    ).exists():
        return {"exito": False, "mensaje": "La ruta contiene máquinas que no están aprobadas como viables para esta evaluación."}
    if operaciones.exclude(equipo_id=F("resultado_viabilidad__equipo_id")).exists():
        return {"exito": False, "mensaje": "La máquina de una operación no coincide con su resultado de viabilidad."}
    
    orden.estado = OrdenProduccion.Estado.APROBADA_JEFE
    orden.jefe_produccion = usuario
    orden.fecha_aprobacion_jefe = timezone.now()
    orden.observaciones_jefe = observaciones
    orden.save()
    
    return {
        "exito": True,
        "mensaje": "Planificación aprobada correctamente",
        "orden_id": orden.id
    }


@transaction.atomic
def modificar_maquina_operacion(produccion_operacion_id, equipo_id, usuario, observaciones=""):
    """
    Permite al jefe modificar la máquina seleccionada para una operación.
    
    Args:
        produccion_operacion_id: ID de la ProduccionOperacion
        equipo_id: ID del nuevo Equipo
        usuario: Usuario que realiza la modificación
        observaciones: Motivo de la modificación
    
    Returns:
        dict: Resultado de la modificación
    """
    operacion = ProduccionOperacion.objects.select_for_update().get(id=produccion_operacion_id)
    
    if operacion.estado != ProduccionOperacion.Estado.PENDIENTE:
        return {
            "exito": False,
            "mensaje": "Solo se pueden modificar operaciones pendientes"
        }

    orden = operacion.orden_ruta.orden_produccion
    # Las etapas posteriores se programan cuando la orden ya está en marcha: la máquina
    # puede cambiarse mientras la operación siga pendiente.
    if orden.estado in (OrdenProduccion.Estado.COMPLETADA, OrdenProduccion.Estado.CANCELADA):
        return {"exito": False, "mensaje": "La orden ya está cerrada: no se puede cambiar la máquina."}
    
    equipo = Equipo.objects.filter(id=equipo_id).first()
    if not equipo:
        return {"exito": False, "mensaje": "El equipo indicado no existe."}

    evaluacion_proceso = operacion.resultado_viabilidad.evaluacion_proceso
    if evaluacion_proceso.evaluacion_viabilidad_id != orden.evaluacion_viabilidad_id:
        return {"exito": False, "mensaje": "La operación no pertenece a la viabilidad de esta orden."}
    resultado_viabilidad = ResultadoViabilidad.objects.filter(
        evaluacion_proceso=evaluacion_proceso,
        equipo=equipo,
        resultado="viable",
    ).first()
    if not resultado_viabilidad:
        return {
            "exito": False,
            "mensaje": f"El equipo {equipo.nombre} no es técnicamente viable para el proceso {evaluacion_proceso.proceso} de esta versión.",
        }

    equipo_anterior = operacion.equipo
    operacion.equipo = equipo
    operacion.resultado_viabilidad = resultado_viabilidad
    operacion.observaciones += (
        f"\n[Selección producción {timezone.now().isoformat()}] "
        f"{usuario.username}: {equipo_anterior.nombre} -> {equipo.nombre}. "
        f"{observaciones}"
    )
    operacion.save()
    
    return {
        "exito": True,
        "mensaje": "Máquina modificada correctamente",
        "operacion_id": operacion.id,
        "equipo": equipo.nombre,
        "resultado_viabilidad": resultado_viabilidad.id,
    }
