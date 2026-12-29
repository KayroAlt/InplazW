"""
Qué bobinas (o paquetes) hay en cada lugar.

Una pieza está en la etapa que la produjo hasta que una entrega la lleva; desde ahí la sigue su última
entrega que no se devolvió. Las entregas por kilos no dicen qué piezas salieron: si en un lugar hay
menos kg que los que suman sus piezas, no se sabe cuáles quedan y ese lugar se maneja por kilos.
"""
from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from apps.produccion.models import BobinaEntregada, EntregaProduccion, RegistroPieza

Estado = EntregaProduccion.Estado
# (etapa que la tiene a cargo, área de paso o None, sin procesar), como los kg en WIP.
Lugar = tuple[int, int | None, bool]


def numero(pieza: RegistroPieza) -> str:
    """Flexografía conserva el número con el que la bobina salió de Extrusión; Refilado saca bobinas nuevas."""
    return str(pieza.numero) if pieza.corte_id else pieza.bobina_entrada or str(pieza.numero)


def _orden(pieza: RegistroPieza) -> tuple:
    n = numero(pieza)
    return int(n) if n.isdecimal() else 0, n, pieza.id


def pieza_json(pieza: RegistroPieza) -> dict:
    return {"id": pieza.id, "numero": numero(pieza), "kg": str(pieza.peso_neto)}


def de_entrega(entrega: EntregaProduccion) -> list[dict]:
    """Bobinas de una entrega. `llego` es False en las que faltaron al recibir."""
    filas = sorted(entrega.bobinas.all(), key=lambda b: _orden(b.pieza))
    return [{**pieza_json(b.pieza), "llego": b.llego} for b in filas]


def _lugar(entrega: EntregaProduccion) -> Lugar | None:
    """Dónde deja sus piezas una entrega; None si van en camino."""
    if entrega.estado != Estado.RECIBIDA:
        return None
    if entrega.area_destino_id:
        return entrega.operacion_origen_id, entrega.area_destino_id, entrega.sin_procesar
    # Vuelve a la etapa que lo tenía, tal como estaba, o llega sin procesar a la siguiente.
    return entrega.operacion_destino_id, None, entrega.sin_procesar or not entrega.es_reingreso


def _ultimas(piezas) -> dict[int, BobinaEntregada]:
    filas = (
        BobinaEntregada.objects.filter(pieza__in=piezas).exclude(entrega__estado=Estado.DEVUELTA)
        .select_related("entrega").order_by("entrega_id")
    )
    return {fila.pieza_id: fila for fila in filas}


def ubicar(orden_ids: Iterable[int]) -> dict[Lugar, list[RegistroPieza]]:
    """Piezas conformes de cada lugar. No están las que van en camino ni las que faltaron al recibir."""
    piezas = sorted(
        RegistroPieza.objects.filter(
            produccion_operacion__orden_ruta__orden_produccion__in=list(orden_ids), anulada_en__isnull=True, conforme=True,
        ),
        key=_orden,
    )
    ultimas = _ultimas([p.id for p in piezas])
    lugares: dict[Lugar, list[RegistroPieza]] = {}
    for pieza in piezas:
        fila = ultimas.get(pieza.id)
        if fila is None:
            lugar = (pieza.produccion_operacion_id, None, False)
        else:
            lugar = _lugar(fila.entrega) if fila.llego else None
        if lugar:
            lugares.setdefault(lugar, []).append(pieza)
    return lugares


def entrega_que_la_tiene(pieza: RegistroPieza) -> EntregaProduccion | None:
    """La entrega que sacó la pieza de su etapa; None si sigue en ella."""
    fila = _ultimas([pieza.id]).get(pieza.id)
    if fila is None or (fila.llego and _lugar(fila.entrega) == (pieza.produccion_operacion_id, None, False)):
        return None
    return fila.entrega


def suma(piezas: Iterable[RegistroPieza]) -> Decimal:
    return sum((p.peso_neto for p in piezas), Decimal("0"))


def identificables(piezas: list[RegistroPieza], kg: Decimal | None) -> list[RegistroPieza]:
    """Las piezas, si caben en los kg que hay; si no, alguna salió por kilos y no se sabe cuál."""
    return piezas if kg is not None and suma(piezas) <= kg else []


def usadas(operacion) -> set[str]:
    """Números de las bobinas que la etapa ya trabajó."""
    numeros = set(
        operacion.piezas.filter(anulada_en__isnull=True).exclude(bobina_entrada="").values_list("bobina_entrada", flat=True)
    )
    for entradas in (operacion.bobinas_confeccionadas, operacion.cortes):
        numeros |= set(entradas.filter(anulada_en__isnull=True).values_list("bobina", flat=True))
    return numeros


def sin_usar(operacion, lugares: dict[Lugar, list[RegistroPieza]]) -> list[RegistroPieza]:
    """Bobinas que la etapa recibió y todavía no trabajó."""
    recibidas = lugares.get((operacion.id, None, True), [])
    if not recibidas:
        return []
    ya = usadas(operacion)
    return [p for p in recibidas if numero(p) not in ya]
