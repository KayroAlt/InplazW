"""
WIP: kg que cada etapa produce, entrega y recibe. La última etapa entrega a Almacenes (NEPA).

Reglas aún por confirmar con la planta, reunidas aquí para cambiarlas en un solo lugar:
- `destino_de`: el material pasa directo a la etapa siguiente, sin custodia de Almacenes.
- `EXIGE_VISTO_BUENO`: cada entrega lleva el nombre de quien la aprobó por Calidad, salvo
  que la etapa ya tenga la calidad final aprobada.
- NEPA: siempre en kg y por partes. Si Almacenes recibe menos, la diferencia queda por aclarar
  (`aclarar_diferencia`); si rechaza, los kg vuelven a la última etapa.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.calidad.models import ControlCalidad
from apps.produccion.models import (
    EntregaProduccion,
    MermaProduccion,
    OrdenProduccion,
    ProduccionOperacion,
    SecuenciaOrdenProduccion,
)
from apps.produccion.services import programacion_service as prog
from apps.produccion.services.pedidos_ids_service import _fase_key, es_unidad_kg

CERO = Decimal("0")
CENTESIMA = Decimal("0.01")
EXIGE_VISTO_BUENO = True
ALMACENES = "Almacenes"

Estado = EntregaProduccion.Estado
Diferencia = EntregaProduccion.Diferencia
EstadoEtapa = ProduccionOperacion.Estado


class WipError(ValueError):
    """Regla de negocio incumplida; el mensaje se muestra al usuario."""


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------

def nombre_etapa(operacion) -> str:
    paso = operacion.ruta_operacion.ruta_paso.nombre
    return prog.NOMBRES_FASE.get(_fase_key(paso), paso)


def nombre_destino(entrega: EntregaProduccion) -> str:
    return nombre_etapa(entrega.operacion_destino) if entrega.operacion_destino_id else ALMACENES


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
    entregado: Decimal
    en_transito: Decimal
    aceptado: Decimal
    """Kg que recibió Almacenes; solo en la última etapa."""
    por_aclarar: Decimal

    @property
    def por_entregar(self) -> Decimal | None:
        if self.producido is None or self.no_conforme is None:
            return None
        return max(self.producido - self.no_conforme - self.entregado - self.en_transito, CERO)

    @property
    def por_procesar(self) -> Decimal | None:
        """Material recibido sin usar; negativo si se registró más de lo recibido."""
        if self.es_primera or self.producido is None or self.merma is None:
            return None
        return self.recibido - self.producido - self.merma


def kg_entregados(entrega: EntregaProduccion) -> Decimal:
    """Kg que salieron de la etapa: lo que faltó al recibir y volvió a producción no cuenta."""
    return entrega.kg_recibidos if entrega.diferencia_estado == Diferencia.RETORNADA else entrega.kg


def saldo_etapa(operacion, es_primera: bool, ratio: Decimal | None) -> SaldoEtapa:
    no_conforme = MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME
    mermas = list(operacion.mermas.all())
    emitidas = list(operacion.entregas_emitidas.all())
    recibidas = list(operacion.entregas_recibidas.all())
    return SaldoEtapa(
        es_primera=es_primera,
        producido=_sumar(operacion.resultados_produccion.all(), ratio),
        no_conforme=_sumar([m for m in mermas if m.clasificacion == no_conforme], ratio),
        merma=_sumar([m for m in mermas if m.clasificacion != no_conforme], ratio),
        recibido=sum((e.kg_recibidos for e in recibidas if e.estado == Estado.RECIBIDA), CERO),
        por_recibir=sum((e.kg for e in recibidas if e.estado == Estado.EN_TRANSITO), CERO),
        entregado=sum((kg_entregados(e) for e in emitidas if e.estado == Estado.RECIBIDA), CERO),
        en_transito=sum((e.kg for e in emitidas if e.estado == Estado.EN_TRANSITO), CERO),
        aceptado=sum(
            (e.kg_recibidos for e in emitidas if e.estado == Estado.RECIBIDA and e.operacion_destino_id is None), CERO,
        ),
        por_aclarar=sum((e.kg - e.kg_recibidos for e in emitidas if e.diferencia_estado == Diferencia.PENDIENTE), CERO),
    )


def falta_entregar_a_almacenes(orden, saldo: SaldoEtapa) -> bool:
    """La última etapa todavía tiene, o puede llegar a tener, kg por entregar."""
    if orden.estado != OrdenProduccion.Estado.COMPLETADA:
        return True
    if saldo.por_entregar is None:
        # Sin peso por unidad no se sabe cuánto queda: basta una entrega con el ID terminado.
        return saldo.aceptado + saldo.en_transito <= 0
    return saldo.por_entregar > 0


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


def control_final(operacion) -> ControlCalidad | None:
    """Última calidad final vigente: un rechazo ya reabierto no cuenta."""
    control = (
        operacion.controles_calidad.filter(momento_control=ControlCalidad.MomentoControl.FINAL)
        .order_by("-fecha_control", "-id").first()
    )
    return None if control and operacion.reaperturas.filter(control_calidad=control).exists() else control


# ---------------------------------------------------------------------------
# Reglas que usa Ejecución
# ---------------------------------------------------------------------------

def tiene_material(operacion) -> bool:
    return operacion.entregas_recibidas.filter(estado=Estado.RECIBIDA).exists()


def impedimento_para_finalizar(operacion) -> str | None:
    """Una etapa no se cierra mientras pueda recibir más material."""
    anterior = _anterior(operacion)
    if anterior is None:
        return None
    if operacion.entregas_recibidas.filter(estado=Estado.EN_TRANSITO).exists():
        return "Hay material en tránsito hacia esta etapa: confírmelo o devuélvalo antes de finalizar."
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


@transaction.atomic
def entregar(usuario, operacion_id: int, kg: Decimal, calidad_por: str = "", observaciones: str = "") -> EntregaProduccion:
    try:
        orden = _bloquear_orden(rutas__operaciones=operacion_id)
    except OrdenProduccion.DoesNotExist:
        raise WipError("La etapa no existe.") from None
    operacion = ProduccionOperacion.objects.select_related("ruta_operacion__ruta_paso").get(id=operacion_id)
    destino = destino_de(operacion)
    es_nepa = destino is None
    # La OT se completa con la calidad final de la última etapa, antes de entregar a Almacenes.
    if orden.estado != OrdenProduccion.Estado.EN_PROCESO and not (
        es_nepa and orden.estado == OrdenProduccion.Estado.COMPLETADA
    ):
        raise WipError("La orden de trabajo no está en proceso.")
    if destino and destino.estado == EstadoEtapa.COMPLETADA:
        raise WipError(f"{nombre_etapa(destino)} ya terminó y no recibe más material.")

    control = control_final(operacion)
    aprobada = control is not None and control.resultado == ControlCalidad.Resultado.APROBADO
    if control is not None and not aprobada:
        raise WipError("La calidad final de la etapa no está aprobada: no se puede entregar.")
    if aprobada:
        calidad_por = nombre_usuario(control.usuario)
    elif EXIGE_VISTO_BUENO and not calidad_por:
        raise WipError("Indique quién dio el visto bueno de Calidad.")

    ctx = prog.indice_cartera().get(orden.id)
    disponible = saldo_etapa(operacion, _anterior(operacion) is None, ctx.ratio_kg if ctx else None).por_entregar
    # Sin peso por unidad, a Almacenes se entregan los kg que marque la balanza.
    if disponible is None and not es_nepa:
        raise WipError("Hay registros en unidades sin peso: no se conocen los kg disponibles.")
    if disponible is not None and kg > disponible:
        raise WipError(f"Solo hay {prog._q(disponible)} kg listos para entregar.")

    return EntregaProduccion.objects.create(
        numero=_siguiente_numero(es_nepa), operacion_origen=operacion, operacion_destino=destino, kg=kg,
        calidad_por=calidad_por, observaciones=observaciones, entregada_por=usuario,
    )


def _bloquear_entrega(entrega_id: int) -> EntregaProduccion:
    try:
        _bloquear_orden(rutas__operaciones__entregas_emitidas=entrega_id)
    except OrdenProduccion.DoesNotExist:
        raise WipError("La entrega no existe.") from None
    return EntregaProduccion.objects.get(id=entrega_id)


def _entrega_en_transito(entrega_id: int) -> EntregaProduccion:
    entrega = _bloquear_entrega(entrega_id)
    if entrega.estado != Estado.EN_TRANSITO:
        raise WipError(f"La entrega {entrega.numero} ya está {entrega.get_estado_display().lower()}.")
    return entrega


def _cerrar(entrega, usuario, estado, motivo, kg_recibidos=None) -> EntregaProduccion:
    entrega.estado = estado
    entrega.kg_recibidos = kg_recibidos
    entrega.motivo = motivo
    entrega.cerrada_por = usuario
    entrega.cerrada_en = timezone.now()
    entrega.save(update_fields=["estado", "kg_recibidos", "motivo", "cerrada_por", "cerrada_en", "diferencia_estado"])
    return entrega


@transaction.atomic
def recibir(usuario, entrega_id: int, kg: Decimal, motivo: str = "") -> EntregaProduccion:
    entrega = _entrega_en_transito(entrega_id)
    if kg > entrega.kg:
        raise WipError(f"Se entregaron {prog._q(entrega.kg)} kg: no se puede recibir más. Si llegó de más, devuelva la entrega.")
    falta = kg < entrega.kg
    if falta and not motivo:
        raise WipError("Indique por qué llegaron menos kg.")
    if entrega.operacion_destino_id is None:
        control = control_final(entrega.operacion_origen)
        if control is not None and control.resultado != ControlCalidad.Resultado.APROBADO:
            raise WipError("Calidad no aprobó el producto después de esta entrega: rechácela para que vuelva a producción.")
        if falta:
            entrega.diferencia_estado = Diferencia.PENDIENTE
    return _cerrar(entrega, usuario, Estado.RECIBIDA, motivo if falta else "", kg)


@transaction.atomic
def devolver(usuario, entrega_id: int, motivo: str) -> EntregaProduccion:
    return _cerrar(_entrega_en_transito(entrega_id), usuario, Estado.DEVUELTA, motivo)


@transaction.atomic
def aclarar_diferencia(usuario, entrega_id: int, resultado: str, nota: str) -> EntregaProduccion:
    """Cierra los kg que faltaron en una NEPA: vuelven a la última etapa o se dan de baja."""
    entrega = _bloquear_entrega(entrega_id)
    if entrega.diferencia_estado != Diferencia.PENDIENTE:
        raise WipError(f"La entrega {entrega.numero} no tiene una diferencia por aclarar.")
    entrega.diferencia_estado = resultado
    entrega.diferencia_nota = nota
    entrega.diferencia_por = usuario
    entrega.diferencia_en = timezone.now()
    entrega.save(update_fields=["diferencia_estado", "diferencia_nota", "diferencia_por", "diferencia_en"])
    return entrega
