from apps.viabilidad.rules.flexografia_rules import (
    validar_ancho,
    validar_colores,
    validar_cara_impresion,
    validar_tratamiento_impresion,
    validar_rodillo,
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



def _evaluar_maquina_flexografia_previa(especificacion, especificacion_bolsa, capacidad,):
    """
    Evalúa preliminarmente una máquina flexográfica.
    Los datos incompletos quedan pendientes de completar.
    """

    from apps.recursos.models import Rodillo
    from apps.viabilidad.services.dimensiones_producto_service import (
        obtener_ancho_bobina_intermedia,
    )

    # --------------------------------------------------
    # 1. EVALUAR ANCHO DE BOBINA
    # --------------------------------------------------
    ancho = obtener_ancho_bobina_intermedia(especificacion_bolsa)

    if ancho is None:
        ancho_resultado = _criterio_pendiente(
            "ancho_bobina",
            {
                "min": capacidad.ancho_min,
                "max": capacidad.ancho_max,
            },
            "Ingresa el ancho y el tipo de bolsa para evaluar la bobina.",
        )
    else:
        ancho_resultado = validar_ancho(
            especificacion_bolsa,
            capacidad,
        )
        ancho_resultado["estado"] = "evaluado"

    # --------------------------------------------------
    # 2. DETERMINAR SI REQUIERE IMPRESIÓN
    # --------------------------------------------------
    requiere_impresion = bool(
        getattr(especificacion, "impresion", False)
    )

    cara = (
        getattr(especificacion, "cara_impresion", None) or ""
    ).strip().lower()

    # --------------------------------------------------
    # 3. EVALUAR CARAS DE IMPRESIÓN
    # --------------------------------------------------
    if requiere_impresion and not cara:
        cara_resultado = _criterio_pendiente(
            "cara_impresion",
            {
                "una_cara": (
                    capacidad.puede_anverso
                    or capacidad.puede_reverso
                ),
                "dos_caras": capacidad.puede_ambas_caras,
            },
            "El producto requiere impresión; indica si será a una o dos caras.",
        )
    else:
        cara_resultado = validar_cara_impresion(
            especificacion,
            capacidad,
        )
        cara_resultado["estado"] = "evaluado"

    # --------------------------------------------------
    # 4. EVALUAR CANTIDAD DE COLORES
    # --------------------------------------------------
    colores_a = getattr(
        especificacion,
        "colores_cara_a",
        None,
    )
    colores_b = getattr(
        especificacion,
        "colores_cara_b",
        None,
    )

    if not requiere_impresion:
        colores_resultado = validar_colores(
            especificacion,
            capacidad,
        )
        colores_resultado["estado"] = "evaluado"

    elif (
        not cara
        or colores_a is None
        or (cara == "dos_caras" and colores_b is None)
    ):
        colores_resultado = _criterio_pendiente(
            "colores",
            {
                "min": capacidad.colores_min,
                "max": capacidad.colores_max,
            },
            "Indica la cantidad de colores de las caras que se imprimirán.",
        )

    else:
        colores_resultado = validar_colores(
            especificacion,
            capacidad,
        )
        colores_resultado["estado"] = "evaluado"

    # --------------------------------------------------
    # 5. EVALUAR TRATAMIENTO DE IMPRESIÓN
    # --------------------------------------------------
    tratamiento = getattr(
        especificacion,
        "tratamiento_impresion",
        None,
    )

    if requiere_impresion and not tratamiento:
        tratamiento_resultado = _criterio_pendiente(
            "tratamiento_impresion",
            {
                "puede_degradado": capacidad.puede_degradado,
                "puede_trameado": capacidad.puede_trameado,
            },
            "Indica el tratamiento de impresión para completar la evaluación.",
        )
    else:
        tratamiento_resultado = validar_tratamiento_impresion(
            especificacion,
            capacidad,
        )
        tratamiento_resultado["estado"] = "evaluado"

    # --------------------------------------------------
    # 6. VERIFICAR DISPONIBILIDAD DE RODILLOS
    # --------------------------------------------------
    rodillo_resultado = validar_rodillo(
        capacidad,
        Rodillo.objects.filter(
            capacidad_flexografia=capacidad,
        ),
    )
    rodillo_resultado["estado"] = "evaluado"

    # --------------------------------------------------
    # 7. CONSOLIDAR CRITERIOS
    # --------------------------------------------------
    criterios = [
        ancho_resultado,
        cara_resultado,
        colores_resultado,
        tratamiento_resultado,
        rodillo_resultado,
    ]

    if any(c["cumple"] is False for c in criterios):
        estado, cumple = "no_viable", False

    elif any(
        c.get("estado") == "pendiente"
        for c in criterios
    ):
        estado, cumple = "pendiente", None

    else:
        estado, cumple = "viable", True

    equipo = capacidad.maquinaria.equipo

    return {
        "resultado": estado,
        "cumple": cumple,
        "disponibilidad": equipo.estado,
        "criterios": criterios,
        "observaciones": (
            "La máquina cumple todos los criterios de flexografía."
            if estado == "viable"
            else "La máquina no cumple uno o más criterios de flexografía."
            if estado == "no_viable"
            else "La evaluación está pendiente de completar datos."
        ),
    }


def evaluar_maquina_flexografia(
    especificacion,
    especificacion_bolsa,
    capacidad,
):
    """
    Evalúa una máquina flexográfica contra
    una especificación de producto.

    No guarda información en la base de datos.
    """

    from apps.recursos.models import Cliche, Rodillo

    rodillos = Rodillo.objects.filter(
        capacidad_flexografia=capacidad
    )

    resultados = [
        validar_ancho(
            especificacion_bolsa,
            capacidad,
        ),

        validar_colores(
            especificacion,
            capacidad,
        ),

        validar_cara_impresion(
            especificacion,
            capacidad,
        ),

        validar_tratamiento_impresion(
            especificacion,
            capacidad,
        ),

        validar_rodillo(
            capacidad,
            rodillos,
        ),
    ]

    cumple_todo = all(
        resultado["cumple"]
        for resultado in resultados
    )

    equipo = capacidad.maquinaria.equipo

    return {
        "resultado": (
            "viable"
            if cumple_todo
            else "no_viable"
        ),

        "cumple": cumple_todo,

        "disponibilidad": equipo.estado,

        "criterios": resultados,

        "observaciones": (
            "La máquina cumple todos los criterios de flexografía."
            if cumple_todo
            else "La máquina no cumple uno o más criterios de flexografía."
        ),
    }
def evaluar_flexografia(
    especificacion,
    especificacion_bolsa,
    previsualizacion=False,
):
    """
    Evalúa todas las capacidades flexográficas
    registradas en el sistema.
    """

    from apps.recursos.models import CapacidadFlexografia

    capacidades = (
        #Busca todas las capacidadFlexografia
        CapacidadFlexografia.objects
        .select_related("maquinaria__equipo")
        .filter(
            maquinaria__area_produccion__nombre="Flexografía"
        )
    )

    resultados = []

    for capacidad in capacidades:
                    #Evalua cada maquina 
        evaluador = (
            _evaluar_maquina_flexografia_previa
            if previsualizacion
            else evaluar_maquina_flexografia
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

        colores_resultado = validar_colores(
            especificacion,
            capacidad,
        )
        colores_resultado["estado"] = "evaluado"

    return resultados

#Esta función recibe los resultados de evaular_flexografia()
#Ademas determina si existe al menos una maquina viable
def consolidar_resultados_flexografia(resultados, previsualizacion=False):
    """
    Consolida los resultados de las máquinas flexográficas.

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

#Esta funcion de las maquinas visibles F1, F2, F3 selecciona 
#Recomendad --> primera viable
#Alternativas --> Restantes
def seleccionar_alternativa_flexografia(resultados):
    """
    Selecciona una máquina flexográfica recomendada
    entre las alternativas técnicamente viables y operativas.

    No guarda información en la base de datos.
    """

    maquinas_viables = [
        resultado
        for resultado in resultados
        if (
            resultado["cumple"]
            and resultado["disponibilidad"] == "operativo"
        )
    ]

    if not maquinas_viables:
        return {
            "hay_alternativa": False,
            "recomendada": None,
            "alternativas": [],
        }

    recomendada = maquinas_viables[0]

    alternativas = maquinas_viables[1:]

    return {
        "hay_alternativa": True,
        "recomendada": recomendada,
        "alternativas": alternativas,
    }
def calcular_puntaje_flexografia(resultado):
    """
    Calcula el puntaje de viabilidad de una máquina
    flexográfica a partir de sus criterios evaluados.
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

def convertir_a_json_serializable(valor):
    """
    Convierte valores Decimal y estructuras anidadas
    a tipos compatibles con JSON.
    """

    from decimal import Decimal

    if isinstance(valor, Decimal):
        return float(valor)

    if isinstance(valor, list):
        return [
            convertir_a_json_serializable(item)
            for item in valor
        ]

    if isinstance(valor, dict):
        return {
            clave: convertir_a_json_serializable(valor)
            for clave, valor in valor.items()
        }

    return valor

def preparar_resultado_viabilidad_flexografia(
        resultado,
        es_recomendada=False
):
    """
    Prepara el resultado de una maquia flexografica para posteriromente
     crear ResultadoViabilidad
    """
    from apps.recursos.models import (
        CapacidadFlexografia,
        Rodillo
    )

    puntaje = calcular_puntaje_flexografia(
        resultado
    )
    criterios = resultado.get(
        "criterios", []
    )

    capacidad = CapacidadFlexografia.objects.get(
        id=resultado["capacidad_id"]
    )
        # --------------------------------------------------------
    # OBTENER CLICHÉ
    # --------------------------------------------------------

    cliche = None

    rodillo = (
        Rodillo.objects.filter(
            capacidad_flexografia=capacidad,
            estado="disponible",
        )
        .first()
    )
    criterios_json = convertir_a_json_serializable(
    criterios
    )
    return {
        "equipo": resultado["equipo"],
        "resultado": resultado["resultado"],
        "puntaje_viabilidad": puntaje,
        "criterios_evaluados":criterios_json,
        "es_recomendada":es_recomendada,
        "requiere_adaptacion":False,
        "adaptacion_propuesta":"",
        "observacion":resultado["observaciones"],
        "cliche":cliche,
        "rodillo":rodillo,

    }
from django.utils import timezone

from apps.recursos.models import Equipo
from apps.viabilidad.models import ResultadoViabilidad


def guardar_resultados_viabilidad_flexografia(
    resultados,
    evaluacion_proceso,
):
    """
    Guarda o actualiza los resultados de flexografía
    asociados a una EvaluacionProceso.

    Para una misma evaluación y equipo:
    - crea el resultado si no existe;
    - actualiza el resultado si ya existe.

    Evita duplicados al repetir una evaluación.
    """

    seleccion = seleccionar_alternativa_flexografia(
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
            preparar_resultado_viabilidad_flexografia(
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

                    "cliche": (
                        resultado_preparado["cliche"]
                    ),

                    "rodillo": (
                        resultado_preparado["rodillo"]
                    ),

                    "resultado": (
                        resultado_preparado["resultado"]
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


def evaluar_flexografia_completa(
    especificacion,
    especificacion_bolsa,
    previsualizacion=False,
):
    """
    Ejecuta el flujo completo de viabilidad de flexografía.

    Flujo:
    1. Evalúa las capacidades de las máquinas.
    2. Consolida los resultados.
    3. Selecciona la alternativa recomendada.
    4. Calcula el puntaje.
    5. Prepara los resultados para persistencia.

    No guarda información en la base de datos.
    """

    resultados = evaluar_flexografia(
        especificacion=especificacion,
        especificacion_bolsa=especificacion_bolsa,
        previsualizacion=previsualizacion,
    )

    consolidado = consolidar_resultados_flexografia(
        resultados,
        previsualizacion=previsualizacion,
    )

    seleccion = seleccionar_alternativa_flexografia(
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
            preparar_resultado_viabilidad_flexografia(
                resultado,
                es_recomendada=es_recomendada,
            )
        )

        resultados_preparados.append(
            resultado_preparado
        )

    respuesta = {
        "proceso": "flexografia",
        "viable": consolidado["viable"],
        "cantidad_viables": consolidado["cantidad_viables"],
        "requiere_seleccion_usuario": len(seleccion["alternativas"]) > 0,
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
