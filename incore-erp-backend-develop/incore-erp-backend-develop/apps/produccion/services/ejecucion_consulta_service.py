"""
Lectura para la pantalla Ejecución: cada ID con su ruta, sus etapas y lo que falta hacer.

Pedido, producto, kg y avance salen de `indice_cartera` para no duplicar cálculos; aquí
solo se agregan las operaciones reales y el paso siguiente.
"""
from __future__ import annotations

from decimal import Decimal

from django.db.models import Prefetch

from apps.calidad.models import ControlCalidad
from apps.inventario.services import mezclado_service as mezclado
from apps.produccion.models import OrdenProduccion, OrdenRuta, ProduccionOperacion
from apps.produccion.permisos import puede_ejecutar, puede_gestionar
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_service as wip
from apps.produccion.services.formato import nombre_desperdicio
from apps.produccion.services.liberacion_service import RUTAS_VERSION
from apps.produccion.services.pedidos_ids_service import _fase_key, es_unidad_kg
from apps.productos.services.homologacion_service import (
    mensaje_bloqueo_homologacion,
    producto_version_de_pedido_detalle,
)

CERO = Decimal("0")
MARCA_FINALIZACION = "[Finalización operación]:"
PASOS = {
    "crear_ruta": "Crear ruta",
    "aprobar": "Aprobar ruta",
    "iniciar": "Por iniciar",
    "producir": "En producción",
    "calidad": "Calidad final",
    "entregar": "Por entregar",
    "recibir": "Por recibir",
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
            "entregas_emitidas__area_destino",
            "entregas_recibidas",
            "paradas",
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
        .select_related("pedido_detalle", *[f"{ruta}__producto" for ruta in RUTAS_VERSION])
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


def _motivo_cierre(operacion):
    """Motivo escrito al finalizar la etapa con menos kg que el objetivo."""
    if operacion.estado != ProduccionOperacion.Estado.COMPLETADA:
        return ""
    return operacion.observaciones.rpartition(MARCA_FINALIZACION)[2].strip() if MARCA_FINALIZACION in operacion.observaciones else ""


def _paso_etapa(operacion, control, es_primera, saldo):
    """Lo que toca hacer en una etapa, sin mirar las demás. None si no le queda nada."""
    if operacion.estado == ProduccionOperacion.Estado.EN_PROCESO:
        return "producir"
    if operacion.estado == ProduccionOperacion.Estado.PENDIENTE:
        if es_primera or saldo.material > 0:
            return "iniciar"
        return "recibir" if saldo.por_recibir > 0 else "esperar"
    return None if control and control.resultado == ControlCalidad.Resultado.APROBADO else "calidad"


def _wip_json(orden, operacion, control, destino, saldo):
    """Material de la etapa: lo que recibió, lo que le queda y lo que puede entregar."""
    aprobada = control is not None and control.resultado == ControlCalidad.Resultado.APROBADO
    if destino:
        abierta = (
            orden.estado == OrdenProduccion.Estado.EN_PROCESO
            and destino.estado != ProduccionOperacion.Estado.COMPLETADA
        )
        hay_kg = bool(saldo.por_entregar)
    else:
        abierta = orden.estado in (OrdenProduccion.Estado.EN_PROCESO, OrdenProduccion.Estado.COMPLETADA)
        # Sin peso por unidad, los kg se conocen al pesar la entrega.
        hay_kg = saldo.por_entregar is None or saldo.por_entregar > 0
    return {
        "destino": wip.nombre_etapa(destino) if destino else wip.ALMACENES,
        "a_almacenes": destino is None,
        "aceptado": prog._q(saldo.aceptado),
        "por_aclarar": prog._q(saldo.por_aclarar),
        "falta_entregar": destino is not None or wip.falta_entregar_a_almacenes(orden, saldo),
        "recibido": None if saldo.es_primera else prog._q(saldo.recibido),
        # Lo recibido menos lo que salió a otra área sin trabajar: contra esto se compara lo anotado.
        "material": None if saldo.es_primera else prog._q(saldo.material),
        "por_recibir": prog._q(saldo.por_recibir),
        "por_procesar": prog._q(saldo.por_procesar),
        "entregado": prog._q(saldo.entregado),
        "en_transito": prog._q(saldo.en_transito),
        "por_entregar": prog._q(saldo.por_entregar),
        "puede_entregar": abierta and hay_kg and (control is None or aprobada),
        "requiere_visto_bueno": wip.EXIGE_VISTO_BUENO and not aprobada,
        # Terminado y sin entregar todo: si lo que hay no coincide con lo anotado, se puede volver a producir.
        "puede_corregir": destino is None and wip.puede_corregir(orden, saldo),
        # Material de la etapa que está en otra área, fuera de la ruta.
        "de_paso": [
            {
                "area": {"id": p.area.id, "nombre": p.area.nombre},
                "sin_procesar": p.sin_procesar,
                "kg": prog._q(p.kg),
                "motivo": p.motivo,
            }
            for p in wip.pasos_de(operacion)
        ],
    }


def _rechazo_json(orden, operacion, control, destino, saldo):
    """Lo que Almacenes devolvió con el ID terminado; None si no hay nada por corregir."""
    entrega = None if destino else wip.rechazo_de_almacenes(orden, operacion.entregas_emitidas.all(), control, saldo)
    return {
        "numero": entrega.numero,
        "kg": prog._q(entrega.kg),
        "motivo": entrega.motivo,
        "usuario": _nombre(entrega.cerrada_por),
        "fecha": entrega.cerrada_en,
    } if entrega else None


def _mezcla_json(operacion, flujo):
    """Mezcla del ID en Extrusión. `disponible` es None si nunca recibió: ya estaba en marcha."""
    return {
        "disponible": prog._q(flujo.en_area) if flujo and flujo.recibido > 0 else None,
        "en_transito": prog._q(flujo.en_transito if flujo else CERO),
        "impide_iniciar": (
            mezclado.mezcla_para_iniciar(flujo) if operacion.estado == ProduccionOperacion.Estado.PENDIENTE else None
        ),
    }


def maquinas_ocupadas():
    """Máquina → número del ID que se está haciendo en ella. Cada máquina trabaja un ID a la vez."""
    return dict(
        ProduccionOperacion.objects.filter(estado=ProduccionOperacion.Estado.EN_PROCESO)
        .values_list("equipo_id", "orden_ruta__orden_produccion__numero")
    )


def _operacion_json(orden, operacion, lineas, es_primera, destino, ratio, flujo, ocupadas):
    paso = operacion.ruta_operacion.ruta_paso.nombre
    clave = _fase_key(paso)
    resultados = list(operacion.resultados_produccion.all())
    mermas = list(operacion.mermas.all())
    control = next(iter(operacion.controles_calidad.all()), None)
    reaperturas = list(operacion.reaperturas.all())
    if control and any(r.control_calidad_id == control.id for r in reaperturas):
        control = None  # Ese rechazo ya se atendió: falta una nueva inspección.
    programada = prog.maquina_programada(orden.id, paso, lineas)
    saldo = wip.saldo_etapa(operacion, es_primera, ratio)
    detalle = orden.pedido_detalle
    por_kilo = detalle is not None and (detalle.venta_por or "").lower() == "kilo"
    return {
        "id": operacion.id,
        "numero": operacion.numero_operacion,
        "clave": clave,
        "etapa": prog.NOMBRES_FASE.get(clave, paso),
        "estado": operacion.estado,
        "equipo": prog._equipo_json(operacion.equipo),
        # Solo cuando difiere de la que se usa.
        "maquina_programada": (
            prog._equipo_json(programada) if programada and programada.id != operacion.equipo_id else None
        ),
        # ID que se hace en su máquina: mientras siga, esta etapa no puede empezar.
        "ocupada_por": (
            ocupadas.get(operacion.equipo_id) if operacion.estado == ProduccionOperacion.Estado.PENDIENTE else None
        ),
        "detenida": any(p.fin is None for p in operacion.paradas.all()),
        "iniciada_en": operacion.fecha_inicio_real,
        "finalizada_en": operacion.fecha_fin_real,
        "motivo_cierre": _motivo_cierre(operacion),
        "unidad_sugerida": "unidad" if clave == "confeccion" and not por_kilo else "kg",
        "requiere_peso": por_kilo,
        "registros": len(resultados),
        "kg_producidos": prog._q(_suma_kg(resultados)),
        "unidades_producidas": prog._q(_suma_unidades(resultados)),
        "kg_merma": prog._q(_suma_kg(mermas)),
        "paso": _paso_etapa(operacion, control, es_primera, saldo),
        "mezcla": _mezcla_json(operacion, flujo) if es_primera and clave == "extrusion" else None,
        "wip": _wip_json(orden, operacion, control, destino, saldo),
        "calidad_final": {
            "resultado": control.resultado,
            "observaciones": control.observaciones,
            "usuario": _nombre(control.usuario),
            "fecha": control.fecha_control,
        } if control else None,
        "rechazo_almacenes": _rechazo_json(orden, operacion, control, destino, saldo),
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
        # Producción terminó; el ID se completa cuando Almacenes acepta el producto (NEPA).
        ultima = operaciones[-1] if operaciones else None
        if ultima and ultima["wip"]["falta_entregar"]:
            return "entregar", ultima
        if ultima and Decimal(ultima["wip"]["en_transito"]) > 0:
            return "recibir", ultima
        return "completada", None
    if not operaciones:
        return "crear_ruta", None
    if orden.estado in (OrdenProduccion.Estado.PLANIFICADA, OrdenProduccion.Estado.REVISION_JEFE):
        return "aprobar", None
    for i, operacion in enumerate(operaciones):
        if operacion["paso"] == "esperar":
            # La anterior ya terminó: lo que falta es que entregue.
            return "entregar", operaciones[i - 1]
        if operacion["paso"]:
            return operacion["paso"], operacion
    return "completada", None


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


def _id_json(orden, ctx, lineas, flujo, ocupadas):
    ruta = next(iter(orden.rutas.all()), None)
    etapas = list(ruta.operaciones.all()) if ruta else []
    operaciones = [
        _operacion_json(orden, o, lineas, i == 0, etapas[i + 1] if i + 1 < len(etapas) else None, ctx.ratio_kg, flujo, ocupadas)
        for i, o in enumerate(etapas)
    ]
    paso, actual = _paso(orden, operaciones)
    return {
        **ctx.json_basico(),
        "lote": orden.lote,
        "revision_comercial": orden.estado_revision_comercial,
        "revision_comercial_label": orden.get_estado_revision_comercial_display(),
        "paso": paso,
        "paso_label": PASOS[paso],
        "bloqueo": _bloqueo(orden),
        "operacion_actual": actual["id"] if actual else None,
        "operaciones": operaciones,
    }


def listar(usuario):
    indice = prog.indice_cartera()
    lineas = prog.lineas_programadas(indice)
    flujos = mezclado.flujo_por_id(indice, indice)
    ocupadas = maquinas_ocupadas()
    return {
        "puede_gestionar": puede_gestionar(usuario),
        "puede_ejecutar": puede_ejecutar(usuario),
        "ids": [_id_json(orden, indice[orden.id], lineas, flujos.get(orden.id), ocupadas) for orden in _ordenes(indice)],
    }


def detalle(orden_id, usuario):
    """Un ID con los registros de cada etapa y las máquinas alternativas. None si no existe."""
    ctx = prog.indice_cartera().get(orden_id)
    orden = _ordenes([orden_id]).first() if ctx else None
    if orden is None:
        return None
    lineas = prog.lineas_programadas([orden_id])
    ocupadas = maquinas_ocupadas()
    data = _id_json(orden, ctx, lineas, mezclado.flujo_por_id([orden_id], {orden_id: ctx}).get(orden_id), ocupadas)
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
                "clasificacion": nombre_desperdicio(m),
                "cantidad": prog._q(m.cantidad),
                "unidad": m.unidad_medida,
                "fecha": m.fecha_merma,
                "usuario": _nombre(m.usuario),
                "observaciones": m.observaciones,
            }
            for m in operacion.mermas.all()
        ]
        fila["alternativas"] = [
            {**prog._equipo_json(r.equipo), "recomendada": r.es_recomendada, "ocupada_por": ocupadas.get(r.equipo_id)}
            for r in operacion.resultado_viabilidad.evaluacion_proceso.resultados_viabilidad
            .filter(resultado="viable").select_related("equipo").order_by("equipo__codigo")
        ] if operacion.estado == ProduccionOperacion.Estado.PENDIENTE else []
    return {
        "puede_gestionar": puede_gestionar(usuario),
        "puede_ejecutar": puede_ejecutar(usuario),
        **data,
    }
