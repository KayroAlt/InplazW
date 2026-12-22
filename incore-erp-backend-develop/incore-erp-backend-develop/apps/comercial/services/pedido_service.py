"""
Servicio para gestión de pedidos.

Flujo:
CotizacionVersion → Pedido → PedidoDetalle
"""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.contrib.auth.models import Group

from apps.comercial.models import (
    Comunicacion,
    CotizacionVersion,
    Cotizacion,
    Pedido,
    PedidoDetalle,
    SolicitudComercial,
)
from apps.productos.models import ProductoVersion


def _notificar_jefe_produccion_pedido_confirmado(pedido):
    """Notifica al Jefe de Producción cada pedido confirmado para generar sus OT."""
    from apps.notificacion.services import crear_notificacion_unica

    grupo = Group.objects.filter(name="Jefe de Producción").first()
    if not grupo:
        return False

    destinatarios = grupo.user_set.filter(is_active=True).distinct()
    if not destinatarios.exists():
        return False

    for destinatario in destinatarios:
        crear_notificacion_unica(
            usuario=destinatario,
            clave_evento=f"pedido:{pedido.id}:confirmado:jefe:{destinatario.id}",
            tipo="pedido_listo_orden_trabajo",
            titulo="Pedido confirmado: generar órdenes de trabajo",
            mensaje=(
                f"El pedido {pedido.numero} fue aceptado por el cliente y confirmado "
                "comercialmente. Revise sus productos y genere una OT individual para cada uno."
            ),
            prioridad="media",
            entidad_tipo="pedido",
            entidad_id=pedido.id,
        )
    return True


@transaction.atomic
def crear_pedido_desde_cotizacion(
    cotizacion_version_id,
    usuario,
    fecha_entrega_comprometida=None,
    observaciones="",
):
    """
    Crea un pedido a partir de una versión de cotización aprobada.
    
    Requiere que la cotización esté aprobada/aceptada.
    """
    cotizacion_version = CotizacionVersion.objects.select_related(
        'cotizacion__solicitud_comercial__cuenta_comercial'
    ).get(id=cotizacion_version_id)
    
    # Verificar que la versión esté aceptada
    if cotizacion_version.estado != CotizacionVersion.Estado.ACEPTADA:
        return {
            "exito": False,
            "mensaje": "Solo se pueden crear pedidos desde cotizaciones aceptadas",
            "cotizacion_version": cotizacion_version_id,
            "estado_actual": cotizacion_version.estado,
        }

    from apps.comercial.services.revision_tecnica_service import _es_producto_nuevo
    from apps.comercial.models import RevisionTecnicaOferta, RevisionTecnicaProducto
    detalles_cotizados = list(cotizacion_version.detalles.select_related(
        "producto_version__producto", "especificacion_producto_solicitado_version"
    ))
    no_viables = [detalle for detalle in detalles_cotizados if _es_producto_nuevo(detalle)]
    revision_cotizacion = RevisionTecnicaOferta.objects.filter(cotizacion_version=cotizacion_version).first()
    if no_viables:
        aprobados = {
            evaluacion.cotizacion_detalle_id
            for evaluacion in revision_cotizacion.productos.filter(estado=RevisionTecnicaProducto.Estado.APROBADO)
        } if revision_cotizacion else set()
        if not revision_cotizacion or any(detalle.id not in aprobados for detalle in no_viables):
            return {"exito": False, "mensaje": "No se puede convertir a pedido: los productos no viables requieren aprobación previa del Jefe de Producción."}
    
    # Verificar que la cotización esté activa
    if cotizacion_version.cotizacion.estado != Cotizacion.Estado.ACTIVA:
        return {
            "exito": False,
            "mensaje": "La cotización debe estar activa para crear un pedido",
            "cotizacion": cotizacion_version.cotizacion.id,
            "estado_cotizacion": cotizacion_version.cotizacion.estado,
        }

    pedido_existente = Pedido.objects.select_for_update().filter(
        cotizacion_id=cotizacion_version.cotizacion_id,
    ).first()
    if pedido_existente:
        return {
            "exito": True,
            "mensaje": "Se conserva el pedido existente para esta cotización.",
            "pedido": pedido_existente.id,
            "numero": pedido_existente.numero,
            "cotizacion_version": cotizacion_version_id,
            "ya_existente": True,
        }

    if not cotizacion_version.comunicaciones.filter(
        evento_oferta=Comunicacion.EventoOferta.ACEPTACION
    ).exists():
        return {
            "exito": False,
            "mensaje": "La versión aceptada no tiene una comunicación de aceptación verificable; requiere revisión manual.",
            "cotizacion_version": cotizacion_version_id,
        }
    
    # Verificar que no exista ya un pedido para esta versión
    if cotizacion_version.pedidos.exists():
        return {
            "exito": False,
            "mensaje": "Ya existe un pedido para esta versión de cotización",
            "cotizacion_version": cotizacion_version_id,
        }
    
    cuenta_comercial = cotizacion_version.cotizacion.solicitud_comercial.cuenta_comercial
    
    # Generar número de pedido
    numero_pedido = f"PED-00{cotizacion_version.id}"
    
    # Verificar unicidad del número
    if Pedido.objects.filter(numero=numero_pedido).exists():
        contador = 1
        while Pedido.objects.filter(numero=f"{numero_pedido}-{contador}").exists():
            contador += 1
        numero_pedido = f"{numero_pedido}-{contador}"
    
    # Fecha de entrega por defecto (30 días)
    if not fecha_entrega_comprometida:
        from datetime import timedelta
        fecha_entrega_comprometida = timezone.now() + timedelta(days=30)
    
    # Crear pedido
    pedido = Pedido.objects.create(
        cotizacion_version=cotizacion_version,
        cotizacion=cotizacion_version.cotizacion,
        cuenta_comercial=cuenta_comercial,
        numero=numero_pedido,
        fecha_pedido=timezone.now(),
        estado=Pedido.Estado.BORRADOR,
        fecha_entrega_comprometida=fecha_entrega_comprometida,
        observaciones=observaciones,
    )
    
    # Actualizar estado de solicitud
    solicitud = cotizacion_version.cotizacion.solicitud_comercial
    solicitud.estado = SolicitudComercial.Estado.CONFIRMADA
    solicitud.save(update_fields=["estado", "updated_at"])
    
    return {
        "exito": True,
        "mensaje": "Pedido creado correctamente desde cotización",
        "pedido": pedido.id,
        "numero": pedido.numero,
        "cotizacion_version": cotizacion_version_id,
        "cuenta_comercial": cuenta_comercial.id,
        "fecha_entrega_comprometida": pedido.fecha_entrega_comprometida,
    }


@transaction.atomic
def crear_detalle_pedido(
    pedido_id,
    producto_version_id,
    cantidad,
    precio_unitario,
    fecha_entrega_comprometida=None,
    observaciones="",
):
    """
    Crea manualmente un detalle de pedido.

    Solo permite crear detalles para pedidos cuya
    cotización asociada haya sido aceptada.
    """

    pedido = Pedido.objects.select_related(
        "cotizacion_version"
    ).get(id=pedido_id)

    # El pedido debe provenir de una cotización aceptada
    if pedido.cotizacion_version.estado != CotizacionVersion.Estado.ACEPTADA:
        return {
            "exito": False,
            "mensaje": "Solo se pueden agregar detalles a pedidos cuya cotización haya sido aceptada",
            "cotizacion_version": pedido.cotizacion_version.id,
            "estado_actual": pedido.cotizacion_version.estado,
        }

    producto_version = ProductoVersion.objects.get(id=producto_version_id)

    cantidad = Decimal(str(cantidad))
    precio_unitario = Decimal(str(precio_unitario))

    if cantidad <= 0:
        return {
            "exito": False,
            "mensaje": "La cantidad debe ser mayor a cero",
        }

    if precio_unitario < 0:
        return {
            "exito": False,
            "mensaje": "El precio unitario no puede ser negativo",
        }

    precio_total = (cantidad * precio_unitario).quantize(
        Decimal("0.01")
    )

    if not fecha_entrega_comprometida:
        fecha_entrega_comprometida = pedido.fecha_entrega_comprometida

    detalle = PedidoDetalle.objects.create(
        pedido=pedido,
        producto_version=producto_version,
        cantidad=cantidad,
        precio_unitario=precio_unitario,
        precio_total=precio_total,
        fecha_entrega_comprometida=fecha_entrega_comprometida,
        observaciones=observaciones,
    )

    return {
        "exito": True,
        "mensaje": "Detalle de pedido creado correctamente",
        "pedido_detalle": detalle.id,
        "pedido": pedido_id,
        "producto_version": producto_version_id,
        "precio_total": float(precio_total),
    }


@transaction.atomic
def crear_detalles_pedido_desde_cotizacion(
    pedido_id,
    usuario,
    cotizacion_version_id=None,
):
    """
    Crea automáticamente los detalles de un pedido
    copiando los detalles de la cotización asociada.

    Nueva responsabilidad: Resuelve ProductoVersion para cada detalle.
    Si el detalle viene de una especificación solicitada, busca o crea
    el producto correspondiente en el catálogo.
    """
    # Import tardío para evitar circularidad
    from apps.productos.services.producto_creation_service import resolver_producto_para_detalle

    pedido = Pedido.objects.select_related(
        "cotizacion_version", "cotizacion"
    ).get(id=pedido_id)
    version_vigente = pedido.versiones_aceptadas.filter(vigente=True).first()
    cotizacion_version = CotizacionVersion.objects.select_related("cotizacion").get(
        pk=cotizacion_version_id or (
            version_vigente.cotizacion_version_id if version_vigente else pedido.cotizacion_version_id
        )
    )
    quote_id = pedido.cotizacion_id or pedido.cotizacion_version.cotizacion_id
    if cotizacion_version.cotizacion_id != quote_id:
        return {"exito": False, "mensaje": "La versión no pertenece a la cotización del pedido."}

    # La cotización debe estar aceptada
    if cotizacion_version.estado != CotizacionVersion.Estado.ACEPTADA:
        return {
            "exito": False,
            "mensaje": "Solo se pueden crear detalles desde una cotización aceptada",
            "cotizacion_version": cotizacion_version.id,
            "estado_actual": cotizacion_version.estado,
        }

    from apps.comercial.models import PedidoVersionAceptada
    from apps.comercial.services.revision_tecnica_service import (
        registrar_version_aceptada,
    )

    version_aceptada = PedidoVersionAceptada.objects.filter(
        pedido=pedido,
        cotizacion_version=cotizacion_version,
    ).first()
    if not version_aceptada:
        aceptacion = Comunicacion.objects.filter(
            cotizacion_version=cotizacion_version,
            evento_oferta=Comunicacion.EventoOferta.ACEPTACION,
        ).order_by("-created_at", "-id").first()
        version_aceptada = registrar_version_aceptada(
            pedido,
            cotizacion_version,
            aceptacion,
        )

    detalles_version = pedido.detalles.filter(version_aceptada=version_aceptada)
    if detalles_version.exists():
        return {
            "exito": True,
            "mensaje": "Los detalles de esta versión ya existen.",
            "pedido": pedido_id,
            "detalles_creados": list(detalles_version.values_list("id", flat=True)),
            "cantidad_detalles": detalles_version.count(),
            "ya_existentes": True,
        }

    # La cotización debe tener al menos un detalle
    if not cotizacion_version.detalles.exists():
        return {
            "exito": False,
            "mensaje": "La versión de cotización no tiene detalles",
            "cotizacion_version": cotizacion_version.id,
            "pedido": pedido_id,
        }

    # Copiar los detalles aceptados de la cotización
    detalles_creados = []
    productos_creados = []

    for detalle_cotizacion in cotizacion_version.detalles.all():

        # Obtener la especificación del producto nuevo
        especificacion_version = (
            detalle_cotizacion.especificacion_producto_solicitado_version
        )

        # La aceptación comercial de la cotización no sustituye la aprobación
        # técnica. Las especificaciones nuevas conservan el flujo de aprobación
        # del Jefe de Producción; aquí no se modifica el estado de viabilidad.

        # Resolver producto_version para este detalle
        resultado_resolucion = resolver_producto_para_detalle(
            detalle_cotizacion,
            usuario
        )

        if not resultado_resolucion["exito"]:
            raise ValidationError(
                f"Error resolviendo producto para detalle {detalle_cotizacion.id}: "
                f"{resultado_resolucion['mensaje']}"
            )

        producto_version = resultado_resolucion["producto_version"]

        if resultado_resolucion["creado"]:
            productos_creados.append(producto_version.producto.id)


        detalle_pedido = PedidoDetalle.objects.create(
            pedido=pedido,
            version_aceptada=version_aceptada,
            especificacion_producto_solicitado_version=(
                detalle_cotizacion.especificacion_producto_solicitado_version
            ),
            producto_version=producto_version,
            cantidad=detalle_cotizacion.cantidad,
            precio_unitario=detalle_cotizacion.precio_unitario,
            precio_total=detalle_cotizacion.precio_total,
            unidad_comercial=detalle_cotizacion.unidad_comercial,
            venta_por=detalle_cotizacion.venta_por,
            peso_kg=detalle_cotizacion.peso_kg,
            fecha_entrega_comprometida=pedido.fecha_entrega_comprometida,
            observaciones=(
                f"Copiado de cotización versión "
                f"{cotizacion_version.version}"
            ),
        )

        detalles_creados.append(detalle_pedido.id)

    return {
        "exito": True,
        "mensaje": (
            f"Detalles de pedido creados correctamente "
            f"({len(detalles_creados)}, {len(productos_creados)} productos nuevos)"
        ),
        "pedido": pedido_id,
        "detalles_creados": detalles_creados,
        "cantidad_detalles": len(detalles_creados),
        "productos_creados": productos_creados,
    }


@transaction.atomic
def confirmar_pedido(
    pedido_id,
    usuario,
    observaciones="",
    confirmacion_aceptada=True,
):
    """Confirma comercialmente el pedido y lo envía al Jefe para generar OT individuales."""
    if not confirmacion_aceptada:
        return {"exito": False, "mensaje": "Debe aceptar la declaración de revisión antes de confirmar el pedido."}

    pedido = Pedido.objects.select_for_update(of=("self",)).select_related(
        "cuenta_comercial__ejecutivo_asignado"
    ).get(id=pedido_id)
    if pedido.estado != Pedido.Estado.BORRADOR:
        return {
            "exito": False,
            "mensaje": "Solo se pueden aprobar comercialmente pedidos en borrador.",
            "estado_actual": pedido.estado,
        }

    detalles_vigentes = list(
        pedido.detalles.filter(version_aceptada__vigente=True)
        .select_for_update(of=("self",)).select_related(
            "producto_version__producto",
            "especificacion_producto_solicitado_version",
        ).order_by("id")
    )
    if not detalles_vigentes:
        return {"exito": False, "mensaje": "El pedido no tiene detalles vigentes."}

    # Se conserva la barrera de viabilidad: un producto no viable debe tener
    # aprobación técnica. La homologación se realiza después de aceptar la OT.
    from apps.comercial.services.revision_tecnica_service import (
        _es_producto_nuevo as _requiere_revision_jefe,
        revision_tecnica_pedido_aprobada,
    )
    productos_no_viables = [d for d in detalles_vigentes if _requiere_revision_jefe(d)]
    if productos_no_viables and not revision_tecnica_pedido_aprobada(pedido):
        return {
            "exito": False,
            "mensaje": "Los productos no viables requieren aprobación del Jefe de Producción antes de la aprobación comercial.",
        }

    # Todo producto del pedido obtiene lote al confirmarlo, incluso si el
    # producto ya existía y no necesitó una revisión técnica nueva.
    from apps.produccion.services.lote_service import asegurar_lote_pedido_detalle

    try:
        for detalle in detalles_vigentes:
            asegurar_lote_pedido_detalle(detalle)
    except ValueError as error:
        # Las secuencias PostgreSQL no revierten nextval(); los registros sí.
        # Dejamos el pedido sin confirmar y evitamos persistir lotes parciales.
        transaction.set_rollback(True)
        return {"exito": False, "mensaje": str(error)}

    pedido.estado = Pedido.Estado.CONFIRMADO
    pedido.aprobado_comercialmente_por = usuario
    pedido.fecha_aprobacion_comercial = timezone.now()
    pedido.observaciones_aprobacion_comercial = (observaciones or "").strip()
    pedido.save(update_fields=[
        "estado",
        "aprobado_comercialmente_por",
        "fecha_aprobacion_comercial",
        "observaciones_aprobacion_comercial",
        "updated_at",
    ])

    notificacion_jefe = _notificar_jefe_produccion_pedido_confirmado(pedido)
    return {
        "exito": True,
        "mensaje": "Pedido confirmado comercialmente y enviado al Jefe de Producción para generar las órdenes de trabajo.",
        "pedido": pedido_id,
        "estado": pedido.estado,
        "notificacion_jefe_produccion_enviada": notificacion_jefe,
        "notificacion_almacenes_enviada": False,
        "flujo_directo_produccion": False,
        "ordenes_produccion": [],
        "cantidad_ordenes_produccion": 0,
    }


@transaction.atomic
def habilitar_pedido_produccion(pedido_id, usuario, observaciones=""):
    """Habilita el pedido solo cuando todas sus OT fueron aceptadas y homologadas."""
    pedido = Pedido.objects.select_for_update().get(id=pedido_id)
    if pedido.estado != Pedido.Estado.CONFIRMADO:
        return {
            "exito": False,
            "mensaje": "Solo se pueden habilitar pedidos confirmados.",
            "estado_actual": pedido.estado,
        }
    if not pedido.aprobado_comercialmente_por_id or not pedido.fecha_aprobacion_comercial:
        return {"exito": False, "mensaje": "El pedido requiere aprobación comercial registrada."}

    detalles_vigentes = list(
        pedido.detalles.filter(version_aceptada__vigente=True).select_related(
            "producto_version__producto",
            "especificacion_producto_solicitado_version__especificacion_producto_solicitado"
            "__producto_version_creado__producto",
        )
    )
    if not detalles_vigentes:
        return {"exito": False, "mensaje": "El pedido no tiene detalles vigentes."}

    from apps.produccion.models import OrdenProduccion
    from apps.productos.services.homologacion_service import (
        mensaje_bloqueo_homologacion,
        producto_version_de_pedido_detalle,
    )

    for detalle in detalles_vigentes:
        orden = detalle.ordenes_produccion.order_by("-created_at", "-id").first()
        if not orden:
            return {
                "exito": False,
                "mensaje": f"El producto del detalle {detalle.id} todavía no tiene una orden de trabajo.",
                "pedido_detalle": detalle.id,
            }
        if orden.estado_revision_comercial != OrdenProduccion.EstadoRevisionComercial.ACEPTADA:
            return {
                "exito": False,
                "mensaje": f"La orden {orden.numero} todavía no fue aceptada por Comercial.",
                "orden_produccion": orden.id,
            }
        producto_version = producto_version_de_pedido_detalle(detalle, orden.evaluacion_viabilidad)
        bloqueo = mensaje_bloqueo_homologacion(producto_version)
        if bloqueo:
            return {
                "exito": False,
                "mensaje": bloqueo,
                "pedido_detalle": detalle.id,
            }

    pedido.estado = Pedido.Estado.HABILITADO_PRODUCCION
    pedido.habilitado_produccion_por = usuario
    pedido.fecha_habilitacion_produccion = timezone.now()
    pedido.observaciones_habilitacion_produccion = (observaciones or "").strip()
    pedido.save(update_fields=[
        "estado", "habilitado_produccion_por", "fecha_habilitacion_produccion",
        "observaciones_habilitacion_produccion", "updated_at",
    ])
    return {
        "exito": True,
        "mensaje": "Pedido habilitado para producción: todas las OT fueron aceptadas y sus productos están homologados.",
        "pedido": pedido_id,
        "estado": pedido.estado,
    }


def obtener_pedido_con_detalles(pedido_id):
    """
    Obtiene un pedido con todos sus detalles y relacionados.
    """
    pedido = Pedido.objects.select_related(
        'cotizacion_version__cotizacion__solicitud_comercial',
        'cotizacion_version__cotizacion',
        'cuenta_comercial',
        'cotizacion',
    ).prefetch_related(
        'detalles__ordenes_produccion',
        'detalles__borrador_revision_fabricacion',
        'versiones_aceptadas__cotizacion_version__cotizacion',
        'versiones_aceptadas__comunicacion_aceptacion',
        'versiones_aceptadas__revision_tecnica__productos__evaluador',
        'versiones_aceptadas__detalles__producto_version__producto__categoria',
        'versiones_aceptadas__detalles__especificacion_producto_solicitado_version__categoria_producto',
        'versiones_aceptadas__detalles__ordenes_produccion',
        'versiones_aceptadas__detalles__borrador_revision_fabricacion',
        'versiones_aceptadas__detalles__evaluaciones_tecnicas__evaluador',
    ).get(id=pedido_id)

    def serializar_detalle(detalle):
        producto_version = detalle.producto_version
        producto = producto_version.producto if producto_version else None
        especificacion = detalle.especificacion_producto_solicitado_version
        
        evaluacion = next(iter(detalle.evaluaciones_tecnicas.all()), None)

        snapshot = (
            evaluacion.especificacion_snapshot
            if evaluacion and evaluacion.especificacion_snapshot
            else None
        )

        if snapshot is None:
            from apps.comercial.services.revision_tecnica_service import (
                crear_snapshot_tecnico_detalle,
            )

            snapshot = crear_snapshot_tecnico_detalle(detalle)

        orden_produccion = (
            detalle.ordenes_produccion
            .order_by("-created_at", "-id")
            .first()
        )
        borrador_revision = getattr(
            detalle, "borrador_revision_fabricacion", None
        )

        peso_unitario = None
        if detalle.version_aceptada_id:
            detalles_cotizacion = (
                detalle.version_aceptada.cotizacion_version.detalles
            )
            if detalle.especificacion_producto_solicitado_version_id:
                detalle_cotizacion = detalles_cotizacion.filter(
                    especificacion_producto_solicitado_version_id=(
                        detalle.especificacion_producto_solicitado_version_id
                    )
                ).first()
            elif detalle.producto_version_id:
                detalle_cotizacion = detalles_cotizacion.filter(
                    producto_version_id=detalle.producto_version_id
                ).first()
            else:
                detalle_cotizacion = None

            if detalle_cotizacion:
                peso_unitario = detalle_cotizacion.peso_unitario_kg

        return {
            "id": detalle.id,
            "version_aceptada_id": detalle.version_aceptada_id,
            "es_historico": bool(detalle.version_aceptada_id and not detalle.version_aceptada.vigente),
            "especificacion_snapshot": snapshot,
            "estado_revision_tecnica": evaluacion.estado if evaluacion else None,
            "observacion_tecnica": evaluacion.observacion_tecnica if evaluacion else "",
            "producto_version": ({
                "id": producto_version.id,
                "numero_version": producto_version.numero_version,
                "codigo": producto.codigo,
                "nombre": producto.nombre,
                "descripcion": producto.descripcion,
                "unidad_medida": producto.unidad_medida,
                "estado_homologacion": producto.estado_homologacion,
                "numero_homologacion": producto.numero_homologacion,
                "categoria": producto.categoria.nombre,
                "material": producto_version.material,
                "capas": producto_version.capas,
                "micraje": str(producto_version.micraje) if producto_version.micraje is not None else None,
                "color_bolsa": producto_version.color_bolsa,
                "impresion": producto_version.impresion,
                "color_impresion": producto_version.color_impresion,
                "metros": str(producto_version.metros) if producto_version.metros is not None else None,
                "medio": producto_version.medio,
                "refilado": producto_version.refilado,
                "laminado": producto_version.laminado,
            } if producto_version and producto else None),
            "especificacion_producto_solicitado_version": (
                {
                    "id": especificacion.id,
                    "version": especificacion.version,
                    "categoria": especificacion.categoria_producto.nombre,
                    "material": especificacion.material,
                    "capas": especificacion.capas,
                    "micraje": str(especificacion.micraje) if especificacion.micraje is not None else None,
                    "apto_alimento": especificacion.apto_alimento,
                    "impresion": especificacion.impresion,
                    "color_impresion": especificacion.color_impresion,
                    "tratamiento_impresion": especificacion.tratamiento_impresion,
                    "otras_caracteristicas": especificacion.otras_caracteristicas,
                } if especificacion else None
            ),
            "cantidad": float(detalle.cantidad),
            "unidad_comercial": detalle.unidad_comercial,
            "venta_por": detalle.venta_por,
            "peso_kg": float(detalle.peso_kg) if detalle.peso_kg is not None else None,
            "peso_unitario_kg": (
                str(peso_unitario) if peso_unitario is not None else None
            ),
            "numero_registro_lote": detalle.numero_registro_lote,
            "lote": detalle.lote,
            "precio_unitario": float(detalle.precio_unitario),
            "precio_total": float(detalle.precio_total),
            "fecha_entrega_comprometida": detalle.fecha_entrega_comprometida,
            "observaciones": detalle.observaciones,
            "produccion_asociada": orden_produccion is not None,
            "orden_produccion_id": orden_produccion.id if orden_produccion else None,
            "orden_produccion_numero": orden_produccion.numero if orden_produccion else None,
            "orden_produccion_lote": (
                detalle.lote
                or (orden_produccion.lote if orden_produccion else None)
                or (borrador_revision.lote if borrador_revision else None)
            ),
            "orden_produccion_estado": orden_produccion.estado if orden_produccion else None,
        }

    versiones = list(pedido.versiones_aceptadas.all())
    version_actual = next((version for version in versiones if version.vigente), None)
    detalles_actuales = (
        list(version_actual.detalles.all())
        if version_actual
        else list(pedido.detalles.filter(version_aceptada__isnull=True))
    )
    detalles_data = [serializar_detalle(detalle) for detalle in detalles_actuales]
    historial_versiones = []
    for version in versiones:
        revision = getattr(version, "revision_tecnica", None)
        historial_versiones.append({
            "id": version.id,
            "cotizacion_version_id": version.cotizacion_version_id,
            "numero": version.cotizacion_version.version,
            "moneda": version.moneda,
            "precio_total": str(version.precio_total),
            "condiciones_comerciales": version.condiciones_comerciales,
            "vigente": version.vigente,
            "fecha_aceptacion": version.comunicacion_aceptacion.created_at if version.comunicacion_aceptacion else None,
            "revision_tecnica": ({
                "id": revision.id,
                "estado": revision.estado,
                "fecha_inicio": revision.fecha_inicio,
                "fecha_finalizacion": revision.fecha_finalizacion,
                "productos": [{
                    "id": evaluacion.id,
                    "pedido_detalle_id": evaluacion.pedido_detalle_id,
                    "estado": evaluacion.estado,
                    "observacion_tecnica": evaluacion.observacion_tecnica,
                    "evaluador": evaluacion.evaluador.get_full_name() if evaluacion.evaluador else None,
                    "fecha_evaluacion": evaluacion.fecha_evaluacion,
                } for evaluacion in revision.productos.all()],
            } if revision else None),
            "detalles": [serializar_detalle(detalle) for detalle in version.detalles.all()],
        })

    subtotal = version_actual.precio_total if version_actual else pedido.cotizacion_version.precio_total
    moneda_actual = version_actual.moneda if version_actual else pedido.cotizacion_version.moneda
    saldo = max(subtotal - pedido.anticipo_recibido, Decimal("0.00"))
    excedente = max(pedido.anticipo_recibido - subtotal, Decimal("0.00"))
    cuenta = pedido.cuenta_comercial
    cliente_nombre = (
        cuenta.nombre_comercial
        or cuenta.razon_social
        or " ".join(filter(None, [cuenta.nombres, cuenta.apellido_paterno, cuenta.apellido_materno]))
        or cuenta.alias
        or f"Cliente {cuenta.codigo_cliente}"
    )
    
    return {
        "pedido": {
            "id": pedido.id,
            "numero": pedido.numero,
            "fecha_pedido": pedido.fecha_pedido,
            "estado": pedido.estado,
            "aprobado_comercialmente_por": pedido.aprobado_comercialmente_por_id,
            "fecha_aprobacion_comercial": pedido.fecha_aprobacion_comercial,
            "habilitado_produccion_por": pedido.habilitado_produccion_por_id,
            "fecha_habilitacion_produccion": pedido.fecha_habilitacion_produccion,
            "fecha_entrega_comprometida": pedido.fecha_entrega_comprometida,
            "observaciones": pedido.observaciones,
            "anticipo_recibido": str(pedido.anticipo_recibido),
            "saldo_por_cobrar": str(saldo),
            "excedente_anticipo": str(excedente),
            "alerta_excedente_anticipo": excedente > 0,
            "cuenta_comercial": {
                "id": pedido.cuenta_comercial.id,
                "razon_social": pedido.cuenta_comercial.razon_social,
                "nombre": cliente_nombre,
                "alias": pedido.cuenta_comercial.alias,
            },
            "cotizacion_version": {
                "id": pedido.cotizacion_version.id,
                "origen": True,
                "version": pedido.cotizacion_version.version,
                "cotizacion_numero": pedido.cotizacion_version.cotizacion.numero,
                "moneda": pedido.cotizacion_version.moneda,
                "precio_total": str(pedido.cotizacion_version.precio_total),
            },
            "version_cotizacion_vigente": ({
                "id": version_actual.cotizacion_version_id,
                "numero": version_actual.cotizacion_version.version,
                "moneda": moneda_actual,
                "precio_total": str(subtotal),
            } if version_actual else None),
        },
        "detalles": detalles_data,
        "cantidad_detalles": len(detalles_data),
        "historial_versiones": historial_versiones,
    }
