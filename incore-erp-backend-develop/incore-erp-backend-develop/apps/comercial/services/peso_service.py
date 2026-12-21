"""Cálculo de peso estimado con los factores definidos en Libro1.xlsx."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


FACTORES_MATERIAL = {
    "PEBD": Decimal("1.84"),
    "BD": Decimal("1.84"),
    "PEAD": Decimal("1.86"),
    "AD": Decimal("1.86"),
    "PP": Decimal("1.72"),
}


def formatear_peso(valor):
    """Format a Decimal without insignificant trailing zeroes or exponents."""
    return format(valor.normalize(), "f") if valor is not None else None


def calcular_pesos_detalle(detalle, cantidad=None, datos_especificacion=None):
    """Return unit and total kg, or None when data/material are unsupported.

    Dimensions and quantities follow the workbook convention: widths/lengths
    in cm, thickness in micras, bobina length in meters, and quantity in bags
    or rolls. The result follows the workbook's two-decimal rounding.
    """
    import logging

    datos_especificacion = datos_especificacion or {}
    try:
        def primera_medida(*valores):
            for valor in valores:
                if valor not in (None, "") and Decimal(str(valor)) != 0:
                    return valor
            return None

        cantidad = Decimal(str(cantidad if cantidad is not None else detalle.cantidad))
        producto_version = getattr(detalle, "producto_version", None)
        version_solicitada = getattr(detalle, "especificacion_producto_solicitado_version", None)

        if producto_version:
            material = producto_version.material
            micraje = producto_version.micraje
            categoria = producto_version.producto.categoria.nombre
            try:
                bolsa = producto_version.especificacion_bolsa
            except AttributeError:
                bolsa = None
            try:
                bobina = producto_version.especificacion_bobina
            except AttributeError:
                bobina = None
            ancho = getattr(bobina, "ancho", None) if bobina else None
            metros = (producto_version.metros or getattr(bobina, "longitud", None)) if bobina else producto_version.metros
            largo = None
            configuracion_pelicula = getattr(bobina, "configuracion_pelicula", "") if bobina else ""
            if bolsa:
                ancho = bolsa.ancho_desdoblado
                largo = bolsa.largo_desdoblado
        elif version_solicitada:
            material = version_solicitada.material
            micraje = version_solicitada.micraje
            categoria = version_solicitada.categoria_producto.nombre
            bolsa = version_solicitada.especificacion_bolsa_version.order_by("-id").first()
            bobina = version_solicitada.especificacion_bobina_version.order_by("-id").first()
            ancho = primera_medida(
                getattr(bobina, "ancho", None),
                getattr(bobina, "ancho_desdoblado", None),
                getattr(bobina, "ancho_doblado", None),
            ) if bobina else None
            metros = getattr(bobina, "longitud", None) if bobina else None
            largo = None
            configuracion_pelicula = getattr(bobina, "configuracion_pelicula", "") if bobina else ""
            if bolsa:
                ancho = bolsa.ancho_desdoblado
                largo = bolsa.largo_desdoblado

            # Preview of unsaved technical edits. Persisted edits are applied
            # by crear_version_especificacion before the final calculation.
            material = datos_especificacion.get("material", material)
            micraje = datos_especificacion.get("micraje", micraje)
            bolsa_datos = datos_especificacion.get("especificacion_bolsa") or {}
            bobina_datos = datos_especificacion.get("especificacion_bobina") or {}
            if bolsa:
                ancho = bolsa_datos.get("ancho_desdoblado", ancho)
                largo = bolsa_datos.get("largo_desdoblado", largo)
            if bobina:
                ancho = primera_medida(
                    bobina_datos.get("ancho"),
                    bobina_datos.get("ancho_desdoblado"),
                    bobina_datos.get("ancho_doblado"),
                    ancho,
                )
                metros = bobina_datos.get("longitud", metros)
                configuracion_pelicula = bobina_datos.get("configuracion_pelicula") or configuracion_pelicula
        elif datos_especificacion:
            raiz = datos_especificacion.get("especificacion") or datos_especificacion
            tipo_producto = str(datos_especificacion.get("tipo_producto") or "").casefold()
            material = raiz.get("material")
            micraje = raiz.get("micraje")
            categoria = tipo_producto
            bolsa = datos_especificacion.get("especificacion_bolsa") or {}
            bobina = datos_especificacion.get("especificacion_bobina") or {}
            configuracion_pelicula = bobina.get("configuracion_pelicula", "")
            if "bobina" in tipo_producto:
                ancho = primera_medida(
                    bobina.get("ancho"),
                    bobina.get("ancho_desdoblado"),
                    bobina.get("ancho_doblado"),
                )
                metros = bobina.get("longitud")
                largo = None
            else:
                #PARA TRABAJAR CON ANCHO DOBLADO O DESDOBLADO
                ancho = bolsa.get("ancho_desdoblado")
                largo = bolsa.get("largo_desdoblado")
                metros = None
        else:
            return None
            
        logger = logging.getLogger(__name__)

        logger.warning(
            "DATOS PARA CALCULAR PESO: material=%r, micraje=%r, "
            "categoria=%r, ancho=%r, largo=%r, metros=%r, cantidad=%r",
            material,
            micraje,
            categoria,
            ancho,
            largo,
            metros,
            cantidad,
        )

        logger.warning(
            "FACTOR MATERIAL: %r",
            FACTORES_MATERIAL.get(str(material or "").strip().upper()),
        )

        factor = FACTORES_MATERIAL.get(str(material or "").strip().upper())
        micraje = Decimal(str(micraje)) if micraje not in (None, "") else None
        if factor is None or micraje is None or cantidad <= 0:
            return None
        nombre_categoria = str(categoria or "").casefold()

        if "bobina" in nombre_categoria:
            ancho = Decimal(str(ancho)) if ancho not in (None, "") else None
            metros = Decimal(str(metros)) if metros not in (None, "") else None

            if ancho is None or metros is None or ancho <= 0 or metros <= 0:
                return None

            # Fórmula del Excel para una bobina tubular.
            peso_tubular = (
                ancho * micraje * metros * factor / Decimal("100000")
            )

            # Leer la configuración desde la especificación recibida.
            bobina_datos = (
                datos_especificacion.get("especificacion_bobina") or {}
            )

            configuracion = str(
                bobina_datos.get("configuracion_pelicula") or configuracion_pelicula or ""
            ).strip().casefold()

            # Corte y separación: cada rollo resultante pesa la mitad.
            if configuracion == "corte_separacion":
                peso_unitario = peso_tubular / Decimal("2")
            else:
                peso_unitario = peso_tubular

            # Conservar precisión para estimar cantidades.
            peso_unitario = peso_unitario.quantize(
                Decimal("0.000001"),
                rounding=ROUND_HALF_UP,
            )

            # El total conserva el redondeo de dos decimales del Excel.
            peso_total = (
                peso_unitario * cantidad
            ).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )

        else:
            ancho = Decimal(str(ancho)) if ancho not in (None, "") else None
            largo = Decimal(str(largo)) if largo not in (None, "") else None

            if ancho is None or largo is None or ancho <= 0 or largo <= 0:
                return None

            # Peso unitario de una bolsa, calculado sin redondear
            # previamente el peso total.
            peso_unitario = (
                ancho * largo * micraje * factor / Decimal("10000000")
            ).quantize(
                Decimal("0.000001"),
                rounding=ROUND_HALF_UP,
            )

            peso_total = (
                ancho * largo * micraje * factor * cantidad
                / Decimal("10000000")
            ).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )

        if not peso_total.is_finite() or peso_total <= 0:
            return None

        return {
            "peso_unitario_kg": peso_unitario,
            "peso_total_kg": peso_total,
        }
    except (InvalidOperation, TypeError, ValueError, AttributeError):
        return None


def calcular_peso_detalle(detalle, cantidad=None, datos_especificacion=None):
    """Return total kg for persistence on CotizacionDetalle.peso_kg."""
    pesos = calcular_pesos_detalle(detalle, cantidad, datos_especificacion)
    return pesos["peso_total_kg"] if pesos else None
