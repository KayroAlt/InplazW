"""
Panel aeropuerto: trabajos habilitados de un área, para un monitor en la planta. Solo lectura.

Los kg salen de la cola de trabajo de la jornada en curso. El material disponible es la mezcla
recibida (Extrusión) o lo recibido de la etapa anterior (WIP), menos lo ya procesado. Se conoce
por ID y área, no por máquina: dos trabajos del mismo ID comparten el mismo material.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.utils import timezone

from apps.inventario.services import mezclado_service as mezclado
from apps.produccion.models import PlanProduccion, ProduccionOperacion
from apps.produccion.services import cola_trabajo_service as cola_svc
from apps.produccion.services import ejecucion_consulta_service as ejecucion
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_service as wip
from apps.recursos.models import AreaProduccion

CERO = Decimal("0")
DESTINO_FINAL = "Producto terminado"
MATERIAL_LABEL = {
    "listo": "Listo",
    "parcial": "Parcial",
    "en_transito": "En tránsito",
    "sin_material": "Sin material",
    "sin_dato": "Sin dato",
}


@dataclass
class Material:
    """Kg de un ID en el área. `disponible` es None si no se puede conocer."""

    disponible: Decimal | None = CERO
    en_transito: Decimal = CERO

    def estado(self, pendiente: Decimal) -> str:
        if self.disponible is None:
            return "sin_dato"
        if self.disponible > prog.TOLERANCIA:
            return "listo" if self.disponible + prog.TOLERANCIA >= pendiente else "parcial"
        return "en_transito" if self.en_transito > prog.TOLERANCIA else "sin_material"


def _material_wip(orden, area: str, ctx) -> Material:
    ruta = next(iter(orden.rutas.all()), None)
    for i, operacion in enumerate(ruta.operaciones.all() if ruta else []):
        if not prog.coincide_area(area, operacion.ruta_operacion.ruta_paso.nombre):
            continue
        if i == 0:
            # Empieza en un área distinta de Extrusión: su entrada no se registra en el sistema.
            return Material(disponible=None)
        saldo = wip.saldo_etapa(operacion, False, ctx.ratio_kg if ctx else None)
        if saldo.por_procesar is None:
            return Material(None, saldo.por_recibir)
        return Material(max(saldo.por_procesar, CERO), saldo.por_recibir)
    return Material()


def _materiales(orden_ids: set[int], area: str, indice) -> dict[int, Material]:
    if prog.coincide_area(mezclado.AREA_MEZCLA, area):
        flujos = mezclado.flujo_por_id(orden_ids, indice)
        return {i: Material(f.en_area, f.en_transito) for i, f in flujos.items()}
    return {o.id: _material_wip(o, area, indice.get(o.id)) for o in ejecucion._ordenes(orden_ids)}


def _destino(ctx, area: str) -> str | None:
    """Área que sigue en la ruta del ID. None si la ruta no se conoce."""
    ruta = ctx.ruta if ctx else []
    for i, paso in enumerate(ruta):
        if prog.coincide_area(area, paso):
            return ruta[i + 1] if i + 1 < len(ruta) else DESTINO_FINAL
    return None


def panel(area: AreaProduccion, ahora: datetime | None = None) -> dict:
    ahora = ahora or timezone.now()
    hoy = prog.jornada_operativa(ahora)
    base = {
        "area": {"id": area.id, "nombre": area.nombre},
        "jornada": hoy.isoformat(),
        "jornada_etiqueta": cola_svc.etiqueta_jornada(hoy),
        "cronograma": None,
        "trabajos": [],
        "siguientes": [],
        "completados": [],
        "maquinas_libres": [],
    }
    plan = (
        PlanProduccion.objects.filter(
            area_produccion=area, estado=PlanProduccion.Estado.PUBLICADO,
            fecha_inicio__lte=hoy, fecha_fin__gte=hoy,
        )
        .select_related("area_produccion").order_by("-id").first()
    )
    if plan is None:
        return base

    indice = prog.indice_cartera()
    cola = cola_svc.cola(plan, jornada=hoy, ahora=ahora, con_historial=True, indice=indice)

    def abierto(t: dict) -> bool:
        ctx = indice.get(t["orden_produccion"]["id"])
        return t["posicion"] is not None and not (ctx and ctx.cerrado)

    abiertos = [t for t in cola["trabajos"] if abierto(t)]
    pendiente: dict[int, Decimal] = {}
    for t in abiertos:
        orden_id = t["orden_produccion"]["id"]
        pendiente[orden_id] = pendiente.get(orden_id, CERO) + Decimal(t["kg_saldo"])
    materiales = _materiales(set(pendiente), area.nombre, indice)

    trabajos = []
    for t in abiertos:
        orden_id = t["orden_produccion"]["id"]
        material = materiales.get(orden_id, Material())
        estado = material.estado(pendiente[orden_id])
        trabajos.append({
            **{k: t[k] for k in (
                "id", "equipo", "equipo_real", "orden_produccion", "pedido", "producto", "posicion", "arrastre",
                "kg_habilitados", "kg_hechos", "kg_saldo",
            )},
            "destino": _destino(indice.get(orden_id), area.nombre),
            "material": {
                "estado": estado,
                "estado_label": MATERIAL_LABEL[estado],
                "kg_disponibles": prog._q(material.disponible),
                "kg_en_transito": prog._q(material.en_transito),
            },
        })

    # Una máquina está ocupada si tiene cola o si en ella corre un ID, aunque se programara en otra.
    ocupadas = {t["equipo"]["id"] for t in trabajos} | set(
        ProduccionOperacion.objects.filter(
            estado=ProduccionOperacion.Estado.EN_PROCESO, equipo_id__in=[m["equipo"]["id"] for m in cola["maquinas"]],
        ).values_list("equipo_id", flat=True)
    )
    return {
        **base,
        "cronograma": {"id": plan.id, "numero": plan.numero, "version": plan.version},
        "trabajos": trabajos,
        "siguientes": [
            {k: c[k] for k in ("linea_id", "equipo", "orden_produccion", "pedido", "producto", "kg_habilitable")}
            for c in cola["candidatos"] if Decimal(c["kg_habilitable"]) > prog.TOLERANCIA
        ],
        "completados": [
            {k: t[k] for k in ("id", "jornada", "equipo", "equipo_real", "orden_produccion", "pedido", "producto", "kg_hechos")}
            for t in cola["historial"]
            if t["estado"] in {"completado", "terminado"} and Decimal(t["kg_hechos"]) > 0 and t["jornada"] <= base["jornada"]
        ],
        "maquinas_libres": [m["equipo"] for m in cola["maquinas"] if m["equipo"]["id"] not in ocupadas],
    }
