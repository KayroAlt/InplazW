"""
Servicio orquestador para evaluación de viabilidad de productos.

Coordina la evaluación de Extrusión + Flexografía + Confección
según la ruta que corresponda al producto.
"""
from decimal import Decimal
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Model
from django.utils import timezone
from types import SimpleNamespace


def convertir_resultado_json(obj):
    if isinstance(obj, Decimal):
        return float(obj)

    if isinstance(obj, Model):
        return {
            "id": obj.id,
            "nombre": str(obj),
        }

    if isinstance(obj, dict):
        return {
            clave: convertir_resultado_json(valor)
            for clave, valor in obj.items()
        }

    if isinstance(obj, list):
        return [
            convertir_resultado_json(item)
            for item in obj
        ]

    return obj


from apps.viabilidad.models import (
    EvaluacionViabilidad,
    EvaluacionProceso,
)

from apps.viabilidad.services.ruta_service import (
    determinar_ruta_producto,
    EspecificacionComercialAmbigua,
    obtener_descripcion_ruta,
)

from apps.viabilidad.services.extrusion_service import (
    evaluar_extrusion_completa,
    guardar_resultados_viabilidad_extrusion,
)

from apps.viabilidad.services.flexografia_service import (
    evaluar_flexografia_completa,
    guardar_resultados_viabilidad_flexografia,
)

from apps.viabilidad.services.confeccion_service import (
    evaluar_confeccion_completa,
    guardar_resultados_viabilidad_confeccion,
)


class _RelatedItems:
    """Small read-only relation adapter for unsaved technical previews."""

    def __init__(self, item=None):
        self.item = item

    def first(self):
        return self.item

    def exists(self):
        return self.item is not None


def _adaptar_bobina_a_dimensiones_maquinaria(especificacion_bobina):
    """Expose developed and folded roll dimensions to existing machine rules."""
    from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_dimensiones_bobina

    ancho_desdoblado = getattr(especificacion_bobina, "ancho_desdoblado", None)
    if ancho_desdoblado in (None, ""):
        ancho_desdoblado = getattr(especificacion_bobina, "ancho", None)
    ancho_doblado = getattr(especificacion_bobina, "ancho_doblado", None)
    izquierdo = getattr(especificacion_bobina, "fuelle_izquierdo", None)
    derecho = getattr(especificacion_bobina, "fuelle_derecho", None)
    largo_desdoblado = getattr(especificacion_bobina, "largo_desdoblado", None)
    superior = getattr(especificacion_bobina, "fuelle_superior", None)
    inferior = getattr(especificacion_bobina, "fuelle_inferior", None)

    if ancho_desdoblado not in (None, ""):
        calculadas = normalizar_y_calcular_dimensiones_bobina({
            "ancho_desdoblado": ancho_desdoblado,
            "largo_desdoblado": largo_desdoblado,
            "fuelle_izquierdo": izquierdo,
            "fuelle_derecho": derecho,
            "fuelle_superior": superior,
            "fuelle_inferior": inferior,
        })
        ancho_doblado = calculadas["ancho_doblado"]
        largo_doblado = calculadas["largo_doblado"]
    elif ancho_doblado in (None, ""):
        ancho_doblado = None
        largo_doblado = getattr(especificacion_bobina, "largo_doblado", None)
    else:
        largo_doblado = getattr(especificacion_bobina, "largo_doblado", None)

    return SimpleNamespace(
        ancho_doblado=ancho_doblado,
        ancho_desdoblado=ancho_desdoblado,
        largo_doblado=largo_doblado,
        largo_desdoblado=largo_desdoblado,
        fuelle=bool(izquierdo not in (None, "", 0) or derecho not in (None, "", 0)),
        fuelle_izquierdo=izquierdo,
        fuelle_derecho=derecho,
        fuelle_inferior=inferior,
        fuelle_superior=superior,
        tipo_troquel="",
        tipo_sello="",
        pestana="",
        acabado_especial="",
        otras_caracteristicas="",
    )


def _preparar_especificacion_previa(datos):
    """Build an in-memory technical version with the same attributes as the
    persisted version models, without creating any commercial/viability rows.
    """
    from decimal import Decimal

    raiz = dict(datos.get("especificacion", datos) or {})
    bolsa_datos = dict(datos.get("especificacion_bolsa", {}) or {})
    bobina_datos = dict(datos.get("especificacion_bobina", {}) or {})
    tipo = datos.get("tipo_producto")

    def dec(value):
        return Decimal(str(value)) if value not in (None, "") else None

    for field in ("micraje", "distancia_impresion_superior", "distancia_impresion_inferior",
                  "distancia_impresion_izquierda", "distancia_impresion_derecha"):
        raiz[field] = dec(raiz.get(field))
    for field in ("ancho_doblado", "ancho_desdoblado", "largo_doblado", "largo_desdoblado",
                  "fuelle_izquierdo", "fuelle_derecho", "fuelle_inferior", "fuelle_superior"):
        bolsa_datos[field] = dec(bolsa_datos.get(field))
    for field in ("ancho", "ancho_doblado", "ancho_desdoblado", "largo_doblado", "largo_desdoblado", "fuelle_izquierdo", "fuelle_derecho", "fuelle_superior", "fuelle_inferior", "diametro", "diametro_nucleo", "peso", "longitud"):
        bobina_datos[field] = dec(bobina_datos.get(field))

    if tipo == "bolsa":
        bolsa_defaults = {
            "ancho_doblado": None,
            "ancho_desdoblado": None,
            "largo_doblado": None,
            "largo_desdoblado": None,
            # None distinguishes an omitted field in a live preview from an
            # explicit choice that the bag has no gusset.
            "fuelle": None,
            "fuelle_izquierdo": None,
            "fuelle_derecho": None,
            "fuelle_inferior": None,
            "fuelle_superior": None,
            "tipo_troquel": "",
            "tipo_sello": "",
            "pestana": "",
            "acabado_especial": "",
            "otras_caracteristicas": "",
        }
        bolsa_defaults.update(bolsa_datos)
        bolsa = SimpleNamespace(**bolsa_defaults)
    else:
        bolsa = None
    if tipo == "bobina":
        bobina_datos.setdefault("ancho_doblado", None)
        bobina_datos.setdefault("ancho_desdoblado", None)
        bobina_datos.setdefault("largo_doblado", None)
        bobina_datos.setdefault("largo_desdoblado", None)
        bobina_datos.setdefault("fuelle_izquierdo", None)
        bobina_datos.setdefault("fuelle_derecho", None)
        bobina_datos.setdefault("fuelle_superior", None)
        bobina_datos.setdefault("fuelle_inferior", None)
        bobina = SimpleNamespace(**bobina_datos)
    else:
        bobina = None

    raiz.setdefault("material", "")
    raiz.setdefault("capas", "")
    raiz.setdefault("micraje", None)
    raiz.setdefault("impresion", False)
    raiz.setdefault("color_impresion", [])
    raiz.setdefault("cara_impresion", "")
    raiz.setdefault("tratamiento_impresion", "")
    raiz.setdefault("diseno", None)
    version = SimpleNamespace(
        **raiz,
        _previsualizacion_comercial=True,
        tipo_producto_comercial=tipo,
        especificacion_producto_solicitado=object(),
        especificacion_bolsa_version=_RelatedItems(bolsa),
        especificacion_bobina_version=_RelatedItems(bobina),
    )
    # Keep route selection consistent with persisted specs: it uses `diseno`.
    if not hasattr(version, "diseno"):
        version.diseno = None
    return version, bolsa, bobina


def evaluar_viabilidad_previa(especificacion_producto, datos_especificacion=None):
    """Run the existing route and machine rules without persisting an
    EvaluacionViabilidad, EvaluacionProceso, or ResultadoViabilidad.
    """
    from apps.productos.models import ProductoVersion

    if datos_especificacion is not None:
        especificacion_producto, especificacion_bolsa, especificacion_bobina = (
            _preparar_especificacion_previa(datos_especificacion)
        )
    elif isinstance(especificacion_producto, ProductoVersion):
        if not especificacion_producto.material or not especificacion_producto.capas:
            return {"exito": False, "mensaje": "La ProductoVersion requiere material y capas para evaluar extrusión."}
        try:
            especificacion_bolsa = especificacion_producto.especificacion_bolsa
        except ObjectDoesNotExist:
            especificacion_bolsa = None
        try:
            especificacion_bobina = especificacion_producto.especificacion_bobina
        except ObjectDoesNotExist:
            especificacion_bobina = None
        if especificacion_bobina and not especificacion_bolsa:
            especificacion_bolsa = _adaptar_bobina_a_dimensiones_maquinaria(especificacion_bobina)
    else:
        return {"exito": False, "mensaje": "La evaluación previa requiere una ProductoVersion o datos técnicos."}

    if datos_especificacion is not None and bool(especificacion_bolsa) == bool(especificacion_bobina):
        return {"exito": False, "mensaje": "La especificación temporal debe ser de bolsa o bobina."}

    if datos_especificacion is None and not especificacion_bolsa and not especificacion_bobina:
        return {"exito": False, "mensaje": "La ProductoVersion no tiene especificación de bolsa o bobina en el catálogo."}

    # Las reglas técnicas existentes representan las dimensiones de entrada
    # siempre mediante `especificacion_bolsa`. Para una bobina, el service
    # persistente utiliza su ancho y la adapta con fuelle desactivado.
    if especificacion_bobina and not especificacion_bolsa:
        especificacion_bolsa = _adaptar_bobina_a_dimensiones_maquinaria(especificacion_bobina)

    try:
        ruta = determinar_ruta_producto(especificacion_producto)
    except EspecificacionComercialAmbigua as exc:
        return {"exito": False, "mensaje": str(exc)}
    resultados_por_proceso = {}
    procesos_viables = []
    procesos_no_viables = []
    procesos_pendientes = []
    evaluadores = {
        "extrusion": lambda **kwargs: evaluar_extrusion_completa(
            **kwargs, previsualizacion=True
        ),
        "flexografia": lambda **kwargs: evaluar_flexografia_completa(
            **kwargs, previsualizacion=True
        ),
        "confeccion": lambda **kwargs: evaluar_confeccion_completa(
            **kwargs, previsualizacion=True
        ),
    }
    for proceso in ruta:
        resultado = evaluadores[proceso](
            especificacion=especificacion_producto,
            especificacion_bolsa=especificacion_bolsa,
        )
        resultados_por_proceso[proceso] = convertir_resultado_json(resultado)
        estado_proceso = resultado.get("estado")
        if estado_proceso == "viable" or (
            estado_proceso is None and resultado.get("viable") is True
        ):
            procesos_viables.append(proceso)
        elif estado_proceso == "no_viable":
            procesos_no_viables.append(proceso)
        elif estado_proceso == "pendiente":
            procesos_pendientes.append(proceso)
        else:
            # A preview with an unknown/missing result cannot be treated as
            # a confirmed technical incompatibility.
            procesos_pendientes.append(proceso)

    if procesos_no_viables:
        estado_global = "no_viable"
    elif procesos_pendientes:
        estado_global = "pendiente"
    else:
        estado_global = "viable"
    viable_global = estado_global == "viable"
    return {
        "exito": True,
        "evaluacion_viabilidad": None,
        "ruta": ruta,
        "descripcion_ruta": obtener_descripcion_ruta(ruta),
        "resultados_por_proceso": resultados_por_proceso,
        "viable_global": viable_global,
        "estado_global": estado_global,
        "procesos_viables": procesos_viables,
        "procesos_no_viables": procesos_no_viables,
        "procesos_pendientes": procesos_pendientes,
    }

@transaction.atomic
def evaluar_viabilidad_producto(
    especificacion_producto,
    usuario,
    evaluacion_comercial=None,
):
    """
    Orquesta la evaluación completa de viabilidad de un producto.

    Flujo:
    1. Determina la ruta del producto (según diseño/impresión)
    2. Evalúa cada proceso según la ruta
    3. Consolida resultados globales
    4. Crea/actualiza EvaluacionViabilidad
    5. Crea EvaluacionProceso para cada proceso
    6. Guarda ResultadoViabilidad para cada máquina evaluada

    Args:
        especificacion_producto: EspecificacionProductoSolicitado
        usuario: Usuario que realiza la evaluación

    Returns:
        dict: Resultado global de la evaluación con:
            - evaluacion_viabilidad: objeto EvaluacionViabilidad
            - ruta: lista de procesos
            - resultados_por_proceso: dict con resultados de cada proceso
            - viable_global: bool (viable si todos los procesos requeridos son viables)
    """
    from apps.comercial.models import EspecificacionProductoSolicitadoVersion
    from apps.productos.models import ProductoVersion

    producto_version = None
    if isinstance(especificacion_producto, EspecificacionProductoSolicitadoVersion):
        if evaluacion_comercial is None or evaluacion_comercial.especificacion_producto_solicitado_version_id != especificacion_producto.id:
            return {"exito": False, "mensaje": "La evaluación comercial debe corresponder a la versión indicada."}
        if evaluacion_comercial.resultado.lower() not in ["aprobado", "aprobada", "viable"]:
            return {"exito": False, "mensaje": "La evaluación comercial debe estar aprobada para evaluar viabilidad."}
    elif isinstance(especificacion_producto, ProductoVersion):
        if evaluacion_comercial is not None:
            return {"exito": False, "mensaje": "Una evaluación de catálogo no debe vincularse a una evaluación comercial de especificación solicitada."}
        producto_version = especificacion_producto
        if not producto_version.material or not producto_version.capas:
            return {"exito": False, "mensaje": "La ProductoVersion requiere material y capas para evaluar extrusión."}
        try:
            especificacion_bolsa = producto_version.especificacion_bolsa
        except ObjectDoesNotExist:
            especificacion_bolsa = None
        try:
            especificacion_bobina = producto_version.especificacion_bobina
        except ObjectDoesNotExist:
            especificacion_bobina = None
        if not especificacion_bolsa and not especificacion_bobina:
            return {"exito": False, "mensaje": "La ProductoVersion debe tener exactamente una especificación de bolsa o bobina."}
        if especificacion_bobina and not especificacion_bolsa:
            # Las reglas de extrusión existentes reciben una dimensión de
            # entrada y datos de fuelle. Para bobina, el ancho registrado es
            # esa dimensión y no existe fuelle de bolsa.
            especificacion_bolsa = _adaptar_bobina_a_dimensiones_maquinaria(especificacion_bobina)

    else:
        return {"exito": False, "mensaje": "La viabilidad requiere una versión solicitada o una ProductoVersion del catálogo."}

    # Paso 1: Determinar la ruta usando la versión técnica congelada.
    try:
        ruta = determinar_ruta_producto(especificacion_producto)
    except EspecificacionComercialAmbigua as exc:
        return {"exito": False, "mensaje": str(exc)}
    descripcion_ruta = obtener_descripcion_ruta(ruta)

    # Las reglas actuales de extrusión/flexografía/confección reciben los
    # atributos dimensionales de bolsa. Para una bobina se adapta su ancho
    # registrado a esa entrada y se indica que no tiene fuelle de bolsa.
    if producto_version is None:
        especificacion_bolsa = especificacion_producto.especificacion_bolsa_version.first()
        especificacion_bobina = especificacion_producto.especificacion_bobina_version.first()
        if not especificacion_bolsa and not especificacion_bobina:
            return {"exito": False, "mensaje": "La versión técnica debe tener exactamente una especificación de bolsa o bobina."}
        if especificacion_bobina and not especificacion_bolsa:
            especificacion_bolsa = _adaptar_bobina_a_dimensiones_maquinaria(especificacion_bobina)

    # Paso 2: Crear EvaluacionViabilidad
    evaluacion_viabilidad = EvaluacionViabilidad.objects.create(
        evaluacion_comercial=evaluacion_comercial,
        producto_version=producto_version,
        usuario=usuario,
        resultado="en_proceso",
        fecha_inicio=timezone.now(),
        observaciones=f"Ruta determinada: {descripcion_ruta}",
    )

    # Paso 3: Evaluar cada proceso según la ruta
    resultados_por_proceso = {}
    procesos_viables = []

    for proceso in ruta:
        # Crear EvaluacionProceso para este proceso
        evaluacion_proceso = EvaluacionProceso.objects.create(
            evaluacion_viabilidad=evaluacion_viabilidad,
            usuario=usuario,
            fecha_inicio=timezone.now(),
            estado=EvaluacionProceso.Estado.EN_PROCESO,
            proceso=proceso,
        )

        # Evaluar según el tipo de proceso
        if proceso == "extrusion":
            resultado = evaluar_extrusion_completa(
                especificacion=especificacion_producto,
                especificacion_bolsa=especificacion_bolsa,
            )
            guardar_resultados_viabilidad_extrusion(
                resultado["resultados_evaluacion"],
                evaluacion_proceso,
            )

        elif proceso == "flexografia":
            resultado = evaluar_flexografia_completa(
                especificacion=especificacion_producto,
                especificacion_bolsa=especificacion_bolsa,
            )
            guardar_resultados_viabilidad_flexografia(
                resultado["resultados_evaluacion"],
                evaluacion_proceso,
            )

        elif proceso == "confeccion":
            resultado = evaluar_confeccion_completa(
                especificacion=especificacion_producto,
                especificacion_bolsa=especificacion_bolsa,
            )
            guardar_resultados_viabilidad_confeccion(
                resultado["resultados_evaluacion"],
                evaluacion_proceso,
            )

        # Marcar la evaluación del proceso como completada
        evaluacion_proceso.estado = EvaluacionProceso.Estado.COMPLETADA
        evaluacion_proceso.fecha_fin = timezone.now()
        evaluacion_proceso.save()

        # Guardar resultado del proceso
        resultados_por_proceso[proceso] = convertir_resultado_json(resultado)

        # Verificar si el proceso es viable
        if resultado["viable"]:
            procesos_viables.append(proceso)

    # Paso 4: Determinar resultado global
    viable_global = len(procesos_viables) == len(ruta)

    # Actualizar EvaluacionViabilidad con el resultado global
    evaluacion_viabilidad.resultado = (
        "viable" if viable_global else "no_viable"
    )
    evaluacion_viabilidad.fecha_fin = timezone.now()

    if viable_global:
        evaluacion_viabilidad.observaciones = (
            f"Producto viable. Ruta: {descripcion_ruta}. "
            f"Procesos viables: {', '.join(procesos_viables)}"
        )
    else:
        procesos_no_viables = [
            p for p in ruta if p not in procesos_viables
        ]
        evaluacion_viabilidad.observaciones = (
            f"Producto no viable. Ruta: {descripcion_ruta}. "
            f"Procesos no viables: {', '.join(procesos_no_viables)}"
        )

    evaluacion_viabilidad.save()

    return {
        "evaluacion_viabilidad": evaluacion_viabilidad,
        "ruta": ruta,
        "descripcion_ruta": descripcion_ruta,
        "resultados_por_proceso": resultados_por_proceso,
        "viable_global": viable_global,
        "procesos_viables": procesos_viables,
        "procesos_no_viables": [
            p for p in ruta if p not in procesos_viables
        ],
    }


def obtener_resumen_evaluacion(evaluacion_viabilidad_id):
    """
    Obtiene un resumen de una evaluación de viabilidad existente.

    Args:
        evaluacion_viabilidad_id: ID de la EvaluacionViabilidad

    Returns:
        dict: Resumen de la evaluación con resultados por proceso
    """
    evaluacion_viabilidad = EvaluacionViabilidad.objects.get(
        id=evaluacion_viabilidad_id
    )

    evaluaciones_proceso = evaluacion_viabilidad.evaluaciones_proceso.all()

    resumen = {
        "evaluacion_viabilidad": {
            "id": evaluacion_viabilidad.id,
            "resultado": evaluacion_viabilidad.resultado,
            "fecha_inicio": evaluacion_viabilidad.fecha_inicio,
            "fecha_fin": evaluacion_viabilidad.fecha_fin,
            "observaciones": evaluacion_viabilidad.observaciones,
        },
        "procesos": [],
    }

    for eval_proceso in evaluaciones_proceso:
        resultados = eval_proceso.resultados_viabilidad.all()

        maquinas_viables = [
            {
                "equipo": r.equipo.nombre,
                "puntaje": r.puntaje_viabilidad,
                "es_recomendada": r.es_recomendada,
            }
            for r in resultados
            if r.resultado == "viable"
        ]

        resumen["procesos"].append({
            "proceso": eval_proceso.proceso,
            "estado": eval_proceso.estado,
            "maquinas_viables": maquinas_viables,
            "cantidad_viables": len(maquinas_viables),
        })

    return resumen
