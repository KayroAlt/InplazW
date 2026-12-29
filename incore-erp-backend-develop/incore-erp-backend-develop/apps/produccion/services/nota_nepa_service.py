"""
Notas NEPA: Producción entrega a Almacenes uno o más ID de una misma área.

Almacenes es un cliente de Producción: lo que no coincide se corrige antes de que salga. Un ID abierto
admite entregas parciales; uno terminado sale completo, con lo que dice su registro. Almacenes recibe
la nota entera o no la recibe, y no queda nada por aclarar.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.produccion.models import (
    EntregaProduccion,
    MermaProduccion,
    NotaNepa,
    OrdenProduccion,
    ProduccionOperacion,
)
from apps.produccion.services import wip_service as wip
from apps.produccion.services.formato import cantidad_texto
from apps.produccion.services.pedidos_ids_service import _fase_key, es_unidad_kg
from apps.produccion.services.registro_service import turno_de
from apps.recursos.models import AreaProduccion

MAXIMO_ID = 10  # Los renglones de la hoja en papel.
Estado = EntregaProduccion.Estado


@dataclass
class Linea:
    """Lo que va de un ID. `area_origen`: el área de paso de la que sale, si no sale de su última etapa."""

    operacion: int
    kg: Decimal
    unidades: int
    bultos: int
    area_origen: int | None = None


# ---------------------------------------------------------------------------
# Unidades y bultos por entregar
# ---------------------------------------------------------------------------

def por_entregar(operacion) -> tuple[int | None, int | None]:
    """
    Unidades (bolsas o rollos) y bultos conformes que la etapa no entregó, según lo que se anotó.

    None: no se sabe, porque algo se anotó solo por kg, salió sin decir cuántos eran o pasó por otra área.
    """
    es_confeccion = _fase_key(operacion.ruta_operacion.ruta_paso.nombre) == "confeccion"
    unidades: int | None = 0
    bultos: int | None = 0
    for r in operacion.resultados_produccion.select_related("pieza"):
        pieza = getattr(r, "pieza", None)
        if pieza and not pieza.conforme:
            continue
        if pieza:
            cuantas = pieza.unidades if es_confeccion else 1
        else:
            cuantas = None if es_unidad_kg(r.unidad_medida) else int(r.cantidad)
        unidades = None if unidades is None or cuantas is None else unidades + cuantas
        bultos = None if bultos is None or pieza is None else bultos + 1
    # Producto no conforme que no se anotó con su pieza: solo se conocen sus kg.
    con_pieza = operacion.piezas.filter(no_conforme__isnull=False).values("no_conforme")
    if operacion.mermas.filter(
        clasificacion=MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME, cantidad__gt=0,
    ).exclude(id__in=con_pieza).exists():
        unidades = bultos = None
    for e in operacion.entregas_emitidas.exclude(estado=Estado.DEVUELTA).exclude(sin_procesar=True):
        completa = e.es_nepa and not e.diferencia_estado and e.area_origen_id is None
        unidades = unidades - e.unidades if completa and unidades is not None and e.unidades is not None else None
        bultos = bultos - e.bultos if completa and bultos is not None and e.bultos is not None else None
    return (
        unidades if unidades is not None and unidades >= 0 else None,
        # Los bultos pueden armarse distinto al entregar: solo sirven para proponer.
        bultos if bultos is not None and bultos > 0 else None,
    )


def terminado(operacion) -> bool:
    """Ya no se produce más en la etapa: lo que queda sale completo."""
    return operacion.estado == ProduccionOperacion.Estado.COMPLETADA


# ---------------------------------------------------------------------------
# Transacciones
# ---------------------------------------------------------------------------

def _bloquear_ordenes(operaciones) -> None:
    """Las OT son el candado de sus entregas. Siempre en el mismo orden, para que dos notas no se esperen entre sí."""
    ids = OrdenProduccion.objects.filter(rutas__operaciones__in=operaciones).values("id")
    list(OrdenProduccion.objects.select_for_update(of=("self",)).filter(id__in=ids).order_by("id"))


def _cuantas(unidades: int | None, kg: Decimal | None) -> str:
    partes = [f"{cantidad_texto(Decimal(unidades), 0)} unidades" if unidades is not None else "",
              f"{cantidad_texto(kg)} kg" if kg is not None else ""]
    return " y ".join(p for p in partes if p)


def _exigir_que_cuadre(operacion, linea: Linea) -> None:
    desde = AreaProduccion.objects.filter(id=linea.area_origen).first() if linea.area_origen else None
    kg = wip._disponible(operacion, desde, False)
    unidades = None if desde else por_entregar(operacion)[0]
    sobra = (kg is not None and linea.kg > kg) or (unidades is not None and linea.unidades > unidades)
    difiere = (kg is not None and linea.kg != kg) or (unidades is not None and linea.unidades != unidades)
    if sobra:
        raise wip.WipError(f"solo hay {_cuantas(unidades, kg)} sin entregar. Si hay más, anótelo primero en Producción.")
    if difiere and terminado(operacion):
        raise wip.WipError(
            f"ya terminó y tiene {_cuantas(unidades, kg)} sin entregar. Se entrega completo: "
            "si no coincide con lo que hay, corrija primero lo anotado en Producción."
        )


@transaction.atomic
def emitir(usuario, lineas: list[Linea], calidad_por: str = "", observaciones: str = "") -> NotaNepa:
    """Saca de un área el producto terminado de uno o más ID. Si uno no se puede entregar, no sale ninguno."""
    if not lineas:
        raise wip.WipError("Elija al menos un ID.")
    if len(lineas) > MAXIMO_ID:
        raise wip.WipError(f"Una nota lleva hasta {MAXIMO_ID} ID.")
    if len({(l.operacion, l.area_origen) for l in lineas}) != len(lineas):
        raise wip.WipError("Un ID está repetido en la nota.")
    _bloquear_ordenes([l.operacion for l in lineas])
    operaciones = ProduccionOperacion.objects.select_related(
        "orden_ruta__orden_produccion", "ruta_operacion__ruta_paso",
    ).in_bulk([l.operacion for l in lineas])
    nota = NotaNepa.objects.create(numero=wip._siguiente_numero(True), turno=turno_de(timezone.now()))
    areas = set()
    for linea in lineas:
        operacion = operaciones.get(linea.operacion)
        if operacion is None:
            raise wip.WipError("La etapa no existe.")
        numero = operacion.orden_ruta.orden_produccion.numero
        try:
            if wip.destino_de(operacion) is not None:
                raise wip.WipError(f"{wip.nombre_etapa(operacion)} no es su última etapa.")
            _exigir_que_cuadre(operacion, linea)
            entrega = wip.entregar(
                usuario, operacion.id, linea.kg, calidad_por, observaciones, area_origen=linea.area_origen,
                bultos=linea.bultos, unidades=linea.unidades, nota=nota,
            )
        except wip.WipError as error:
            raise wip.WipError(f"{numero}: {error}") from None
        areas.add(wip.nombre_origen(entrega))
    if len(areas) > 1:
        raise wip.WipError(f"Una nota lleva ID de una sola área y estos salen de {' y '.join(sorted(areas))}.")
    return nota


def _entregas_por_cerrar(nota_id: int) -> tuple[NotaNepa, list[EntregaProduccion]]:
    _bloquear_ordenes(EntregaProduccion.objects.filter(nota=nota_id).values("operacion_origen"))
    nota = NotaNepa.objects.filter(id=nota_id).first()
    if nota is None:
        raise wip.WipError("La nota no existe.")
    entregas = list(nota.entregas.order_by("id"))
    cerrada = next((e for e in entregas if e.estado != Estado.EN_TRANSITO), None)
    if cerrada:
        raise wip.WipError(f"{nota.numero} ya está {cerrada.get_estado_display().lower()}.")
    return nota, entregas


@transaction.atomic
def recibir(usuario, nota_id: int, recibio: str) -> NotaNepa:
    """Almacenes recibe la nota completa. `usuario` la autoriza; `recibio` es quien recibió el producto."""
    nota, entregas = _entregas_por_cerrar(nota_id)
    for entrega in entregas:
        wip.recibir(usuario, entrega.id, entrega.kg, con_nota=True)
    nota.recibio = recibio
    nota.save(update_fields=["recibio"])
    return nota


@transaction.atomic
def no_recibir(usuario, nota_id: int, motivo: str) -> NotaNepa:
    """No entra nada a Almacenes: todo sigue en el área que lo entregó."""
    nota, entregas = _entregas_por_cerrar(nota_id)
    for entrega in entregas:
        wip.devolver(usuario, entrega.id, motivo, con_nota=True)
    return nota
