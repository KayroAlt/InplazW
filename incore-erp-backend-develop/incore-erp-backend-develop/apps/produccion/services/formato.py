"""Cantidades en los mensajes que lee el usuario: «1.234,50», igual que en las pantallas."""

from decimal import ROUND_HALF_UP, Decimal


def cantidad_texto(valor: Decimal | int | None, decimales: int = 2, redondeo: str = ROUND_HALF_UP) -> str:
    """Decimal con coma y punto de miles. La API sigue enviando los datos con `_q`; esto es solo para textos."""
    valor = Decimal(valor or 0).quantize(Decimal(1).scaleb(-decimales), rounding=redondeo)
    return f"{valor:,}".translate(str.maketrans(",.", ".,"))
