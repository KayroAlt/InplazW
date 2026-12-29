"""
Tintas y solventes: Flexografía los pide por cámara y Almacenes los entrega según ese pedido.

Sigue el circuito de Materiales y mezclas (entrega, recepción y devolución con motivo):
- Las existencias son las de `Inventario`, con su `MovimientoInventario`; las mismas que usan las dosificaciones.
- El pedido no mueve existencias. La entrega sale del saldo y queda en tránsito hasta que Flexografía la recibe.
- Un pedido se entrega una vez. Si se entrega o se recibe menos hace falta un motivo; lo que falte se pide aparte.
- Lo recibido se suma a la tinta o al solvente inicial de su cámara en el Registro por área.
- El sobrante se devuelve con motivo y vuelve a las existencias cuando Almacenes lo recibe.
- Cantidades con dos decimales, como `Inventario`.
"""
from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.inventario.models import (
    Almacen,
    DevolucionTintas,
    Disolvente,
    Inventario,
    MovimientoInventario,
    PedidoTintas,
    PedidoTintasLinea,
    Pintura,
)
from apps.inventario.services.mezclado_service import _siguiente, puede_recibir_devolucion
from apps.produccion.models import InsumoFlexografia, OrdenProduccion, ProduccionOperacion
from apps.produccion.permisos import puede_ejecutar
from apps.produccion.services import registro_service as registro
from apps.produccion.services import wip_service as wip
from apps.produccion.services.formato import cantidad_texto
from apps.produccion.services.programacion_service import normalizar

CERO = Decimal("0")
MODELOS = {"tinta": Pintura, "solvente": Disolvente}
Estado = PedidoTintas.Estado


class TintasError(ValueError):
    """Error de negocio con mensaje para mostrar al usuario."""


def permisos(usuario) -> dict:
    return {
        "puede_pedir": puede_ejecutar(usuario),
        # Almacenes: el mismo permiso con el que recibe las devoluciones de mezcla.
        "puede_entregar": puede_recibir_devolucion(usuario),
    }


# ---------------------------------------------------------------------------
# Catálogo y existencias
# ---------------------------------------------------------------------------

def tipo_de(articulo) -> str:
    return "tinta" if isinstance(articulo, Pintura) else "solvente"


def clave_de(articulo) -> str:
    """Identifica el artículo en la API: «tinta-3», «solvente-5»."""
    return f"{tipo_de(articulo)}-{articulo.pk}"


def campo_de(articulo) -> str:
    return "pintura" if isinstance(articulo, Pintura) else "disolvente"


def existencias() -> dict[str, Inventario]:
    """Existencia de la que se entrega cada artículo: la de mayor saldo, si hay más de un almacén."""
    filas = (
        Inventario.objects.exclude(estado=Inventario.Estado.BLOQUEADO)
        .filter(producto__isnull=True, materia_prima__isnull=True, tesa__isnull=True).order_by("cantidad", "-id")
    )
    return {
        f"tinta-{i.pintura_id}" if i.pintura_id else f"solvente-{i.disolvente_id}": i
        for i in filas if i.pintura_id or i.disolvente_id
    }


def en_otros_almacenes() -> dict[str, Decimal]:
    """Lo que hay de cada artículo fuera de la existencia de la que se entrega."""
    usadas = existencias()
    otros: dict[str, Decimal] = {}
    filas = Inventario.objects.filter(producto__isnull=True, materia_prima__isnull=True, tesa__isnull=True, cantidad__gt=0)
    for i in filas.exclude(pk__in=[u.pk for u in usadas.values()]):
        if i.pintura_id or i.disolvente_id:
            clave = f"tinta-{i.pintura_id}" if i.pintura_id else f"solvente-{i.disolvente_id}"
            otros[clave] = otros.get(clave, CERO) + i.cantidad
    return otros


def _inventario(articulo) -> Inventario:
    """Bloquea la existencia del artículo; la crea vacía si nunca tuvo."""
    # El artículo serializa la creación de su primera existencia.
    type(articulo).objects.select_for_update().get(pk=articulo.pk)
    actual = existencias().get(clave_de(articulo))
    if actual:
        return Inventario.objects.select_for_update().get(pk=actual.pk)
    almacen = Almacen.objects.filter(estado=True).order_by("id").first()
    if almacen is None:
        almacen, _ = Almacen.objects.get_or_create(codigo="ALM-01", defaults={"nombre": "Almacén principal"})
    return Inventario.objects.create(
        almacen=almacen, unidad_medida=articulo.unidad_medida, estado=Inventario.Estado.AGOTADO, **{campo_de(articulo): articulo},
    )


def _mover(inventario: Inventario, cantidad: Decimal, usuario, motivo: str, operacion=None, observaciones: str = "") -> None:
    """Suma o resta (negativo) existencias y deja el movimiento. El inventario llega bloqueado."""
    if not cantidad:
        return
    inventario.cantidad += cantidad
    if inventario.estado != Inventario.Estado.BLOQUEADO:
        inventario.estado = Inventario.Estado.DISPONIBLE if inventario.cantidad > 0 else Inventario.Estado.AGOTADO
    inventario.save(update_fields=["cantidad", "estado", "updated_at"])
    MovimientoInventario.objects.create(
        inventario=inventario, produccion_operacion=operacion, usuario=usuario, cantidad=abs(cantidad), fecha=timezone.now(),
        tipo_movimiento="entrada" if cantidad > 0 else "salida", motivo=motivo, observaciones=observaciones,
    )


@transaction.atomic
def guardar_articulo(usuario, datos: dict, articulo=None):
    """Crea o edita una tinta o un solvente. El código se numera solo si no se escribe."""
    datos = dict(datos)
    tipo, saldo = datos.pop("tipo", None), datos.pop("saldo", CERO)
    nuevo = articulo is None
    if nuevo:
        articulo = MODELOS[tipo](unidad_medida="kg")
    codigo = datos.pop("codigo", "").strip()
    if codigo:
        articulo.codigo = codigo
    elif nuevo:
        clave, prefijo = ("tinta", "TIN") if tipo == "tinta" else ("solvente", "SOL")
        while not articulo.codigo or type(articulo).objects.filter(codigo=articulo.codigo).exists():
            articulo.codigo = f"{prefijo}-{_siguiente(clave):04d}"
    if type(articulo).objects.filter(codigo__iexact=articulo.codigo).exclude(pk=articulo.pk).exists():
        raise TintasError(f"Ya existe el código {articulo.codigo}.")
    clase = datos.pop("clase", None)
    if clase is not None:
        if isinstance(articulo, Disolvente) and clase not in Disolvente.Tipo.values:
            raise TintasError("Elige si es alcohol, solvente o acetato.")
        articulo.tipo = clase
    if isinstance(articulo, Disolvente):
        datos.pop("color", None)
    for campo, valor in datos.items():
        setattr(articulo, campo, valor)
    if isinstance(articulo, Pintura) and not articulo.color.strip():
        raise TintasError("Indica el color de la tinta.")
    if isinstance(articulo, Disolvente) and not articulo.tipo:
        raise TintasError("Elige si es alcohol, solvente o acetato.")
    articulo.save()
    if saldo:
        _mover(_inventario(articulo), saldo, usuario, "Saldo inicial")
    return articulo


@transaction.atomic
def ingresar(usuario, articulo, cantidad: Decimal, observaciones: str = "") -> None:
    _mover(_inventario(articulo), cantidad, usuario, "Ingreso a Almacenes", observaciones=observaciones)


@transaction.atomic
def ajustar(usuario, articulo, contado: Decimal, motivo: str) -> None:
    """Deja el saldo en lo contado físicamente."""
    inventario = _inventario(articulo)
    if inventario.cantidad == contado:
        raise TintasError("El saldo ya es ese.")
    _mover(inventario, contado - inventario.cantidad, usuario, "Ajuste por conteo", observaciones=motivo)


# ---------------------------------------------------------------------------
# Pedido de Flexografía
# ---------------------------------------------------------------------------

def etapa_flexografia(operacion_id: int) -> ProduccionOperacion:
    operacion = (
        ProduccionOperacion.objects.select_related("orden_ruta__orden_produccion", "ruta_operacion__ruta_paso", "equipo")
        .filter(pk=operacion_id).first()
    )
    if operacion is None or registro._clave(operacion) != "flexografia":
        raise TintasError("Las tintas y los solventes se piden desde una etapa de Flexografía.")
    return operacion


def admite_pedidos(operacion: ProduccionOperacion) -> bool:
    """Desde que la ruta está aprobada hasta que la etapa termina: se puede pedir antes de iniciar."""
    orden = operacion.orden_ruta.orden_produccion
    return operacion.estado in (
        ProduccionOperacion.Estado.PENDIENTE, ProduccionOperacion.Estado.EN_PROCESO,
    ) and orden.estado not in (OrdenProduccion.Estado.PLANIFICADA, OrdenProduccion.Estado.REVISION_JEFE)


def _bloquear_etapa(operacion_id: int) -> ProduccionOperacion:
    """Mismo orden que Ejecución y Registro: primero la OT. Serializa recepciones y devoluciones."""
    wip._bloquear_orden(rutas__operaciones=operacion_id)
    return etapa_flexografia(operacion_id)


@transaction.atomic
def pedir(usuario, operacion_id: int, lineas: list[dict], observaciones: str = "") -> PedidoTintas:
    etapa_flexografia(operacion_id)
    operacion = _bloquear_etapa(operacion_id)
    if not admite_pedidos(operacion):
        raise TintasError("Solo se pide para una etapa con la ruta aprobada y sin terminar.")
    if len({(l["camara"], clave_de(l["articulo"])) for l in lineas}) != len(lineas):
        raise TintasError("Un artículo está repetido en la misma cámara.")
    inactivos = [l["articulo"].nombre for l in lineas if not l["articulo"].activo]
    if inactivos:
        raise TintasError(f"Artículo inactivo: {', '.join(inactivos)}.")
    pedido = PedidoTintas.objects.create(
        numero=f"PT-{_siguiente('pedido_tintas'):05d}", produccion_operacion=operacion, observaciones=observaciones, pedido_por=usuario,
    )
    PedidoTintasLinea.objects.bulk_create(
        PedidoTintasLinea(pedido=pedido, camara=l["camara"], pedida=l["cantidad"], **{campo_de(l["articulo"]): l["articulo"]})
        for l in lineas
    )
    return pedido


def _bloquear_pedido(pedido_id: int, estado: str, accion: str) -> PedidoTintas:
    pedido = PedidoTintas.objects.select_for_update().get(pk=pedido_id)
    if pedido.estado != estado:
        raise TintasError(f"El pedido {pedido.numero} está {pedido.get_estado_display().lower()}: no se puede {accion}.")
    return pedido


def _cantidades(pedido: PedidoTintas, cantidades: dict[int, Decimal], campo: str, motivo: str) -> tuple[list[PedidoTintasLinea], bool]:
    """Líneas con su cantidad y si alguna es menor que `campo`. Exige todas las líneas."""
    lineas = list(pedido.lineas.select_related("pintura", "disolvente"))
    if set(cantidades) != {l.id for l in lineas}:
        raise TintasError("Indica la cantidad de cada artículo del pedido.")
    menor = False
    for linea in lineas:
        tope, cantidad = getattr(linea, campo), cantidades[linea.id]
        if cantidad > tope:
            raise TintasError(f"{linea.articulo.nombre}: el máximo es {cantidad_texto(tope)} {linea.articulo.unidad_medida}.")
        menor = menor or cantidad < tope
    if menor and not motivo:
        raise TintasError("Indica el motivo de la diferencia.")
    return lineas, menor


@transaction.atomic
def entregar(usuario, pedido_id: int, cantidades: dict[int, Decimal], motivo: str = "") -> PedidoTintas:
    """Almacenes entrega lo pedido, o menos con motivo. Sale de las existencias."""
    pedido = _bloquear_pedido(pedido_id, Estado.PENDIENTE, "entregar")
    lineas, menor = _cantidades(pedido, cantidades, "pedida", motivo)
    if not any(cantidades.values()):
        raise TintasError("No hay nada que entregar. Si no se va a atender, anula el pedido.")
    # Orden fijo de bloqueo entre entregas simultáneas.
    for linea in sorted(lineas, key=lambda l: clave_de(l.articulo)):
        cantidad = cantidades[linea.id]
        inventario = _inventario(linea.articulo)
        if cantidad > inventario.cantidad:
            raise TintasError(f"Saldo insuficiente de {linea.articulo.nombre}: hay {cantidad_texto(inventario.cantidad)} {inventario.unidad_medida}.")
        _mover(inventario, -cantidad, usuario, f"{pedido.numero}: entrega a Flexografía", pedido.produccion_operacion)
        linea.entregada, linea.inventario = cantidad, inventario
        linea.save(update_fields=["entregada", "inventario"])
    pedido.estado, pedido.motivo_entrega = Estado.ENTREGADO, motivo if menor else ""
    pedido.entregado_por, pedido.entregado_en = usuario, timezone.now()
    pedido.save()
    return pedido


@transaction.atomic
def anular_entrega(usuario, pedido_id: int, motivo: str) -> PedidoTintas:
    """Corrige una entrega que Flexografía todavía no recibió: vuelve al saldo y el pedido queda por entregar."""
    pedido = _bloquear_pedido(pedido_id, Estado.ENTREGADO, "anular su entrega")
    for linea in sorted(pedido.lineas.select_related("pintura", "disolvente"), key=lambda l: clave_de(l.articulo)):
        inventario = Inventario.objects.select_for_update().get(pk=linea.inventario_id)
        _mover(inventario, linea.entregada, usuario, f"{pedido.numero}: entrega anulada", pedido.produccion_operacion, motivo)
        linea.entregada, linea.inventario = None, None
        linea.save(update_fields=["entregada", "inventario"])
    pedido.estado, pedido.entregado_por, pedido.entregado_en, pedido.motivo_entrega = Estado.PENDIENTE, None, None, ""
    pedido.save()
    return pedido


@transaction.atomic
def anular(usuario, pedido_id: int, motivo: str) -> PedidoTintas:
    pedido = _bloquear_pedido(pedido_id, Estado.PENDIENTE, "anular")
    pedido.estado, pedido.anulado_por, pedido.motivo_anulacion = Estado.ANULADO, usuario, motivo
    pedido.save(update_fields=["estado", "anulado_por", "motivo_anulacion"])
    return pedido


def _anotar_en_camara(operacion, usuario, camara: int, articulo, cantidad: Decimal, incluida: bool = False) -> None:
    """Suma lo recibido al peso inicial de la cámara y completa los datos que sigan vacíos.

    `incluida`: el operador ya lo había escrito en el inicial, así que no se suma otra vez.
    """
    def inicial(anotado: Decimal | None) -> Decimal:
        return max(anotado or CERO, cantidad) if incluida else (anotado or CERO) + cantidad

    fila = InsumoFlexografia.objects.filter(produccion_operacion=operacion, camara=camara).first()
    if fila is None:
        propuesta = next((c for c in registro.camaras_de_la_ot(operacion.orden_ruta.orden_produccion) if c.camara == camara), None)
        fila = propuesta or InsumoFlexografia(camara=camara)
        fila.produccion_operacion = operacion
    if isinstance(articulo, Pintura):
        fila.color = fila.color or articulo.color[:50]
        fila.tinta_tipo = fila.tinta_tipo or articulo.tipo[:30]
        fila.tinta_inicial = inicial(fila.tinta_inicial)
    else:
        fila.color = fila.color or "Sin color"
        fila.solvente_tipo = fila.solvente_tipo or articulo.nombre[:30]
        fila.solvente_inicial = inicial(fila.solvente_inicial)
    fila.usuario = usuario
    fila.save()


@transaction.atomic
def recibir(usuario, pedido_id: int, cantidades: dict[int, Decimal], motivo: str = "", incluidas: Iterable[int] = ()) -> PedidoTintas:
    """Flexografía confirma lo que llegó. Se puede recibir aunque la etapa ya haya terminado.

    `incluidas`: líneas que el operador ya había contado en el peso inicial de su cámara.
    """
    operacion = _bloquear_etapa(PedidoTintas.objects.get(pk=pedido_id).produccion_operacion_id)
    pedido = _bloquear_pedido(pedido_id, Estado.ENTREGADO, "recibir")
    lineas, menor = _cantidades(pedido, cantidades, "entregada", motivo)
    # Las tintas primero: su color nombra la cámara si todavía no está anotada.
    for linea in sorted(lineas, key=lambda l: l.pintura_id is None):
        linea.recibida = cantidades[linea.id]
        linea.save(update_fields=["recibida"])
        if linea.recibida:
            _anotar_en_camara(operacion, usuario, linea.camara, linea.articulo, linea.recibida, linea.id in incluidas)
    pedido.estado, pedido.motivo_recepcion = Estado.RECIBIDO, motivo if menor else ""
    pedido.recibido_por, pedido.recibido_en = usuario, timezone.now()
    pedido.save()
    return pedido


# ---------------------------------------------------------------------------
# Sobrante
# ---------------------------------------------------------------------------

def en_area(operacion: ProduccionOperacion) -> list[dict]:
    """Recibido que todavía no se devolvió, por artículo. Sugiere devolver el peso final de sus cámaras."""
    filas: dict[str, dict] = {}
    camaras: dict[tuple[str, int], set[str]] = {}
    pesadas: dict[tuple[str, int], bool] = {}
    lineas = PedidoTintasLinea.objects.filter(
        pedido__produccion_operacion=operacion, recibida__gt=0,
    ).select_related("pintura", "disolvente").order_by("camara", "id")
    for l in lineas:
        clave = clave_de(l.articulo)
        fila = filas.setdefault(clave, {"articulo": l.articulo, "recibida": CERO, "devuelta": CERO, "final": CERO})
        fila["recibida"] += l.recibida
        camaras.setdefault((tipo_de(l.articulo), l.camara), set()).add(clave)
    devoluciones = operacion.devoluciones_tintas.exclude(estado=DevolucionTintas.Estado.ANULADA)
    for d in devoluciones.select_related("pintura", "disolvente"):
        filas[clave_de(d.articulo)]["devuelta"] += d.cantidad
    for insumo in operacion.insumos_flexografia.all():
        for tipo, final in (("tinta", insumo.tinta_final), ("solvente", insumo.solvente_final)):
            claves = camaras.get((tipo, insumo.camara), set())
            pesadas[tipo, insumo.camara] = final is not None
            # Con dos artículos en la misma cámara no se sabe de cuál es el sobrante.
            if final and len(claves) == 1:
                filas[next(iter(claves))]["final"] += final
    for clave, fila in filas.items():
        suyas = [c for c, claves in camaras.items() if clave in claves]
        queda = max(fila.pop("final") - fila["devuelta"], CERO).quantize(Decimal("0.01"))
        fila["por_devolver"] = fila["recibida"] - fila["devuelta"]
        fila["sugerida"] = min(queda, fila["por_devolver"])
        # Con el peso final de todas sus cámaras ya se sabe lo que sobró: el resto se usó.
        fila["pesada"] = all(len(camaras[c]) == 1 and pesadas.get(c) for c in suyas)
        if fila["pesada"]:
            fila["por_devolver"] = fila["sugerida"]
    return list(filas.values())


@transaction.atomic
def devolver(usuario, operacion_id: int, articulo, cantidad: Decimal, motivo: str) -> DevolucionTintas:
    etapa_flexografia(operacion_id)
    operacion = _bloquear_etapa(operacion_id)
    fila = next((f for f in en_area(operacion) if f["articulo"] == articulo), None)
    disponible = fila["por_devolver"] if fila else CERO
    if cantidad > disponible:
        if fila and fila["pesada"]:
            raise TintasError(
                f"Según el peso final anotado en la cámara quedan {cantidad_texto(disponible)} {articulo.unidad_medida} de "
                f"{articulo.nombre} por devolver. Si sobró más, corrige primero ese peso final."
            )
        raise TintasError(f"Flexografía tiene {cantidad_texto(disponible)} {articulo.unidad_medida} de {articulo.nombre} recibidos para este trabajo.")
    return DevolucionTintas.objects.create(
        numero=f"DT-{_siguiente('devolucion_tintas'):05d}", produccion_operacion=operacion, cantidad=cantidad, motivo=motivo,
        emitida_por=usuario, **{campo_de(articulo): articulo},
    )


def _cerrar_devolucion(usuario, devolucion_id: int, estado: str, nota: str, cantidad: Decimal | None = None) -> DevolucionTintas:
    d = DevolucionTintas.objects.select_for_update().get(pk=devolucion_id)
    if d.estado != DevolucionTintas.Estado.PENDIENTE:
        raise TintasError(f"La devolución {d.numero} ya está {d.get_estado_display().lower()}.")
    if cantidad is not None:
        if cantidad > d.cantidad:
            raise TintasError(f"No se puede recibir más de lo devuelto ({cantidad_texto(d.cantidad)}).")
        if cantidad < d.cantidad and not nota:
            raise TintasError("Indica el motivo de la diferencia.")
    d.estado, d.recibida, d.nota_cierre = estado, cantidad, nota
    d.cerrada_por, d.cerrada_en = usuario, timezone.now()
    d.save()
    return d


@transaction.atomic
def recibir_devolucion(usuario, devolucion_id: int, cantidad: Decimal, nota: str = "") -> DevolucionTintas:
    """Almacenes confirma lo que llegó, que vuelve a las existencias."""
    d = _cerrar_devolucion(usuario, devolucion_id, DevolucionTintas.Estado.RECIBIDA, nota, cantidad)
    if cantidad:
        _mover(_inventario(d.articulo), cantidad, usuario, f"{d.numero}: devolución de Flexografía", d.produccion_operacion, d.motivo)
    return d


@transaction.atomic
def anular_devolucion(usuario, devolucion_id: int, motivo: str) -> DevolucionTintas:
    """El artículo se queda en Flexografía."""
    return _cerrar_devolucion(usuario, devolucion_id, DevolucionTintas.Estado.ANULADA, motivo)


# ---------------------------------------------------------------------------
# Propuesta del pedido
# ---------------------------------------------------------------------------

def _tinta_para(color: str, tintas: Iterable[Pintura], saldos: dict[str, Inventario]) -> Pintura | None:
    """Tinta de ese color; si hay varias, la de mayor saldo."""
    buscado = normalizar(color)
    iguales = [t for t in tintas if buscado and buscado in (normalizar(t.color), normalizar(t.nombre))]
    return max(iguales, key=lambda t: saldos[clave_de(t)].cantidad if clave_de(t) in saldos else CERO, default=None)


def propuesta(operacion: ProduccionOperacion) -> list[dict]:
    """Una fila por cámara, con la tinta de su color y el solvente que indica la OT. La cantidad la pone el operador."""
    orden = operacion.orden_ruta.orden_produccion
    p = getattr(orden, "parametros_flexografia", None)
    camaras = {c.camara: c for c in registro.camaras_de_la_ot(orden)}
    camaras.update({c.camara: c for c in operacion.insumos_flexografia.all()})
    tintas, saldos = list(Pintura.objects.filter(activo=True).order_by("id")), existencias()
    solvente = next((d for d in (p.solvente, p.alcohol, p.acetato) if d and d.activo), None) if p else None
    filas = []
    for n, c in sorted(camaras.items()):
        tinta = _tinta_para(c.color, tintas, saldos)
        if tinta is None and len(camaras) == 1 and p and p.pintura and p.pintura.activo:
            tinta = p.pintura
        filas.append({
            "camara": n, "color": c.color, "tinta": tinta and clave_de(tinta), "solvente": solvente and clave_de(solvente),
        })
    return filas
