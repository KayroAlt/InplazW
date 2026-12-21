
from decimal import Decimal
from django.db import transaction

from rest_framework.exceptions import ValidationError

from apps.produccion.models import (
    OrdenProduccion,
    ProduccionOperacion,
    ParametrosExtrusionOT,
    ParametrosFlexografiaOT,
    ParametrosConfeccionOT,
    HistorialCambioParametroOT,
)

from apps.produccion.serializers import (
    ParametrosExtrusionOTSerializer,
    ParametrosFlexografiaOTSerializer,
    ParametrosConfeccionOTSerializer,
)


SERIALIZERS_POR_AREA = {
    "extrusion": (
        ParametrosExtrusionOT,
        ParametrosExtrusionOTSerializer,
    ),
    "flexografia": (
        ParametrosFlexografiaOT,
        ParametrosFlexografiaOTSerializer,
    ),
    "confeccion": (
        ParametrosConfeccionOT,
        ParametrosConfeccionOTSerializer,
    ),
}


def _valor_auditoria(valor):
    """Convierte valores de modelos a formatos compatibles con JSON."""

    if valor is None:
        return None

    if isinstance(valor, dict):
        return {clave: _valor_auditoria(item) for clave, item in valor.items()}

    if hasattr(valor, "all") and callable(valor.all):
        return [
            {
                field.name: _valor_auditoria(getattr(item, field.attname))
                for field in item._meta.concrete_fields
                if field.name not in {"id", "parametros_flexografia"}
            }
            for item in valor.all()
        ]

    if hasattr(valor, "pk"):
        return valor.pk

    if isinstance(valor, Decimal):
        return str(valor)

    if hasattr(valor, "isoformat"):
        return valor.isoformat()

    if isinstance(valor, (list, tuple)):
        return [_valor_auditoria(item) for item in valor]

    return valor


def _validar_orden_modificable(orden):
    """Impide modificar parámetros cuando la producción ya comenzó."""

    estados_permitidos = [
        OrdenProduccion.Estado.PLANIFICADA,
        OrdenProduccion.Estado.REVISION_JEFE,
        OrdenProduccion.Estado.APROBADA_JEFE,
    ]

    if orden.estado not in estados_permitidos:
        raise ValidationError(
            "No se pueden modificar los parámetros de una OT "
            "que ya inició, finalizó o fue cancelada."
        )

    operacion_iniciada = ProduccionOperacion.objects.filter(
        orden_ruta__orden_produccion=orden,
        estado__in=[
            ProduccionOperacion.Estado.EN_PROCESO,
            ProduccionOperacion.Estado.COMPLETADA,
        ],
    ).exists()

    if operacion_iniciada:
        raise ValidationError(
            "Los parámetros están bloqueados porque la producción ya inició."
        )

    fecha_inicio_registrada = ProduccionOperacion.objects.filter(
        orden_ruta__orden_produccion=orden,
        fecha_inicio_real__isnull=False,
    ).exists()

    if fecha_inicio_registrada:
        raise ValidationError(
            "Los parámetros están bloqueados porque existe una operación iniciada."
        )


@transaction.atomic
def actualizar_parametros_ot(
    orden_produccion_id,
    area,
    datos,
    usuario,
    observacion="",
):
    """
    Actualiza los parámetros de un área de una OT
    y registra individualmente cada cambio en el historial.
    """

    if area not in SERIALIZERS_POR_AREA:
        raise ValidationError({
            "area": "Área inválida. Use extrusion, flexografia o confeccion."
        })

    orden = (
        OrdenProduccion.objects
        .select_for_update()
        .filter(pk=orden_produccion_id)
        .first()
    )

    if not orden:
        raise ValidationError("La orden de producción no existe.")

    _validar_orden_modificable(orden)

    modelo, serializer_class = SERIALIZERS_POR_AREA[area]

    parametros = modelo.objects.filter(
        orden_produccion=orden
    ).first()

    if not parametros:
        raise ValidationError(
            f"La OT no tiene parámetros inicializados para {area}."
        )

    serializer = serializer_class(
        instance=parametros,
        data=datos,
        partial=True,
    )

    serializer.is_valid(raise_exception=True)

    cambios = []

    for campo, valor_nuevo in serializer.validated_data.items():
        valor_anterior = getattr(parametros, campo)

        anterior_json = _valor_auditoria(valor_anterior)
        nuevo_json = _valor_auditoria(valor_nuevo)

        if anterior_json != nuevo_json:
            cambios.append({
                "campo": campo,
                "valor_anterior": anterior_json,
                "valor_nuevo": nuevo_json,
            })

    if not cambios:
        return {
            "exito": True,
            "mensaje": "No se detectaron cambios en los parámetros.",
            "parametros": parametros,
            "cambios": 0,
        }

    parametros_actualizados = serializer.save()

    HistorialCambioParametroOT.objects.bulk_create([
        HistorialCambioParametroOT(
            orden_produccion=orden,
            area=area,
            campo=cambio["campo"],
            valor_anterior=cambio["valor_anterior"],
            valor_nuevo=cambio["valor_nuevo"],
            usuario=usuario,
            observacion=observacion,
        )
        for cambio in cambios
    ])

    return {
        "exito": True,
        "mensaje": "Parámetros actualizados correctamente.",
        "parametros": parametros_actualizados,
        "cambios": len(cambios),
    }
