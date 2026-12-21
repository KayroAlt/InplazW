"""
Su responsabilidad es responder preguntas como:
¿El material es compatible?
¿El ancho está dentro del rango?
¿El micraje está dentro del rango?
¿La cantidad de capas es compatible?
¿El fuelle está dentro de la capacidad?
"""
from decimal import Decimal

def _resultado(
    criterio,
    cumple,
    valor_solicitado,
    valor_capacidad,
    mensaje,
    estado=None,
):
    resultado = {
        "criterio": criterio,
        "cumple": cumple,
        "valor_solicitado": valor_solicitado,
        "valor_capacidad": valor_capacidad,
        "mensaje": mensaje,
    }

    if estado is not None:
        resultado["estado"] = estado

    return resultado




def validar_material(especificacion, capacidad):
    material = getattr(especificacion, "material", None)
    material_capacidad = getattr(capacidad, "material", None)

    # Si no se seleccionó material, queda pendiente.
    if not material:
        return _resultado(
            criterio="material",
            cumple=None,
            valor_solicitado=None,
            valor_capacidad=material_capacidad,
            mensaje="Selecciona un material para evaluar su compatibilidad.",
            estado="pendiente",
        )

    # Normalizar espacios y mayúsculas antes de comparar.
    material_normalizado = str(material).strip().upper()
    capacidad_normalizada = (
        str(material_capacidad).strip().upper()
        if material_capacidad is not None
        else ""
    )

    cumple = material_normalizado == capacidad_normalizada

    return _resultado(
        criterio="material",
        cumple=cumple,
        valor_solicitado=material_normalizado,
        valor_capacidad=material_capacidad,
        mensaje=(
            "El material es compatible con la máquina."
            if cumple
            else "El material no es compatible con la máquina."
        ),
        estado="evaluado",
    )




def validar_ancho(especificacion_bolsa, capacidad):
    from apps.productos.services.bolsa_dimensions import dimension_para_maquinaria
    ancho = dimension_para_maquinaria(especificacion_bolsa, "ancho_doblado", "ancho_desdoblado")

    ancho_min = capacidad.ancho_min
    ancho_max = capacidad.ancho_max

    rango_capacidad = {
        "min": ancho_min,
        "max": ancho_max,
    }

    # Si aún no se ingresó el ancho, queda pendiente.
    if ancho is None or ancho == "":
        return _resultado(
            criterio="ancho",
            cumple=None,
            valor_solicitado=None,
            valor_capacidad=rango_capacidad,
            mensaje="Ingresa el ancho de la bolsa para evaluar la compatibilidad.",
            estado="pendiente",
        )

    ancho = Decimal(str(ancho))

    cumple = ancho_min <= ancho <= ancho_max

    return _resultado(
        criterio="ancho",
        cumple=cumple,
        valor_solicitado=ancho,
        valor_capacidad=rango_capacidad,
        mensaje=(
            "El ancho está dentro del rango permitido por la máquina."
            if cumple
            else (
                f"El ancho solicitado ({ancho}) está fuera del rango "
                f"permitido ({ancho_min}–{ancho_max})."
            )
        ),
        estado="evaluado",
    )




def validar_micraje(especificacion, capacidad):
    micraje = getattr(especificacion, "micraje", None)

    rango_capacidad = {
        "min": capacidad.micronaje_min,
        "max": capacidad.micronaje_max,
    }

    # Si aún no se ingresó el micronaje, queda pendiente.
    if micraje is None or micraje == "":
        return _resultado(
            criterio="micronaje",
            cumple=None,
            valor_solicitado=None,
            valor_capacidad=rango_capacidad,
            mensaje="Ingresa el micronaje para evaluar la compatibilidad.",
            estado="pendiente",
        )

    micraje = Decimal(str(micraje))

    cumple = (
        capacidad.micronaje_min <= micraje
        and micraje <= capacidad.micronaje_max
    )

    return _resultado(
        criterio="micronaje",
        cumple=cumple,
        valor_solicitado=micraje,
        valor_capacidad=rango_capacidad,
        mensaje=(
            "El micronaje está dentro del rango permitido por la máquina."
            if cumple
            else (
                f"El micronaje solicitado ({micraje} µm) está fuera "
                f"del rango permitido ({capacidad.micronaje_min}–"
                f"{capacidad.micronaje_max} µm)."
            )
        ),
        estado="evaluado",
    )


def validar_capas(especificacion, capacidad):
    mapa_capas = {
        "monocapa": 1,
        "bicapa": 2,
        "tricapa": 3,
    }

    capas_solicitadas = getattr(especificacion, "capas", None)

    # Si todavía no se seleccionaron las capas, queda pendiente.
    if not capas_solicitadas:
        return _resultado(
            criterio="capas",
            cumple=None,
            valor_solicitado=None,
            valor_capacidad=capacidad.capas,
            mensaje="Selecciona la cantidad de capas para evaluar la compatibilidad.",
            estado="pendiente",
        )

    cantidad_capas = mapa_capas.get(capas_solicitadas)

    # El valor ingresado no corresponde a una opción reconocida.
    if cantidad_capas is None:
        return _resultado(
            criterio="capas",
            cumple=False,
            valor_solicitado=capas_solicitadas,
            valor_capacidad=capacidad.capas,
            mensaje="La cantidad de capas solicitada no es válida.",
            estado="evaluado",
        )

    cumple = cantidad_capas <= capacidad.capas

    return _resultado(
        criterio="capas",
        cumple=cumple,
        valor_solicitado=capas_solicitadas,
        valor_capacidad=capacidad.capas,
        mensaje=(
            "La cantidad de capas es compatible con la máquina."
            if cumple
            else (
                f"El producto requiere {cantidad_capas} capas, "
                f"pero la máquina admite hasta {capacidad.capas}."
            )
        ),
        estado="evaluado",
    )



def validar_fuelle(especificacion_bolsa, capacidad):
    # Si todavía no existe la especificación de la bolsa,
    # no podemos determinar si requiere fuelle.
    if especificacion_bolsa is None:
        return _resultado(
            criterio="fuelle",
            cumple=None,
            valor_solicitado=None,
            valor_capacidad={
                "min": capacidad.fuelle_minimo,
                "max": capacidad.fuelle_maximo,
            },
            mensaje="Pendiente: falta la especificación de la bolsa.",
            estado="pendiente",
        )

    fuelle = getattr(especificacion_bolsa, "fuelle", None)

    # Si aún no se indicó si requiere fuelle, queda pendiente.
    if fuelle is None or fuelle == "":
        return _resultado(
            criterio="fuelle",
            cumple=None,
            valor_solicitado=None,
            valor_capacidad={
                "min": capacidad.fuelle_minimo,
                "max": capacidad.fuelle_maximo,
            },
            mensaje="Indica si la bolsa requiere fuelle.",
            estado="pendiente",
        )

    # Si no requiere fuelle, este criterio se cumple.
    if not fuelle:
        return _resultado(
            criterio="fuelle",
            cumple=True,
            valor_solicitado=False,
            valor_capacidad={
                "min": capacidad.fuelle_minimo,
                "max": capacidad.fuelle_maximo,
            },
            mensaje="El producto no requiere fuelle.",
            estado="evaluado",
        )

    dimensiones = [
        getattr(especificacion_bolsa, "fuelle_izquierdo", None),
        getattr(especificacion_bolsa, "fuelle_derecho", None),
        getattr(especificacion_bolsa, "fuelle_inferior", None),
        getattr(especificacion_bolsa, "fuelle_superior", None),
    ]

    dimensiones_validas = [
        Decimal(str(d))
        for d in dimensiones
        if d is not None and d != "" and Decimal(str(d)) > 0
    ]

    fuelle_min = capacidad.fuelle_minimo
    fuelle_max = capacidad.fuelle_maximo

    rango_capacidad = {
        "min": fuelle_min,
        "max": fuelle_max,
    }

    # Requiere fuelle, pero todavía no se ingresaron dimensiones.
    if not dimensiones_validas:
        return _resultado(
            criterio="fuelle",
            cumple=None,
            valor_solicitado=None,
            valor_capacidad=rango_capacidad,
            mensaje="Ingresa al menos una dimensión del fuelle.",
            estado="pendiente",
        )

    # Si la máquina no tiene configurado el rango, no se puede evaluar.
    if fuelle_min is None or fuelle_max is None:
        return _resultado(
            criterio="fuelle",
            cumple=None,
            valor_solicitado=dimensiones_validas,
            valor_capacidad=rango_capacidad,
            mensaje="No se puede evaluar: la máquina no tiene definido un rango de fuelle.",
            estado="pendiente",
        )

    cumple = all(
        fuelle_min <= dimension <= fuelle_max
        for dimension in dimensiones_validas
    )

    return _resultado(
        criterio="fuelle",
        cumple=cumple,
        valor_solicitado=dimensiones_validas,
        valor_capacidad=rango_capacidad,
        mensaje=(
            "Las dimensiones del fuelle son compatibles con la máquina."
            if cumple
            else "Una o más dimensiones del fuelle están fuera del rango permitido."
        ),
        estado="evaluado",
    )
