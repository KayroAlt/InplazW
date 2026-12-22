"""
Lectura para la pantalla Ejecución: cada ID con su ruta, sus etapas y lo que falta hacer.

Pedido, producto, kg y avance salen de `indice_cartera` para no duplicar cálculos; aquí
solo se agregan las operaciones reales y el paso siguiente.
"""
from __future__ import annotations

from decimal import Decimal

from django.db.models import Prefetch

from apps.calidad.models import ControlCalidad
from apps.produccion.models import OrdenProduccion, OrdenRuta, ProduccionOperacion
from apps.produccion.permisos import puede_ejecutar, puede_gestionar
from apps.produccion.services import programacion_service as prog
from apps.produccion.services.pedidos_ids_service import _fase_key, es_unidad_kg
from apps.productos.services.homologacion_service import (
    mensaje_bloqueo_homologacion,
    producto_version_de_pedido_detalle,
)

CERO = Decimal("0")
PASOS = {
    "crear_ruta": "Crear ruta",
    "aprobar": "Aprobar ruta",
    "iniciar": "Por iniciar",
    "producir": "En producción",
    "calidad": "Calidad final",
    "completada": "Completado",
}


def _ordenes(ids):
    operaciones = (
        ProduccionOperacion.objects.exclude(estado=ProduccionOperacion.Estado.CANCELADA)
        .select_related("equipo", "ruta_operacion__ruta_paso")
        .prefetch_related(
            "resultados_produccion__lote__bobinas",
            "mermas__usuario",
            "reaperturas__usuario",
            "reaperturas__control_calidad",
            Prefetch(
                "controles_calidad",
                queryset=ControlCalidad.objects.filter(
                    momento_control=ControlCalidad.MomentoControl.FINAL,
                ).select_related("usuario").order_by("-fecha_control", "-id"),
            ),
        )
        .order_by("numero_operacion")
    )
    return (
        OrdenProduccion.objects.filter(id__in=list(ids))
        .exclude(estado=OrdenProduccion.Estado.CANCELADA)
        .select_related("pedido_detalle")
        .prefetch_related(Prefetch(
            "rutas",
            queryset=OrdenRuta.objects.exclude(estado=OrdenRuta.Estado.CANCELADA)
            .order_by("-id").prefetch_related(Prefetch("operaciones", queryset=operaciones)),
        ))
        .order_by("id")
    )


def _suma_kg(filas):
    """Kg de resultados o mermas; None si alguno está en unidades y no tiene peso."""
    total = CERO
    for fila in filas:
        peso = getattr(fila, "peso_obtenido", None)
        if peso is None:
            if not es_unidad_kg(fila.unidad_medida):
                return None
            peso = fila.cantidad
        total += peso
    return total


def _suma_unidades(filas):
    en_unidades = [fila.cantidad for fila in filas if not es_unidad_kg(fila.unidad_medida)]
    return sum(en_unidades, CERO) if en_unidades else None


def _nombre(usuario):
    return (usuario.get_full_name() or usuario.username) if usuario else ""


def _operacion_json(orden, operacion, lineas):
    paso = operacion.ruta_operacion.ruta_paso.nombre
    clave = _fase_key(paso)
    resultados = list(operacion.resultados_produccion.all())
    mermas = list(operacion.mermas.all())
    control = next(iter(operacion.controles_calidad.all()), None)
    reaperturas = list(operacion.reaperturas.all())
    if control and any(r.control_calidad_id == control.id for r in reaperturas):
        control = None  # Ese rechazo ya se atendió: falta una nueva inspección.
    programada = prog.maquina_programada(orden.id, paso, lineas)
    detalle = orden.pedido_detalle
    por_kilo = detalle is not None and (detalle.venta_por or "").lower() == "kilo"
    return {
        "id": operacion.id,
        "numero": operacion.numero_operacion,
        "clave": clave,
        "etapa": prog.NOMBRES_FASE.get(clave, paso),
        "estado": operacion.estado,
        "equipo": prog._equipo_json(operacion.equipo),
        # Solo cuando difiere: la cola no cuenta lo producido en otra máquina.
        "maquina_programada": (
            prog._equipo_json(programada) if programada and programada.id != operacion.equipo_id else None
        ),
        "iniciada_en": operacion.fecha_inicio_real,
        "finalizada_en": operacion.fecha_fin_real,
        "unidad_sugerida": "unidad" if clave == "confeccion" and not por_kilo else "kg",
        "requiere_peso": por_kilo,
        "registros": len(resultados),
        "kg_producidos": prog._q(_suma_kg(resultados)),
        "unidades_producidas": prog._q(_suma_unidades(resultados)),
        "kg_merma": prog._q(_suma_kg(mermas)),
        "calidad_final": {
            "resultado": control.resultado,
            "observaciones": control.observaciones,
            "usuario": _nombre(control.usuario),
            "fecha": control.fecha_control,
        } if control else None,
        "reaperturas": [
            {
                "id": r.id,
                "motivo": r.motivo,
                "rechazo": r.control_calidad.observaciones,
                "usuario": _nombre(r.usuario),
                "fecha": r.created_at,
            }
            for r in reaperturas
        ],
    }


def _paso(orden, operaciones):
    """Paso pendiente del ID y la operación a la que corresponde."""
    if orden.estado == OrdenProduccion.Estado.COMPLETADA:
        return "completada", None
    if not operaciones:
        return "crear_ruta", None
    if orden.estado in (OrdenProduccion.Estado.PLANIFICADA, OrdenProduccion.Estado.REVISION_JEFE):
        return "aprobar", None
    for operacion in operaciones:
        if operacion["estado"] == ProduccionOperacion.Estado.EN_PROCESO:
            return "producir", operacion
        if operacion["estado"] == ProduccionOperacion.Estado.PENDIENTE:
            return "iniciar", operacion
        calidad = operacion["calidad_final"]
        if not calidad or calidad["resultado"] != ControlCalidad.Resultado.APROBADO:
            return "calidad", operacion
    return "completada", None


def _id_json(orden, ctx, lineas):
    ruta = next(iter(orden.rutas.all()), None)
    operaciones = [_operacion_json(orden, o, lineas) for o in ruta.operaciones.all()] if ruta else []
    paso, actual = _paso(orden, operaciones)
    return {
        **ctx.json_basico(),
        "lote": orden.lote,
        "revision_comercial": orden.estado_revision_comercial,
        "revision_comercial_label": orden.get_estado_revision_comercial_display(),
        "paso": paso,
        "paso_label": PASOS[paso],
        "operacion_actual": actual["id"] if actual else None,
        "operaciones": operaciones,
    }


def listar(usuario):
    indice = prog.indice_cartera()
    lineas = prog.lineas_programadas(indice)
    return {
        "puede_gestionar": puede_gestionar(usuario),
        "puede_ejecutar": puede_ejecutar(usuario),
        "ids": [_id_json(orden, indice[orden.id], lineas) for orden in _ordenes(indice)],
    }


def _bloqueo(orden):
    """Motivo por el que el ID todavía no puede iniciar, además de su ruta."""
    if orden.estado == OrdenProduccion.Estado.COMPLETADA:
        return None
    if orden.pedido_detalle_id and (
        orden.estado_revision_comercial != OrdenProduccion.EstadoRevisionComercial.ACEPTADA
    ):
        return f"Orden de trabajo: {orden.get_estado_revision_comercial_display().lower()}."
    return mensaje_bloqueo_homologacion(
        producto_version_de_pedido_detalle(orden.pedido_detalle, orden.evaluacion_viabilidad)
    )


def detalle(orden_id, usuario):
    """Un ID con los registros de cada etapa y las máquinas alternativas. None si no existe."""
    ctx = prog.indice_cartera().get(orden_id)
    orden = _ordenes([orden_id]).first() if ctx else None
    if orden is None:
        return None
    lineas = prog.lineas_programadas([orden_id])
    data = _id_json(orden, ctx, lineas)
    ruta = next(iter(orden.rutas.all()), None)
    modelos = {o.id: o for o in ruta.operaciones.all()} if ruta else {}
    for fila in data["operaciones"]:
        operacion = modelos[fila["id"]]
        fila["resultados"] = [
            {
                "id": r.id,
                "lote": r.lote.codigo if r.lote else r.codigo,
                "cantidad": prog._q(r.cantidad),
                "unidad": "kg" if es_unidad_kg(r.unidad_medida) else r.unidad_medida,
                "peso_kg": prog._q(r.peso_obtenido),
                "bobinas": len(r.lote.bobinas.all()) if r.lote else 0,
                "fecha": r.created_at,
                "observaciones": r.observaciones,
            }
            for r in operacion.resultados_produccion.all()
        ]
        fila["mermas"] = [
            {
                "id": m.id,
                "clasificacion": m.get_clasificacion_display() or "",
                "cantidad": prog._q(m.cantidad),
                "unidad": m.unidad_medida,
                "fecha": m.fecha_merma,
                "usuario": _nombre(m.usuario),
                "observaciones": m.observaciones,
            }
            for m in operacion.mermas.all()
        ]
        fila["alternativas"] = [
            {**prog._equipo_json(r.equipo), "recomendada": r.es_recomendada}
            for r in operacion.resultado_viabilidad.evaluacion_proceso.resultados_viabilidad
            .filter(resultado="viable").select_related("equipo").order_by("equipo__codigo")
        ] if operacion.estado == ProduccionOperacion.Estado.PENDIENTE else []
    return {
        "puede_gestionar": puede_gestionar(usuario),
        "puede_ejecutar": puede_ejecutar(usuario),
        "bloqueo": _bloqueo(orden),
        **data,
    }
