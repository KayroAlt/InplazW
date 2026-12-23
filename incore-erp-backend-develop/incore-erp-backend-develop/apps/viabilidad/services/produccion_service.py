from apps.comercial.models import(
    PedidoDetalle,
    Pedido,
)
from django.db import transaction
"""
Servicio para aprobación e inicio de producción desde evaluación de viabilidad.

Conecta el flujo de viabilidad con:
- OrdenProduccion
- OrdenRuta
- ProduccionOperacion
"""
from django.utils import timezone
from decimal import Decimal, InvalidOperation
from apps.viabilidad.services.ruta_service import (
    determinar_ruta_producto,
    ruta_de_pedido,
    validar_ruta_completa,
    EspecificacionComercialAmbigua,
)

from apps.viabilidad.models import (
    EvaluacionViabilidad,
    EvaluacionProceso,
    ResultadoViabilidad,
)


def _procesos_evaluados_en_orden(evaluacion_viabilidad):
    """Procesos de la viabilidad del producto; Refilado se evalúa aparte, por pedido."""
    procesos = evaluacion_viabilidad.evaluaciones_proceso.order_by("id").values_list(
        "proceso", flat=True
    )
    return [proceso for proceso in procesos if proceso != refilado_service.PROCESO]
from apps.produccion.models import (
    OrdenProduccion,
    OrdenRuta,
    ProduccionOperacion,
    RutaProduccion,
    PasoRuta,
    RutaOperacion,
    OrdenProduccionDetalle,
    ParametrosExtrusionOT,
    ParametrosFlexografiaOT,
    ParametrosConfeccionOT,
)
from apps.produccion.services.numeracion_service import obtener_siguiente_numero_ot
from apps.productos.services.homologacion_service import (
    mensaje_bloqueo_homologacion,
    producto_version_de_pedido_detalle,
)
from apps.recursos.models import Equipo
from apps.viabilidad.services import refilado_service
from apps.viabilidad.services.seleccion_service import(
    seleccionar_maquina_automaticamente,
)


def aprobar_evaluacion_viabilidad(
    evaluacion_viabilidad_id,
    usuario,
    observaciones="",
):
    """
    Aprueba una evaluación de viabilidad.
    """

    evaluacion_viabilidad = EvaluacionViabilidad.objects.get(
        id=evaluacion_viabilidad_id
    )

    # Verificar que la evaluación sea viable
    if evaluacion_viabilidad.resultado != "viable":
        return {
            "exito": False,
            "mensaje": "Solo se pueden aprobar evaluaciones viables",
            "evaluacion_viabilidad": evaluacion_viabilidad_id,
        }

    # Verificar y completar automáticamente las máquinas seleccionadas
    evaluaciones_proceso = (
        evaluacion_viabilidad.evaluaciones_proceso.all()
    )

    procesos_sin_seleccion = []

    for evaluacion_proceso in evaluaciones_proceso:

        # Si el usuario ya seleccionó una máquina,
        # respetar esa decisión.
        if evaluacion_proceso.maquina_seleccionada:
            continue

        # Si no hay selección, intentar seleccionar
        # automáticamente la máquina recomendada.
        resultado_seleccion = seleccionar_maquina_automaticamente(
            evaluacion_proceso_id=evaluacion_proceso.id,
            usuario=usuario,
        )

        if not resultado_seleccion["exito"]:
            procesos_sin_seleccion.append(
                evaluacion_proceso.proceso
            )

    # Si algún proceso no pudo obtener una máquina,
    # no aprobar todavía.
    if procesos_sin_seleccion:
        return {
            "exito": False,
            "mensaje": (
                "No fue posible seleccionar automáticamente "
                f"una máquina para: {', '.join(procesos_sin_seleccion)}"
            ),
            "evaluacion_viabilidad": evaluacion_viabilidad_id,
            "procesos_sin_seleccion": procesos_sin_seleccion,
        }

    # Actualizar estado de aprobación
    evaluacion_viabilidad.estado_aprobacion = (
        EvaluacionViabilidad.EstadoAprobacion.APROBADA
    )
    evaluacion_viabilidad.fecha_aprobacion = timezone.now()
    evaluacion_viabilidad.aprobado_por = usuario

    if observaciones:
        evaluacion_viabilidad.observaciones += (
            f"\n[Aprobación]: {observaciones}"
        )

    evaluacion_viabilidad.save()

    return {
        "exito": True,
        "mensaje": "Evaluación aprobada correctamente",
        "evaluacion_viabilidad": evaluacion_viabilidad_id,
        "fecha_aprobacion": evaluacion_viabilidad.fecha_aprobacion,
        "aprobado_por": usuario.username,
    }


def rechazar_evaluacion_viabilidad(
    evaluacion_viabilidad_id,
    usuario,
    observaciones="",
):
    """
    Rechaza una evaluación de viabilidad.

    Args:
        evaluacion_viabilidad_id: ID de la EvaluacionViabilidad
        usuario: Usuario que rechaza
        observaciones: Motivo del rechazo

    Returns:
        dict: Resultado del rechazo
    """
    evaluacion_viabilidad = EvaluacionViabilidad.objects.get(
        id=evaluacion_viabilidad_id
    )
    
    # Actualizar estado de rechazo
    evaluacion_viabilidad.estado_aprobacion = (
        EvaluacionViabilidad.EstadoAprobacion.RECHAZADA
    )
    evaluacion_viabilidad.fecha_aprobacion = timezone.now()
    evaluacion_viabilidad.aprobado_por = usuario
    if observaciones:
        evaluacion_viabilidad.observaciones += f"\n[Rechazo]: {observaciones}"
    evaluacion_viabilidad.save()
    
    return {
        "exito": True,
        "mensaje": "Evaluación rechazada",
        "evaluacion_viabilidad": evaluacion_viabilidad_id,
        "fecha_aprobacion": evaluacion_viabilidad.fecha_aprobacion,
        "aprobado_por": usuario.username,
    }

@transaction.atomic
def crear_orden_produccion_desde_viabilidad(
    evaluacion_viabilidad_id,
    usuario,
    cantidad_planificada,
    pedido_detalle_id=None,
    fecha_inicio_planificada=None,
    fecha_fin_planificada=None,
    prioridad="normal",
    observaciones="",
):
    """
    Crea una orden de producción a partir de una evaluación de viabilidad aprobada.
    """

    evaluacion_viabilidad = EvaluacionViabilidad.objects.get(
        id=evaluacion_viabilidad_id
    )

    # Verificar que esté aprobada
    if evaluacion_viabilidad.estado_aprobacion != (
        EvaluacionViabilidad.EstadoAprobacion.APROBADA
    ):
        return {
            "exito": False,
            "mensaje": "La evaluación debe estar aprobada para crear orden de producción",
            "evaluacion_viabilidad": evaluacion_viabilidad_id,
        }

    # Verificar que no tenga orden ya creada
    if evaluacion_viabilidad.ordenes_produccion.exists():
        return {
            "exito": False,
            "mensaje": "Ya existe una orden de producción para esta evaluación",
            "evaluacion_viabilidad": evaluacion_viabilidad_id,
        }

    # Obtener pedido detalle si fue proporcionado
    pedido_detalle = None
    numero_registro_lote = None
    lote = None

    if pedido_detalle_id:
        try:
            pedido_detalle = (
                PedidoDetalle.objects.select_for_update(of=("self",))
                .select_related("pedido__cuenta_comercial__ejecutivo_asignado")
                .get(id=pedido_detalle_id)
            )
        except PedidoDetalle.DoesNotExist:
            return {
                "exito": False,
                "mensaje": "El detalle del pedido no existe",
                "pedido_detalle": pedido_detalle_id,
            }

        # Verificar que el pedido esté finalizado
        if pedido_detalle.pedido.estado != "finalizado":
            return {
                "exito": False,
                "mensaje": "El pedido debe estar finalizado para crear la orden de producción",
                "pedido": pedido_detalle.pedido.id,
            }

    producto_version = producto_version_de_pedido_detalle(
        pedido_detalle,
        evaluacion_viabilidad,
    )
    mensaje_homologacion = mensaje_bloqueo_homologacion(producto_version)
    if mensaje_homologacion:
        return {
            "exito": False,
            "mensaje": mensaje_homologacion,
            "pedido_detalle_id": pedido_detalle_id,
            "producto_version_id": producto_version.id,
        }

    # Fechas por defecto
    if not fecha_inicio_planificada:
        fecha_inicio_planificada = timezone.now()

    if not fecha_fin_planificada:
        from datetime import timedelta
        fecha_fin_planificada = fecha_inicio_planificada + timedelta(days=7)

    if pedido_detalle:
        from apps.produccion.services.lote_service import obtener_lote_para_crear_ot

        try:
            numero_registro_lote, lote = obtener_lote_para_crear_ot(pedido_detalle)
        except ValueError as error:
            return {"exito": False, "mensaje": str(error)}

    # Generar número de orden después de validar/reservar los componentes del lote.
    numero_orden = obtener_siguiente_numero_ot()

    # Crear OrdenProduccion
    orden_produccion = OrdenProduccion.objects.create(
        evaluacion_viabilidad=evaluacion_viabilidad,
        pedido_detalle=pedido_detalle,
        numero=numero_orden,
        numero_registro_lote=numero_registro_lote,
        lote=lote,
        cantidad_planificada=cantidad_planificada,
        fecha_inicio_planificada=fecha_inicio_planificada,
        fecha_fin_planificada=fecha_fin_planificada,
        prioridad=prioridad,
        observaciones=observaciones,
    )

    # Crear detalle de orden de producción
    if pedido_detalle:
        OrdenProduccionDetalle.objects.create(
            orden_produccion=orden_produccion,
            pedido_detalle=pedido_detalle,
            cantidad_programada=cantidad_planificada,
        )

    return {
        "exito": True,
        "mensaje": "Orden de producción creada correctamente",
        "orden_produccion": orden_produccion.id,
        "numero_orden": orden_produccion.numero,
        "evaluacion_viabilidad": evaluacion_viabilidad_id,
        "pedido_detalle": pedido_detalle_id,
    }


def _obtener_relacion_opcional(instancia, nombre):
    """Obtiene una relación OneToOne/reverse opcional sin asumir que exista."""
    from django.core.exceptions import ObjectDoesNotExist

    if instancia is None:
        return None
    try:
        return getattr(instancia, nombre)
    except (AttributeError, ObjectDoesNotExist):
        return None


def _resolver_diseno_por_denominacion(especificacion_version, denominacion):
    """Resuelve un diseño solo si coincide exactamente con su denominación."""
    if not especificacion_version or not denominacion:
        return None

    from apps.recursos.models import Diseno

    return Diseno.objects.filter(
        especificacion_producto_solicitado_id=(
            especificacion_version.especificacion_producto_solicitado_id
        ),
        nombre__iexact=denominacion.strip(),
    ).order_by("-version", "-id").first()


def _crear_parametros_iniciales_ot(orden_produccion, pedido_detalle):
    """Crea la configuración inicial de las áreas aplicables a la OT.

    Los valores se copian desde la versión técnica aceptada. No se modifica
    ninguna especificación original ni se reutilizan modelos de resultados.
    """
    from apps.productos.services.bolsa_dimensions import dimension_para_maquinaria
    from apps.recursos.models import Rodillo

    especificacion_version = (
        pedido_detalle.especificacion_producto_solicitado_version
    )
    producto_version = pedido_detalle.producto_version

    if especificacion_version:
        # La ProductoVersion creada está relacionada con la especificación
        # original, no directamente con su versión histórica.
        especificacion_original = (
            especificacion_version.especificacion_producto_solicitado
        )

        producto_version = (
            especificacion_original.producto_version_creado or producto_version
        )

    # Determinar el tipo de producto y la ruta con la misma regla que ya usa
    # Viabilidad. Así evitamos duplicar las condiciones de bolsa/bobina/impresión.
    fuente_tecnica = especificacion_version or producto_version
    if fuente_tecnica is None:
        raise ValueError(
            "El detalle del pedido no tiene una versión técnica para inicializar la OT."
        )

    ruta = determinar_ruta_producto(fuente_tecnica)
    es_bolsa = False
    es_bobina = False

    if especificacion_version:
        bolsa = especificacion_version.especificacion_bolsa_version.order_by("id").first()
        bobina = especificacion_version.especificacion_bobina_version.order_by("id").first()
    else:
        bolsa = _obtener_relacion_opcional(producto_version, "especificacion_bolsa")
        bobina = _obtener_relacion_opcional(producto_version, "especificacion_bobina")

    es_bolsa = bolsa is not None
    es_bobina = bobina is not None
    if es_bolsa == es_bobina:
        raise ValueError(
            "La versión técnica debe tener exactamente una especificación de bolsa o bobina."
        )

    # Extrusión aplica a las dos presentaciones comerciales.
    ancho_inicial = dimension_para_maquinaria(
        bolsa or bobina,
        "ancho_doblado",
        "ancho_desdoblado",
    )
    if es_bobina and ancho_inicial in (None, ""):
        # Compatibilidad con EspecificacionBobina de catálogo, cuyo campo
        # original se llama `ancho` y no `ancho_desdoblado`.
        ancho_inicial = getattr(bobina, "ancho", None)

    material = getattr(especificacion_version, "material", None) or getattr(
        producto_version, "material", ""
    )
    micraje = getattr(especificacion_version, "micraje", None)
    if micraje is None:
        micraje = getattr(producto_version, "micraje", None)

    ParametrosExtrusionOT.objects.create(
        orden_produccion=orden_produccion,
        material=material or "",
        ancho_extrusion=ancho_inicial,
        ancho_desdoblado=(
            getattr(bolsa, "ancho_desdoblado", None)
            if es_bolsa else getattr(bobina, "ancho", None)
        ),
        micraje=micraje,
        # `metros` existe en ProductoVersion. `longitud` de bobina no se copia
        # porque no se ha definido que ambos conceptos sean equivalentes.
        metros=getattr(producto_version, "metros", None),
        refilado=getattr(producto_version, "refilado", "") or "",
        laminado=getattr(producto_version, "laminado", "") or "",
        medio=getattr(producto_version, "medio", "") or "",
        fuelle=getattr(bolsa, "fuelle", None) if es_bolsa else None,
        fuelle_izquierdo=getattr(bolsa or bobina, "fuelle_izquierdo", None),
        fuelle_derecho=getattr(bolsa or bobina, "fuelle_derecho", None),
        fuelle_superior=getattr(bolsa or bobina, "fuelle_superior", None),
        fuelle_inferior=getattr(bolsa or bobina, "fuelle_inferior", None),
        configuracion_pelicula=(
            getattr(bobina, "configuracion_pelicula", "") if es_bobina else ""
        ) or "",
        diametro_nucleo=(
            getattr(bobina, "diametro_nucleo", None) if es_bobina else None
        ),
        tipo_nucleo=(
            getattr(bobina, "tipo_nucleo", "") if es_bobina else ""
        ) or "",
    )

    # Flexografía solo se crea cuando la ruta técnica incluye impresión.
    if "flexografia" in ruta:
        denominacion_a = getattr(
            especificacion_version, "denominacion_arte_cara_a", ""
        )
        denominacion_b = getattr(
            especificacion_version, "denominacion_arte_cara_b", ""
        )
        arte_a = _resolver_diseno_por_denominacion(
            especificacion_version, denominacion_a
        )
        arte_b = _resolver_diseno_por_denominacion(
            especificacion_version, denominacion_b
        )

        # Para versiones de catálogo solo hay un diseño general. Se asigna a
        # Arte A; no se duplica automáticamente en Arte B.
        if especificacion_version and not arte_a and especificacion_version.diseno_id:
            arte_a = especificacion_version.diseno
        elif not especificacion_version and producto_version and producto_version.diseno_id:
            arte_a = producto_version.diseno

        rodillo_a = None
        rodillo_b = None
        codigo_rodillo_a = getattr(
            especificacion_version, "numero_rodillo_cara_a", ""
        ) or getattr(producto_version, "numero_rodillo_cara_a", "")
        codigo_rodillo_b = getattr(
            especificacion_version, "numero_rodillo_cara_b", ""
        ) or getattr(producto_version, "numero_rodillo_cara_b", "")
        if codigo_rodillo_a:
            rodillo_a = Rodillo.objects.filter(codigo=codigo_rodillo_a.strip()).first()
        if codigo_rodillo_b:
            rodillo_b = Rodillo.objects.filter(codigo=codigo_rodillo_b.strip()).first()

        ParametrosFlexografiaOT.objects.create(
            orden_produccion=orden_produccion,
            arte_a=arte_a,
            arte_b=arte_b,
            colores_impresion=(
                getattr(especificacion_version, "color_impresion", None)
                or getattr(producto_version, "color_impresion", None)
                or []
            ),
            tratamiento=(
                getattr(especificacion_version, "tratamiento_impresion", "")
                or getattr(producto_version, "tratamiento_impresion", "")
                or ""
            ),
            rodillo_cara_a=rodillo_a,
            rodillo_cara_b=rodillo_b,
        )

    # Confección solo aplica a bolsas cuya ruta incluye ese proceso.
    if es_bolsa and "confeccion" in ruta:
        ParametrosConfeccionOT.objects.create(
            orden_produccion=orden_produccion,
            tipo_troquel=getattr(bolsa, "tipo_troquel", "") or "",
            tipo_sello=getattr(bolsa, "tipo_sello", "") or "",
            ancho_confeccion=getattr(bolsa, "ancho_desdoblado", None),
            largo_confeccion=getattr(bolsa, "largo_desdoblado", None),
            # Asa es independiente de pestaña; no copiar `pestana` ni inferirla.
            asa=None,
            numero_troquel="",
        )


@transaction.atomic
def crear_orden_produccion_desde_pedido(
    pedido_detalle_id,
    usuario,
    observaciones="",
    cantidad_planificada=None,
):
    """
    Crea orden de producción desde pedido detalle confirmado.
    
    Esta función reemplaza a crear_orden_produccion_desde_viabilidad
    para el flujo correcto desde pedidos confirmados.
    
    Args:
        pedido_detalle_id: ID del PedidoDetalle
        usuario: Usuario que crea la orden
        observaciones: Observaciones adicionales
    
    Returns:
        dict: Resultado con la orden creada
    """
    from apps.comercial.models import PedidoDetalle
    
    pedido_detalle = PedidoDetalle.objects.select_for_update(
    of=("self",)
    ).select_related(
        'pedido__cotizacion_version__cotizacion__solicitud_comercial',
        'pedido__aprobado_comercialmente_por',
        'pedido__habilitado_produccion_por',
        'pedido__cuenta_comercial__ejecutivo_asignado',
        'version_aceptada__cotizacion_version',
    ).get(id=pedido_detalle_id)
    
    # La OT se puede generar después de la confirmación comercial aunque el
    # producto todavía no esté homologado. La homologación se exige al iniciar
    # operaciones productivas, no al crear la orden.
    if pedido_detalle.pedido.estado not in (
        Pedido.Estado.CONFIRMADO,
        Pedido.Estado.HABILITADO_PRODUCCION,
        Pedido.Estado.EN_PRODUCCION,
    ):
        return {
            "exito": False,
            "mensaje": "El pedido debe estar confirmado comercialmente para crear una orden de trabajo.",
            "pedido_id": pedido_detalle.pedido.id,
            "estado_actual": pedido_detalle.pedido.estado,
        }

    if pedido_detalle.version_aceptada_id and not pedido_detalle.version_aceptada.vigente:
        return {
            "exito": False,
            "mensaje": "No se puede crear una orden desde detalles históricos de una versión sustituida.",
            "pedido_detalle_id": pedido_detalle.id,
        }

    if not pedido_detalle.pedido.aprobado_comercialmente_por_id:
        return {
            "exito": False,
            "mensaje": "El pedido requiere confirmación comercial registrada.",
            "pedido_id": pedido_detalle.pedido_id,
        }

    especificacion_version = pedido_detalle.especificacion_producto_solicitado_version
    producto_version = pedido_detalle.producto_version
    if especificacion_version:
        evaluaciones_comerciales_ids = [
            evaluacion.id for evaluacion in especificacion_version.evaluaciones_comerciales.all()
            if evaluacion.resultado.strip().lower() in ["aprobado", "aprobada", "viable"]
        ]
        evaluaciones_viabilidad = EvaluacionViabilidad.objects.filter(
            evaluacion_comercial_id__in=evaluaciones_comerciales_ids,
            producto_version__isnull=True,
        ).select_related("evaluacion_comercial").order_by("-created_at", "-id")
        referencia_tecnica = f"la versión solicitada V{especificacion_version.version}"
    elif producto_version:
        evaluaciones_viabilidad = EvaluacionViabilidad.objects.filter(
            producto_version=producto_version,
            evaluacion_comercial__isnull=True,
        ).select_related("producto_version").order_by("-created_at", "-id")
        referencia_tecnica = f"ProductoVersion {producto_version.pk}"
    else:
        return {
            "exito": False,
            "mensaje": "El detalle del pedido no tiene una referencia técnica para determinar su viabilidad",
            "pedido_detalle_id": pedido_detalle_id
        }
    evaluacion_viabilidad = evaluaciones_viabilidad.first()
    if not evaluacion_viabilidad:
        return {
            "exito": False,
            "mensaje": f"{referencia_tecnica} no tiene una evaluación automática de viabilidad"
        }

    if evaluacion_viabilidad.resultado.strip().lower() == "no_viable":
        # La autorización excepcional debe existir en la revisión técnica
        # asociada a la versión exacta aceptada de la cotización.
        version_aceptada = pedido_detalle.version_aceptada
        revision = None
        if version_aceptada:
            revision = getattr(version_aceptada.cotizacion_version, "revision_tecnica", None)
        if not revision or revision.estado != "aprobada":
            return {
                "exito": False,
                "mensaje": f"{referencia_tecnica} fue evaluada como no viable y no cuenta con aprobación del Jefe de Producción.",
                "evaluacion_viabilidad": evaluacion_viabilidad.id,
            }
        from apps.comercial.models import RevisionTecnicaProducto
        revisiones_detalle = revision.productos.filter(
            estado=RevisionTecnicaProducto.Estado.APROBADO,
        )
        if especificacion_version:
            aprobado_jefe = revisiones_detalle.filter(
                cotizacion_detalle__especificacion_producto_solicitado_version=especificacion_version
            ).exists()
        else:
            aprobado_jefe = revisiones_detalle.filter(
                cotizacion_detalle__producto_version=producto_version
            ).exists()
        if not aprobado_jefe:
            return {
                "exito": False,
                "mensaje": f"{referencia_tecnica} no tiene aprobación técnica individual del Jefe de Producción.",
                "evaluacion_viabilidad": evaluacion_viabilidad.id,
            }
    
    # A cada lote/ID le corresponde su propia OT. La cantidad planificada de
    # las OT no canceladas limita la suma para evitar producir por encima del
    # detalle comercial.
    ordenes_existentes = pedido_detalle.ordenes_produccion.exclude(
        estado=OrdenProduccion.Estado.CANCELADA
    )
    cantidad_asignada = sum(
        (orden.cantidad_planificada for orden in ordenes_existentes),
        start=Decimal("0"),
    )
    cantidad_disponible = max(pedido_detalle.cantidad - cantidad_asignada, 0)
    if cantidad_planificada in (None, ""):
        cantidad_planificada = cantidad_disponible
    else:
        try:
            cantidad_planificada = Decimal(str(cantidad_planificada))
        except (InvalidOperation, TypeError):
            return {"exito": False, "mensaje": "La cantidad del ID debe ser un número válido."}
    if not cantidad_planificada.is_finite():
        return {"exito": False, "mensaje": "La cantidad del ID debe ser un número finito."}
    try:
        cantidad_redondeada = cantidad_planificada.quantize(Decimal("0.01"))
    except InvalidOperation:
        return {"exito": False, "mensaje": "La cantidad del ID excede el formato permitido."}
    if cantidad_planificada != cantidad_redondeada:
        return {"exito": False, "mensaje": "La cantidad del ID admite hasta dos decimales."}
    if cantidad_planificada <= 0 or cantidad_planificada > cantidad_disponible:
        return {
            "exito": False,
            "mensaje": "La cantidad del ID debe ser mayor que cero y no superar la cantidad pendiente del detalle.",
            "pedido_detalle": pedido_detalle.id,
            "cantidad_disponible": str(cantidad_disponible),
        }
    from apps.produccion.services.lote_service import obtener_lote_para_crear_ot

    numero_registro_lote, lote = obtener_lote_para_crear_ot(pedido_detalle)

    # Generar número de orden
    numero_orden = obtener_siguiente_numero_ot()
    
    # Fechas por defecto
    fecha_inicio_planificada = timezone.now()
    from datetime import timedelta
    fecha_fin_planificada = fecha_inicio_planificada + timedelta(days=7)
    
    # Crear orden con cantidad del pedido
    orden_produccion = OrdenProduccion.objects.create(
        pedido_detalle=pedido_detalle,
        evaluacion_viabilidad=evaluacion_viabilidad,
        numero=numero_orden,
        numero_registro_lote=numero_registro_lote,
        lote=lote,
        cantidad_planificada=cantidad_planificada,
        fecha_inicio_planificada=fecha_inicio_planificada,
        fecha_fin_planificada=fecha_fin_planificada,
        prioridad="normal",
        observaciones=observaciones,
    )
    
    # Crear detalle
    OrdenProduccionDetalle.objects.create(
        orden_produccion=orden_produccion,
        pedido_detalle=pedido_detalle,
            cantidad_programada=cantidad_planificada,
    )

    # Crear parámetros iniciales dentro de la misma transacción que la OT.
    # Si falla la configuración, también se revierte la creación de la orden.
    _crear_parametros_iniciales_ot(orden_produccion, pedido_detalle)

    cuenta_comercial = getattr(pedido_detalle.pedido, "cuenta_comercial", None)
    ejecutivo = getattr(cuenta_comercial, "ejecutivo_asignado", None) if cuenta_comercial else None
    if ejecutivo is not None and ejecutivo.is_active:
        from apps.notificacion.services import crear_notificacion_unica
        crear_notificacion_unica(
            usuario=ejecutivo,
            clave_evento=f"orden-produccion:{orden_produccion.id}:revision-comercial:{ejecutivo.id}",
            tipo="orden_trabajo_revision_comercial",
            titulo="Orden de trabajo pendiente de revisión",
            mensaje=(
                f"Se generó la orden {numero_orden} del pedido {pedido_detalle.pedido.numero}. "
                "Revísela y acéptela o rechácela individualmente."
            ),
            prioridad="media",
            entidad_tipo="orden_produccion",
            entidad_id=orden_produccion.id,
        )

    return {
        "exito": True,
        "orden_produccion_id": orden_produccion.id,
        "numero_orden": numero_orden,
        "cantidad_planificada": str(cantidad_planificada),
        "mensaje": "Orden de producción creada desde pedido"
    }


def _maquina_para_proceso(orden_produccion, evaluacion_proceso):
    """Elige la máquina inicial de una operación y dice de dónde sale.

    Orden: la programada en un cronograma publicado, la seleccionada en la viabilidad,
    la recomendada y, si no hay ninguna, la viable de mayor puntaje. Siempre debe ser
    viable; el Jefe de Producción puede cambiarla antes de iniciar la operación.
    """
    from apps.produccion.services.programacion_service import maquina_programada

    viables = {
        resultado.equipo_id: resultado
        for resultado in evaluacion_proceso.resultados_viabilidad
        .filter(resultado="viable")
        .select_related("equipo")
    }
    programada = maquina_programada(orden_produccion.id, evaluacion_proceso.proceso)
    if programada and programada.id in viables:
        return viables[programada.id], "cronograma"
    if evaluacion_proceso.maquina_seleccionada_id in viables:
        return viables[evaluacion_proceso.maquina_seleccionada_id], "viabilidad"
    if not viables:
        return None, None
    mejor = max(viables.values(), key=lambda x: (x.es_recomendada, x.puntaje_viabilidad, -x.id))
    return mejor, "recomendada" if mejor.es_recomendada else "mayor_puntaje"


@transaction.atomic
def crear_ruta_produccion(
    orden_produccion_id,
    usuario,
):
    """
    Crea la OrdenRuta y las ProduccionOperacion
    utilizando una RutaProduccion previamente configurada.

    La ruta se determina según la especificación del producto
    y se utilizan los PasoRuta y RutaOperacion existentes.
    """

    # El bloqueo evita dos rutas si la petición llega repetida.
    orden_produccion = (
        OrdenProduccion.objects.select_for_update()
        .filter(id=orden_produccion_id)
        .first()
    )
    if orden_produccion is None:
        return {
            "exito": False,
            "mensaje": "La orden de producción no existe.",
            "orden_produccion": orden_produccion_id,
        }
    if orden_produccion.estado in (
        OrdenProduccion.Estado.COMPLETADA,
        OrdenProduccion.Estado.CANCELADA,
    ):
        return {
            "exito": False,
            "mensaje": "No se puede crear la ruta de una orden completada o cancelada.",
            "orden_produccion": orden_produccion_id,
        }
    if orden_produccion.pedido_detalle_id is None:
        return {
            "exito": False,
            "mensaje": "La orden no está vinculada a un producto de un pedido.",
            "orden_produccion": orden_produccion_id,
        }

    evaluacion_viabilidad = orden_produccion.evaluacion_viabilidad

    if not evaluacion_viabilidad:
        return {
            "exito": False,
            "mensaje": "La orden no tiene una evaluación de viabilidad asociada.",
            "orden_produccion": orden_produccion_id,
        }

    # Obtener exactamente la fuente técnica evaluada, sea versión solicitada
    # o ProductoVersion del catálogo.
    if evaluacion_viabilidad.evaluacion_comercial_id:
        especificacion_producto = (
            evaluacion_viabilidad.evaluacion_comercial
            .especificacion_producto_solicitado_version
        )
        if (
            especificacion_producto is None
            or orden_produccion.pedido_detalle.especificacion_producto_solicitado_version_id
            != especificacion_producto.id
            or evaluacion_viabilidad.producto_version_id is not None
        ):
            return {
                "exito": False,
                "mensaje": "La viabilidad no corresponde a la versión técnica del detalle del pedido.",
                "orden_produccion": orden_produccion_id,
            }
    else:
        especificacion_producto = evaluacion_viabilidad.producto_version
        if (
            especificacion_producto is None
            or orden_produccion.pedido_detalle.producto_version_id != especificacion_producto.id
        ):
            return {
                "exito": False,
                "mensaje": "La viabilidad no corresponde a ProductoVersion del detalle del pedido.",
                "orden_produccion": orden_produccion_id,
            }

    # Reuse the ordered process sequence persisted by the viability evaluation.
    # Recompute only to detect stale or inconsistent evaluations.
    try:
        ruta_especificacion = determinar_ruta_producto(especificacion_producto)
    except EspecificacionComercialAmbigua as exc:
        return {
            "exito": False,
            "mensaje": str(exc),
            "orden_produccion": orden_produccion_id,
        }
    procesos_requeridos = _procesos_evaluados_en_orden(evaluacion_viabilidad)
    validacion_ruta = validar_ruta_completa(procesos_requeridos)
    if not validacion_ruta["valida"] or procesos_requeridos != ruta_especificacion:
        return {
            "exito": False,
            "mensaje": "La secuencia de la evaluación de viabilidad no coincide con la ruta vigente del producto.",
            "orden_produccion": orden_produccion_id,
            "ruta_evaluada": procesos_requeridos,
            "ruta_esperada": ruta_especificacion,
        }
    ancho_corte = orden_produccion.pedido_detalle.ancho_corte
    procesos_requeridos = ruta_de_pedido(especificacion_producto, ancho_corte)

    # Buscar una RutaProduccion activa cuya secuencia de pasos
    # coincida con los procesos requeridos (manejo de tildes simplificado)
    rutas_activas = RutaProduccion.objects.filter(
        estado=RutaProduccion.Estado.ACTIVA
    )

    ruta_produccion = None

    # Función simple para normalizar texto (quitar tildes comunes)
    def normalizar_texto(texto):
        replacements = {
            'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u',
            'Á': 'A', 'É': 'E', 'Í': 'I', 'Ó': 'O', 'Ú': 'U',
        }
        for old, new in replacements.items():
            texto = texto.replace(old, new)
        return texto.strip().lower()
    
    procesos_requeridos_normalizados = [
        normalizar_texto(proceso)
        for proceso in procesos_requeridos
    ]

    for ruta in rutas_activas:

        pasos = list(
            ruta.pasos
            .filter(
                estado=PasoRuta.Estado.ACTIVO
            )
            .order_by("orden_ejecucion")
        )

        procesos_ruta = [
            normalizar_texto(paso.nombre)
            for paso in pasos
        ]

        # Verificar coincidencia exacta de procesos
        if procesos_ruta == procesos_requeridos_normalizados:
            ruta_produccion = ruta
            break

    if not ruta_produccion:
        return {
            "exito": False,
            "mensaje": (
                "No existe una RutaProduccion activa configurada "
                f"para la ruta: {' → '.join(procesos_requeridos)}"
            ),
            "orden_produccion": orden_produccion_id,
            "ruta_requerida": procesos_requeridos,
        }
    

    # Verificar si la orden ya tiene una ruta activa
    orden_ruta_existente = OrdenRuta.objects.filter(
        orden_produccion=orden_produccion,
        estado=OrdenRuta.Estado.ACTIVA,
    ).first()

    if orden_ruta_existente:
        return {
            "exito": False,
            "mensaje": "La orden de producción ya tiene una ruta activa.",
            "orden_ruta": orden_ruta_existente.id,
            "orden_produccion": orden_produccion_id,
        }

    # Crear la nueva ruta para la orden
    orden_ruta = OrdenRuta.objects.create(
        orden_produccion=orden_produccion,
        ruta_produccion=ruta_produccion,
        version=1,
        estado=OrdenRuta.Estado.ACTIVA,
    )

    operaciones_creadas = []

    # Crear las operaciones respetando el orden de los pasos
    for numero_operacion, proceso in enumerate(
        procesos_requeridos,
        start=1,
    ):

        # Buscar el PasoRuta correspondiente usando la misma normalización
        proceso_normalizado = normalizar_texto(proceso)
        
        paso_ruta = next(
            (
                paso
                for paso in ruta_produccion.pasos.filter(
                    estado=PasoRuta.Estado.ACTIVO
                )
                if normalizar_texto(paso.nombre) == proceso_normalizado
            ),
            None,
        )

        if not paso_ruta:
            raise ValueError(
                f"No se encontró el PasoRuta para el proceso '{proceso}'."
            )

        # Buscar la operación existente del paso
        ruta_operacion = (
            RutaOperacion.objects
            .filter(
                ruta_paso=paso_ruta,
                estado=RutaOperacion.Estado.ACTIVA,
            )
            .order_by("orden_ejecucion")
            .first()
        )

        if not ruta_operacion:
            raise ValueError(
                f"No existe una RutaOperacion activa para el proceso '{proceso}'."
            )

        if proceso == refilado_service.PROCESO:
            evaluacion_proceso = refilado_service.evaluar_refilado(
                evaluacion_viabilidad,
                refilado_service.ancho_bobina(especificacion_producto),
                ancho_corte,
                usuario,
            )
        else:
            evaluacion_proceso = (
                evaluacion_viabilidad.evaluaciones_proceso
                .filter(proceso=proceso)
                .order_by("id")
                .first()
            )
        resultado_viabilidad, origen_maquina = _maquina_para_proceso(
            orden_produccion, evaluacion_proceso
        )
        if resultado_viabilidad is None:
            raise ValueError(
                f"No hay ninguna máquina viable para {paso_ruta.nombre}. "
                "Revise la evaluación de viabilidad del producto."
            )

        # Utilizar el tiempo real configurado en RutaOperacion
        tiempo_estandar = ruta_operacion.tiempo_estandar_min

        fecha_inicio = orden_produccion.fecha_inicio_planificada

        from datetime import timedelta

        fecha_fin = fecha_inicio + timedelta(
            minutes=float(tiempo_estandar)
        )

        produccion_operacion = ProduccionOperacion.objects.create(
            orden_ruta=orden_ruta,
            ruta_operacion=ruta_operacion,
            resultado_viabilidad=resultado_viabilidad,
            equipo=resultado_viabilidad.equipo,
            numero_operacion=numero_operacion,
            fecha_inicio_planificada=fecha_inicio,
            fecha_fin_planificada=fecha_fin,
            estado=ProduccionOperacion.Estado.PENDIENTE,
        )

        operaciones_creadas.append({
            "numero": numero_operacion,
            "proceso": proceso,
            "equipo": resultado_viabilidad.equipo.nombre,
            "origen_maquina": origen_maquina,
            "operacion_id": produccion_operacion.id,
            "tiempo_estandar_min": float(tiempo_estandar),
        })

    return {
        "exito": True,
        "mensaje": "Ruta de producción creada correctamente",
        "orden_ruta": orden_ruta.id,
        "orden_produccion": orden_produccion_id,
        "ruta_produccion": ruta_produccion.codigo,
        "procesos": procesos_requeridos,
        "operaciones_creadas": operaciones_creadas,
    }


def iniciar_produccion(orden_produccion_id, usuario, observaciones=""):
    orden_produccion = OrdenProduccion.objects.get(id=orden_produccion_id)

    # La ruta confirmada por el responsable de producción es la que puede
    # comenzar. La aprobación registra la selección final de equipos.
    if orden_produccion.estado != OrdenProduccion.Estado.APROBADA_JEFE:
        return {
            "exito": False,
            "mensaje": "La orden debe estar aprobada por el responsable de producción para iniciar",
            "orden_produccion": orden_produccion_id,
        }

    # La orden debe tener una ruta configurada
    if not orden_produccion.rutas.exists():
        return {
            "exito": False,
            "mensaje": "La orden no tiene ruta de producción configurada",
            "orden_produccion": orden_produccion_id,
        }

    orden_ruta = orden_produccion.rutas.first()

    # Obtener operaciones ordenadas
    operaciones = orden_ruta.operaciones.all().order_by("numero_operacion")

    if not operaciones.exists():
        return {
            "exito": False,
            "mensaje": "La ruta no tiene operaciones configuradas",
            "orden_produccion": orden_produccion_id,
        }

    primera_operacion = operaciones.first()
    from apps.produccion.services.ejecucion_produccion_service import iniciar_operacion

    inicio = iniciar_operacion(
        produccion_operacion_id=primera_operacion.id,
        usuario=usuario,
        observaciones=observaciones,
    )
    if not inicio.get("exito"):
        return inicio

    primera_operacion.refresh_from_db()

    orden_produccion.estado = OrdenProduccion.Estado.EN_PROCESO
    if observaciones:
        orden_produccion.observaciones += f"\n{observaciones}"
    orden_produccion.save(update_fields=["estado", "observaciones", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Producción iniciada correctamente",
        "orden_produccion": str(orden_produccion.id),
        "numero_orden": orden_produccion.numero,
        "fecha_inicio": inicio.get("fecha_inicio"),
        "operacion_iniciada": {
            "operacion_id": primera_operacion.id,
            "numero_operacion": primera_operacion.numero_operacion,
            "equipo": primera_operacion.equipo.nombre if primera_operacion.equipo else None,
            "estado": primera_operacion.estado,
        },
        "total_operaciones": operaciones.count(),
    }
