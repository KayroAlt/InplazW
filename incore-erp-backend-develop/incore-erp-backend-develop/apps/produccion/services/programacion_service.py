"""
Programación de producción: cronogramas semanales por área.

Reglas (acordadas a partir del prototipo INCORE V0.52):
- Un cronograma = un área × una semana (lunes a domingo). Corte operativo:
  lunes 07:00 hora de Bolivia. La producción entre el lunes 07:00 y el lunes
  siguiente 07:00 cuenta para esa semana.
- Se planifica en kilogramos. Una línea por ID por cronograma; la máquina debe
  pertenecer al área. El día es opcional y debe caer dentro de la semana.
- La suma planificada de un ID en un área no puede superar su saldo real
  (kg objetivo − kg ya hechos en el área − lo reservado en otros cronogramas
  abiertos del área).
- Estados guardados: borrador, publicado, cerrado, cancelado. «Vigente»,
  «Publicado · futuro» y «Pendiente de cierre» se calculan con las fechas.
- Reprogramar crea una versión nueva y guarda la anterior en PlanVersion.
- La semana se cierra sola el lunes 07:00. No depende de un proceso programado:
  la primera consulta a Programación después del corte cierra lo vencido con los
  datos exactos del corte (`cerrar_vencidos`). Cerrar libera lo no producido y ese
  saldo se sugiere en el cronograma siguiente (`saldos_por_arrastrar`).
- Un borrador de una semana terminada ya no reserva kg.
- Producido y conforme son datos distintos. La meta se cumple con lo conforme: lo que Calidad
  rechaza cuenta como producido, pero sigue pendiente (`kg_conformes`).

Los datos de pedidos, IDs, rutas, fases y kg vienen del read model de
Pedidos e IDs (`obtener_cartera_pedidos_ids`) para no duplicar cálculos.
"""
from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import F, Min, Prefetch, Q
from django.utils import timezone

from apps.produccion.models import (
    EntregaProduccion,
    HabilitacionJornada,
    MermaProduccion,
    OrdenProduccion,
    PlanDetalle,
    PlanProduccion,
    PlanVersion,
    ProduccionOperacion,
    ResultadoProduccion,
    SecuenciaOrdenProduccion,
)
from apps.calidad.models import ControlCalidad
from apps.comercial.models import PedidoDetalle
from apps.inventario.models import DevolucionMezcla, RecepcionMezcla
from apps.produccion.services.formato import cantidad_texto
from apps.produccion.services.pedidos_ids_service import (
    FASE_ALMACENES,
    NOMBRE_ALMACENES,
    NOMBRES_FASE,
    UNIDADES_KG,
    _ruta_comercial,
    obtener_cartera_pedidos_ids,
)
from apps.recursos.models import AreaProduccion, CapacidadExtrusion, Equipo

logger = logging.getLogger(__name__)

ZONA_OPERATIVA = ZoneInfo("America/La_Paz")
HORA_CORTE = time(7, 0)
CLAVE_SECUENCIA = "cronograma_produccion"
PRIMER_NUMERO = 100
TOLERANCIA = Decimal("0.005")
CERO = Decimal("0")
GRUPO_PROGRAMACION = "Jefe de Producción"
ESTADOS_ID_CERRADOS = {"completada", "cancelada", "finalizada"}
ESTADOS_ABIERTOS = (PlanProduccion.Estado.BORRADOR, PlanProduccion.Estado.PUBLICADO)


class ProgramacionError(ValueError):
    """Error de negocio con mensaje para mostrar al usuario."""

    def __init__(self, mensaje: str, campo: str | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.campo = campo


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _dec(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _q(value: Decimal | None) -> str | None:
    """Decimal a texto con 2 decimales (formato de la API)."""
    if value is None:
        return None
    return str(value.quantize(Decimal("0.01")))


def _pct(parte: Decimal | None, total: Decimal | None) -> float | None:
    if parte is None or not total:
        return None
    return round(float(min(parte / total * 100, Decimal("100"))), 2)


def normalizar(texto: str | None) -> str:
    texto = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").strip().lower()


def coincide_area(area: str | None, fase: str | None) -> bool:
    """Compara un área con un paso de ruta sin tildes ni mayúsculas.

    «Paso 1 - extrusion» coincide con «Extrusión».
    """
    a, f = normalizar(area), normalizar(fase)
    if not a or not f:
        return False
    return a == f or a in f or f in a


def puede_programar(usuario) -> bool:
    if not usuario or not usuario.is_authenticated:
        return False
    return bool(
        usuario.is_superuser
        or usuario.groups.filter(name=GRUPO_PROGRAMACION).exists()
        or usuario.has_perm("produccion.change_planproduccion")
    )


# ---------------------------------------------------------------------------
# Calendario operativo
# ---------------------------------------------------------------------------

def jornada_operativa(ahora: datetime | None = None) -> date:
    """Fecha operativa en Bolivia: antes de las 07:00 aún cuenta el día anterior."""
    local = timezone.localtime(ahora or timezone.now(), ZONA_OPERATIVA)
    dia = local.date()
    return dia - timedelta(days=1) if local.time() < HORA_CORTE else dia


def semana_de(fecha: date) -> tuple[date, date]:
    lunes = fecha - timedelta(days=fecha.weekday())
    return lunes, lunes + timedelta(days=6)


def ventana_semana(lunes: date) -> tuple[datetime, datetime]:
    inicio = datetime.combine(lunes, HORA_CORTE, tzinfo=ZONA_OPERATIVA)
    return inicio, inicio + timedelta(days=7)


def estado_visual(plan: PlanProduccion, ahora: datetime | None = None) -> str:
    if plan.estado == PlanProduccion.Estado.BORRADOR:
        return "borrador"
    if plan.estado == PlanProduccion.Estado.CANCELADO:
        return "cancelado"
    if plan.estado == PlanProduccion.Estado.CERRADO:
        return "cerrado"
    hoy = jornada_operativa(ahora)
    if plan.fecha_fin and hoy > plan.fecha_fin:
        return "pendiente_cierre"
    if plan.fecha_inicio and hoy < plan.fecha_inicio:
        return "publicado_futuro"
    return "vigente"


ESTADO_VISUAL_LABEL = {
    "borrador": "Borrador",
    "vigente": "Vigente",
    "publicado_futuro": "Publicado · futuro",
    "pendiente_cierre": "Pendiente de cierre",
    "cerrado": "Cerrado",
    "cancelado": "Cancelado",
}


def siguiente_numero() -> int:
    """Correlativo de cronogramas (desde 100). Debe llamarse dentro de una transacción."""
    secuencia, _ = SecuenciaOrdenProduccion.objects.select_for_update().get_or_create(
        clave=CLAVE_SECUENCIA, defaults={"ultimo_numero": PRIMER_NUMERO - 1},
    )
    secuencia.ultimo_numero = max(secuencia.ultimo_numero, PRIMER_NUMERO - 1) + 1
    secuencia.save(update_fields=["ultimo_numero"])
    return secuencia.ultimo_numero


# ---------------------------------------------------------------------------
# Máquinas
# ---------------------------------------------------------------------------

def maquinas_del_area(area: AreaProduccion):
    return Equipo.objects.filter(maquinaria__area_produccion=area).order_by("codigo")


def lineas_programadas(orden_ids: Iterable[int]) -> list[PlanDetalle]:
    """Líneas con máquina en cronogramas publicados, primero las semanas vigentes o futuras."""
    hoy = jornada_operativa()
    lineas = (
        PlanDetalle.objects.filter(
            orden_produccion_id__in=list(orden_ids),
            equipo__isnull=False,
            plan_produccion__estado=PlanProduccion.Estado.PUBLICADO,
            plan_produccion__area_produccion__isnull=False,
        )
        .select_related("equipo", "plan_produccion__area_produccion")
    )

    def prioridad(linea):
        plan = linea.plan_produccion
        if plan.fecha_fin and plan.fecha_fin >= hoy:
            return (0, plan.fecha_inicio.toordinal() if plan.fecha_inicio else 0)
        return (1, -(plan.fecha_inicio.toordinal() if plan.fecha_inicio else 0))

    return sorted(lineas, key=prioridad)


def maquina_programada(orden_id: int, proceso: str, lineas: list[PlanDetalle] | None = None) -> Equipo | None:
    """Máquina en la que está programado el ID para un proceso; al ejecutar puede usarse otra."""
    for linea in lineas_programadas([orden_id]) if lineas is None else lineas:
        if linea.orden_produccion_id == orden_id and coincide_area(
            linea.plan_produccion.area_produccion.nombre, proceso,
        ):
            return linea.equipo
    return None


def _equipo_json(equipo: Equipo | None) -> dict | None:
    if equipo is None:
        return None
    return {"id": equipo.id, "codigo": equipo.codigo, "nombre": equipo.nombre, "estado": equipo.estado}


# ---------------------------------------------------------------------------
# Cartera (IDs, rutas, saldos)
# ---------------------------------------------------------------------------

@dataclass
class ContextoId:
    orden_id: int
    numero: str
    estado: str
    avance: float
    pedido: dict
    producto: dict
    data: dict
    ruta: list[str] = field(default_factory=list)
    # "orden": ruta asignada al ID (OrdenRuta). "comercial": ruta prevista según el
    # tipo de producto, para IDs que aún no tienen ruta de producción creada.
    ruta_origen: str = "orden"
    # Etapas que producción ya finalizó, aunque quedaran por debajo del objetivo.
    etapas_terminadas: set[str] = field(default_factory=set)
    # Kg conformes de las etapas con producto no conforme (nombre de paso → kg).
    conforme: dict[str, Decimal] = field(default_factory=dict)

    @property
    def objetivo(self) -> Decimal:
        return _dec(self.data.get("objetivo")) or CERO

    @property
    def kg_objetivo(self) -> Decimal | None:
        return _dec(self.data.get("kg_objetivo"))

    @property
    def ratio_kg(self) -> Decimal | None:
        """Kg por unidad comercial del ID (1 si se vende por kilo)."""
        if self.kg_objetivo is None or not self.objetivo:
            return None
        return self.kg_objetivo / self.objetivo

    @property
    def cerrado(self) -> bool:
        return self.estado in ESTADOS_ID_CERRADOS or self.avance >= 100

    def termino_en(self, area: str) -> bool:
        """El área ya cerró su etapa, aunque produjera menos del objetivo. Reabrirla la vuelve a abrir."""
        return self.cerrado or any(coincide_area(area, paso) for paso in self.etapas_terminadas)

    def en_ruta(self, area: str) -> bool:
        return any(coincide_area(area, paso) for paso in self.ruta)

    def kg_hechos_area(self, area: str) -> Decimal | None:
        ratio = self.ratio_kg
        if ratio is None:
            return None
        for fase in self.data.get("fases") or []:
            if coincide_area(area, fase.get("nombre")) or coincide_area(area, fase.get("clave")):
                return (_dec(fase.get("producido")) or CERO) * ratio
        return CERO

    def saldo_area(self, area: str) -> Decimal | None:
        if self.termino_en(area):
            return CERO
        if self.kg_objetivo is None:
            return None
        # Lo rechazado no cumple la meta: hay que volver a producirlo.
        conforme = next((kg for paso, kg in self.conforme.items() if coincide_area(area, paso)), None)
        hechos = conforme if conforme is not None else self.kg_hechos_area(area) or CERO
        return max(self.kg_objetivo - hechos, CERO)

    @property
    def importe_bs(self) -> Decimal | None:
        total = _dec(self.producto.get("importe_bs"))
        objetivo_producto = _dec(self.producto.get("objetivo"))
        if total is None or not objetivo_producto:
            return None
        return total * min(self.objetivo / objetivo_producto, Decimal("1"))

    def medida(self) -> str:
        s = self.producto.get("especificaciones") or {}
        ancho = s.get("ancho_desdoblado") or s.get("ancho") or s.get("ancho_doblado")
        largo = s.get("largo_desdoblado") or s.get("largo") or s.get("largo_doblado")
        partes = [p for p in (ancho, largo, s.get("micraje")) if p]
        # «25.00» → «25» y «35.50» → «35,5», como en la Pantalla de planta.
        return "×".join(str(p) if _dec(p) is None else f"{_dec(p).normalize():f}".replace(".", ",") for p in partes)

    def fases_kg(self) -> list[dict]:
        """Avance por etapa de la ruta, en kg (para el reporte «Avance productivo»).

        Si el ID ya tiene ruta de producción, usa sus fases reales; si no, lista las
        etapas de la ruta prevista con avance 0.
        """
        ratio = self.ratio_kg
        objetivo_kg = self.kg_objetivo
        fases = self.data.get("fases") or []
        filas = []
        if fases:
            for fase in fases:
                hecho = _dec(fase.get("producido")) or CERO
                # Sin peso por unidad se muestran los kg reales registrados en la etapa.
                # A Almacenes se entrega siempre en kg: valen los pesados.
                es_almacenes = fase.get("clave") == FASE_ALMACENES
                hecho_kg = hecho * ratio if ratio is not None and not es_almacenes else _dec(fase.get("producido_kg"))
                pendiente_kg = max(objetivo_kg - hecho_kg, CERO) if objetivo_kg is not None and hecho_kg is not None else None
                if es_almacenes and fase.get("estado") == "completada":
                    pendiente_kg = CERO
                if "avance" in fase:
                    avance = float(fase["avance"]) if fase["avance"] is not None else None
                else:
                    avance = _pct(min(hecho, self.objetivo), self.objetivo) or 0.0
                filas.append({
                    "etapa": fase.get("nombre") or fase.get("clave"),
                    "objetivo_kg": _q(objetivo_kg),
                    "hecho_kg": _q(hecho_kg),
                    "pendiente_kg": _q(pendiente_kg),
                    "avance": round(avance, 2) if avance is not None else None,
                    "estado": fase.get("estado", "pendiente"),
                })
        else:
            for etapa in [*self.ruta, NOMBRE_ALMACENES] if self.ruta else []:
                filas.append({
                    "etapa": etapa,
                    "objetivo_kg": _q(objetivo_kg),
                    "hecho_kg": _q(CERO) if objetivo_kg is not None else None,
                    "pendiente_kg": _q(objetivo_kg),
                    "avance": 0.0,
                    "estado": "pendiente",
                })
        return filas

    def json_basico(self) -> dict:
        espec = self.producto.get("especificaciones") or {}
        return {
            "orden_produccion": {"id": self.orden_id, "numero": self.numero, "estado": self.estado},
            "pedido": self.pedido,
            "producto": {
                "detalle_id": self.producto.get("id"),
                "nombre": self.producto.get("nombre"),
                "medida": self.medida(),
                "material": espec.get("material", ""),
                "unidad": self.producto.get("unidad"),
            },
            "objetivo": _q(self.objetivo),
            "avance_id": self.avance,
            "importe_bs": _q(self.importe_bs),
            "kg_objetivo": _q(self.kg_objetivo),
            "sin_kg_objetivo": self.kg_objetivo is None,
            "ruta_origen": self.ruta_origen,
            "ruta": self.ruta,
            "fases": self.fases_kg(),
            # Producto terminado aceptado por Almacenes (kg).
            "kg_pt": _q(_dec(self.data.get("kg_terminado"))),
        }


def _rutas_comerciales(detalle_ids: Iterable[int]) -> dict[int, list[str]]:
    """Ruta prevista por tipo de producto (bolsa/bobina, con o sin impresión).

    Es la misma regla que usa Pedidos e IDs para los productos sin ID. Sirve para
    programar IDs recién generados que todavía no tienen OrdenRuta.
    """
    ids = list(set(detalle_ids))
    if not ids:
        return {}
    detalles = PedidoDetalle.objects.filter(id__in=ids).select_related(
        "producto_version__especificacion_bolsa", "producto_version__especificacion_bobina",
        "especificacion_producto_solicitado_version",
    )
    rutas: dict[int, list[str]] = {}
    for detalle in detalles:
        try:
            claves = _ruta_comercial(detalle)
        except Exception:  # especificación incompleta: sin ruta prevista
            claves = []
        rutas[detalle.id] = [NOMBRES_FASE.get(clave, clave) for clave in claves]
    return rutas


def etapas_terminadas(orden_ids: Iterable[int]) -> dict[int, set[str]]:
    """Etapas de cada ID con todas sus operaciones completadas (orden → nombres de paso)."""
    estados: dict[tuple[int, str], bool] = {}
    operaciones = (
        ProduccionOperacion.objects.filter(orden_ruta__orden_produccion_id__in=list(orden_ids))
        .exclude(estado=ProduccionOperacion.Estado.CANCELADA)
        .exclude(orden_ruta__estado="cancelada")
        .values_list("orden_ruta__orden_produccion_id", "ruta_operacion__ruta_paso__nombre", "estado")
    )
    for orden_id, paso, estado in operaciones:
        completada = estado == ProduccionOperacion.Estado.COMPLETADA
        estados[orden_id, paso] = estados.get((orden_id, paso), True) and completada
    terminadas: dict[int, set[str]] = {}
    for (orden_id, paso), completa in estados.items():
        if completa:
            terminadas.setdefault(orden_id, set()).add(paso)
    return terminadas


_ORDEN = "produccion_operacion__orden_ruta__orden_produccion_id"
_PASO = "produccion_operacion__ruta_operacion__ruta_paso__nombre"


def _vigentes(modelo, orden_ids: Iterable[int]):
    """Resultados o mermas de los ID, sin las etapas ni rutas canceladas."""
    return (
        modelo.objects.filter(**{f"{_ORDEN}__in": list(orden_ids)})
        .exclude(produccion_operacion__estado=ProduccionOperacion.Estado.CANCELADA)
        .exclude(produccion_operacion__orden_ruta__estado="cancelada")
        .order_by()
    )


def _mermas(orden_ids: Iterable[int], no_conforme: bool):
    """Producto no conforme, o el resto de la merma: (orden, paso, cantidad, unidad).

    El producto no conforme ya está dentro de lo producido; la otra merma, no.
    """
    es_no_conforme = Q(clasificacion=MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME)
    mermas = _vigentes(MermaProduccion, orden_ids)
    mermas = mermas.filter(es_no_conforme) if no_conforme else mermas.exclude(es_no_conforme)
    return mermas.values_list(_ORDEN, _PASO, "cantidad", "unidad_medida")


def _conforme_por_etapa(indice: dict[int, ContextoId]) -> dict[tuple[int, str], Decimal]:
    """Kg conformes de las etapas que tienen producto no conforme: (orden, paso) → kg.

    Parte de lo registrado y no del avance, que se corta en el objetivo: así, lo que se
    repone después de un rechazo sí cuenta.
    """
    conforme: dict[tuple[int, str], Decimal] = {}
    for orden_id, paso, cantidad, unidad in _mermas(indice, no_conforme=True):
        kg = _kg_resultado(cantidad, unidad, None, indice[orden_id].ratio_kg)
        conforme[orden_id, paso] = conforme.get((orden_id, paso), CERO) - kg
    if conforme:
        resultados = _vigentes(ResultadoProduccion, {orden_id for orden_id, _ in conforme})
        for orden_id, paso, cantidad, unidad, peso in resultados.values_list(
            _ORDEN, _PASO, "cantidad", "unidad_medida", "peso_obtenido",
        ):
            if (orden_id, paso) in conforme:
                conforme[orden_id, paso] += _kg_resultado(cantidad, unidad, peso, indice[orden_id].ratio_kg)
    return conforme


def indice_cartera() -> dict[int, ContextoId]:
    """IDs de pedidos en seguimiento productivo, indexados por id de OrdenProduccion."""
    cartera = obtener_cartera_pedidos_ids({})
    indice: dict[int, ContextoId] = {}
    sin_ruta: list[ContextoId] = []
    for pedido in cartera["results"]:
        pedido_json = {
            "id": pedido["id"],
            "numero": pedido["numero"],
            "cliente": pedido.get("cliente", ""),
            "fecha_entrega": pedido.get("fecha_entrega"),
        }
        for producto in pedido.get("productos", []):
            ruta_producto = [p.get("nombre") or p.get("clave") for p in producto.get("ruta") or []]
            for id_data in producto.get("ids", []):
                ruta = [p.get("nombre") or p.get("clave") for p in id_data.get("ruta") or []] or ruta_producto
                ctx = ContextoId(
                    orden_id=id_data["id"],
                    numero=id_data["numero"],
                    estado=id_data.get("estado", ""),
                    avance=float(id_data.get("avance") or 0),
                    pedido=pedido_json,
                    producto=producto,
                    data=id_data,
                    ruta=[r for r in ruta if r],
                )
                indice[ctx.orden_id] = ctx
                if not ctx.ruta:
                    sin_ruta.append(ctx)
    if sin_ruta:
        rutas = _rutas_comerciales(c.producto.get("id") for c in sin_ruta if c.producto.get("id"))
        for ctx in sin_ruta:
            ctx.ruta = rutas.get(ctx.producto.get("id"), [])
            ctx.ruta_origen = "comercial"
    for orden_id, etapas in etapas_terminadas(indice).items():
        indice[orden_id].etapas_terminadas = etapas
    for (orden_id, paso), kg in _conforme_por_etapa(indice).items():
        indice[orden_id].conforme[paso] = kg
    return indice


# ---------------------------------------------------------------------------
# Kg procesados, conformes y recibidos (producción real registrada)
# ---------------------------------------------------------------------------

def _kg_resultado(cantidad: Any, unidad: str, peso: Any, ratio: Decimal | None) -> Decimal:
    peso_d = _dec(peso)
    if peso_d is not None:
        return peso_d
    cantidad_d = _dec(cantidad) or CERO
    if normalizar(unidad) in UNIDADES_KG:
        return cantidad_d
    if ratio is not None:
        return cantidad_d * ratio
    return CERO


def kg_procesados(
    orden_ids: Iterable[int],
    area: str,
    inicio: datetime,
    fin: datetime,
    ratios: dict[int, Decimal | None] | None = None,
) -> dict[int, Decimal]:
    """Kg producidos por ID en un área dentro de la ventana [inicio, fin)."""
    ids = list(set(orden_ids))
    resultado: dict[int, Decimal] = {i: CERO for i in ids}
    if not ids:
        return resultado
    ratios = ratios or {}
    filas = (
        ResultadoProduccion.objects.filter(
            produccion_operacion__orden_ruta__orden_produccion_id__in=ids,
            created_at__gte=inicio,
            created_at__lt=fin,
        )
        .exclude(produccion_operacion__estado="cancelada")
        .exclude(produccion_operacion__orden_ruta__estado="cancelada")
        .values(
            "cantidad",
            "unidad_medida",
            "peso_obtenido",
            "produccion_operacion__orden_ruta__orden_produccion_id",
            "produccion_operacion__ruta_operacion__ruta_paso__nombre",
        )
    )
    for fila in filas:
        if not coincide_area(area, fila["produccion_operacion__ruta_operacion__ruta_paso__nombre"]):
            continue
        orden_id = fila["produccion_operacion__orden_ruta__orden_produccion_id"]
        resultado[orden_id] += _kg_resultado(
            fila["cantidad"], fila["unidad_medida"], fila["peso_obtenido"], ratios.get(orden_id),
        )
    return resultado


def _retenido_por_calidad(orden_ids: list[int], area: str, fin: datetime,
                          ratios: dict[int, Decimal | None]) -> dict[int, Decimal | None]:
    """Kg sin entregar de las etapas que Calidad rechazó antes de `fin` y seguían sin reabrirse.

    Todo se mira como estaba en `fin`: una semana da lo mismo sin importar cuándo se consulte.
    Lo que ya se entregó tuvo su propio visto bueno. None: no se conoce el peso, así que se
    retiene todo.
    """
    from apps.produccion.services import wip_service as wip  # wip_service importa este módulo

    hasta = {"created_at__lt": fin}
    operaciones = (
        ProduccionOperacion.objects.filter(
            orden_ruta__orden_produccion_id__in=orden_ids,
            controles_calidad__momento_control=ControlCalidad.MomentoControl.FINAL,
            controles_calidad__resultado=ControlCalidad.Resultado.RECHAZADO,
            controles_calidad__fecha_control__lt=fin,
        )
        .exclude(estado=ProduccionOperacion.Estado.CANCELADA)
        .exclude(orden_ruta__estado="cancelada")
        .select_related("orden_ruta", "ruta_operacion__ruta_paso")
        .prefetch_related(
            Prefetch("resultados_produccion", ResultadoProduccion.objects.filter(**hasta)),
            Prefetch("mermas", MermaProduccion.objects.filter(**hasta)),
            Prefetch("entregas_emitidas", EntregaProduccion.objects.filter(entregada_en__lt=fin)),
            "entregas_recibidas",
        )
        .distinct()
    )
    retenido: dict[int, Decimal | None] = {}
    for operacion in operaciones:
        if not coincide_area(area, operacion.ruta_operacion.ruta_paso.nombre):
            continue
        control = wip.control_final(operacion, fin)
        if control and control.resultado == ControlCalidad.Resultado.RECHAZADO:
            for entrega in operacion.entregas_emitidas.all():
                # Volvió después de `fin`: entonces todavía estaba fuera de la etapa.
                if entrega.estado == EntregaProduccion.Estado.DEVUELTA and entrega.cerrada_en >= fin:
                    entrega.estado = EntregaProduccion.Estado.EN_TRANSITO
            orden_id = operacion.orden_ruta.orden_produccion_id
            retenido[orden_id] = wip.saldo_etapa(operacion, False, ratios.get(orden_id)).por_entregar
    return retenido


def kg_conformes(
    procesado: dict[int, Decimal],
    area: str,
    inicio: datetime,
    fin: datetime,
    ratios: dict[int, Decimal | None] | None = None,
) -> dict[int, Decimal]:
    """De lo procesado en [inicio, fin), los kg que Calidad no rechazó.

    Descuenta el producto no conforme registrado en la ventana y lo que retiene una calidad
    final rechazada. Lo que todavía no pasó por Calidad cuenta como conforme.
    """
    conforme = dict(procesado)
    if not conforme:
        return conforme
    ratios = ratios or {}
    mermas = _mermas(conforme, no_conforme=True).filter(created_at__gte=inicio, created_at__lt=fin)
    for orden_id, paso, cantidad, unidad in mermas:
        if coincide_area(area, paso):
            conforme[orden_id] -= _kg_resultado(cantidad, unidad, None, ratios.get(orden_id))
    for orden_id, kg in _retenido_por_calidad(list(conforme), area, fin, ratios).items():
        conforme[orden_id] = CERO if kg is None else conforme[orden_id] - kg
    return {orden_id: max(kg, CERO) for orden_id, kg in conforme.items()}


@dataclass
class MaterialEnArea:
    """Material de un ID en un área durante una ventana."""

    inicial: Decimal = CERO
    """Lo que ya tenía al empezar, sin usar."""
    ingresos: Decimal = CERO
    entrado: Decimal = CERO
    """Todo lo que entró desde que empezó el ID, para medir su avance."""

    @property
    def total(self) -> Decimal:
        return max(self.inicial + self.ingresos, CERO)


def terminados_antes(area: str, momento: datetime, orden_ids: Iterable[int] | None = None) -> set[int]:
    """ID cuya etapa en el área ya había terminado en ese momento."""
    operaciones = ProduccionOperacion.objects.filter(
        estado=ProduccionOperacion.Estado.COMPLETADA, fecha_fin_real__lt=momento,
    ).exclude(orden_ruta__estado="cancelada")
    if orden_ids is not None:
        operaciones = operaciones.filter(orden_ruta__orden_produccion_id__in=list(orden_ids))
    return {
        orden_id for orden_id, paso in operaciones.order_by().values_list(
            "orden_ruta__orden_produccion_id", "ruta_operacion__ruta_paso__nombre")
        if coincide_area(area, paso)
    }


def _ids_con_material(area: str, inicio: datetime, fin: datetime) -> set[int]:
    """ID con material recibido en el área antes de `fin` y etapa sin terminar al empezar la ventana."""
    destino = "operacion_destino__orden_ruta__"
    entregas = EntregaProduccion.objects.filter(
        estado=EntregaProduccion.Estado.RECIBIDA, cerrada_en__lt=fin, operacion_destino__isnull=False,
    ).exclude(**{f"{destino}estado": "cancelada"}).exclude(
        **{f"{destino}orden_produccion__estado": OrdenProduccion.Estado.CANCELADA},
    )
    ids = {
        orden_id for orden_id, paso in entregas.order_by().values_list(
            f"{destino}orden_produccion_id", "operacion_destino__ruta_operacion__ruta_paso__nombre").distinct()
        if coincide_area(area, paso)
    }
    if coincide_area(area, "Extrusión"):
        ids |= set(
            RecepcionMezcla.objects.filter(salida__anulacion__isnull=True, recibido_en__lt=fin)
            .exclude(salida__orden_produccion__estado=OrdenProduccion.Estado.CANCELADA)
            .values_list("salida__orden_produccion_id", flat=True)
        )
    return ids - terminados_antes(area, inicio)


def material_en_area(
    orden_ids: Iterable[int],
    area: str,
    inicio: datetime,
    fin: datetime,
    ratios: dict[int, Decimal | None] | None = None,
) -> dict[int, MaterialEnArea]:
    """Lo que cada ID tenía en el área al empezar [inicio, fin) y lo que le ingresó.

    Ingresa lo recibido del área anterior por WIP o, en Extrusión, la mezcla de Materiales.
    """
    ids = list(set(orden_ids))
    ratios = ratios or {}
    material = {i: MaterialEnArea() for i in ids}

    def sumar(orden_id: int, momento: datetime, kg: Decimal) -> None:
        m = material[orden_id]
        m.entrado += kg
        if momento < inicio:
            m.inicial += kg
        else:
            m.ingresos += kg

    entregas = EntregaProduccion.objects.filter(
        operacion_destino__orden_ruta__orden_produccion_id__in=ids,
        estado=EntregaProduccion.Estado.RECIBIDA, cerrada_en__lt=fin,
    ).exclude(
        # Volvió de un área fuera de la ruta: ya había entrado antes.
        operacion_destino=F("operacion_origen"),
    ).order_by().values_list(
        "operacion_destino__orden_ruta__orden_produccion_id",
        "operacion_destino__ruta_operacion__ruta_paso__nombre", "cerrada_en", "kg_recibidos",
    )
    for orden_id, paso, momento, kg in entregas:
        if coincide_area(area, paso):
            sumar(orden_id, momento, kg)
    if coincide_area(area, "Extrusión"):
        recepciones = RecepcionMezcla.objects.filter(
            salida__orden_produccion_id__in=ids, salida__anulacion__isnull=True, recibido_en__lt=fin,
        ).order_by().values_list("salida__orden_produccion_id", "recibido_en", "kg_recibidos")
        for orden_id, momento, kg in recepciones:
            sumar(orden_id, momento, kg)
        devoluciones = DevolucionMezcla.objects.filter(
            orden_produccion_id__in=ids, emitida_en__lt=fin,
        ).exclude(estado=DevolucionMezcla.Estado.ANULADA).order_by().values_list(
            "orden_produccion_id", "emitida_en", "kg",
        )
        for orden_id, momento, kg in devoluciones:
            sumar(orden_id, momento, -kg)

    con_saldo = [i for i in ids if material[i].inicial > 0]
    if con_saldo:
        origen = datetime(2000, 1, 1, tzinfo=ZONA_OPERATIVA)
        usado = kg_procesados(con_saldo, area, origen, inicio, ratios)
        for orden_id, paso, cantidad, unidad in _mermas(con_saldo, no_conforme=False).filter(created_at__lt=inicio):
            if coincide_area(area, paso):
                usado[orden_id] += _kg_resultado(cantidad, unidad, None, ratios.get(orden_id))
        # Lo que se perdió sin procesar en un área fuera de la ruta ya no está pendiente.
        perdido = EntregaProduccion.objects.filter(
            operacion_origen__orden_ruta__orden_produccion_id__in=con_saldo, sin_procesar=True,
            estado=EntregaProduccion.Estado.BAJA, entregada_en__lt=inicio,
        ).order_by().values_list(
            "operacion_origen__orden_ruta__orden_produccion_id",
            "operacion_origen__ruta_operacion__ruta_paso__nombre", "kg",
        )
        for orden_id, paso, kg in perdido:
            if coincide_area(area, paso):
                usado[orden_id] += kg
        for i in con_saldo:
            material[i].inicial = max(material[i].inicial - usado[i], CERO)
    return material


def kg_salidos(orden_ids: Iterable[int], area: str, fin: datetime) -> dict[int, Decimal]:
    """Kg que cada ID sacó del área antes de `fin`, por WIP a otra área o por NEPA a Almacenes."""
    from apps.produccion.services import wip_service as wip  # wip_service importa este módulo

    salido = {i: CERO for i in orden_ids}
    entregas = (
        EntregaProduccion.objects.filter(
            operacion_origen__orden_ruta__orden_produccion_id__in=list(salido), entregada_en__lt=fin,
            sin_procesar=False,
        )
        .exclude(estado=EntregaProduccion.Estado.DEVUELTA)
        .select_related("operacion_origen__orden_ruta", "operacion_origen__ruta_operacion__ruta_paso")
    )
    for entrega in entregas:
        origen = entrega.operacion_origen
        if not coincide_area(area, origen.ruta_operacion.ruta_paso.nombre):
            continue
        orden_id = origen.orden_ruta.orden_produccion_id
        if entrega.area_origen_id is None:
            salido[orden_id] += wip.kg_entregados(entrega)
        elif entrega.es_reingreso and entrega.estado == EntregaProduccion.Estado.RECIBIDA and entrega.cerrada_en < fin:
            salido[orden_id] -= entrega.kg_recibidos
    return salido


def _avance_por_linea(plan: PlanProduccion, lineas,
                      indice: dict[int, ContextoId]) -> tuple[dict[int, Decimal], dict[int, Decimal]]:
    """Kg procesados y kg conformes de cada ID en la semana del cronograma."""
    ids = [linea.orden_produccion_id for linea in lineas]
    if not plan.fecha_inicio or not plan.area_produccion_id:
        return {i: CERO for i in ids}, {i: CERO for i in ids}
    inicio, fin = ventana_semana(plan.fecha_inicio)
    ratios = {i: indice[i].ratio_kg if i in indice else None for i in ids}
    area = plan.area_produccion.nombre
    procesado = kg_procesados(ids, area, inicio, fin, ratios)
    return procesado, kg_conformes(procesado, area, inicio, fin, ratios)


def reservado_en_otros(
    area: AreaProduccion,
    orden_ids: Iterable[int],
    indice: dict[int, ContextoId],
    excluir_plan_id: int | None = None,
) -> dict[int, Decimal]:
    """Kg planificados y aún sin cumplir de cada ID en otros cronogramas abiertos del área."""
    ids = list(set(orden_ids))
    reservado = {i: CERO for i in ids}
    if not ids:
        return reservado
    lineas = (
        PlanDetalle.objects.filter(
            plan_produccion__area_produccion=area,
            plan_produccion__estado__in=ESTADOS_ABIERTOS,
            orden_produccion_id__in=ids,
        )
        .exclude(plan_produccion_id=excluir_plan_id)
        # Vencida la semana, lo no producido vuelve a estar disponible.
        .exclude(plan_produccion__fecha_fin__lt=jornada_operativa())
        .select_related("plan_produccion", "plan_produccion__area_produccion")
    )
    por_plan: dict[int, list[PlanDetalle]] = {}
    for linea in lineas:
        por_plan.setdefault(linea.plan_produccion_id, []).append(linea)
    for grupo in por_plan.values():
        _, conforme = _avance_por_linea(grupo[0].plan_produccion, grupo, indice)
        for linea in grupo:
            pendiente = max(linea.cantidad_programada - conforme.get(linea.orden_produccion_id, CERO), CERO)
            reservado[linea.orden_produccion_id] += pendiente
    return reservado


# ---------------------------------------------------------------------------
# Validación de líneas
# ---------------------------------------------------------------------------

@dataclass
class LineaValidada:
    orden: OrdenProduccion
    equipo: Equipo
    cantidad: Decimal
    fecha: date | None
    posicion: int
    observaciones: str = ""


def validar_lineas(
    area: AreaProduccion,
    lunes: date,
    lineas: list[dict],
    excluir_plan_id: int | None = None,
    indice: dict[int, ContextoId] | None = None,
    plan_vigente: PlanProduccion | None = None,
) -> list[LineaValidada]:
    """Valida las líneas de un cronograma.

    `plan_vigente` es el cronograma que se reprograma: sus ID ya terminados se conservan tal
    como estaban y lo producido en la semana no reduce los kg que cada línea puede tener.
    """
    indice = indice if indice is not None else indice_cartera()
    domingo = lunes + timedelta(days=6)
    maquinas = {e.id: e for e in maquinas_del_area(area)}
    vistos: set[int] = set()
    validadas: list[LineaValidada] = []

    orden_ids = []
    for i, linea in enumerate(lineas):
        try:
            orden_ids.append(int(linea.get("orden_produccion")))
        except (TypeError, ValueError):
            raise ProgramacionError(f"Línea {i + 1}: indica el ID (orden de producción).", "lineas")
    ordenes = {o.id: o for o in OrdenProduccion.objects.filter(id__in=orden_ids)}
    reservado = reservado_en_otros(area, orden_ids, indice, excluir_plan_id)
    previas = {d.orden_produccion_id: d for d in plan_vigente.detalles.select_related("equipo")} if plan_vigente else {}
    conforme = _avance_por_linea(plan_vigente, previas.values(), indice)[1] if plan_vigente else {}

    for i, linea in enumerate(lineas):
        n = i + 1
        orden_id = orden_ids[i]
        if orden_id in vistos:
            raise ProgramacionError(f"Línea {n}: el ID ya está en este cronograma. Usa una sola línea por ID.", "lineas")
        vistos.add(orden_id)
        orden = ordenes.get(orden_id)
        ctx = indice.get(orden_id)
        if orden is None or ctx is None:
            raise ProgramacionError(f"Línea {n}: el ID {orden_id} no está en la cartera de pedidos confirmados.", "lineas")
        previa = previas.get(orden_id)
        conservada = previa is not None and ctx.termino_en(area.nombre)
        if ctx.cerrado and not conservada:
            raise ProgramacionError(f"Línea {n}: el ID {ctx.numero} ya está finalizado o cancelado.", "lineas")
        if ctx.termino_en(area.nombre) and not conservada:
            raise ProgramacionError(f"Línea {n}: el ID {ctx.numero} ya terminó en {area.nombre}.", "lineas")
        if not conservada and not ctx.en_ruta(area.nombre):
            raise ProgramacionError(f"Línea {n}: la ruta del ID {ctx.numero} no incluye {area.nombre}.", "lineas")

        try:
            equipo_id = int(linea.get("equipo"))
        except (TypeError, ValueError):
            raise ProgramacionError(f"Línea {n}: selecciona una máquina para el ID {ctx.numero}.", "lineas")
        # La máquina de un ID terminado se conserva aunque ya no esté disponible en el área.
        equipo = previa.equipo if conservada and previa.equipo_id == equipo_id else maquinas.get(equipo_id)
        if equipo is None:
            raise ProgramacionError(f"Línea {n}: la máquina no pertenece al área {area.nombre}.", "lineas")

        cantidad = _dec(linea.get("cantidad_programada"))
        if cantidad is None or cantidad <= 0:
            raise ProgramacionError(f"Línea {n}: la cantidad de kg del ID {ctx.numero} debe ser mayor que 0.", "lineas")
        cantidad = cantidad.quantize(Decimal("0.01"))
        if conservada and (previa.equipo_id != equipo_id or previa.cantidad_programada != cantidad):
            raise ProgramacionError(
                f"Línea {n}: el ID {ctx.numero} ya terminó en {area.nombre}. Déjalo con su máquina y sus "
                f"{cantidad_texto(previa.cantidad_programada)} kg, o quítalo del programa.",
                "lineas",
            )

        fecha = linea.get("fecha_programada") or None
        if fecha:
            if isinstance(fecha, str):
                try:
                    fecha = date.fromisoformat(fecha)
                except ValueError:
                    raise ProgramacionError(f"Línea {n}: fecha inválida (usa AAAA-MM-DD).", "lineas")
            if not (lunes <= fecha <= domingo):
                raise ProgramacionError(f"Línea {n}: el día debe estar entre {lunes} y {domingo}.", "lineas")

        saldo = ctx.saldo_area(area.nombre)
        if saldo is not None and not conservada:
            # Los kg de la línea incluyen lo que ya se cumplió en esta semana.
            libre = max(saldo - reservado.get(orden_id, CERO), CERO) + conforme.get(orden_id, CERO)
            if cantidad > libre + TOLERANCIA:
                raise ProgramacionError(
                    f"Línea {n}: {cantidad_texto(cantidad)} kg excede el saldo libre del ID {ctx.numero} en "
                    f"{area.nombre} ({cantidad_texto(libre)} kg).",
                    "lineas",
                )

        posicion = linea.get("posicion")
        validadas.append(LineaValidada(
            orden=orden,
            equipo=equipo,
            cantidad=cantidad,
            fecha=fecha,
            posicion=int(posicion) if posicion not in (None, "") else n,
            observaciones=str(linea.get("observaciones") or ""),
        ))
    return validadas


def _guardar_lineas(plan: PlanProduccion, lineas: list[LineaValidada]) -> None:
    plan.detalles.all().delete()
    PlanDetalle.objects.bulk_create([
        PlanDetalle(
            plan_produccion=plan,
            orden_produccion=l.orden,
            equipo=l.equipo,
            cantidad_programada=l.cantidad,
            fecha_programada=l.fecha,
            posicion=l.posicion,
            observaciones=l.observaciones,
        )
        for l in lineas
    ])


def _snapshot_lineas(plan: PlanProduccion) -> list[dict]:
    return [
        {
            "orden_produccion": d.orden_produccion_id,
            "numero": d.orden_produccion.numero,
            "equipo": d.equipo_id,
            "equipo_codigo": d.equipo.codigo if d.equipo else None,
            "cantidad_programada": _q(d.cantidad_programada),
            "fecha_programada": d.fecha_programada.isoformat() if d.fecha_programada else None,
            "posicion": d.posicion,
        }
        for d in plan.detalles.select_related("orden_produccion", "equipo")
    ]


def _area(area_id) -> AreaProduccion:
    try:
        return AreaProduccion.objects.get(pk=area_id)
    except (AreaProduccion.DoesNotExist, ValueError, TypeError):
        raise ProgramacionError("Selecciona un área de producción válida.", "area_produccion")


def _bloquear_area(area_id) -> None:
    """Un cambio de plan por área a la vez: dos semanas no reparten el mismo saldo de un ID."""
    # Sin bloquear a quien solo la nombra: ID, máquinas y entregas siguen guardándose.
    list(AreaProduccion.objects.select_for_update(no_key=True).filter(pk=area_id))


def _fecha(valor, campo="fecha_inicio") -> date:
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor))
    except (TypeError, ValueError):
        raise ProgramacionError("Indica una fecha válida (AAAA-MM-DD).", campo)


def _cronograma_activo(area: AreaProduccion, lunes: date, excluir_id: int | None = None):
    qs = PlanProduccion.objects.filter(area_produccion=area, fecha_inicio=lunes).exclude(
        estado=PlanProduccion.Estado.CANCELADO
    )
    if excluir_id:
        qs = qs.exclude(pk=excluir_id)
    return qs.first()


def liberar_habilitaciones(plan: PlanProduccion, causa: str, usuario=None, motivo: str = "",
                           version: int | None = None, momento: datetime | None = None) -> int:
    """Libera las habilitaciones de jornada abiertas del cronograma (no borra historia)."""
    qs = HabilitacionJornada.objects.filter(plan_produccion=plan, liberado_en__isnull=True)
    if version is not None:
        qs = qs.filter(version=version)
    return qs.update(
        liberado_en=momento or timezone.now(),
        liberado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
        causa_liberacion=causa,
        motivo_liberacion=motivo[:255],
    )


# ---------------------------------------------------------------------------
# Operaciones
# ---------------------------------------------------------------------------

@transaction.atomic
def crear_borrador(usuario, area_id, fecha, lineas: list[dict] | None = None, observaciones: str = "",
                   origen: PlanProduccion | None = None, motivo: str = "") -> PlanProduccion:
    area = _area(area_id)
    lunes, domingo = semana_de(_fecha(fecha))
    _bloquear_area(area.pk)
    existente = _cronograma_activo(area, lunes)
    if existente:
        raise ProgramacionError(
            f"Ya existe el cronograma N° {existente.numero} de {area.nombre} para la semana del {lunes}.",
            "fecha_inicio",
        )
    validadas = validar_lineas(area, lunes, lineas or [])
    plan = PlanProduccion.objects.create(
        numero=siguiente_numero(),
        area_produccion=area,
        fecha_plan=lunes,
        fecha_inicio=lunes,
        fecha_fin=domingo,
        version=0,
        estado=PlanProduccion.Estado.BORRADOR,
        observaciones=observaciones or "",
        motivo_ultimo_cambio=motivo or "",
        origen=origen,
        creado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
    )
    _guardar_lineas(plan, validadas)
    return plan


@transaction.atomic
def actualizar_borrador(plan: PlanProduccion, usuario, lineas: list[dict] | None = None,
                        observaciones: str | None = None, visto: datetime | None = None) -> PlanProduccion:
    """`visto`: el `actualizado_en` que se estaba cambiando. Las líneas reemplazan a todas."""
    _bloquear_area(plan.area_produccion_id)
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if plan.estado != PlanProduccion.Estado.BORRADOR:
        raise ProgramacionError("Solo se edita directamente un borrador. Para cambiar un cronograma publicado usa Reprogramar.")
    if visto is not None and visto != plan.updated_at:
        raise ProgramacionError(
            "Otra persona cambió este borrador mientras lo editabas. Tu cambio no se guardó, para no borrar el suyo: "
            "pulsa «Descartar cambios» y vuelve a hacerlo sobre lo nuevo.",
            "visto",
        )
    if lineas is not None:
        validadas = validar_lineas(plan.area_produccion, plan.fecha_inicio, lineas, excluir_plan_id=plan.pk)
        _guardar_lineas(plan, validadas)
    if observaciones is not None:
        plan.observaciones = observaciones
    # También al cambiar solo líneas: `updated_at` dice si alguien lo tocó después.
    plan.save(update_fields=["observaciones", "updated_at"])
    return plan


@transaction.atomic
def eliminar_borrador(plan: PlanProduccion) -> None:
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if plan.estado != PlanProduccion.Estado.BORRADOR:
        raise ProgramacionError("Solo se puede eliminar un borrador.")
    plan.detalles.all().delete()
    plan.delete()


@transaction.atomic
def publicar(plan: PlanProduccion, usuario, ahora: datetime | None = None) -> PlanProduccion:
    _bloquear_area(plan.area_produccion_id)
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if plan.estado != PlanProduccion.Estado.BORRADOR:
        raise ProgramacionError("Solo se publica un borrador.")
    if not plan.area_produccion_id or not plan.fecha_inicio:
        raise ProgramacionError("El cronograma no tiene área o semana definida.")
    if jornada_operativa(ahora) > plan.fecha_fin:
        raise ProgramacionError("No se puede publicar un cronograma de una semana que ya terminó.")
    actuales = [
        {
            "orden_produccion": d.orden_produccion_id,
            "equipo": d.equipo_id,
            "cantidad_programada": d.cantidad_programada,
            "fecha_programada": d.fecha_programada,
            "posicion": d.posicion,
            "observaciones": d.observaciones,
        }
        for d in plan.detalles.all()
    ]
    if not actuales:
        raise ProgramacionError("Añade al menos un ID antes de publicar.")
    validar_lineas(plan.area_produccion, plan.fecha_inicio, actuales, excluir_plan_id=plan.pk)
    plan.estado = PlanProduccion.Estado.PUBLICADO
    plan.publicado_por = usuario if getattr(usuario, "is_authenticated", False) else None
    plan.publicado_en = timezone.now()
    plan.save(update_fields=["estado", "publicado_por", "publicado_en", "updated_at"])
    return plan


@transaction.atomic
def reprogramar(plan: PlanProduccion, usuario, motivo: str, lineas: list[dict],
                observaciones: str | None = None, ahora: datetime | None = None,
                version: int | None = None) -> PlanProduccion:
    """`version`: la que se estaba cambiando. Las líneas reemplazan a todas, así que debe ser la vigente."""
    _bloquear_area(plan.area_produccion_id)
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if plan.estado != PlanProduccion.Estado.PUBLICADO:
        raise ProgramacionError("Solo se reprograma un cronograma publicado y abierto.")
    if version is not None and version != plan.version:
        ultima = plan.versiones.order_by("-version").first()
        autor = (ultima.usuario.get_full_name() or ultima.usuario.username) if ultima and ultima.usuario else "Otra persona"
        raise ProgramacionError(
            f"{autor} guardó la V{plan.version} mientras cambiabas la V{version}. Tu cambio no se guardó, para no "
            "borrar el suyo: cancela, pulsa Reprogramar y vuelve a hacerlo sobre la versión nueva.",
            "version",
        )
    if jornada_operativa(ahora) > plan.fecha_fin:
        raise ProgramacionError("La semana ya terminó. Programa sus saldos en la semana siguiente.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise ProgramacionError("Indica el motivo de la reprogramación.", "motivo")
    if not lineas:
        raise ProgramacionError("El cronograma reprogramado debe tener al menos un ID.", "lineas")
    validadas = validar_lineas(plan.area_produccion, plan.fecha_inicio, lineas, excluir_plan_id=plan.pk,
                               plan_vigente=plan)
    PlanVersion.objects.create(
        plan_produccion=plan,
        version=plan.version,
        motivo=motivo,
        usuario=usuario if getattr(usuario, "is_authenticated", False) else None,
        fecha_inicio=plan.fecha_inicio,
        fecha_fin=plan.fecha_fin,
        lineas=_snapshot_lineas(plan),
    )
    # La cola importa este módulo: aquí se importa al usarla.
    from apps.produccion.services import cola_trabajo_service as cola

    saldos = cola.saldos_abiertos(plan)
    _guardar_lineas(plan, validadas)
    liberar_habilitaciones(
        plan, HabilitacionJornada.Causa.REPROGRAMACION, usuario,
        f"Reprogramación a V{plan.version + 1}: {motivo}", version=plan.version,
    )
    plan.version += 1
    plan.motivo_ultimo_cambio = motivo
    campos = ["version", "motivo_ultimo_cambio", "updated_at"]
    if observaciones is not None:
        plan.observaciones = observaciones
        campos.append("observaciones")
    plan.save(update_fields=campos)
    cola.conservar(plan, usuario, saldos, ahora)
    return plan


def _cerrar(plan: PlanProduccion, usuario, cerrado_en: datetime, ahora: datetime | None,
            indice: dict[int, ContextoId] | None = None) -> PlanProduccion:
    """Congela la evaluación y libera los saldos. El plan ya debe estar bloqueado y vencido."""
    autor = usuario if getattr(usuario, "is_authenticated", False) else None
    evaluacion = tablero(plan, ahora=ahora, indice=indice)
    plan.evaluacion_cierre = {
        "cerrado_en": timezone.now().isoformat(),
        "automatico": autor is None,
        "resumen": evaluacion["resumen"],
        "lineas": [
            {
                "orden_produccion": l["orden_produccion"]["id"],
                "numero": l["orden_produccion"]["numero"],
                "equipo": (l["equipo"] or {}).get("id"),
                "kg_plan": l["kg_plan"],
                "kg_procesados": l["kg_procesados"],
                "kg_conformes": l["kg_conformes"],
                "kg_saldo": l["kg_saldo"],
            }
            for maquina in evaluacion["maquinas"]
            for l in maquina["lineas"]
        ],
    }
    liberar_habilitaciones(plan, HabilitacionJornada.Causa.CIERRE, autor, "Cierre semanal · saldo liberado",
                           momento=cerrado_en)
    plan.estado = PlanProduccion.Estado.CERRADO
    plan.cerrado_por = autor
    plan.cerrado_en = cerrado_en
    plan.save(update_fields=["estado", "evaluacion_cierre", "cerrado_por", "cerrado_en", "updated_at"])
    return plan


@transaction.atomic
def cerrar(plan: PlanProduccion, usuario, ahora: datetime | None = None) -> PlanProduccion:
    """Cierre pedido por un usuario. Si el corte del lunes ya lo cerró, no hace nada."""
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if plan.estado == PlanProduccion.Estado.CERRADO:
        return plan
    if plan.estado != PlanProduccion.Estado.PUBLICADO:
        raise ProgramacionError("Solo se cierra un cronograma publicado.")
    if jornada_operativa(ahora) <= plan.fecha_fin:
        raise ProgramacionError(
            f"El cronograma se cierra solo al terminar la semana: el {plan.fecha_fin + timedelta(days=1)} a las 07:00."
        )
    return _cerrar(plan, usuario, timezone.now(), ahora)


def cerrar_vencidos(ahora: datetime | None = None) -> list[int]:
    """Cierra los cronogramas publicados cuya semana ya terminó (corte: lunes 07:00).

    Lo procesado se cuenta hasta el corte, así que el resultado es el mismo aunque se
    ejecute horas o días después. Devuelve los ids cerrados en esta llamada.
    """
    vencidos = list(
        PlanProduccion.objects.filter(
            estado=PlanProduccion.Estado.PUBLICADO, area_produccion__isnull=False,
            fecha_inicio__isnull=False, fecha_fin__lt=jornada_operativa(ahora),
        ).order_by("fecha_inicio", "id").values_list("id", flat=True)
    )
    cerrados: list[int] = []
    indice = None
    for plan_id in vencidos:
        try:
            with transaction.atomic():
                plan = PlanProduccion.objects.select_for_update().get(pk=plan_id)
                # Otra petición simultánea pudo cerrarlo mientras se esperaba el bloqueo.
                if plan.estado != PlanProduccion.Estado.PUBLICADO:
                    continue
                if indice is None:
                    indice = indice_cartera()
                _, corte = ventana_semana(plan.fecha_inicio)
                _cerrar(plan, None, corte, ahora, indice)
            cerrados.append(plan_id)
        except Exception:
            # Un cronograma con datos dañados no debe dejar sin pantalla a los demás; se reintenta luego.
            logger.exception("No se pudo cerrar el cronograma %s al terminar su semana.", plan_id)
    return cerrados


def _no_conforme(linea: dict) -> Decimal:
    """Kg rechazados de una línea. Los cierres anteriores a este dato no lo guardaron: 0."""
    procesado = _dec(linea.get("kg_procesados")) or CERO
    conforme = _dec(linea.get("kg_conformes"))
    return CERO if conforme is None else max(procesado - conforme, CERO)


def saldos_por_arrastrar(
    area: AreaProduccion,
    orden_ids: Iterable[int],
    indice: dict[int, ContextoId],
    reservado: dict[int, Decimal],
    antes_de: date | None = None,
) -> dict[int, dict]:
    """Lo que cada ID dejó sin terminar en su último cronograma cerrado del área.

    Descuenta lo producido después del cierre y lo ya comprometido en otros cronogramas
    abiertos, y nunca supera el saldo libre del ID.
    """
    ids = set(orden_ids)
    planes = PlanProduccion.objects.filter(
        area_produccion=area, estado=PlanProduccion.Estado.CERRADO, fecha_inicio__isnull=False,
    )
    if antes_de:
        planes = planes.filter(fecha_inicio__lt=antes_de)
    ultimo: dict[int, tuple[PlanProduccion, dict]] = {}
    for plan in planes.order_by("-fecha_inicio", "-id"):
        for l in (plan.evaluacion_cierre or {}).get("lineas", []):
            if l["orden_produccion"] in ids:
                ultimo.setdefault(l["orden_produccion"], (plan, l))
        if len(ultimo) == len(ids):
            break

    por_plan: dict[int, tuple[PlanProduccion, list[dict]]] = {}
    for plan, l in ultimo.values():
        por_plan.setdefault(plan.id, (plan, []))[1].append(l)
    saldos: dict[int, dict] = {}
    for plan, lineas in por_plan.values():
        inicio, corte = ventana_semana(plan.fecha_inicio)
        ordenes = [l["orden_produccion"] for l in lineas]
        ratios = {i: indice[i].ratio_kg if i in indice else None for i in ordenes}
        ahora = timezone.now()
        # Se vuelve a contar: tras el cierre pudo anularse una pieza de esa semana o rechazarla Calidad.
        semana = kg_procesados(ordenes, area.nombre, inicio, corte, ratios)
        en_semana = kg_conformes(semana, area.nombre, inicio, corte, ratios)
        despues = kg_procesados(ordenes, area.nombre, corte, ahora, ratios)
        hasta_hoy = kg_conformes({i: semana[i] + despues[i] for i in semana}, area.nombre, inicio, ahora, ratios)
        for l in lineas:
            orden_id = l["orden_produccion"]
            comprometido = reservado.get(orden_id, CERO)
            kg = (_dec(l.get("kg_plan")) or CERO) - hasta_hoy.get(orden_id, CERO) - comprometido
            saldo = indice[orden_id].saldo_area(area.nombre) if orden_id in indice else None
            if saldo is not None:
                kg = min(kg, saldo - comprometido)
            if kg > TOLERANCIA:
                saldos[orden_id] = {
                    "cronograma": {"id": plan.id, "numero": plan.numero},
                    "semana_iso": plan.fecha_inicio.isocalendar()[1],
                    "equipo": l.get("equipo"),
                    "kg_plan": l.get("kg_plan"),
                    "kg_procesados": _q(semana.get(orden_id, CERO)),
                    "kg_no_conformes": _q(semana.get(orden_id, CERO) - en_semana.get(orden_id, CERO)),
                    "kg_saldo": _q(kg),
                }
    return saldos


@transaction.atomic
def siguiente_ciclo(plan: PlanProduccion, usuario, ahora: datetime | None = None) -> PlanProduccion:
    """Crea el borrador de la semana siguiente con los saldos no producidos."""
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if plan.estado != PlanProduccion.Estado.CERRADO:
        raise ProgramacionError("Primero cierra el cronograma para arrastrar sus saldos.")
    if plan.siguientes.exclude(estado=PlanProduccion.Estado.CANCELADO).exists():
        siguiente = plan.siguientes.exclude(estado=PlanProduccion.Estado.CANCELADO).first()
        raise ProgramacionError(f"Ya existe el siguiente ciclo: cronograma N° {siguiente.numero}.")
    hoy = jornada_operativa(ahora)
    lunes = plan.fecha_inicio + timedelta(days=7)
    if lunes + timedelta(days=6) < hoy:
        lunes, _ = semana_de(hoy)
    existente = _cronograma_activo(plan.area_produccion, lunes)
    if existente:
        raise ProgramacionError(
            f"Esa semana ya tiene el cronograma N° {existente.numero}: ábrelo y usa «Añadir saldos al programa»."
        )
    indice = indice_cartera()
    ids = [
        l["orden_produccion"] for l in (plan.evaluacion_cierre or {}).get("lineas", [])
        if l["orden_produccion"] in indice
        and not indice[l["orden_produccion"]].cerrado
        and indice[l["orden_produccion"]].en_ruta(plan.area_produccion.nombre)
    ]
    reservado = reservado_en_otros(plan.area_produccion, ids, indice)
    saldos = saldos_por_arrastrar(plan.area_produccion, ids, indice, reservado, antes_de=lunes)
    maquinas = set(maquinas_del_area(plan.area_produccion).values_list("id", flat=True))
    lineas = []
    for orden_id in ids:
        saldo = saldos.get(orden_id)
        if saldo and saldo["equipo"] in maquinas:
            lineas.append({
                "orden_produccion": orden_id,
                "equipo": saldo["equipo"],
                "cantidad_programada": saldo["kg_saldo"],
                "posicion": len(lineas) + 1,
            })
    return crear_borrador(
        usuario, plan.area_produccion_id, lunes, lineas,
        observaciones=f"Arrastre de saldos del cronograma N° {plan.numero}.",
        origen=plan,
        motivo=f"Arrastre de N° {plan.numero}",
    )


# ---------------------------------------------------------------------------
# Lecturas (tablero, integral, pendientes, calendario)
# ---------------------------------------------------------------------------

def cronograma_json(plan: PlanProduccion, ahora: datetime | None = None) -> dict:
    visual = estado_visual(plan, ahora)
    inicio, fin = ventana_semana(plan.fecha_inicio) if plan.fecha_inicio else (None, None)
    usuario = lambda u: (u.get_full_name() or u.username) if u else None  # noqa: E731
    return {
        "id": plan.id,
        "numero": plan.numero,
        "area": {"id": plan.area_produccion_id, "nombre": plan.area_produccion.nombre} if plan.area_produccion_id else None,
        "fecha_inicio": plan.fecha_inicio.isoformat() if plan.fecha_inicio else None,
        "fecha_fin": plan.fecha_fin.isoformat() if plan.fecha_fin else None,
        "semana_iso": plan.fecha_inicio.isocalendar()[1] if plan.fecha_inicio else None,
        "corte_inicio": inicio.isoformat() if inicio else None,
        "corte_fin": fin.isoformat() if fin else None,
        "version": plan.version,
        "estado": plan.estado,
        "estado_visual": visual,
        "estado_visual_label": ESTADO_VISUAL_LABEL[visual],
        "observaciones": plan.observaciones,
        "motivo_ultimo_cambio": plan.motivo_ultimo_cambio,
        "origen": {"id": plan.origen_id, "numero": plan.origen.numero} if plan.origen_id else None,
        "creado_por": usuario(plan.creado_por),
        "publicado_por": usuario(plan.publicado_por),
        "actualizado_en": plan.updated_at.isoformat(),
        "publicado_en": plan.publicado_en.isoformat() if plan.publicado_en else None,
        "cerrado_por": usuario(plan.cerrado_por),
        "cerrado_en": plan.cerrado_en.isoformat() if plan.cerrado_en else None,
        "cierre_automatico": bool((plan.evaluacion_cierre or {}).get("automatico")),
        "puede_cerrar": visual == "pendiente_cierre",
        "puede_reprogramar": visual in {"vigente", "publicado_futuro"},
        "puede_editar": plan.estado == PlanProduccion.Estado.BORRADOR,
    }


def _totales(lineas: list[dict]) -> dict:
    plan = sum((_dec(l["kg_plan"]) or CERO for l in lineas), CERO)
    procesado = sum((_dec(l["kg_procesados"]) or CERO for l in lineas), CERO)
    conforme = sum((_dec(l["kg_conformes"]) or CERO for l in lineas), CERO)
    conforme_plan = sum((min(_dec(l["kg_conformes"]) or CERO, _dec(l["kg_plan"]) or CERO) for l in lineas), CERO)
    saldo = sum((_dec(l["kg_saldo"]) or CERO for l in lineas), CERO)
    montos = [_dec(l["importe_bs"]) for l in lineas]
    return {
        "ids": len({l["orden_produccion"]["id"] for l in lineas}),
        "kg_plan": _q(plan),
        "kg_procesados": _q(procesado),
        "kg_conformes": _q(conforme),
        "kg_saldo": _q(saldo),
        "cumplimiento": _pct(conforme_plan, plan),
        "monto_bs": _q(sum((m for m in montos if m is not None), CERO)),
        "monto_parcial": any(m is None for m in montos),
    }


def resumen_area(area: AreaProduccion, indice: dict[int, ContextoId]) -> dict:
    """Indicadores de cartera del área: IDs pendientes, kg pendientes, kg libres por asignar y cuándo se entregan."""
    candidatos = [c for c in indice.values() if not c.cerrado and c.en_ruta(area.nombre)]
    saldos = {c.orden_id: c.saldo_area(area.nombre) for c in candidatos}
    con_saldo = [c for c in candidatos if saldos[c.orden_id] is None or saldos[c.orden_id] > TOLERANCIA]
    reservado = reservado_en_otros(area, [c.orden_id for c in con_saldo], indice)
    kg_objetivo = sum((c.kg_objetivo or CERO for c in con_saldo), CERO)
    kg_pendiente = sum((c.saldo_area(area.nombre) or CERO for c in con_saldo), CERO)
    libres = {
        c.orden_id: max((c.saldo_area(area.nombre) or CERO) - reservado.get(c.orden_id, CERO), CERO) for c in con_saldo
    }
    # Sin peso por unidad no se conoce el saldo: cuenta mientras no esté en ningún cronograma.
    sin_programar = [
        c for c in con_saldo
        if libres[c.orden_id] > TOLERANCIA or (saldos[c.orden_id] is None and not reservado.get(c.orden_id))
    ]
    return {
        "ids_pendientes_area": len(con_saldo),
        "kg_objetivo_cartera": _q(kg_objetivo),
        "kg_pendientes_area": _q(kg_pendiente),
        "kg_libres": _q(sum(libres.values(), CERO)),
        "entregas_sin_programar": sorted({
            c.pedido["fecha_entrega"][:10] for c in sin_programar if c.pedido.get("fecha_entrega")
        }),
    }


def tablero(plan: PlanProduccion, ahora: datetime | None = None, indice: dict[int, ContextoId] | None = None) -> dict:
    """Datos de la pantalla de un cronograma: máquinas → líneas con plan vs. real."""
    indice = indice if indice is not None else indice_cartera()
    lineas = list(plan.detalles.select_related("orden_produccion", "equipo").order_by("posicion", "id"))
    procesado, conforme = _avance_por_linea(plan, lineas, indice)

    filas: list[dict] = []
    for linea in lineas:
        ctx = indice.get(linea.orden_produccion_id)
        kg_plan = linea.cantidad_programada
        kg_conforme = conforme.get(linea.orden_produccion_id, CERO)
        base = ctx.json_basico() if ctx else {
            "orden_produccion": {"id": linea.orden_produccion_id, "numero": linea.orden_produccion.numero,
                                 "estado": linea.orden_produccion.estado},
            "pedido": None, "producto": None, "avance_id": None, "importe_bs": None,
            "kg_objetivo": None, "sin_kg_objetivo": True,
        }
        filas.append({
            "linea_id": linea.id,
            "posicion": linea.posicion,
            "fecha_programada": linea.fecha_programada.isoformat() if linea.fecha_programada else None,
            "equipo": _equipo_json(linea.equipo),
            **base,
            "kg_plan": _q(kg_plan),
            "kg_procesados": _q(procesado.get(linea.orden_produccion_id, CERO)),
            "kg_conformes": _q(kg_conforme),
            "kg_saldo": _q(max(kg_plan - kg_conforme, CERO)),
            "avance_plan": _pct(min(kg_conforme, kg_plan), kg_plan),
            "observaciones": linea.observaciones,
            "fuera_de_cartera": ctx is None,
            # El área ya terminó con este ID: al reprogramar no se cambian sus kg ni su máquina.
            "terminado": bool(ctx and plan.area_produccion_id and ctx.termino_en(plan.area_produccion.nombre)),
        })

    maquinas_area = list(maquinas_del_area(plan.area_produccion)) if plan.area_produccion_id else []
    grupos: list[dict] = []
    for equipo in maquinas_area:
        propias = [f for f in filas if f["equipo"] and f["equipo"]["id"] == equipo.id]
        grupos.append({"equipo": _equipo_json(equipo), "lineas": propias, "totales": _totales(propias)})
    ids_area = {e.id for e in maquinas_area}
    huerfanas = [f for f in filas if not f["equipo"] or f["equipo"]["id"] not in ids_area]
    if huerfanas:
        grupos.append({"equipo": None, "lineas": huerfanas, "totales": _totales(huerfanas)})

    resumen = _totales(filas)
    if plan.area_produccion_id:
        resumen.update(resumen_area(plan.area_produccion, indice))
    return {
        "cronograma": cronograma_json(plan, ahora),
        "resumen": resumen,
        "maquinas": grupos,
        "totales": _totales(filas),
    }


def tablero_integral(fecha: date, ahora: datetime | None = None, incluir_borradores: bool = False) -> dict:
    """Suma de todas las áreas para una semana."""
    lunes, domingo = semana_de(fecha)
    estados = [PlanProduccion.Estado.PUBLICADO, PlanProduccion.Estado.CERRADO]
    if incluir_borradores:
        estados.append(PlanProduccion.Estado.BORRADOR)
    planes = (
        PlanProduccion.objects.filter(fecha_inicio=lunes, estado__in=estados, area_produccion__isnull=False)
        .select_related("area_produccion", "origen", "creado_por", "publicado_por", "cerrado_por")
        .order_by("area_produccion__nombre")
    )
    indice = indice_cartera()
    areas = [tablero(p, ahora=ahora, indice=indice) for p in planes]
    todas = [l for t in areas for m in t["maquinas"] for l in m["lineas"]]
    resumen = _totales(todas)
    resumen["ids"] = len({l["orden_produccion"]["id"] for l in todas})
    con_plan = {t["cronograma"]["area"]["id"]: t["resumen"] for t in areas}
    cartera = []
    for area in AreaProduccion.objects.order_by("nombre"):
        datos = con_plan.get(area.id) or resumen_area(area, indice)
        cartera.append({
            "area": area.id, "kg_libres": datos["kg_libres"], "entregas_sin_programar": datos["entregas_sin_programar"],
        })
    return {
        "semana": {"fecha_inicio": lunes.isoformat(), "fecha_fin": domingo.isoformat(),
                   "semana_iso": lunes.isocalendar()[1]},
        "resumen": resumen,
        "areas": areas,
        # Lo que cada área tiene sin programar, también las que no tienen cronograma esa semana.
        "cartera": cartera,
    }


def pendientes(area: AreaProduccion, plan: PlanProduccion | None = None, busqueda: str = "") -> list[dict]:
    """IDs del área con saldo: primero los que quedaron sin terminar en un cronograma anterior,
    y dentro de cada grupo por fecha de entrega."""
    indice = indice_cartera()
    en_plan = set(plan.detalles.values_list("orden_produccion_id", flat=True)) if plan else set()
    candidatos = [c for c in indice.values() if not c.cerrado and c.en_ruta(area.nombre)]
    reservado = reservado_en_otros(area, [c.orden_id for c in candidatos], indice,
                                   excluir_plan_id=plan.pk if plan else None)
    arrastre = saldos_por_arrastrar(area, [c.orden_id for c in candidatos], indice, reservado,
                                    antes_de=plan.fecha_inicio if plan else None)
    q = normalizar(busqueda)
    filas = []
    for c in candidatos:
        saldo = c.saldo_area(area.nombre)
        if saldo is not None and saldo <= TOLERANCIA:
            continue
        texto = normalizar(" ".join(str(x) for x in (
            c.numero, c.pedido["numero"], c.pedido["cliente"], c.producto.get("nombre"),
            (c.producto.get("especificaciones") or {}).get("material", ""),
        )))
        if q and q not in texto:
            continue
        libre = None if saldo is None else max(saldo - reservado.get(c.orden_id, CERO), CERO)
        filas.append({
            **c.json_basico(),
            "kg_hechos_area": _q(c.kg_hechos_area(area.nombre)),
            "kg_saldo_area": _q(saldo),
            "kg_reservado_otros": _q(reservado.get(c.orden_id, CERO)),
            "kg_libre": _q(libre),
            "en_cronograma": c.orden_id in en_plan,
            "arrastre": arrastre.get(c.orden_id),
        })
    filas.sort(key=lambda f: (f["arrastre"] is None, f["pedido"]["fecha_entrega"] or "9999", f["orden_produccion"]["numero"]))
    return filas


def velocidades_extrusion() -> dict[int, dict[str, str]]:
    """Kg por hora de cada extrusora según el material. Con varios rangos de medidas vale el más lento."""
    velocidades: dict[int, dict[str, str]] = {}
    filas = (
        CapacidadExtrusion.objects.filter(kg_h__gt=0)
        .values_list("maquinaria__equipo_id", "material").annotate(kg_h=Min("kg_h"))
    )
    for equipo_id, material, kg_h in filas.order_by("material"):
        velocidades.setdefault(equipo_id, {})[material] = _q(kg_h)
    return velocidades


def areas_con_maquinas() -> list[dict]:
    """Áreas con sus máquinas. `kg_h` permite calcular su carga: solo las extrusoras lo tienen registrado."""
    velocidades = velocidades_extrusion()
    return [
        {
            "id": area.id,
            "nombre": area.nombre,
            "maquinas": [{**_equipo_json(e), "kg_h": velocidades.get(e.id, {})} for e in maquinas_del_area(area)],
        }
        for area in AreaProduccion.objects.order_by("nombre")
    ]


def historial(plan: PlanProduccion) -> list[dict]:
    usuario = lambda u: (u.get_full_name() or u.username) if u else None  # noqa: E731
    return [
        {
            "version": v.version,
            "motivo": v.motivo,
            "usuario": usuario(v.usuario),
            "fecha": v.created_at.isoformat(),
            "fecha_inicio": v.fecha_inicio.isoformat() if v.fecha_inicio else None,
            "fecha_fin": v.fecha_fin.isoformat() if v.fecha_fin else None,
            "lineas": v.lineas,
        }
        for v in plan.versiones.select_related("usuario").order_by("-version")
    ]


def listar(area_id=None, desde: date | None = None, hasta: date | None = None, estado: str | None = None,
           ahora: datetime | None = None) -> list[dict]:
    """Cronogramas para el calendario mensual, con totales de plan."""
    qs = PlanProduccion.objects.select_related(
        "area_produccion", "origen", "creado_por", "publicado_por", "cerrado_por",
    ).order_by("fecha_inicio", "area_produccion__nombre")
    if area_id:
        qs = qs.filter(area_produccion_id=area_id)
    if desde:
        qs = qs.filter(Q(fecha_fin__gte=desde) | Q(fecha_fin__isnull=True))
    if hasta:
        qs = qs.filter(Q(fecha_inicio__lte=hasta) | Q(fecha_inicio__isnull=True))
    if estado:
        qs = qs.filter(estado=estado)
    salida = []
    for plan in qs:
        detalles = list(plan.detalles.all())
        salida.append({
            **cronograma_json(plan, ahora),
            "ids": len(detalles),
            "kg_plan": _q(sum((d.cantidad_programada for d in detalles), CERO)),
        })
    return salida


# ---------------------------------------------------------------------------
# Documento imprimible y evaluación semanal
# ---------------------------------------------------------------------------

def documento(plan: PlanProduccion, version: int | None = None, ahora: datetime | None = None) -> dict:
    """Datos del «Ver cronograma»: máquinas → IDs con plan, hecho y pendiente.

    Para una versión anterior se usa la copia guardada al reprogramar (solo plan).
    """
    cabecera = cronograma_json(plan, ahora)
    if version is None or version == plan.version:
        datos = tablero(plan, ahora=ahora)
        maquinas = [
            {
                "equipo": m["equipo"],
                "lineas": [
                    {
                        "posicion": l["posicion"],
                        "fecha_programada": l["fecha_programada"],
                        "orden_produccion": l["orden_produccion"],
                        "pedido": l["pedido"],
                        "producto": l["producto"],
                        "kg_plan": l["kg_plan"],
                        "kg_procesados": l["kg_procesados"],
                        "kg_no_conformes": _q(_no_conforme(l)),
                        "kg_saldo": l["kg_saldo"],
                    }
                    for l in m["lineas"]
                ],
                "totales": {k: m["totales"][k] for k in ("kg_plan", "kg_procesados", "kg_saldo")},
            }
            for m in datos["maquinas"] if m["lineas"]
        ]
        totales = {k: datos["totales"][k] for k in ("kg_plan", "kg_procesados", "kg_saldo")}
        return {
            "cronograma": cabecera,
            "version": plan.version,
            "historico": False,
            "estado_label": cabecera["estado_visual_label"],
            "motivo": plan.motivo_ultimo_cambio,
            "maquinas": maquinas,
            "totales": totales,
        }

    copia = plan.versiones.filter(version=version).select_related("usuario").first()
    if copia is None:
        raise ProgramacionError(f"No existe la versión V0.{version} de este cronograma.", "version")
    indice = indice_cartera()
    equipos = {e.id: e for e in Equipo.objects.filter(id__in={l.get("equipo") for l in copia.lineas if l.get("equipo")})}
    grupos: dict[int | None, list[dict]] = {}
    for l in sorted(copia.lineas, key=lambda x: (x.get("posicion") or 0)):
        ctx = indice.get(l.get("orden_produccion"))
        base = ctx.json_basico() if ctx else {
            "orden_produccion": {"id": l.get("orden_produccion"), "numero": l.get("numero"), "estado": None},
            "pedido": None, "producto": None,
        }
        grupos.setdefault(l.get("equipo"), []).append({
            "posicion": l.get("posicion"),
            "fecha_programada": l.get("fecha_programada"),
            "orden_produccion": base["orden_produccion"],
            "pedido": base["pedido"],
            "producto": base["producto"],
            "kg_plan": l.get("cantidad_programada"),
            "kg_procesados": None,
            "kg_no_conformes": None,
            "kg_saldo": None,
        })
    maquinas = []
    for equipo_id, lineas in sorted(grupos.items(), key=lambda kv: (equipos[kv[0]].codigo if kv[0] in equipos else "zz")):
        maquinas.append({
            "equipo": _equipo_json(equipos.get(equipo_id)),
            "lineas": lineas,
            "totales": {"kg_plan": _q(sum((_dec(x["kg_plan"]) or CERO for x in lineas), CERO)),
                        "kg_procesados": None, "kg_saldo": None},
        })
    total = sum((_dec(x["kg_plan"]) or CERO for m in maquinas for x in m["lineas"]), CERO)
    usuario = (copia.usuario.get_full_name() or copia.usuario.username) if copia.usuario else None
    return {
        "cronograma": {**cabecera, "version": version},
        "version": version,
        "historico": True,
        "estado_label": "Sustituido",
        "motivo": copia.motivo,
        "sustituido_en": copia.created_at.isoformat(),
        "sustituido_por": usuario,
        "maquinas": maquinas,
        "totales": {"kg_plan": _q(total), "kg_procesados": None, "kg_saldo": None},
    }


def _origen_material(ctx: ContextoId | None, area: str) -> str | None:
    """Quién entrega el material del ID a esta área: la etapa anterior de su ruta o, en la primera, Materiales."""
    posicion = next((i for i, paso in enumerate(ctx.ruta) if coincide_area(area, paso)), None) if ctx else None
    if posicion is None:
        return None
    return ctx.ruta[posicion - 1] if posicion else "Materiales"


def evaluacion(plan: PlanProduccion, ahora: datetime | None = None) -> dict:
    """Evaluación semanal del área, por ID y en total.

    - Cumplimiento del programa: conforme ÷ programado. Lo rechazado sigue pendiente.
    - Producido: todo lo registrado en la semana, conforme o no.
    - Avance de los pendientes del área: conforme ÷ (material inicial + ingresos de la semana). Cuenta
      todos los ID con material en el área, estén o no en el cronograma.
    - Avance de cada ID en el área: lo que salió por WIP o NEPA ÷ lo que entró, desde que empezó.
    """
    if plan.estado == PlanProduccion.Estado.BORRADOR:
        raise ProgramacionError("Un borrador no se evalúa: publícalo primero.")
    indice = indice_cartera()
    area = plan.area_produccion.nombre if plan.area_produccion_id else ""
    copias = list(plan.versiones.order_by("version"))
    actuales = list(plan.detalles.select_related("orden_produccion", "equipo"))

    filas: dict[int, dict] = {}

    def fila(orden_id: int, numero: str | None) -> dict:
        if orden_id not in filas:
            filas[orden_id] = {"orden_id": orden_id, "numero": numero, "equipo_id": None,
                               "inicial": CERO, "final": CERO}
        return filas[orden_id]

    if copias:
        for l in copias[0].lineas:
            f = fila(l["orden_produccion"], l.get("numero"))
            f["inicial"] += _dec(l.get("cantidad_programada")) or CERO
            f["equipo_id"] = l.get("equipo")
        for copia in copias[1:]:
            for l in copia.lineas:
                f = fila(l["orden_produccion"], l.get("numero"))
                f["equipo_id"] = l.get("equipo") or f["equipo_id"]
    for d in actuales:
        f = fila(d.orden_produccion_id, d.orden_produccion.numero)
        f["final"] = d.cantidad_programada
        f["equipo_id"] = d.equipo_id
        if not copias:
            f["inicial"] = d.cantidad_programada

    cierre = {l["orden_produccion"]: l for l in (plan.evaluacion_cierre or {}).get("lineas", [])}
    ids = set(filas)
    if plan.fecha_inicio and plan.area_produccion_id:
        inicio, fin = ventana_semana(plan.fecha_inicio)
        ids |= _ids_con_material(area, inicio, fin)
        ratios = {i: indice[i].ratio_kg if i in indice else None for i in ids}
        procesado = kg_procesados(ids, area, inicio, fin, ratios)
        conforme = kg_conformes(procesado, area, inicio, fin, ratios)
        material = material_en_area(ids, area, inicio, fin, ratios)
        salido = kg_salidos(filas, area, fin)
    else:
        procesado, conforme, salido = ({i: CERO for i in filas} for _ in range(3))
        material = {i: MaterialEnArea() for i in filas}
    for orden_id, l in cierre.items():
        if orden_id in procesado and l.get("kg_procesados") is not None:
            procesado[orden_id] = _dec(l["kg_procesados"]) or CERO
        if orden_id in conforme and l.get("kg_conformes") is not None:
            conforme[orden_id] = _dec(l["kg_conformes"]) or CERO

    # De lo que una reprogramación sustituyó solo cuenta lo hecho: el resto se habilitó de nuevo o salió del plan.
    from apps.produccion.services import cola_trabajo_service as cola

    habilitaciones = list(HabilitacionJornada.objects.filter(plan_produccion=plan))
    hechos_cola = cola.kg_hechos(plan, habilitaciones, indice)
    habilitado: dict[int, Decimal] = {}
    for h in habilitaciones:
        kg = hechos_cola[h.id] if h.causa_liberacion == HabilitacionJornada.Causa.REPROGRAMACION else h.kg_habilitados
        habilitado[h.orden_produccion_id] = habilitado.get(h.orden_produccion_id, CERO) + kg

    equipos = {e.id: e for e in Equipo.objects.filter(id__in={f["equipo_id"] for f in filas.values() if f["equipo_id"]})}
    salida = []
    for f in filas.values():
        ctx = indice.get(f["orden_id"])
        hecho = procesado.get(f["orden_id"], CERO)
        # Un cierre antiguo guardó lo procesado, pero no lo conforme.
        bueno = min(conforme.get(f["orden_id"], CERO), hecho)
        en_area, salio = material[f["orden_id"]], salido[f["orden_id"]]
        pendiente = max(f["final"] - bueno, CERO)
        # Se produjo sin registrar la entrega: no se sabe si le faltó material.
        sin_registro = en_area.total <= 0 and hecho > 0
        falta = CERO if sin_registro else min(pendiente, max(f["final"] - en_area.total, CERO))
        base = ctx.json_basico() if ctx else {
            "orden_produccion": {"id": f["orden_id"], "numero": f["numero"], "estado": None},
            "pedido": None, "producto": None,
        }
        salida.append({
            "equipo": _equipo_json(equipos.get(f["equipo_id"])),
            "orden_produccion": base["orden_produccion"],
            "pedido": base["pedido"],
            "producto": base["producto"],
            "kg_inicial": _q(f["inicial"]),
            "kg_final": _q(f["final"]),
            "kg_procesados": _q(hecho),
            "kg_conformes": _q(bueno),
            "kg_no_conformes": _q(hecho - bueno),
            "kg_pendiente": _q(pendiente),
            "cumplimiento": _pct(min(bueno, f["final"]), f["final"]),
            "kg_entrado": _q(en_area.entrado),
            "kg_salido": _q(salio),
            "avance_id_area": _pct(min(salio, en_area.entrado), en_area.entrado),
            "kg_falta_material": _q(falta),
            "origen_material": _origen_material(ctx, area),
            "kg_habilitados": _q(habilitado.get(f["orden_id"], CERO)),
            "kg_saldo_area": _q(ctx.saldo_area(area)) if ctx else None,
            "retirado_del_plan": f["final"] == CERO and f["inicial"] > CERO,
        })
    salida.sort(key=lambda x: ((x["equipo"] or {}).get("codigo") or "zz", x["orden_produccion"]["numero"] or ""))

    siguiente = plan.siguientes.exclude(estado=PlanProduccion.Estado.CANCELADO).first()
    if siguiente is None and plan.area_produccion_id and plan.fecha_inicio:
        # La semana siguiente pudo crearse desde el calendario, sin «Siguiente ciclo».
        siguiente = _cronograma_activo(plan.area_produccion, plan.fecha_inicio + timedelta(days=7))

    inicial = sum((_dec(x["kg_inicial"]) for x in salida), CERO)
    final = sum((_dec(x["kg_final"]) for x in salida), CERO)
    hecho_total = sum((_dec(x["kg_procesados"]) for x in salida), CERO)
    bueno_total = sum((_dec(x["kg_conformes"]) for x in salida), CERO)
    bueno_plan = sum((min(_dec(x["kg_conformes"]), _dec(x["kg_final"])) for x in salida), CERO)
    area_inicial = sum((m.inicial for m in material.values()), CERO)
    area_ingresos = sum((m.ingresos for m in material.values()), CERO)
    # Lo producido por encima de lo recibido es de material sin registrar: no avanza los pendientes.
    area_hecho = sum((min(conforme[i], m.total) for i, m in material.items()), CERO)
    return {
        "cronograma": cronograma_json(plan, ahora),
        "versiones": len(copias) + 1,
        "resumen": {
            "kg_plan_inicial": _q(inicial),
            "kg_plan_final": _q(final),
            "kg_procesados": _q(hecho_total),
            "kg_conformes": _q(bueno_total),
            "kg_no_conformes": _q(hecho_total - bueno_total),
            "area_kg_inicial": _q(area_inicial),
            "area_kg_ingresos": _q(area_ingresos),
            "area_kg_hechos": _q(area_hecho),
            "avance_area": _pct(area_hecho, area_inicial + area_ingresos),
            "kg_falta_material": _q(sum((_dec(x["kg_falta_material"]) for x in salida), CERO)),
            "kg_saldo": _q(sum((_dec(x["kg_pendiente"]) for x in salida), CERO)),
            "kg_habilitados": _q(sum((_dec(x["kg_habilitados"]) for x in salida), CERO)),
            "cumplimiento": _pct(bueno_plan, final),
        },
        "filas": salida,
        "cierre": {
            "cerrado_en": plan.cerrado_en.isoformat() if plan.cerrado_en else None,
            "cerrado_por": (plan.cerrado_por.get_full_name() or plan.cerrado_por.username) if plan.cerrado_por else None,
            "siguiente": {"id": siguiente.id, "numero": siguiente.numero} if siguiente else None,
        },
    }
