from django.utils import timezone
from decimal import Decimal
from apps.recursos.models import (
    CapacidadConfeccion,
    Equipo,
)
from apps.viabilidad.models import (
    ResultadoViabilidad,
)
from apps.viabilidad.rules.confeccion_rules import (
    validar_material,
    validar_ancho_bobina,
    validar_tipo_sello,
    validar_tipo_troquel,
    validar_acabado_especial,
    validar_ancho_producto,
    validar_largo_producto,
    validar_fuelle_producto,
)
from apps.viabilidad.services.dimensiones_producto_service import (
    obtener_ancho_bobina_intermedia,
)


def _criterio_pendiente(criterio, valor_capacidad, mensaje):
    return {
        "criterio": criterio,
        "cumple": None,
        "valor_solicitado": None,
        "valor_capacidad": valor_capacidad,
        "mensaje": mensaje,
        "estado": "pendiente",
    }


def evaluar_maquina_confeccion_previa(especificacion, especificacion_bolsa, capacidad):
    """Preview-only wrapper that treats absent required inputs as pending."""
    equipo = capacidad.maquinaria.equipo
    nombre_equipo = (equipo.nombre or "").strip().casefold()
    es_troqueladora = nombre_equipo == "troqueladora"
    material = getattr(especificacion, "material", None)
    resultados = [
        validar_material(especificacion, capacidad)
        if material
        else _criterio_pendiente(
            "material", capacidad.materiales,
            "Selecciona un material para evaluar su compatibilidad.",
        )
    ]

    fuelle = getattr(especificacion_bolsa, "fuelle", None)
    ancho_bobina = obtener_ancho_bobina_intermedia(especificacion_bolsa)
    if fuelle is None or ancho_bobina is None:
        resultados.append(_criterio_pendiente(
            "ancho_bobina",
            {"min": capacidad.bobina_ancho_min, "max": capacidad.bobina_ancho_max},
            "Completa el ancho y si la bolsa lleva fuelle para determinar el ancho de bobina.",
        ))
    else:
        resultados.append(validar_ancho_bobina(especificacion_bolsa, capacidad))

    
    # La Troqueladora no requiere validar el tipo de sello.
    if not es_troqueladora:
        tipo_sello = getattr(especificacion_bolsa, "tipo_sello", None)

        resultados.append(
            validar_tipo_sello(especificacion_bolsa, capacidad)
            if tipo_sello
            else _criterio_pendiente(
                "tipo_sello",
                capacidad.tipo_sello,
                "Indica el tipo de sello para evaluar la compatibilidad.",
            )
        )

    tipo_troquel = getattr(
    especificacion_bolsa,
    "tipo_troquel",
    None,
)

    resultados.append(
        validar_tipo_troquel(especificacion_bolsa, capacidad)
        if tipo_troquel
        else _criterio_pendiente(
            "tipo_troquel",
            capacidad.tipo_troquel,
            "Indica el tipo de troquel para evaluar la compatibilidad.",
        )
    )
    #resultados.append(validar_acabado_especial(especificacion_bolsa, capacidad))

    from apps.productos.services.bolsa_dimensions import dimension_para_maquinaria
    ancho_producto = dimension_para_maquinaria(especificacion_bolsa, "ancho_doblado", "ancho_desdoblado")
    if (
        ancho_producto is None
        and capacidad.producto_ancho_min is not None
        and capacidad.producto_ancho_max is not None
    ):
        resultados.append(_criterio_pendiente(
            "ancho_producto",
            {"min": capacidad.producto_ancho_min, "max": capacidad.producto_ancho_max},
            "Ingresa el ancho del producto para evaluar el rango de la máquina.",
        ))
    else:
        resultados.append(validar_ancho_producto(especificacion_bolsa, capacidad))

    largo_producto = dimension_para_maquinaria(especificacion_bolsa, "largo_doblado", "largo_desdoblado")

    if largo_producto is None or largo_producto == "" or largo_producto == 0:
        resultados.append(_criterio_pendiente(
            "largo_producto",
            {"min": capacidad.largo_min, "max": capacidad.largo_max},
            "Ingresa el largo del producto para evaluar el rango de la máquina.",
        ))
    else:
        resultados.append(
            validar_largo_producto(especificacion_bolsa, capacidad)
        )

    dimensiones_fuelle = [
        getattr(especificacion_bolsa, nombre, None)
        for nombre in (
            "fuelle_izquierdo", "fuelle_derecho", "fuelle_inferior", "fuelle_superior"
        )
    ]
    if fuelle is None or (fuelle and not any(v not in (None, "") for v in dimensiones_fuelle)):
        resultados.append(_criterio_pendiente(
            "fuelle_producto",
            {"min": capacidad.fuelle_min, "max": capacidad.fuelle_max},
            "Indica si lleva fuelle y, cuando corresponda, sus dimensiones.",
        ))
    else:
        resultados.append(validar_fuelle_producto(especificacion_bolsa, capacidad))

    for resultado in resultados:
        resultado.setdefault("estado", "evaluado")

    incompatibles = [r for r in resultados if r["cumple"] is False]
    pendientes = [r for r in resultados if r.get("estado") == "pendiente"]
    if incompatibles:
        estado = "no_viable"
        cumple = False
    elif pendientes:
        estado = "pendiente"
        cumple = None
    else:
        estado = "viable"
        cumple = True

    equipo = capacidad.maquinaria.equipo
    return {
        "resultado": estado,
        "cumple": cumple,
        "disponibilidad": equipo.estado,
        "criterios": resultados,
        "observaciones": (
            "La máquina cumple todos los criterios de confección."
            if estado == "viable"
            else "La máquina no cumple uno o más criterios de confección."
            if estado == "no_viable"
            else "La evaluación está pendiente de completar datos."
        ),
    }



def evaluar_maquina_confeccion(
    especificacion,
    especificacion_bolsa,
    capacidad,
):
    """
    Evalúa una máquina de confección contra una especificación
    de producto solicitada.
    """

    equipo = capacidad.maquinaria.equipo
    nombre_equipo = (equipo.nombre or "").strip().casefold()
    es_troqueladora = nombre_equipo == "troqueladora"

    resultados = [
        validar_material(especificacion, capacidad),
        validar_ancho_bobina(especificacion_bolsa, capacidad),
    ]

    # La Troqueladora no necesita validar el tipo de sello.
    if not es_troqueladora:
        resultados.append(
            validar_tipo_sello(especificacion_bolsa, capacidad)
        )

    resultados.extend([
        validar_tipo_troquel(especificacion_bolsa, capacidad),
        #validar_acabado_especial(especificacion_bolsa, capacidad),
        validar_ancho_producto(especificacion_bolsa, capacidad),
        validar_largo_producto(especificacion_bolsa, capacidad),
        validar_fuelle_producto(especificacion_bolsa, capacidad),
    ])

    cumple_todo = all(
        resultado["cumple"]
        for resultado in resultados
    )

    return {
        "resultado": "viable" if cumple_todo else "no_viable",
        "cumple": cumple_todo,
        "disponibilidad": equipo.estado,
        "criterios": resultados,
        "observaciones": (
            "La máquina cumple todos los criterios de confección."
            if cumple_todo
            else "La máquina no cumple uno o más criterios de confección."
        ),
    }




def evaluar_confeccion(
    especificacion,
    especificacion_bolsa,
    previsualizacion=False,
):
    """
    Evalúa las capacidades de confección compatibles
    con el material solicitado.
    """

    capacidades = (
        CapacidadConfeccion.objects
        .select_related("maquinaria__equipo")
    )

    material = (getattr(especificacion, "material", None) or "").strip().upper()

    if material:
        capacidades = capacidades.filter(materiales__contains=[material])
    elif not previsualizacion:
        return []

    resultados = []

    for capacidad in capacidades:
        evaluador = (
            evaluar_maquina_confeccion_previa
            if previsualizacion
            else evaluar_maquina_confeccion
        )

        resultado = evaluador(
            especificacion=especificacion,
            especificacion_bolsa=especificacion_bolsa,
            capacidad=capacidad,
        )

        resultados.append({
            "capacidad_id": capacidad.id,
            "maquinaria_id": capacidad.maquinaria.id,
            "equipo_id": capacidad.maquinaria.equipo.id,
            "equipo": capacidad.maquinaria.equipo.nombre,
            **resultado,
        })

    return resultados



def convertir_a_json(valor):
    """
    Convierte valores Decimal a float para poder
    almacenarlos correctamente en JSONField.
    """

    if isinstance(valor, Decimal):
        return float(valor)

    if isinstance(valor, dict):
        return {
            clave: convertir_a_json(valor)
            for clave, valor in valor.items()
        }

    if isinstance(valor, list):
        return [
            convertir_a_json(item)
            for item in valor
        ]

    return valor


def consolidar_resultados_confeccion(resultados, previsualizacion=False):
    """
    Consolida los resultados obtenidos de las máquinas
    de confección.

    No guarda información en la base de datos.
    """

    maquinas_viables = []
    maquinas_no_viables = []
    maquinas_no_disponibles = []
    maquinas_pendientes = []

    for resultado in resultados:

        if resultado["disponibilidad"] != "operativo":
            maquinas_no_disponibles.append(resultado)
            continue

        if resultado["cumple"]:
            maquinas_viables.append(resultado)
        elif previsualizacion and resultado.get("resultado") == "pendiente":
            maquinas_pendientes.append(resultado)
        else:
            maquinas_no_viables.append(resultado)

    consolidado = {
        "viable": len(maquinas_viables) > 0,
        "cantidad_viables": len(maquinas_viables),
        "maquinas_viables": maquinas_viables,
        "maquinas_no_viables": maquinas_no_viables,
        "maquinas_no_disponibles": maquinas_no_disponibles,
    }
    if previsualizacion:
        consolidado.update({
            "estado": (
                "viable" if maquinas_viables
                else "no_viable" if maquinas_no_viables and not maquinas_pendientes
                else "pendiente"
            ),
            "cantidad_no_viables": len(maquinas_no_viables),
            "cantidad_pendientes": len(maquinas_pendientes),
            "maquinas_pendientes": maquinas_pendientes,
        })
    return consolidado


def seleccionar_alternativa_confeccion(resultados):
    """
    Selecciona una máquina recomendada entre las alternativas
    técnicamente viables y operativas.

    Reglas:
    - 0 máquinas viables → no hay alternativa.
    - 1 máquina viable → se recomienda automáticamente.
    - 2 o más máquinas viables → se recomienda la primera
      y las demás quedan como alternativas.

    No guarda información en la base de datos.
    """

    maquinas_viables = [
        resultado
        for resultado in resultados
        if resultado["resultado"] == "viable"
        and resultado["disponibilidad"] == "operativo"
    ]

    if not maquinas_viables:
        return {
            "hay_alternativa": False,
            "recomendada": None,
            "alternativas": [],
            "requiere_seleccion_usuario": False,
        }

    # La primera máquina viable se propone como recomendada.
    recomendada = maquinas_viables[0]

    # Las demás máquinas viables quedan como alternativas.
    alternativas = maquinas_viables[1:]

    return {
        "hay_alternativa": True,
        "recomendada": recomendada,
        "alternativas": alternativas,
        "requiere_seleccion_usuario": False,
    }


def calcular_puntaje_confeccion(resultado):
    """
    Calcula el puntaje de viabilidad de una máquina
    a partir de los criterios evaluados.
    """

    criterios = resultado.get("criterios", [])

    if not criterios:
        return 0

    criterios_cumplidos = sum(
        1
        for criterio in criterios
        if criterio["cumple"]
    )

    total_criterios = len(criterios)

    puntaje = (
        criterios_cumplidos / total_criterios
    ) * 100

    return round(puntaje, 2)


def preparar_resultado_viabilidad_confeccion(
    resultado,
    es_recomendada=False,
):
    """
    Prepara el resultado de una máquina de confección
    para posteriormente crear un ResultadoViabilidad.
    """

    puntaje = calcular_puntaje_confeccion(resultado)

    criterios = resultado.get("criterios", [])

    return {
        "equipo": resultado["equipo"],
        "resultado": resultado["resultado"],
        "puntaje_viabilidad": puntaje,
        "criterios_evaluados": convertir_a_json(
            criterios
        ),
        "es_recomendada": es_recomendada,
        "requiere_adaptacion": False,
        "adaptacion_propuesta": "",
        "observacion": resultado["observaciones"],
    }


def guardar_resultados_viabilidad_confeccion(
    resultados,
    evaluacion_proceso,
):
    """
    Guarda o actualiza los resultados de confección
    asociados a una EvaluacionProceso.

    Para una misma evaluación y equipo:
    - crea el resultado si no existe;
    - actualiza el resultado si ya existe.

    Evita duplicados al repetir una evaluación.
    """

    seleccion = seleccionar_alternativa_confeccion(
        resultados
    )

    recomendada = seleccion["recomendada"]

    resultados_guardados = []

    for resultado in resultados:

        equipo = Equipo.objects.get(
            id=resultado["equipo_id"]
        )

        es_recomendada = (
            recomendada is not None
            and resultado["equipo"]
            == recomendada["equipo"]
        )

        resultado_preparado = (
            preparar_resultado_viabilidad_confeccion(
                resultado,
                es_recomendada=es_recomendada,
            )
        )

        resultado_viabilidad, creado = (
            ResultadoViabilidad.objects.update_or_create(
                evaluacion_proceso=evaluacion_proceso,
                equipo=equipo,
                defaults={
                    "usuario": evaluacion_proceso.usuario,
                    "resultado": (
                        resultado_preparado[
                            "resultado"
                        ]
                    ),
                    "puntaje_viabilidad": (
                        resultado_preparado[
                            "puntaje_viabilidad"
                        ]
                    ),
                    "criterios_evaluados": (
                        resultado_preparado[
                            "criterios_evaluados"
                        ]
                    ),
                    "es_recomendada": (
                        resultado_preparado[
                            "es_recomendada"
                        ]
                    ),
                    "requiere_adaptacion": (
                        resultado_preparado[
                            "requiere_adaptacion"
                        ]
                    ),
                    "adaptacion_propuesta": (
                        resultado_preparado[
                            "adaptacion_propuesta"
                        ]
                    ),
                    "observacion": (
                        resultado_preparado[
                            "observacion"
                        ]
                    ),
                    "fecha_evaluacion": timezone.now(),
                },
            )
        )

        resultados_guardados.append(
            {
                "objeto": resultado_viabilidad,
                "creado": creado,
            }
        )

    return resultados_guardados


def evaluar_confeccion_completa(
    especificacion,
    especificacion_bolsa,
    previsualizacion=False,
):
    """
    Ejecuta el flujo completo de viabilidad de confección.

    Flujo:
    1. Evalúa las capacidades de las máquinas.
    2. Consolida los resultados.
    3. Selecciona la alternativa recomendada.
    4. Calcula el puntaje.
    5. Prepara los resultados para persistencia.

    No guarda información en la base de datos.
    """

    resultados = evaluar_confeccion(
        especificacion=especificacion,
        especificacion_bolsa=especificacion_bolsa,
        previsualizacion=previsualizacion,
    )

    consolidado = consolidar_resultados_confeccion(
        resultados,
        previsualizacion=previsualizacion,
    )

    seleccion = seleccionar_alternativa_confeccion(
        resultados
    )

    resultados_preparados = []

    recomendada = seleccion["recomendada"]

    for resultado in resultados:

        es_recomendada = (
            recomendada is not None
            and resultado["equipo"]
            == recomendada["equipo"]
        )

        resultado_preparado = (
            preparar_resultado_viabilidad_confeccion(
                resultado,
                es_recomendada=es_recomendada,
            )
        )

        resultados_preparados.append(
            resultado_preparado
        )

    respuesta = {
        "proceso": "confeccion",
        "viable": consolidado["viable"],
        "cantidad_viables": consolidado["cantidad_viables"],
        "requiere_seleccion_usuario": seleccion["requiere_seleccion_usuario"],
        # Resultados originales de las reglas
        "resultados_evaluacion": resultados,

        # Resultados preparados para ResultadoViabilidad
        "resultados": resultados_preparados,

        "recomendada": seleccion["recomendada"],
        "alternativas": seleccion["alternativas"],

        "no_viables": consolidado["maquinas_no_viables"],
        "no_disponibles": consolidado["maquinas_no_disponibles"],
    }
    if previsualizacion:
        respuesta.update({
            "estado": consolidado["estado"],
            "cantidad_no_viables": consolidado["cantidad_no_viables"],
            "cantidad_pendientes": consolidado["cantidad_pendientes"],
            "pendientes": consolidado["maquinas_pendientes"],
        })
    return respuesta
