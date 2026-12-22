"""Determine manufacturing routes from the commercial product specification."""

from django.core.exceptions import ObjectDoesNotExist


class EspecificacionComercialAmbigua(ValueError):
    """Raised when a source is not exactly one commercial bag or roll."""


def _ruta_por_tipo_y_impresion(es_bolsa, requiere_impresion):
    if es_bolsa:
        if requiere_impresion:
            return ["extrusion", "flexografia", "confeccion"]
        return ["extrusion", "confeccion"]
    if requiere_impresion:
        return ["extrusion", "flexografia"]
    return ["extrusion"]


def determinar_ruta_producto(especificacion_producto):
    """Return the route for a commercial product, rejecting ambiguous sources.

    ``impresion`` is the business signal for both catalog and requested
    specifications. A design reference alone does not imply printing.
    BobinaProduccion is deliberately not accepted: it is an intermediate
    production unit, not a commercial product specification.
    """
    from apps.productos.models import ProductoVersion
    from apps.comercial.models import (
        EspecificacionProductoSolicitado,
        EspecificacionProductoSolicitadoVersion,
    )

    if isinstance(especificacion_producto, ProductoVersion):
        try:
            bolsa = especificacion_producto.especificacion_bolsa
        except ObjectDoesNotExist:
            bolsa = None
        try:
            bobina = especificacion_producto.especificacion_bobina
        except ObjectDoesNotExist:
            bobina = None
        impresion = especificacion_producto.impresion
    elif isinstance(especificacion_producto, EspecificacionProductoSolicitadoVersion):
        bolsa = especificacion_producto.especificacion_bolsa_version.first()
        bobina = especificacion_producto.especificacion_bobina_version.first()
        impresion = especificacion_producto.impresion
    elif getattr(especificacion_producto, "_previsualizacion_comercial", False):
        tipo = getattr(especificacion_producto, "tipo_producto_comercial", None)
        if tipo not in {"bolsa", "bobina"}:
            raise EspecificacionComercialAmbigua(
                "La previsualización debe indicar si el producto comercial es bolsa o bobina."
            )
        bolsa = especificacion_producto.especificacion_bolsa_version.first()
        bobina = especificacion_producto.especificacion_bobina_version.first()
        impresion = getattr(especificacion_producto, "impresion", False)
    elif isinstance(especificacion_producto, EspecificacionProductoSolicitado):
        try:
            bolsa = especificacion_producto.especificacion_bolsa
        except ObjectDoesNotExist:
            bolsa = None
        try:
            bobina = especificacion_producto.especificacion_bobina
        except ObjectDoesNotExist:
            bobina = None
        impresion = especificacion_producto.impresion
    else:
        raise EspecificacionComercialAmbigua(
            "La ruta requiere una especificación comercial de catálogo o solicitada."
        )

    es_bolsa = bolsa is not None
    es_bobina = bobina is not None
    if es_bolsa == es_bobina:
        raise EspecificacionComercialAmbigua(
            "La especificación comercial debe tener exactamente una especificación de bolsa o bobina."
        )

    return _ruta_por_tipo_y_impresion(es_bolsa, bool(impresion))


def ruta_de_pedido(especificacion_producto, ancho_corte):
    """Ruta de un producto dentro de un pedido: cortar a medida agrega Refilado al final.

    Una bolsa no se refila: su última etapa es Confección.
    """
    ruta = determinar_ruta_producto(especificacion_producto)
    return [*ruta, "refilado"] if ancho_corte and "confeccion" not in ruta else ruta


def validar_ruta_completa(ruta):
    """Validate one of the four supported commercial manufacturing routes.

    Refilado is not part of them: it is requested per order (see ``ruta_de_pedido``).
    """
    rutas_validas = [
        ["extrusion"],
        ["extrusion", "flexografia"],
        ["extrusion", "confeccion"],
        ["extrusion", "flexografia", "confeccion"],
    ]
    if ruta in rutas_validas:
        return {"valida": True, "mensaje": "Ruta válida"}
    return {
        "valida": False,
        "mensaje": f"Ruta no válida: {ruta}. Rutas permitidas: {rutas_validas}",
    }


def obtener_descripcion_ruta(ruta):
    descripciones = {
        "extrusion": "Extrusión",
        "flexografia": "Flexografía",
        "confeccion": "Confección",
    }
    return " -> ".join(descripciones.get(proceso, proceso) for proceso in ruta)
