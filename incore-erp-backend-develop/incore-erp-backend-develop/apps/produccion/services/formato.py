"""Cantidades en los mensajes que lee el usuario: «1.234,50», igual que en las pantallas."""

from decimal import ROUND_HALF_UP, Decimal


def cantidad_texto(valor: Decimal | int | None, decimales: int = 2, redondeo: str = ROUND_HALF_UP) -> str:
    """Decimal con coma y punto de miles. La API sigue enviando los datos con `_q`; esto es solo para textos."""
    valor = Decimal(valor or 0).quantize(Decimal(1).scaleb(-decimales), rounding=redondeo)
    return f"{valor:,}".translate(str.maketrans(",.", ".,"))


def nombre_desperdicio(merma) -> str:
    """Cómo se llama en las pantallas. Lo anotado antes con otra clasificación conserva la suya."""
    return {
        "merma_normal": "Otro desperdicio", "merma_extraordinaria": "Desperdicio extraordinario", "producto_no_conforme": "Con defecto",
    }.get(merma.clasificacion) or merma.get_clasificacion_display() or "Desperdicio"


def nombre_cliente(pedido) -> str:
    """El mismo nombre que da Pedidos e IDs, para que un cliente no salga con dos nombres."""
    cuenta = pedido.cuenta_comercial if pedido and pedido.cuenta_comercial_id else None
    if not cuenta:
        return ""
    persona = " ".join(filter(None, [cuenta.nombres, cuenta.apellido_paterno, cuenta.apellido_materno]))
    return cuenta.nombre_comercial or cuenta.razon_social or cuenta.alias or persona or f"Cliente {cuenta.codigo_cliente}"
