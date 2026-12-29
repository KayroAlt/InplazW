"""
Panel aeropuerto: qué hace cada máquina de un área, para un monitor en la planta. Solo lectura.

Cada máquina muestra un trabajo: el ID en marcha o, si no hay, el primero de su cola. Un ID que
se trabaja en otra máquina aparece en la que lo trabaja. Los kg son los habilitados en la jornada
en curso, con el arrastre; si el ID en marcha no tiene, los de su etapa. El material disponible es la mezcla
recibida (Extrusión) o lo recibido de la etapa anterior (WIP), menos lo ya procesado. Se conoce
por ID y área, no por máquina: dos trabajos del mismo ID comparten el mismo material.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from django.db.models import Max, Prefetch
from django.utils import timezone

from apps.inventario.services import mezclado_service as mezclado
from apps.produccion.models import ParadaMaquina, PlanProduccion, ProduccionOperacion
from apps.produccion.services import cola_trabajo_service as cola_svc
from apps.produccion.services import ejecucion_consulta_service as ejecucion
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_service as wip
from apps.recursos.models import AreaProduccion, Equipo

CERO = Decimal("0")
DESTINO_FINAL = "Producto terminado"
MATERIAL_LABEL = {
    "listo": "Listo",
    "parcial": "Parcial",
    "en_transito": "En tránsito",
    "sin_material": "Sin material",
    "sin_dato": "Sin dato",
}
# Habilitaciones que cuentan para la meta de la jornada; las retiradas, no, y de las sustituidas solo lo hecho.
ESTADOS_META = {"habilitado", "parcial", "completado"}
MEDIDA_EN_NOMBRE = re.compile(r"\d\s*[x×*]\s*\d", re.IGNORECASE)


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


def _en_marcha(equipo_ids: list[int]) -> dict[int, ProduccionOperacion]:
    """Etapa en proceso de cada máquina, con su parada abierta y su último registro."""
    operaciones = (
        ProduccionOperacion.objects.filter(estado=ProduccionOperacion.Estado.EN_PROCESO, equipo_id__in=equipo_ids)
        .exclude(orden_ruta__estado="cancelada")
        .select_related("orden_ruta__orden_produccion")
        .prefetch_related(
            Prefetch("paradas", queryset=ParadaMaquina.objects.filter(fin__isnull=True), to_attr="parada_abierta"),
        )
        .annotate(ultimo_registro=Max("resultados_produccion__created_at"))
        .order_by("fecha_inicio_real", "id")
    )
    return {o.equipo_id: o for o in operaciones}


def _producto(ctx, producto: dict | None) -> dict | None:
    """Producto con su medida legible, vacía si el nombre ya la trae («BLS NEGRA 71X35X60»)."""
    if not producto:
        return producto
    s = (ctx.producto.get("especificaciones") or {}) if ctx else {}
    ancho = s.get("ancho_desdoblado") or s.get("ancho") or s.get("ancho_doblado")
    largo = s.get("largo_desdoblado") or s.get("largo") or s.get("largo_doblado")
    lados = " × ".join(_numero(v) for v in (ancho, largo) if v)
    partes = [f"{lados} cm" if lados else "", f"{_numero(s['micraje'])} µ" if s.get("micraje") else ""]
    en_nombre = MEDIDA_EN_NOMBRE.search(producto.get("nombre") or "")
    return {**producto, "medida": "" if en_nombre else " · ".join(p for p in partes if p)}


def _numero(valor) -> str:
    """«71.00» → «71»; «35.50» → «35,5»."""
    return f"{Decimal(str(valor)).normalize():f}".replace(".", ",")


def _entrega(ctx, hoy: date) -> dict | None:
    """Fecha comprometida del pedido y días que faltan (negativo: atrasado)."""
    valor = ctx.pedido.get("fecha_entrega") if ctx else None
    if not valor:
        return None
    momento = valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor))
    # Es una fecha sin hora, guardada a medianoche UTC: pasarla a la hora de Bolivia la adelantaría un día.
    dia = momento.date()
    return {"fecha": dia.isoformat(), "dias": (dia - hoy).days}


def _trabajos_por_maquina(trabajos: list[dict]) -> dict[int, list[dict]]:
    """Trabajos de la jornada por máquina, uno por ID y en el orden de la cola."""
    maquinas: dict[int, dict[int, dict]] = {}
    for t in trabajos:
        if t["estado"] not in ESTADOS_META:
            continue
        equipo = t["equipo_real"] or t["equipo"]
        orden_id = t["orden_produccion"]["id"]
        fila = maquinas.setdefault(equipo["id"], {}).setdefault(orden_id, {
            **{k: t[k] for k in ("orden_produccion", "pedido", "producto")},
            "equipo": equipo, "meta": CERO, "hecho": CERO, "falta": CERO, "arrastre": False,
        })
        fila["meta"] += Decimal(t["kg_habilitados"])
        fila["hecho"] += Decimal(t["kg_hechos"])
        fila["falta"] += Decimal(t["kg_saldo"])
        fila["arrastre"] = fila["arrastre"] or t["arrastre"]
    # Reprogramar parte la habilitación en dos: lo que ya se había hecho cuenta con lo que sigue abierto.
    for t in trabajos:
        equipo = t["equipo_real"] or t["equipo"]
        fila = maquinas.get(equipo["id"], {}).get(t["orden_produccion"]["id"])
        if fila and t["estado"] == "sustituido":
            fila["meta"] += Decimal(t["kg_hechos"])
            fila["hecho"] += Decimal(t["kg_hechos"])
    return {equipo_id: list(filas.values()) for equipo_id, filas in maquinas.items()}


def _trabajo_sin_habilitar(orden, equipo: Equipo, area: str, ctx) -> dict:
    """ID en marcha sin kg en la cola de hoy: su avance es el de toda la etapa."""
    fase = next((f for f in ctx.fases_kg() if prog.coincide_area(area, f["etapa"])), {}) if ctx else {}
    return {
        **cola_svc._info_id(ctx, orden=orden),
        "equipo": prog._equipo_json(equipo), "arrastre": False,
        "meta": prog._dec(fase.get("objetivo_kg")), "hecho": prog._dec(fase.get("hecho_kg")),
        "falta": prog._dec(fase.get("pendiente_kg")),
    }


def _estado(equipo: Equipo, operacion, trabajo: dict | None, material: str | None) -> str:
    if operacion:
        return "detenida" if operacion.parada_abierta else "trabajando"
    if equipo.estado != Equipo.Estado.OPERATIVO:
        return "fuera_servicio"
    if trabajo is None:
        return "libre"
    return "espera_material" if material in {"en_transito", "sin_material"} else "por_empezar"


def panel(area: AreaProduccion, ahora: datetime | None = None) -> dict:
    ahora = ahora or timezone.now()
    hoy = prog.jornada_operativa(ahora)
    plan = (
        PlanProduccion.objects.filter(
            area_produccion=area, estado=PlanProduccion.Estado.PUBLICADO,
            fecha_inicio__lte=hoy, fecha_fin__gte=hoy,
        )
        .select_related("area_produccion").order_by("-id").first()
    )
    indice = prog.indice_cartera()
    cola = cola_svc.cola(plan, jornada=hoy, ahora=ahora, indice=indice) if plan else {"trabajos": [], "candidatos": []}
    equipos = list(prog.maquinas_del_area(area))
    en_marcha = _en_marcha([e.id for e in equipos])
    por_maquina = _trabajos_por_maquina(cola["trabajos"])

    # Trabajo de cada máquina y lo que espera detrás en su cola.
    actuales: dict[int, dict | None] = {}
    en_espera: list[dict] = []
    for e in equipos:
        operacion = en_marcha.get(e.id)
        corriendo = operacion.orden_ruta.orden_produccion if operacion else None
        filas = por_maquina.get(e.id, [])
        pendientes = [f for f in filas if f["falta"] > prog.TOLERANCIA
                      and not (corriendo and f["orden_produccion"]["id"] == corriendo.id)
                      and not getattr(indice.get(f["orden_produccion"]["id"]), "cerrado", False)]
        if corriendo:
            actuales[e.id] = next(
                (f for f in filas if f["orden_produccion"]["id"] == corriendo.id), None,
            ) or _trabajo_sin_habilitar(corriendo, e, area.nombre, indice.get(corriendo.id))
        else:
            actuales[e.id] = pendientes.pop(0) if pendientes else None
        en_espera += pendientes

    falta: dict[int, Decimal] = {}
    for f in [*filter(None, actuales.values()), *en_espera]:
        orden_id = f["orden_produccion"]["id"]
        falta[orden_id] = falta.get(orden_id, CERO) + (f["falta"] or CERO)
    materiales = _materiales(set(falta), area.nombre, indice)

    def material_json(orden_id: int) -> dict:
        material = materiales.get(orden_id, Material())
        estado = material.estado(falta[orden_id])
        return {
            "estado": estado,
            "estado_label": MATERIAL_LABEL[estado],
            "kg_disponibles": prog._q(material.disponible),
            "kg_en_transito": prog._q(material.en_transito),
        }

    def maquina_json(e: Equipo) -> dict:
        operacion, trabajo = en_marcha.get(e.id), actuales[e.id]
        parada = operacion.parada_abierta[0] if operacion and operacion.parada_abierta else None
        orden_id = trabajo and trabajo["orden_produccion"]["id"]
        material = material_json(orden_id) if trabajo else None
        return {
            "equipo": prog._equipo_json(e),
            "estado": _estado(e, operacion, trabajo, material and material["estado"]),
            "iniciada_en": operacion.fecha_inicio_real if operacion else None,
            "ultimo_registro_en": operacion.ultimo_registro if operacion else None,
            "parada": {"motivo": parada.motivo, "inicio": parada.inicio} if parada else None,
            "trabajo": trabajo and {
                **{k: trabajo[k] for k in ("orden_produccion", "arrastre")},
                "producto": _producto(indice.get(orden_id), trabajo["producto"]),
                "kg_meta": prog._q(trabajo["meta"]),
                "kg_hechos": prog._q(trabajo["hecho"]),
                "kg_faltan": prog._q(trabajo["falta"]),
                "destino": _destino(indice.get(orden_id), area.nombre),
                "entrega": _entrega(indice.get(orden_id), hoy),
                "material": material,
            },
        }

    # Lo que sigue: primero lo ya habilitado y después lo que falta habilitar de la semana.
    siguientes = [
        {**{k: f[k] for k in ("equipo", "orden_produccion")},
         "producto": _producto(indice.get(f["orden_produccion"]["id"]), f["producto"]), "kg": prog._q(f["falta"]),
         "habilitado": True, "material": material_json(f["orden_produccion"]["id"])}
        for f in en_espera
    ] + [
        {**{k: c[k] for k in ("equipo", "orden_produccion")},
         "producto": _producto(indice.get(c["orden_produccion"]["id"]), c["producto"]), "kg": c["kg_habilitable"],
         "habilitado": False, "material": None}
        for c in cola["candidatos"]
        if Decimal(c["kg_habilitable"]) > prog.TOLERANCIA and c["orden_produccion"]["id"] not in falta
    ]
    # Los del encabezado son los de Trabajos del día, que usa este módulo: por eso se importa aquí.
    from apps.produccion.services import trabajos_dia_service as trabajos_dia
    kg_meta, kg_hechos = trabajos_dia.kg_del_dia(plan, hoy, hoy, indice) if plan else (CERO, CERO)
    return {
        "area": {"id": area.id, "nombre": area.nombre},
        "jornada": hoy.isoformat(),
        "cronograma": {"id": plan.id, "numero": plan.numero, "version": plan.version} if plan else None,
        "kg_meta": prog._q(kg_meta),
        "kg_hechos": prog._q(kg_hechos),
        "maquinas": [maquina_json(e) for e in equipos],
        "siguientes": siguientes,
    }
