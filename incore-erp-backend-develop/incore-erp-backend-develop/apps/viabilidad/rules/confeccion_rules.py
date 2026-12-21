from apps.viabilidad.services.dimensiones_producto_service import (
    obtener_ancho_bobina_intermedia,
)


def _normalizar_capacidades(valor):
    """Normaliza un texto o lista de capacidades separadas por comas."""
    if not valor:
        return []

    valores = [valor] if isinstance(valor, str) else valor
    resultado = []

    for elemento in valores:
        if not elemento:
            continue

        for parte in str(elemento).split(","):
            parte = parte.strip().casefold()
            if parte:
                resultado.append(parte)

    return resultado

def validar_material(especificacion, capacidad):
    """
    RT-C-01
    Verifica que el material solicitado
    sea compatible con la máquina de confección.
    """

    material_solicitado = (especificacion.material or "").strip().upper()
    materiales_permitidos = [
        material.strip().upper()
        for material in (capacidad.materiales or [])
    ]

    cumple = material_solicitado in materiales_permitidos

    return {
        "criterio": "material",
        "cumple": cumple,
        "valor_solicitado": material_solicitado,
        "valor_capacidad": materiales_permitidos,
        "mensaje": (
            "El material es compatible con la máquina."
            if cumple
            else
            "El material solicitado no es compatible con la máquina."
        ),
    }
def validar_ancho_bobina(especificacion_bolsa, capacidad):
    """
    RT-C-07
    Valida que el ancho de la bobina de entrada
    esté dentro del rango aceptado por la máquina.
    """

    ancho_bobina = obtener_ancho_bobina_intermedia(
        especificacion_bolsa
    )
    if ancho_bobina is None:
        return {
            "criterio": "ancho_bobina",
            "cumple": False,
            "valor_solicitado": None,
            "valor_capacidad": {
                "min": capacidad.bobina_ancho_min,
                "max": capacidad.bobina_ancho_max,
            },
            "mensaje":(
                "No se puedo determina el ancho de  "
                "la bobina intermedia"
            ),
        }
    
    cumple = (
        capacidad.bobina_ancho_min
        <= ancho_bobina
        <= capacidad.bobina_ancho_max
    )

    return {
        "criterio": "ancho_bobina",
        "cumple": cumple,
        "valor_solicitado": ancho_bobina,
        "valor_capacidad": {
            "min": capacidad.bobina_ancho_min,
            "max": capacidad.bobina_ancho_max,
        },
        "mensaje": (
            "El ancho de la bobina está dentro "
            "del rango permitido."
            if cumple
            else
            "El ancho de la bobina está fuera "
            "del rango permitido."
        ),
    }



def validar_tipo_sello(especificacion_bolsa, capacidad):
    """
    RT-C-02
    Verifica si el sello solicitado está admitido
    por la máquina de confección.
    """
    solicitado = (
        getattr(especificacion_bolsa, "tipo_sello", None) or ""
    ).strip().casefold()

    capacidades = _normalizar_capacidades(
        getattr(capacidad, "tipo_sello", None)
    )

    # Mantener la regla previa: "fondo y precorte" se interpreta
    # como "fondo". No se aplica a "fondo, precorte".
    capacidades = [
        "fondo" if valor == "fondo y precorte" else valor
        for valor in capacidades
    ]

    if not solicitado:
        return {
            "criterio": "tipo_sello",
            "cumple": True,
            "valor_solicitado": None,
            "valor_capacidad": capacidades,
            "mensaje": "No se especificó un tipo de sello.",
        }

    if not capacidades:
        return {
            "criterio": "tipo_sello",
            "cumple": None,
            "estado": "pendiente",
            "valor_solicitado": solicitado,
            "valor_capacidad": [],
            "mensaje": "No hay tipos de sello registrados para esta máquina.",
        }

    cumple = (
        solicitado != "ninguna"
        and solicitado != "ninguno"
        and solicitado in capacidades
    )

    return {
        "criterio": "tipo_sello",
        "cumple": cumple,
        "valor_solicitado": solicitado,
        "valor_capacidad": capacidades,
        "mensaje": (
            "El tipo de sello es compatible con la máquina."
            if cumple
            else "El tipo de sello solicitado no es compatible con la máquina."
        ),
    }


def validar_tipo_troquel(especificacion_bolsa, capacidad):
    """
    RT-C-03
    Verifica si el troquel solicitado está admitido
    por la máquina de confección.
    """
    solicitado = (
        getattr(especificacion_bolsa, "tipo_troquel", None) or ""
    ).strip().casefold()

    capacidades = _normalizar_capacidades(
        getattr(capacidad, "tipo_troquel", None)
    )

    if not solicitado:
        return {
            "criterio": "tipo_troquel",
            "cumple": True,
            "valor_solicitado": None,
            "valor_capacidad": capacidades,
            "mensaje": "No se especificó un tipo de troquel.",
        }

    if not capacidades:
        return {
            "criterio": "tipo_troquel",
            "cumple": None,
            "estado": "pendiente",
            "valor_solicitado": solicitado,
            "valor_capacidad": [],
            "mensaje": "No hay tipos de troquel registrados para esta máquina.",
        }

    cumple = (
        solicitado not in {"ninguno", "ninguna"}
        and solicitado in capacidades
    )

    return {
        "criterio": "tipo_troquel",
        "cumple": cumple,
        "valor_solicitado": solicitado,
        "valor_capacidad": capacidades,
        "mensaje": (
            "El tipo de troquel es compatible con la máquina."
            if cumple
            else "El tipo de troquel solicitado no es compatible con la máquina."
        ),
    }


def validar_acabado_especial(especificacion_bolsa, capacidad):
    """
    RT-C-04
    Verifica que todos los acabados especiales solicitados
    estén admitidos por la máquina de confección.
    """
    solicitados = _normalizar_capacidades(
        getattr(especificacion_bolsa, "acabado_especial", None)
    )

    capacidades = _normalizar_capacidades(
        getattr(capacidad, "acabado_especial", None)
    )

    valores_sin_acabado = {"no", "ninguno", "ninguna"}

    # "No" significa que no se solicita un acabado especial.
    solicitados = [
        valor for valor in solicitados
        if valor not in valores_sin_acabado
    ]

    if not solicitados:
        return {
            "criterio": "acabado_especial",
            "cumple": True,
            "valor_solicitado": None,
            "valor_capacidad": capacidades,
            "mensaje": "No se requiere acabado especial.",
        }

    # Una lista vacía indica que no hay información registrada,
    # no que la máquina sea necesariamente incompatible.
    if not capacidades:
        return {
            "criterio": "acabado_especial",
            "cumple": None,
            "estado": "pendiente",
            "valor_solicitado": sorted(set(solicitados)),
            "valor_capacidad": [],
            "mensaje": "No hay acabados especiales registrados para esta máquina.",
        }

    # Si la máquina tiene registrado explícitamente que no admite
    # acabados especiales, sí se puede determinar incompatibilidad.
    soportados = [
        valor for valor in capacidades
        if valor not in valores_sin_acabado
    ]

    if not soportados:
        cumple = False
    else:
        cumple = set(solicitados).issubset(set(soportados))

    return {
        "criterio": "acabado_especial",
        "cumple": cumple,
        "valor_solicitado": sorted(set(solicitados)),
        "valor_capacidad": capacidades,
        "mensaje": (
            "Los acabados especiales son compatibles con la máquina."
            if cumple
            else "Uno o más acabados solicitados no son compatibles con la máquina."
        ),
    }

def validar_ancho_producto(especificacion_bolsa, capacidad):
    """
    RT-C-05
    Valida que el ancho del producto terminado
    esté dentro del rango aceptado por la máquina.
    """

    from apps.productos.services.bolsa_dimensions import dimension_para_maquinaria
    ancho_producto = dimension_para_maquinaria(especificacion_bolsa, "ancho_doblado", "ancho_desdoblado")

    if capacidad.producto_ancho_min is None or capacidad.producto_ancho_max is None:
        return {
            "criterio": "ancho_producto",
            "cumple": True,
            "valor_solicitado": ancho_producto,
            "valor_capacidad": {
                "min": capacidad.producto_ancho_min,
                "max": capacidad.producto_ancho_max,
            },
            "mensaje": "La máquina no tiene restricciones de ancho de producto.",
        }

    cumple = (
        capacidad.producto_ancho_min
        <= ancho_producto
        <= capacidad.producto_ancho_max
    )

    return {
        "criterio": "ancho_producto",
        "cumple": cumple,
        "valor_solicitado": ancho_producto,
        "valor_capacidad": {
            "min": capacidad.producto_ancho_min,
            "max": capacidad.producto_ancho_max,
        },
        "mensaje": (
            "El ancho del producto está dentro del rango permitido."
            if cumple
            else "El ancho del producto está fuera del rango permitido."
        ),
    }


def validar_largo_producto(especificacion_bolsa, capacidad):
    """
    RT-C-06
    Valida que el largo del producto terminado
    esté dentro del rango aceptado por la máquina.
    """

    from apps.productos.services.bolsa_dimensions import dimension_para_maquinaria
    largo_producto = dimension_para_maquinaria(especificacion_bolsa, "largo_doblado", "largo_desdoblado")

    cumple = (
        capacidad.largo_min
        <= largo_producto
        <= capacidad.largo_max
    )

    return {
        "criterio": "largo_producto",
        "cumple": cumple,
        "valor_solicitado": largo_producto,
        "valor_capacidad": {
            "min": capacidad.largo_min,
            "max": capacidad.largo_max,
        },
        "mensaje": (
            "El largo del producto está dentro del rango permitido."
            if cumple
            else "El largo del producto está fuera del rango permitido."
        ),
    }


def validar_fuelle_producto(especificacion_bolsa, capacidad):
    """
    RT-C-08
    Verifica si el fuelle solicitado es compatible
    con la capacidad de la máquina de confección.
    """

    if not especificacion_bolsa.fuelle:
        return {
            "criterio": "fuelle_producto",
            "cumple": True,
            "valor_solicitado": False,
            "valor_capacidad": {
                "min": capacidad.fuelle_min,
                "max": capacidad.fuelle_max,
            },
            "mensaje": "El producto no requiere fuelle.",
        }

    dimensiones = [
        especificacion_bolsa.fuelle_izquierdo,
        especificacion_bolsa.fuelle_derecho,
        especificacion_bolsa.fuelle_inferior,
        especificacion_bolsa.fuelle_superior,
    ]

    dimensiones_validas = [
        dimension
        for dimension in dimensiones
        if dimension is not None
    ]

    if not dimensiones_validas:
        return {
            "criterio": "fuelle_producto",
            "cumple": False,
            "valor_solicitado": None,
            "valor_capacidad": {
                "min": capacidad.fuelle_min,
                "max": capacidad.fuelle_max,
            },
            "mensaje": "Se requiere fuelle, pero no se especificó su dimensión.",
        }

    cumple = all(
        (
            capacidad.fuelle_min is None
            or dimension >= capacidad.fuelle_min
        )
        and
        (
            capacidad.fuelle_max is None
            or dimension <= capacidad.fuelle_max
        )
        for dimension in dimensiones_validas
    )

    return {
        "criterio": "fuelle_producto",
        "cumple": cumple,
        "valor_solicitado": dimensiones_validas,
        "valor_capacidad": {
            "min": capacidad.fuelle_min,
            "max": capacidad.fuelle_max,
        },
        "mensaje": (
            "Las dimensiones del fuelle son compatibles."
            if cumple
            else "Las dimensiones del fuelle están fuera del rango permitido."
        ),
    }
