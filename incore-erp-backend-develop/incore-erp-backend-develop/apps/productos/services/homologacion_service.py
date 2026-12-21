"""Validaciones de homologación requeridas antes de usar un producto en producción."""

from apps.productos.models import Producto


def mensaje_bloqueo_homologacion(producto_version):
    """Devuelve el motivo por el que una versión no puede entrar a producción.

    Retorna ``None`` cuando el producto está homologado. El código interno del
    catálogo y el número manual de homologación siguen siendo identificadores
    independientes.
    """
    if producto_version is None:
        return (
            "No se puede ingresar a Producción: el detalle no tiene una "
            "versión de producto del catálogo asociada para verificar su "
            "homologación."
        )

    producto = producto_version.producto
    if producto.estado_homologacion == Producto.EstadoHomologacion.HOMOLOGADO:
        return None

    estado = producto.get_estado_homologacion_display()
    return (
        f"No se puede ingresar a Producción: el producto {producto.codigo} "
        f"- {producto.nombre} tiene homologación {estado}. "
        "El encargado de almacén debe homologarlo antes de continuar."
    )


def producto_version_de_pedido_detalle(pedido_detalle, evaluacion_viabilidad=None):
    """Resuelve la versión de catálogo vinculada a un detalle comercial."""
    if pedido_detalle is not None:
        producto_version = getattr(pedido_detalle, "producto_version", None)
        if producto_version is not None:
            return producto_version

        especificacion = getattr(
            pedido_detalle,
            "especificacion_producto_solicitado_version",
            None,
        )
        if especificacion is not None:
            producto_version = getattr(especificacion, "producto_version_creado", None)
            if producto_version is None:
                especificacion_base = getattr(
                    especificacion,
                    "especificacion_producto_solicitado",
                    None,
                )
                producto_version = getattr(
                    especificacion_base,
                    "producto_version_creado",
                    None,
                )
            if producto_version is not None:
                return producto_version

    producto_version = getattr(evaluacion_viabilidad, "producto_version", None)
    if producto_version is not None:
        return producto_version

    evaluacion_comercial = getattr(evaluacion_viabilidad, "evaluacion_comercial", None)
    especificacion = getattr(
        evaluacion_comercial,
        "especificacion_producto_solicitado_version",
        None,
    )
    especificacion_base = getattr(
        especificacion,
        "especificacion_producto_solicitado",
        None,
    )
    return getattr(especificacion_base, "producto_version_creado", None)
