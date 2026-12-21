
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError


def normalizar_y_calcular_dimensiones_bolsa(datos):
    """
    Valida las dimensiones desdobladas de una bolsa y calcula
    automáticamente sus dimensiones dobladas.
    """
    datos = dict(datos)

    ancho = datos.get("ancho_desdoblado")
    largo = datos.get("largo_desdoblado")

    if ancho in (None, ""):
        raise ValidationError({
            "ancho_desdoblado": "El ancho desdoblado es obligatorio."
        })

    if largo in (None, ""):
        raise ValidationError({
            "largo_desdoblado": "El largo desdoblado es obligatorio."
        })

    try:
        ancho = Decimal(str(ancho))
        largo = Decimal(str(largo))

        if not ancho.is_finite() or ancho <= 0:
            raise InvalidOperation

        if not largo.is_finite() or largo <= 0:
            raise InvalidOperation

        fuelle = datos.get("fuelle", False)

        if isinstance(fuelle, str):
            fuelle = fuelle.strip().casefold() in {
                "1", "true", "yes", "si", "sí"
            }

        dimensiones = {
            campo: Decimal(str((datos.get(campo) if fuelle else None) or 0))
            for campo in (
                "fuelle_izquierdo",
                "fuelle_derecho",
                "fuelle_inferior",
                "fuelle_superior",
            )
        }

        if any(
            not medida.is_finite() or medida < 0
            for medida in dimensiones.values()
        ):
            raise ValidationError({
                "fuelle": "Las dimensiones de fuelle no pueden ser negativas."
            })

        izquierdo = dimensiones["fuelle_izquierdo"]
        derecho = dimensiones["fuelle_derecho"]
        inferior = dimensiones["fuelle_inferior"]
        superior = dimensiones["fuelle_superior"]

        if izquierdo + derecho >= ancho:
            raise ValidationError({
                "fuelle": "La suma de los fuelles laterales debe ser menor que el ancho desdoblado."
            })

        if inferior + superior >= largo:
            raise ValidationError({
                "fuelle": "La suma de los fuelles superior e inferior debe ser menor que el largo desdoblado."
            })

    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({
            "dimensiones": "El ancho y largo desdoblados deben ser números mayores que cero."
        })

    datos["ancho_desdoblado"] = ancho
    datos["largo_desdoblado"] = largo

    datos["ancho_doblado"] = (
        ancho - izquierdo - derecho
    ).quantize(Decimal("0.01"))

    datos["largo_doblado"] = (
        largo - inferior - superior
    ).quantize(Decimal("0.01"))

    return datos


def normalizar_y_calcular_ancho_doblado(datos):
    """
    Mantiene compatibilidad con los servicios que utilizan
    la función anterior.
    """
    datos = dict(datos)

    # Los consumidores antiguos solo necesitan calcular el ancho.
    ancho = datos.get("ancho_desdoblado")

    if ancho in (None, ""):
        raise ValidationError({
            "ancho_desdoblado": "El ancho desdoblado es obligatorio."
        })

    try:
        ancho = Decimal(str(ancho))

        if not ancho.is_finite() or ancho <= 0:
            raise InvalidOperation

        fuelle = datos.get("fuelle", False)

        if isinstance(fuelle, str):
            fuelle = fuelle.strip().casefold() in {
                "1", "true", "yes", "si", "sí"
            }

        izquierdo = Decimal(str(
            (datos.get("fuelle_izquierdo") if fuelle else None) or 0
        ))
        derecho = Decimal(str(
            (datos.get("fuelle_derecho") if fuelle else None) or 0
        ))

        if izquierdo < 0 or derecho < 0:
            raise ValidationError({
                "fuelle": "Las dimensiones de fuelle no pueden ser negativas."
            })

        if izquierdo + derecho >= ancho:
            raise ValidationError({
                "fuelle": "La suma de los fuelles debe ser menor que el ancho desdoblado."
            })

    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({
            "ancho_desdoblado": "El ancho desdoblado debe ser un número mayor que cero."
        })

    datos["ancho_doblado"] = (ancho - izquierdo - derecho).quantize(
        Decimal("0.01")
    )

    return datos


def normalizar_y_calcular_dimensiones_bobina(datos):
    """Validate developed roll dimensions and derive folded width and length."""
    datos = dict(datos)
    ancho = datos.get("ancho_desdoblado", datos.get("ancho"))
    largo = datos.get("largo_desdoblado")

    if ancho in (None, ""):
        raise ValidationError({"ancho": "El ancho desdoblado de la bobina es obligatorio."})

    try:
        ancho = Decimal(str(ancho))
        if not ancho.is_finite() or ancho <= 0:
            raise InvalidOperation

        izquierdo = Decimal(str(datos.get("fuelle_izquierdo") or 0))
        derecho = Decimal(str(datos.get("fuelle_derecho") or 0))
        superior = Decimal(str(datos.get("fuelle_superior") or 0))
        inferior = Decimal(str(datos.get("fuelle_inferior") or 0))

        if any(not medida.is_finite() or medida < 0 for medida in (izquierdo, derecho, superior, inferior)):
            raise ValidationError({"fuelle": "Las dimensiones de fuelle no pueden ser negativas."})

        if izquierdo + derecho > ancho:
            raise ValidationError({"fuelle": "La suma de los fuelles no puede superar el ancho desdoblado."})

    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({"ancho": "El ancho desdoblado debe ser un número mayor que cero."})
    except ValidationError:
        raise

    datos["ancho_desdoblado"] = ancho
    datos["ancho_doblado"] = (ancho - izquierdo - derecho).quantize(Decimal("0.01"))

    if largo in (None, ""):
        if superior or inferior:
            raise ValidationError({"largo_desdoblado": "El largo desdoblado es obligatorio cuando se especifican fuelles superior o inferior."})
        datos["largo_desdoblado"] = None
        datos["largo_doblado"] = None
        return datos

    try:
        largo = Decimal(str(largo))
        if not largo.is_finite() or largo <= 0:
            raise InvalidOperation

        if superior + inferior > largo:
            raise ValidationError({"fuelle": "La suma de los fuelles no puede superar el largo desdoblado."})

    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({"largo_desdoblado": "El largo desdoblado debe ser un número mayor que cero."})
    except ValidationError:
        raise

    datos["largo_desdoblado"] = largo
    datos["largo_doblado"] = (largo - superior - inferior).quantize(Decimal("0.01"))

    return datos


def dimension_para_maquinaria(especificacion, doblada, desdoblada):
    """Prefer folded dimensions for machine-capacity checks."""
    valor = getattr(especificacion, doblada, None)
    return valor if valor not in (None, "") else getattr(especificacion, desdoblada, None)
