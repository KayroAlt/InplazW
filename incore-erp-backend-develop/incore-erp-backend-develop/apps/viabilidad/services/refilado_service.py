"""
Refilado: corte a medida de una bobina ya extruida (e impresa, si lleva impresión).

El corte se marca en el pedido (`PedidoDetalle.ancho_corte`) y no en la especificación del
producto, así que no forma parte de la viabilidad comercial: la máquina se evalúa al crear la ruta.
"""
from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone

from apps.productos.services.bolsa_dimensions import dimension_para_maquinaria
from apps.recursos.models import Equipo
from apps.viabilidad.models import EvaluacionProceso, ResultadoViabilidad

PROCESO = "refilado"


def ancho_bobina(fuente_tecnica) -> Decimal | None:
    """Ancho en cm con el que la bobina sale de Extrusión. None si el producto no es una bobina."""
    if fuente_tecnica is None:
        return None
    if hasattr(fuente_tecnica, "especificacion_bobina_version"):
        bobina = next(iter(fuente_tecnica.especificacion_bobina_version.all()), None)
    else:
        try:
            bobina = fuente_tecnica.especificacion_bobina
        except ObjectDoesNotExist:
            bobina = None
    if bobina is None:
        return None
    ancho = dimension_para_maquinaria(bobina, "ancho_doblado", "ancho_desdoblado")
    return ancho if ancho is not None else getattr(bobina, "ancho", None)


def _criterios(capacidad, ancho_entrada, ancho_salida) -> list[dict]:
    if capacidad is None:
        return []
    return [
        {
            "criterio": criterio, "valor_solicitado": float(valor), "minimo": float(minimo), "maximo": float(maximo),
            "cumple": minimo <= valor <= maximo,
        }
        for criterio, valor, minimo, maximo in (
            ("ancho_entrada", ancho_entrada, capacidad.ancho_entrada_min, capacidad.ancho_entrada_max),
            ("ancho_salida", ancho_salida, capacidad.ancho_salida_min, capacidad.ancho_salida_max),
        )
        if valor is not None
    ]


def evaluar_refilado(evaluacion_viabilidad, ancho_entrada, ancho_salida, usuario) -> EvaluacionProceso:
    """
    Guarda qué máquinas del área Refilado pueden hacer el corte.

    Una máquina sin capacidad registrada se acepta: los anchos solo descartan cuando se conocen.
    Lanza ValueError si ninguna sirve.
    """
    maquinas = (
        Equipo.objects.filter(
            maquinaria__area_produccion__nombre__icontains=PROCESO, estado=Equipo.Estado.OPERATIVO,
        )
        .select_related("maquinaria__capacidades_refilado").order_by("codigo")
    )
    evaluadas = []
    for equipo in maquinas:
        criterios = _criterios(getattr(equipo.maquinaria, "capacidades_refilado", None), ancho_entrada, ancho_salida)
        evaluadas.append((equipo, criterios, all(c["cumple"] for c in criterios)))
    if not evaluadas:
        raise ValueError("No hay ninguna máquina operativa en el área Refilado. Regístrela en Maquinaria.")
    if not any(viable for _, _, viable in evaluadas):
        raise ValueError(f"Ninguna máquina de Refilado admite cortar de {ancho_entrada} a {ancho_salida} cm.")

    ahora = timezone.now()
    proceso = EvaluacionProceso.objects.create(
        evaluacion_viabilidad=evaluacion_viabilidad, usuario=usuario, proceso=PROCESO,
        fecha_inicio=ahora, fecha_fin=ahora, estado=EvaluacionProceso.Estado.COMPLETADA,
        observaciones=f"Corte a medida de {ancho_entrada} a {ancho_salida} cm.",
    )
    # Se recomienda la primera máquina cuya capacidad se conoce; si no hay, la primera que sirva.
    viables = sorted((e for e in evaluadas if e[2]), key=lambda e: not e[1])
    recomendada = viables[0][0]
    ResultadoViabilidad.objects.bulk_create(
        ResultadoViabilidad(
            evaluacion_proceso=proceso, usuario=usuario, equipo=equipo,
            resultado="viable" if viable else "no_viable", puntaje_viabilidad=100 if viable else 0,
            criterios_evaluados=criterios, es_recomendada=equipo == recomendada, fecha_evaluacion=ahora,
            observacion="" if criterios else "Sin capacidad de refilado registrada.",
        )
        for equipo, criterios, viable in evaluadas
    )
    return proceso
