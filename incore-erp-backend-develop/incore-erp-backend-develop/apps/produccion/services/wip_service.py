"""
WIP: kg que cada etapa produce, entrega y recibe. La última etapa entrega a Almacenes (NEPA).

Reglas aún por confirmar con la planta, reunidas aquí para cambiarlas en un solo lugar:
- `destino_de`: el material pasa directo a la etapa siguiente, sin custodia de Almacenes.
- `EXIGE_VISTO_BUENO`: cada entrega lleva el nombre de quien la aprobó por Calidad, salvo
  que la etapa ya tenga la calidad final aprobada.
- Fuera de la ruta: el material puede pasar por cualquier otra área, con motivo, y seguir desde ahí.
  La etapa de origen lo conserva a su cargo, así que ni su producción ni el avance del ID cambian.
  Saltarse una etapa no la reemplaza: el área solo lo tiene de paso.
- NEPA: sale con su nota (nota_nepa_service) y Almacenes la recibe completa; si la rechaza, los kg
  vuelven a la última etapa. `aclarar_diferencia` cierra las que se recibieron con menos kg antes de
  esta regla.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.calidad.models import ControlCalidad
from apps.produccion.models import (
    BobinaEntregada,
    EntregaProduccion,
    MermaProduccion,
    NotaNepa,
    OrdenProduccion,
    ProduccionOperacion,
    SecuenciaOrdenProduccion,
)
from apps.produccion.services import bobinas_service as piezas
from apps.produccion.services import programacion_service as prog
from apps.produccion.services.formato import cantidad_texto
from apps.produccion.services.pedidos_ids_service import _fase_key, es_unidad_kg
from apps.recursos.models import AreaProduccion

CERO = Decimal("0")
CENTESIMA = Decimal("0.01")
EXIGE_VISTO_BUENO = True
ALMACENES = "Almacenes"

Estado = EntregaProduccion.Estado
Diferencia = EntregaProduccion.Diferencia
EstadoEtapa = ProduccionOperacion.Estado


# Lo que puede variar una balanza respecto de otra.
MARGEN_RECEPCION = Decimal("0.02")


class WipError(ValueError):
    """Regla de negocio incumplida; el mensaje se muestra al usuario."""


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------

def nombre_paso(paso: str) -> str:
    return prog.NOMBRES_FASE.get(_fase_key(paso), paso)


def nombre_etapa(operacion) -> str:
    return nombre_paso(operacion.ruta_operacion.ruta_paso.nombre)


def nombre_origen(entrega: EntregaProduccion) -> str:
    return entrega.area_origen.nombre if entrega.area_origen_id else nombre_etapa(entrega.operacion_origen)


def nombre_destino(entrega: EntregaProduccion) -> str:
    if entrega.operacion_destino_id:
        return nombre_etapa(entrega.operacion_destino)
    if entrega.area_destino_id:
        return entrega.area_destino.nombre
    return "Desperdicio" if entrega.estado == Estado.BAJA else ALMACENES


def areas_de_planta() -> list[AreaProduccion]:
    """Áreas por las que se mueve el WIP, en el orden del proceso. Almacenes recibe por NEPA."""
    orden = ("extrusion", "flexografia", "refilado", "confeccion")
    areas = [a for a in AreaProduccion.objects.all() if "almacen" not in prog.normalizar(a.nombre)]
    clave = {a.id: _fase_key(a.nombre) for a in areas}
    return sorted(areas, key=lambda a: (orden.index(clave[a.id]) if clave[a.id] in orden else len(orden), a.nombre))


def nombre_usuario(usuario) -> str:
    return (usuario.get_full_name() or usuario.username) if usuario else ""


def kg_de(fila, ratio: Decimal | None) -> Decimal | None:
    """Kg de un resultado o merma. None si está en unidades y no hay peso para convertir."""
    peso = getattr(fila, "peso_obtenido", None)
    if peso is not None:
        return peso
    if es_unidad_kg(fila.unidad_medida):
        return fila.cantidad
    return None if ratio is None else (fila.cantidad * ratio).quantize(CENTESIMA)


def _sumar(filas, ratio) -> Decimal | None:
    total = CERO
    for fila in filas:
        kg = kg_de(fila, ratio)
        if kg is None:
            return None
        total += kg
    return total


@dataclass
class SaldoEtapa:
    """Kg de un ID en una etapa. None: hay registros en unidades sin peso."""

    es_primera: bool
    producido: Decimal | None
    no_conforme: Decimal | None
    merma: Decimal | None
    recibido: Decimal
    por_recibir: Decimal
    apartado: Decimal
    """Recibido y sin procesar que salió a otra área y no volvió."""
    salido: Decimal
    """Kg producidos que ya no están en la etapa, incluidos los que van en camino."""
    entregado: Decimal
    en_transito: Decimal
    """Kg producidos en camino, también los que salen de un área de paso."""
    de_paso: Decimal
    """Kg producidos que están en otra área, fuera de la ruta."""
    aceptado: Decimal
    """Kg que recibió Almacenes; solo en la última etapa."""
    por_aclarar: Decimal

    @property
    def por_entregar(self) -> Decimal | None:
        if self.producido is None or self.no_conforme is None:
            return None
        return max(self.producido - self.no_conforme - self.salido, CERO)

    @property
    def material(self) -> Decimal:
        """Material recibido que sigue a disposición de la etapa."""
        return self.recibido - self.apartado

    @property
    def por_procesar(self) -> Decimal | None:
        """Material recibido sin usar; negativo si se registró más de lo recibido."""
        if self.es_primera or self.producido is None or self.merma is None:
            return None
        return self.material - self.producido - self.merma


def kg_entregados(entrega: EntregaProduccion) -> Decimal:
    """Kg que salieron de la etapa: lo que faltó al recibir y volvió a producción no cuenta."""
    return entrega.kg_recibidos if entrega.diferencia_estado == Diferencia.RETORNADA else entrega.kg


@dataclass
class Paso:
    """Material de una etapa que está en otra área, fuera de la ruta."""

    area: AreaProduccion
    sin_procesar: bool
    kg: Decimal = CERO
    motivo: str = ""


def pasos_de(operacion) -> list[Paso]:
    """Lo que queda en cada área de paso a cargo de la etapa."""
    pasos: dict[tuple[int, bool], Paso] = {}
    # Por orden de creación: del área solo sale lo que antes entró.
    for e in sorted(operacion.entregas_emitidas.all(), key=lambda e: e.id):
        if e.area_destino_id and e.estado == Estado.RECIBIDA:
            paso = pasos.setdefault((e.area_destino_id, e.sin_procesar), Paso(e.area_destino, e.sin_procesar))
            paso.kg += e.kg_recibidos
            paso.motivo = e.motivo_desvio
    for e in operacion.entregas_emitidas.all():
        if e.area_origen_id and e.estado != Estado.DEVUELTA:
            pasos[(e.area_origen_id, e.sin_procesar)].kg -= kg_entregados(e)
    return [p for p in pasos.values() if p.kg > 0]


def saldo_etapa(operacion, es_primera: bool, ratio: Decimal | None) -> SaldoEtapa:
    no_conforme = MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME
    mermas = list(operacion.mermas.all())
    emitidas = list(operacion.entregas_emitidas.all())
    recibidas = list(operacion.entregas_recibidas.all())
    propias = [e for e in emitidas if e.area_origen_id is None and e.estado != Estado.DEVUELTA]
    reingresos = [e for e in emitidas if e.es_reingreso and e.estado == Estado.RECIBIDA]

    def fuera(sin_procesar: bool, estados=(Estado.RECIBIDA, Estado.EN_TRANSITO)) -> Decimal:
        """Kg que salieron de la etapa y no volvieron a ella."""
        salidas = sum(
            (kg_entregados(e) for e in propias if e.sin_procesar == sin_procesar and e.estado in estados), CERO,
        )
        return salidas - sum((e.kg_recibidos for e in reingresos if e.sin_procesar == sin_procesar), CERO)

    hay_pasos = any(e.area_destino_id for e in emitidas)
    return SaldoEtapa(
        es_primera=es_primera,
        producido=_sumar(operacion.resultados_produccion.all(), ratio),
        no_conforme=_sumar([m for m in mermas if m.clasificacion == no_conforme], ratio),
        merma=_sumar([m for m in mermas if m.clasificacion != no_conforme], ratio),
        recibido=sum((e.kg_recibidos for e in recibidas if e.estado == Estado.RECIBIDA and not e.es_reingreso), CERO),
        por_recibir=sum((e.kg for e in recibidas if e.estado == Estado.EN_TRANSITO), CERO),
        apartado=fuera(True),
        salido=fuera(False),
        entregado=fuera(False, (Estado.RECIBIDA,)),
        en_transito=sum((e.kg for e in emitidas if e.estado == Estado.EN_TRANSITO and not e.sin_procesar), CERO),
        de_paso=sum((p.kg for p in pasos_de(operacion) if not p.sin_procesar), CERO) if hay_pasos else CERO,
        aceptado=sum(
            (e.kg_recibidos for e in emitidas if e.estado == Estado.RECIBIDA and e.es_nepa), CERO,
        ),
        por_aclarar=sum((e.kg - e.kg_recibidos for e in emitidas if e.diferencia_estado == Diferencia.PENDIENTE), CERO),
    )


def falta_entregar_a_almacenes(orden, saldo: SaldoEtapa) -> bool:
    """La última etapa todavía tiene, o puede llegar a tener, kg por entregar."""
    if orden.estado != OrdenProduccion.Estado.COMPLETADA:
        return True
    if saldo.de_paso > 0:
        return True
    if saldo.por_entregar is None:
        # Sin peso por unidad no se sabe cuánto queda: basta una entrega con el ID terminado.
        return saldo.aceptado + saldo.en_transito <= 0
    return saldo.por_entregar > 0


def puede_corregir(orden, saldo: SaldoEtapa) -> bool:
    """El ID terminó y la última etapa conserva kg: lo anotado se puede corregir antes de que salgan."""
    return orden.estado == OrdenProduccion.Estado.COMPLETADA and (
        saldo.por_entregar > 0 if saldo.por_entregar is not None else falta_entregar_a_almacenes(orden, saldo)
    )


def nepa_cerrada(orden, saldo: SaldoEtapa) -> bool:
    """Almacenes aceptó todo lo que el ID produjo y no queda nada por aclarar."""
    return (
        saldo.aceptado > 0 and saldo.en_transito <= 0 and saldo.por_aclarar <= 0
        and not falta_entregar_a_almacenes(orden, saldo)
    )


def _ruta(operacion):
    return ProduccionOperacion.objects.filter(orden_ruta=operacion.orden_ruta_id).exclude(estado=EstadoEtapa.CANCELADA)


def destino_de(operacion) -> ProduccionOperacion | None:
    """Etapa que recibe lo que produce `operacion`; None si es la última y entrega a Almacenes."""
    return _ruta(operacion).filter(numero_operacion__gt=operacion.numero_operacion).order_by("numero_operacion").first()


def _anterior(operacion) -> ProduccionOperacion | None:
    return _ruta(operacion).filter(numero_operacion__lt=operacion.numero_operacion).order_by("-numero_operacion").first()


def control_final(operacion, hasta: datetime | None = None) -> ControlCalidad | None:
    """Última calidad final vigente, ahora o en `hasta`: un rechazo ya reabierto no cuenta."""
    controles = operacion.controles_calidad.filter(momento_control=ControlCalidad.MomentoControl.FINAL)
    reaperturas = operacion.reaperturas.all()
    if hasta:
        controles, reaperturas = controles.filter(fecha_control__lt=hasta), reaperturas.filter(created_at__lt=hasta)
    control = controles.order_by("-fecha_control", "-id").first()
    return None if control and reaperturas.filter(control_calidad=control).exists() else control


def calidad_aprobada(operacion) -> bool:
    control = control_final(operacion)
    return control is not None and control.resultado == ControlCalidad.Resultado.APROBADO


def rechazo_de_almacenes(orden, emitidas, control: ControlCalidad | None, saldo: SaldoEtapa) -> EntregaProduccion | None:
    """Última NEPA que Almacenes rechazó con el ID ya terminado, mientras queden kg por entregar.

    Una aprobación posterior al rechazo significa que ya se corrigió.
    """
    if orden.estado != OrdenProduccion.Estado.COMPLETADA or control is None:
        return None
    if saldo.por_entregar is not None and saldo.por_entregar <= 0:
        return None
    rechazadas = [
        e for e in emitidas if e.es_nepa and e.estado == Estado.DEVUELTA and e.cerrada_en > control.fecha_control
    ]
    return max(rechazadas, key=lambda e: e.cerrada_en, default=None)


def sigue_despues(entrega: EntregaProduccion) -> str:
    """A dónde va el material después de su destino. Vacío si el destino es Almacenes o una merma."""
    if entrega.operacion_destino_id:
        siguiente = destino_de(entrega.operacion_destino)
    elif entrega.area_destino_id:
        # De paso: vuelve a la etapa que lo tiene a cargo o sigue por la ruta.
        siguiente = entrega.operacion_origen if entrega.sin_procesar else destino_de(entrega.operacion_origen)
    else:
        return ""
    return nombre_etapa(siguiente) if siguiente else ALMACENES


# ---------------------------------------------------------------------------
# Reglas que usa Ejecución
# ---------------------------------------------------------------------------

def tiene_material(operacion) -> bool:
    return saldo_etapa(operacion, False, None).material > 0


def _fuera_de_ruta(operacion, sin_procesar: bool) -> str:
    """Áreas donde hay, o adonde va, material de la etapa fuera de la ruta. Vacío si no hay."""
    areas = {p.area.nombre for p in pasos_de(operacion) if p.sin_procesar == sin_procesar}
    areas |= {
        e.area_destino.nombre for e in operacion.entregas_emitidas.all()
        if e.area_destino_id and e.estado == Estado.EN_TRANSITO and e.sin_procesar == sin_procesar
    }
    return ", ".join(sorted(areas))


def impedimento_para_finalizar(operacion) -> str | None:
    """Una etapa no se cierra mientras pueda recibir más material."""
    anterior = _anterior(operacion)
    if anterior is None:
        return None
    if operacion.entregas_recibidas.filter(estado=Estado.EN_TRANSITO).exists():
        return "Hay material en tránsito hacia esta etapa: confírmelo o devuélvalo antes de finalizar."
    areas = _fuera_de_ruta(anterior, False) or _fuera_de_ruta(operacion, True)
    if areas:
        return f"Hay material de este ID de paso en {areas}: recíbalo o regístrelo como desperdicio antes de finalizar."
    control = control_final(anterior)
    if (
        anterior.estado != EstadoEtapa.COMPLETADA
        or control is None
        or control.resultado != ControlCalidad.Resultado.APROBADO
    ):
        return f"{nombre_etapa(anterior)} todavía no terminó con la calidad final aprobada."
    return None


def falta_para_objetivo(operacion) -> bool:
    """La etapa tiene avance conocido y no llegó al 100 %."""
    ctx = prog.indice_cartera().get(operacion.orden_ruta.orden_produccion_id)
    etapa = nombre_etapa(operacion)
    fase = next((f for f in ctx.fases_kg() if f["etapa"] == etapa), None) if ctx else None
    return bool(fase and fase["avance"] is not None and fase["avance"] < 100)


# ---------------------------------------------------------------------------
# Transacciones
# ---------------------------------------------------------------------------

def _bloquear_orden(**filtro) -> OrdenProduccion:
    """La OT es el candado común de entregas, inicio y cierre de etapas."""
    return OrdenProduccion.objects.select_for_update(of=("self",)).get(**filtro)


def _siguiente_numero(es_nepa: bool) -> str:
    secuencia, _ = SecuenciaOrdenProduccion.objects.select_for_update().get_or_create(
        clave="entrega_nepa" if es_nepa else "entrega_wip", defaults={"ultimo_numero": 0},
    )
    secuencia.ultimo_numero += 1
    secuencia.save(update_fields=["ultimo_numero"])
    return f"{'NEPA' if es_nepa else 'WIP'}-{secuencia.ultimo_numero:05d}"


def _area(area_id: int) -> AreaProduccion:
    area = next((a for a in areas_de_planta() if a.id == area_id), None)
    if area is None:
        raise WipError("El área no existe o no recibe material por WIP.")
    return area


@dataclass
class _Destino:
    etapa: ProduccionOperacion | None = None
    area: AreaProduccion | None = None
    por_ruta: bool = True

    @property
    def es_nepa(self) -> bool:
        return self.etapa is None and self.area is None

    @property
    def nombre(self) -> str:
        return nombre_etapa(self.etapa) if self.etapa else self.area.nombre if self.area else ALMACENES


def _elegir_destino(operacion, area_origen, sin_procesar: bool, area_id: int | None) -> _Destino:
    """A dónde va el material: sin área, a lo que sigue en la ruta."""
    # Lo que está sin procesar sigue siendo de su etapa: lo previsto es que vuelva a ella.
    previsto = operacion if sin_procesar else destino_de(operacion)
    if area_id is None:
        if sin_procesar and area_origen is None:
            raise WipError("Elija el área de destino.")
        return _Destino(previsto)
    area = _area(area_id)
    actual = area_origen.nombre if area_origen else nombre_etapa(operacion)
    if prog.coincide_area(area.nombre, actual):
        raise WipError(f"El material ya está en {actual}.")
    if previsto and prog.coincide_area(area.nombre, nombre_etapa(previsto)):
        return _Destino(previsto)
    if prog.coincide_area(area.nombre, nombre_etapa(operacion)):
        return _Destino(operacion, por_ruta=False)
    return _Destino(area=area, por_ruta=False)


def _disponible(operacion, area_origen, sin_procesar: bool) -> Decimal | None:
    """Kg que pueden salir de donde está el material. None: hay registros en unidades sin peso."""
    if area_origen:
        return sum(
            (p.kg for p in pasos_de(operacion) if p.area.id == area_origen.id and p.sin_procesar == sin_procesar), CERO,
        )
    ctx = prog.indice_cartera().get(operacion.orden_ruta.orden_produccion_id)
    saldo = saldo_etapa(operacion, _anterior(operacion) is None, ctx.ratio_kg if ctx else None)
    if not sin_procesar:
        return saldo.por_entregar
    return None if saldo.por_procesar is None else max(saldo.por_procesar, CERO)


def _bloquear_operacion(operacion_id: int) -> tuple[OrdenProduccion, ProduccionOperacion]:
    try:
        orden = _bloquear_orden(rutas__operaciones=operacion_id)
    except OrdenProduccion.DoesNotExist:
        raise WipError("La etapa no existe.") from None
    return orden, ProduccionOperacion.objects.select_related("ruta_operacion__ruta_paso", "orden_ruta").get(id=operacion_id)


def _exigir_orden_abierta(orden, operacion, sin_procesar: bool) -> None:
    # La OT se completa con la calidad final de la última etapa, antes de entregar a Almacenes.
    if orden.estado != OrdenProduccion.Estado.EN_PROCESO and not (
        orden.estado == OrdenProduccion.Estado.COMPLETADA and not sin_procesar and destino_de(operacion) is None
    ):
        raise WipError("La orden de trabajo no está en proceso.")


def _crear_merma(usuario, operacion, area, sin_procesar: bool, kg: Decimal, motivo: str) -> EntregaProduccion:
    ahora = timezone.now()
    return EntregaProduccion.objects.create(
        numero=_siguiente_numero(False), operacion_origen=operacion, area_origen=area, sin_procesar=sin_procesar,
        kg=kg, estado=Estado.BAJA, motivo_desvio=motivo, entregada_por=usuario, entregada_en=ahora,
        cerrada_por=usuario, cerrada_en=ahora,
    )


def _elegir_bobinas(operacion, area_origen, sin_procesar: bool, ids: list[int], kg: Decimal) -> list[int]:
    """Comprueba que las bobinas sigan donde se eligieron y que los kg sean los suyos."""
    ids = set(ids)
    lugares = piezas.ubicar([operacion.orden_ruta.orden_produccion_id])
    propias = sin_procesar and area_origen is None
    aqui = piezas.sin_usar(operacion, lugares) if propias else (
        lugares.get((operacion.id, area_origen.id if area_origen else None, sin_procesar), [])
    )
    elegidas = [p for p in aqui if p.id in ids]
    if len(elegidas) != len(ids):
        raise WipError("Alguna de las bobinas ya no está disponible. Vuelva a elegirlas.")
    total = piezas.suma(elegidas)
    # Lo que ya pasó por otra área pudo perder peso; lo recién producido pesa lo que se anotó.
    if kg > total or (kg < total and area_origen is None and not sin_procesar):
        raise WipError(f"Las bobinas elegidas suman {cantidad_texto(total)} kg.")
    return [p.id for p in elegidas]


@transaction.atomic
def entregar(usuario, operacion_id: int, kg: Decimal, calidad_por: str = "", observaciones: str = "", *,
             destino: int | None = None, area_origen: int | None = None, sin_procesar: bool = False,
             motivo: str = "", kg_merma: Decimal | None = None, bultos: int | None = None,
             bobinas: list[int] | None = None, nota: NotaNepa | None = None,
             unidades: int | None = None) -> EntregaProduccion:
    """
    Saca kg de una etapa, o del área de paso `area_origen`, hacia la ruta o hacia el área `destino`.

    `bobinas`: las piezas que van, entre áreas. Vacío: se entrega por kilos.
    `nota` y `unidades`: solo hacia Almacenes; ver nota_nepa_service.emitir.
    """
    orden, operacion = _bloquear_operacion(operacion_id)
    desde = _area(area_origen) if area_origen else None
    hacia = _elegir_destino(operacion, desde, sin_procesar, destino)
    if hacia.es_nepa and nota is None:
        raise WipError("El producto terminado se entrega a Almacenes con una nota NEPA.")
    vuelve = hacia.etapa is not None and hacia.etapa.id == operacion.id
    _exigir_orden_abierta(orden, operacion, sin_procesar)
    if hacia.etapa and hacia.etapa.estado == EstadoEtapa.COMPLETADA and (sin_procesar or not vuelve):
        raise WipError(f"{hacia.nombre} ya terminó y no recibe más material.")
    if sin_procesar and operacion.estado == EstadoEtapa.COMPLETADA:
        raise WipError(f"{nombre_etapa(operacion)} ya terminó: no tiene material sin procesar.")
    if not hacia.por_ruta and not motivo:
        raise WipError(f"Indique por qué va a {hacia.nombre}, que no es lo que sigue en la ruta.")
    if kg_merma and not desde:
        raise WipError("El desperdicio de la etapa se registra en Ejecución.")

    # Calidad libera lo que avanza en la ruta; un desvío solo lo mueve de lugar.
    if not sin_procesar:
        avanza = hacia.por_ruta
        control = control_final(operacion)
        aprobada = control is not None and control.resultado == ControlCalidad.Resultado.APROBADO
        if control is not None and not aprobada and (avanza or desde is None):
            raise WipError("La calidad final de la etapa no está aprobada: no se puede entregar.")
        if aprobada:
            calidad_por = nombre_usuario(control.usuario)
        elif avanza and EXIGE_VISTO_BUENO and not calidad_por:
            raise WipError("Indique quién dio el visto bueno de Calidad.")

    if bobinas:
        bobinas = _elegir_bobinas(operacion, desde, sin_procesar, bobinas, kg)
        bultos = len(bobinas)
    disponible = _disponible(operacion, desde, sin_procesar)
    # Sin peso por unidad, a Almacenes se entregan los kg que marque la balanza.
    if disponible is None and not hacia.es_nepa:
        raise WipError("Hay registros en unidades sin peso: no se conocen los kg disponibles.")
    if disponible is not None and kg + (kg_merma or CERO) > disponible:
        raise WipError(f"Solo hay {cantidad_texto(disponible)} kg listos para entregar.")

    if kg_merma:
        _crear_merma(usuario, operacion, desde, sin_procesar, kg_merma, motivo or f"Desperdicio al pasar por {desde.nombre}")
    entrega = EntregaProduccion.objects.create(
        numero=nota.numero if nota else _siguiente_numero(False), nota=nota, unidades=unidades, operacion_origen=operacion, operacion_destino=hacia.etapa,
        area_origen=desde, area_destino=hacia.area, sin_procesar=sin_procesar, motivo_desvio=motivo, kg=kg,
        bultos=bultos, calidad_por=calidad_por, observaciones=observaciones, entregada_por=usuario,
    )
    BobinaEntregada.objects.bulk_create(BobinaEntregada(entrega=entrega, pieza_id=pieza) for pieza in bobinas or ())
    return entrega


@transaction.atomic
def registrar_merma_de_paso(usuario, operacion_id: int, area_origen: int, sin_procesar: bool, kg: Decimal,
                            motivo: str) -> EntregaProduccion:
    """Da de baja kg que se perdieron en un área de paso."""
    orden, operacion = _bloquear_operacion(operacion_id)
    _exigir_orden_abierta(orden, operacion, sin_procesar)
    area = _area(area_origen)
    disponible = _disponible(operacion, area, sin_procesar)
    if kg > disponible:
        raise WipError(f"Solo hay {cantidad_texto(disponible)} kg de paso en {area.nombre}.")
    return _crear_merma(usuario, operacion, area, sin_procesar, kg, motivo)


def _bloquear_entrega(entrega_id: int) -> EntregaProduccion:
    try:
        _bloquear_orden(rutas__operaciones__entregas_emitidas=entrega_id)
    except OrdenProduccion.DoesNotExist:
        raise WipError("La entrega no existe.") from None
    return EntregaProduccion.objects.get(id=entrega_id)


def _entrega_en_transito(entrega_id: int, con_nota: bool = False) -> EntregaProduccion:
    entrega = _bloquear_entrega(entrega_id)
    if entrega.nota_id and not con_nota:
        raise WipError("Almacenes recibe la nota completa, con todos sus ID. Hágalo en NEPA.")
    if entrega.estado != Estado.EN_TRANSITO:
        raise WipError(f"La entrega {entrega.numero} ya está {entrega.get_estado_display().lower()}.")
    return entrega


def _cerrar(entrega, usuario, estado, motivo, kg_recibidos=None) -> EntregaProduccion:
    entrega.estado = estado
    entrega.kg_recibidos = kg_recibidos
    entrega.motivo = motivo
    entrega.cerrada_por = usuario
    entrega.cerrada_en = timezone.now()
    entrega.save(update_fields=["estado", "kg_recibidos", "motivo", "cerrada_por", "cerrada_en"])
    return entrega


def _marcar_las_que_llegaron(entrega, llegaron: set[int], kg: Decimal) -> None:
    filas = list(entrega.bobinas.select_related("pieza"))
    if not llegaron <= {b.pieza_id for b in filas}:
        raise WipError("Alguna de las bobinas no es de esta entrega.")
    if len(llegaron) == len(filas):
        return
    total = piezas.suma(b.pieza for b in filas if b.pieza_id in llegaron)
    if kg > total:
        raise WipError(f"Las bobinas que llegaron suman {cantidad_texto(total)} kg.")
    entrega.bobinas.exclude(pieza__in=llegaron).update(llego=False)


def _exigir_que_cuadren(entrega, llegaron: set[int], kg: Decimal) -> None:
    """Si faltan los kg de una bobina entera y ninguna figura como faltante, alguna no llegó y seguiría contándose."""
    filas = [b.pieza for b in entrega.bobinas.select_related("pieza") if not llegaron or b.pieza_id in llegaron]
    if len(filas) < 2:
        return
    esperado = min(piezas.suma(filas), entrega.kg)
    falta = esperado - kg
    if falta >= min(p.peso_neto for p in filas) and falta > esperado * MARGEN_RECEPCION:
        raise WipError(
            f"Lo que marcas como llegado pesa {cantidad_texto(esperado)} kg y escribes {cantidad_texto(kg)}: falta lo de una pieza entera. "
            "Quita la marca a la que no llegó o corrige los kg."
        )


@transaction.atomic
def recibir(usuario, entrega_id: int, kg: Decimal, motivo: str = "", bobinas: list[int] | None = None, *,
            con_nota: bool = False) -> EntregaProduccion:
    """`bobinas`: las que llegaron, si faltó alguna. Vacío: llegaron todas. `con_nota`: ver nota_nepa_service.recibir."""
    entrega = _entrega_en_transito(entrega_id, con_nota)
    if kg > entrega.kg:
        raise WipError(f"Se entregaron {cantidad_texto(entrega.kg)} kg: no se puede recibir más. Si llegó de más, devuelva la entrega.")
    falta = kg < entrega.kg
    if falta and not motivo:
        raise WipError("Indique por qué llegaron menos kg.")
    if entrega.es_nepa:
        control = control_final(entrega.operacion_origen)
        if control is not None and control.resultado != ControlCalidad.Resultado.APROBADO:
            raise WipError("Calidad no aprobó el producto después de esta entrega: rechácela para que vuelva a producción.")
    if bobinas:
        _marcar_las_que_llegaron(entrega, set(bobinas), kg)
    if falta:
        _exigir_que_cuadren(entrega, set(bobinas or ()), kg)
    return _cerrar(entrega, usuario, Estado.RECIBIDA, motivo if falta else "", kg)


@transaction.atomic
def devolver(usuario, entrega_id: int, motivo: str, *, con_nota: bool = False) -> EntregaProduccion:
    return _cerrar(_entrega_en_transito(entrega_id, con_nota), usuario, Estado.DEVUELTA, motivo)


@transaction.atomic
def aclarar_diferencia(usuario, entrega_id: int, resultado: str, nota: str) -> EntregaProduccion:
    """Cierra los kg que faltaron en una NEPA anterior: vuelven a la última etapa o se dan de baja."""
    entrega = _bloquear_entrega(entrega_id)
    if entrega.diferencia_estado != Diferencia.PENDIENTE:
        raise WipError(f"La entrega {entrega.numero} no tiene una diferencia por aclarar.")
    entrega.diferencia_estado = resultado
    entrega.diferencia_nota = nota
    entrega.diferencia_por = usuario
    entrega.diferencia_en = timezone.now()
    entrega.save(update_fields=["diferencia_estado", "diferencia_nota", "diferencia_por", "diferencia_en"])
    return entrega
