from apps.viabilidad.services.dimensiones_producto_service import (
    obtener_ancho_bobina_intermedia,
)

from .extrusion_rules import _resultado

def validar_ancho(especificacion_bolsa, capacidad):
    """
    Valida que el ancho de la bobina intermedia
    esté dentro del rango permitido por la capacidad
    flexográfica.
    """

    ancho = obtener_ancho_bobina_intermedia(
        especificacion_bolsa
    )

    if ancho is None:
        return {
            "criterio": "ancho_bobina",
            "cumple": False,
            "valor_solicitado": None,
            "valor_capacidad": {
                "min": capacidad.ancho_min,
                "max": capacidad.ancho_max,
            },
            "mensaje": (
                "No se pudo determinar el ancho "
                "de la bobina intermedia."
            ),
        }

    cumple = (
        capacidad.ancho_min
        <= ancho
        <= capacidad.ancho_max
    )

    return {
        "criterio": "ancho_bobina",
        "cumple": cumple,
        "valor_solicitado": ancho,
        "valor_capacidad": {
            "min": capacidad.ancho_min,
            "max": capacidad.ancho_max,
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



def validar_colores(especificacion, capacidad):
    """
    Valida que la cantidad total de colores solicitada por pasada
    esté dentro del rango permitido por la máquina flexográfica.

    - Una cara: utiliza los colores de la cara A.
    - Dos caras: suma los colores de las caras A y B.
    """

    if not especificacion.impresion:
        return _resultado(
            criterio="colores",
            cumple=True,
            valor_solicitado=None,
            valor_capacidad={
                "min": capacidad.colores_min,
                "max": capacidad.colores_max,
            },
            mensaje="El producto no requiere impresión.",
        )

    cara = (
        getattr(especificacion, "cara_impresion", None) or ""
    ).strip().lower()

    colores_a = getattr(especificacion, "colores_cara_a", None)
    colores_b = getattr(especificacion, "colores_cara_b", None)

    if cara == "una_cara":
        if colores_a is None:
            return _resultado(
                criterio="colores",
                cumple=False,
                valor_solicitado=None,
                valor_capacidad={
                    "min": capacidad.colores_min,
                    "max": capacidad.colores_max,
                },
                mensaje="Indica la cantidad de colores de la cara A.",
            )

        total_colores = colores_a

    elif cara == "dos_caras":
        if colores_a is None or colores_b is None:
            return _resultado(
                criterio="colores",
                cumple=False,
                valor_solicitado={
                    "cara_a": colores_a,
                    "cara_b": colores_b,
                },
                valor_capacidad={
                    "min": capacidad.colores_min,
                    "max": capacidad.colores_max,
                },
                mensaje="Indica la cantidad de colores de ambas caras.",
            )

        total_colores = colores_a + colores_b

    else:
        return _resultado(
            criterio="colores",
            cumple=False,
            valor_solicitado=None,
            valor_capacidad={
                "min": capacidad.colores_min,
                "max": capacidad.colores_max,
            },
            mensaje="No se puede evaluar los colores sin especificar las caras de impresión.",
        )

    cumple = (
        capacidad.colores_min
        <= total_colores
        <= capacidad.colores_max
    )

    return _resultado(
        criterio="colores",
        cumple=cumple,
        valor_solicitado=total_colores,
        valor_capacidad={
            "min": capacidad.colores_min,
            "max": capacidad.colores_max,
        },
        mensaje=(
            f"El total de {total_colores} colores por pasada está dentro del rango permitido."
            if cumple
            else f"El total de {total_colores} colores por pasada está fuera del rango permitido."
        ),
    )


def validar_cara_impresion(especificacion, capacidad):
    """
    Valida la cara o caras donde se requiere impresión cuando el producto requiere impresión.
    """

    # Machine capabilities store the printable sides; requests now store the
    # requested number of sides.
    capacidades = {
        "una_cara": capacidad.puede_anverso or capacidad.puede_reverso,
        "dos_caras": capacidad.puede_ambas_caras,
    }
    # Si no requiere impresión, este criterio no aplica. 
    if not especificacion.impresion:
        return _resultado(
            criterio="cara_impresion",
            cumple=True,
            valor_solicitado=None,
            valor_capacidad=capacidades,
            mensaje="El producto no requiere impresión.",
        )
    
    cara = (especificacion.cara_impresion or "").strip().lower()
    caras_legacy = {
        "anverso": capacidad.puede_anverso,
        "reverso": capacidad.puede_reverso,
        "ambas": capacidad.puede_ambas_caras,
    }

    #Requiere impresión, pero falta indicar cara.
    if not cara:
        return _resultado(
            criterio="cara_impresion",
            cumple=False,
            valor_solicitado=None,
            valor_capacidad=capacidades,
            mensaje="El producto requiere impresión, pero no se especificó la cara"
        )

    cumple = capacidades.get(cara, caras_legacy.get(cara, False))

    return _resultado(
            criterio="cara_impresion",
            cumple=cumple,
            valor_solicitado=cara,
            valor_capacidad=capacidades,
            mensaje=(
                "La cara de impresión es compatible con la máquina."
                if cumple
                else "La cara de impresión no es compatible con la máquina."
            ),
        )

def validar_tratamiento_impresion(
    especificacion,
    capacidad,
):
    """
    Valida el tratamiento de impresión solicitado.
    """

    tratamiento = especificacion.tratamiento_impresion

    if tratamiento == "degradado":
        cumple = capacidad.puede_degradado

    elif tratamiento == "trameado":
        cumple = capacidad.puede_trameado

    else:
        cumple = True

    return {
        "criterio": "tratamiento_impresion",
        "cumple": cumple,
        "valor_solicitado": tratamiento,
        "valor_capacidad": {
            "puede_degradado": capacidad.puede_degradado,
            "puede_trameado": capacidad.puede_trameado,
        },
        "mensaje": (
            "El tratamiento de impresión es compatible."
            if cumple
            else "El tratamiento de impresión no es compatible con la máquina."
        ),
    }


def validar_cliche(
    especificacion,
    cliches,
):
    """
    Valida que exista un cliché activo asociado
    al diseño solicitado.
    """

    diseno = getattr(especificacion,"diseno",None,)

    if not diseno:
        cumple = False
    else:
        cumple = cliches.filter(
            diseno=diseno,
            estado="activo",
        ).exists()

    return {
        "criterio": "cliche",
        "cumple": cumple,
        "valor_solicitado": (
            diseno.id
            if diseno
            else None
        ),
        "valor_capacidad": (
            "cliché activo disponible"
        ),
        "mensaje": (
            "Existe un cliché activo para el diseño solicitado."
            if cumple
            else "No existe un cliché activo para el diseño solicitado."
        ),
    }


def validar_rodillo(
    capacidad,
    rodillos,
):
    """
    Valida que exista al menos un rodillo disponible
    asociado a la capacidad flexográfica.
    """

    cumple = rodillos.filter(
        capacidad_flexografia=capacidad,
        estado="disponible",
    ).exists()

    return {
        "criterio": "rodillo",
        "cumple": cumple,
        "valor_solicitado": "rodillo requerido",
        "valor_capacidad": "rodillo disponible",
        "mensaje": (
            "Existe un rodillo disponible para la máquina."
            if cumple
            else "No existe un rodillo disponible para la máquina."
        ),
    }
