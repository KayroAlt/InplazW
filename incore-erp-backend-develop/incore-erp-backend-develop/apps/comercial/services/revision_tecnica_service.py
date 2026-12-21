from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from datetime import date, datetime
from decimal import Decimal
from django.db.models.fields.files import FieldFile

from apps.comercial.models import (
    Comunicacion,
    CotizacionVersion,
    Pedido,
    PedidoDetalle,
    PedidoVersionAceptada,
    RevisionTecnicaOferta,
    RevisionTecnicaProducto,
)


SNAPSHOT_FIELDS = (
    "forma_pago",
    "validez_dias",
    "plazo_entrega_dias",
    "tipo_dias",
    "inicio_plazo",
    "fecha_entrega_comprometida",
    "tipo_lugar_entrega",
    "departamento_destino",
    "ciudad_destino",
    "ubicacion_cliente_id",
    "sucursal_inplaz",
    "observaciones_comerciales",
    "venta_por",
)


def _condiciones_snapshot(version):
    snapshot = {}
    for field in SNAPSHOT_FIELDS:
        value = getattr(version, field)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        snapshot[field] = value
    return snapshot


def _json_snapshot_value(value):
    if isinstance(value, FieldFile):
        return value.name if value else None
    if isinstance(value, Decimal):
        # Keep decimal precision in immutable technical history while storing
        # a JSON-compatible value.
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_json_snapshot_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_snapshot_value(item) for key, item in value.items()}
    return value


def _snapshot_model(instance, exclude=()):
    if instance is None:
        return None
    excluded = set(exclude)
    return {
        field.name: _json_snapshot_value(getattr(instance, field.attname))
        for field in instance._meta.concrete_fields
        if field.name not in excluded and field.attname not in excluded
    }



def crear_snapshot_tecnico_detalle(detalle):
    """
    Construye el snapshot técnico respetando la fuente de información
    de la versión aceptada.

    Prioridad:
    1. Especificación solicitada vinculada al detalle aceptado.
    2. Versión de producto del catálogo.
    """
    version_producto = detalle.producto_version
    producto = version_producto.producto if version_producto else None
    especificacion_solicitada = detalle.especificacion_producto_solicitado_version

    # Priorizar siempre la especificación solicitada vinculada
    # al detalle aceptado. Esta es la versión congelada en la cotización.
    if especificacion_solicitada:
        categoria = especificacion_solicitada.categoria_producto

        bolsa = next(
            iter(especificacion_solicitada.especificacion_bolsa_version.all()),
            None,
        )
        bobina = next(
            iter(especificacion_solicitada.especificacion_bobina_version.all()),
            None,
        )

        return {
            "tipo": "solicitado",
            "codigo": producto.codigo if producto else None,
            "nombre": producto.nombre if producto else categoria.nombre,
            "descripcion": (
                producto.descripcion
                if producto
                else "Especificación solicitada por el cliente"
            ),
            "unidad_medida": producto.unidad_medida if producto else None,
            "estado_homologacion": (
                producto.estado_homologacion if producto else None
            ),
            "numero_homologacion": (
                producto.numero_homologacion if producto else None
            ),
            "version": _snapshot_model(
                especificacion_solicitada,
                exclude=("especificacion_producto_solicitado", "usuario"),
            ),
            "especificacion_bolsa": _snapshot_model(
                bolsa,
                exclude=("especificacion_producto_version",),
            ),
            "especificacion_bobina": _snapshot_model(
                bobina,
                exclude=("especificacion_producto_version",),
            ),
        }

    # Si no existe especificación solicitada, utilizar el catálogo.
    if version_producto and producto:
        return {
            "tipo": "catalogo",
            "codigo": producto.codigo,
            "nombre": producto.nombre,
            "descripcion": producto.descripcion,
            "unidad_medida": producto.unidad_medida,
            "estado_homologacion": producto.estado_homologacion,
            "numero_homologacion": producto.numero_homologacion,
            "version": _snapshot_model(
                version_producto,
                exclude=("producto",),
            ),
            "especificacion_bolsa": _snapshot_model(
                getattr(version_producto, "especificacion_bolsa", None),
                exclude=("producto_version",),
            ),
            "especificacion_bobina": _snapshot_model(
                getattr(version_producto, "especificacion_bobina", None),
                exclude=("producto_version",),
            ),
        }

    return {
        "tipo": "sin_referencia",
        "codigo": None,
        "nombre": "Producto no disponible",
    }


def _tiene_produccion_activa(pedido):
    from apps.produccion.models import OrdenProduccion

    return OrdenProduccion.objects.filter(
        pedido_detalle__pedido=pedido,
        pedido_detalle__version_aceptada__vigente=True,
    ).exclude(estado=OrdenProduccion.Estado.CANCELADA).exists()


def validar_nueva_version_cotizacion(cotizacion, version_nueva=None):
    """Allow a new quote revision only after the active technical review observed it."""
    ultima_aceptada = cotizacion.versiones.filter(
        estado=CotizacionVersion.Estado.ACEPTADA
    ).order_by("-version").first()
    if not ultima_aceptada:
        return None

    registro = getattr(ultima_aceptada, "pedido_version_aceptada", None)
    revision = getattr(registro, "revision_tecnica", None) if registro else None
    pedido = registro.pedido if registro else None
    if not revision or revision.estado != RevisionTecnicaOferta.Estado.OBSERVADA:
        return {
            "exito": False,
            "mensaje": "Solo se puede crear otra versión si la revisión técnica vigente está observada.",
        }
    if not pedido or pedido.estado != Pedido.Estado.BORRADOR:
        return {
            "exito": False,
            "mensaje": "El pedido debe permanecer en borrador para gestionar una nueva versión observada.",
        }
    if _tiene_produccion_activa(pedido):
        return {
            "exito": False,
            "mensaje": "No se puede sustituir la versión vigente porque el pedido ya tiene producción asociada.",
        }
    if version_nueva and version_nueva.moneda != registro.moneda:
        return {
            "exito": False,
            "mensaje": f"La nueva versión debe conservar la moneda {registro.moneda} de la cotización.",
        }
    return pedido


@transaction.atomic
def registrar_version_aceptada(pedido, cotizacion_version, comunicacion=None):
    if cotizacion_version.estado != CotizacionVersion.Estado.ACEPTADA:
        raise ValidationError("Solo se puede registrar una versión de cotización aceptada.")
    if cotizacion_version.cotizacion_id != pedido.cotizacion_id:
        raise ValidationError("La versión aceptada debe pertenecer a la cotización del pedido.")

    existente = PedidoVersionAceptada.objects.select_for_update().filter(
        cotizacion_version=cotizacion_version,
    ).first()
    if existente:
        if existente.pedido_id != pedido.id:
            raise ValidationError("La versión aceptada ya está asociada a otro pedido.")
        return existente

    actual = PedidoVersionAceptada.objects.select_for_update().filter(
        pedido=pedido,
        vigente=True,
    ).first()
    if actual:
        if actual.moneda != cotizacion_version.moneda:
            raise ValidationError(
                f"La versión nueva debe conservar la moneda {actual.moneda} de la cotización."
            )
        revision = getattr(actual, "revision_tecnica", None)
        if not revision or revision.estado != RevisionTecnicaOferta.Estado.OBSERVADA:
            raise ValidationError("La revisión vigente debe estar observada antes de aceptar otra versión.")
        if pedido.estado != Pedido.Estado.BORRADOR:
            raise ValidationError("El pedido debe estar en borrador para aceptar una versión nueva.")
        if _tiene_produccion_activa(pedido):
            raise ValidationError("No se pueden sustituir detalles cuando el pedido tiene producción asociada.")
        actual.vigente = False
        actual.save(update_fields=["vigente"])

    if comunicacion and (
        comunicacion.cotizacion_version_id != cotizacion_version.id
        or comunicacion.evento_oferta != Comunicacion.EventoOferta.ACEPTACION
    ):
        raise ValidationError("La comunicación vinculada debe ser la aceptación de esta versión.")

    return PedidoVersionAceptada.objects.create(
        pedido=pedido,
        cotizacion_version=cotizacion_version,
        comunicacion_aceptacion=comunicacion,
        moneda=cotizacion_version.moneda,
        precio_total=cotizacion_version.precio_total,
        condiciones_comerciales=_condiciones_snapshot(cotizacion_version),
        vigente=True,
    )


def _notificar_jefe_produccion(revision):
    from apps.notificacion.services import crear_notificacion_unica

    group = Group.objects.filter(name="Jefe de Producción").first()
    if not group:
        return
    version = revision.cotizacion_version or revision.pedido_version_aceptada.cotizacion_version
    pedido = revision.pedido_version_aceptada.pedido if revision.pedido_version_aceptada_id else None
    origen = f"Pedido {pedido.numero}: " if pedido else ""
    for usuario in group.user_set.filter(is_active=True).distinct():
        crear_notificacion_unica(
            usuario=usuario,
            clave_evento=f"revision-tecnica:{revision.id}:nueva:{usuario.id}",
            tipo="revision_tecnica_nueva",
            titulo="Nueva revisión técnica pendiente",
            mensaje=f"{origen}revisar cotización {version.cotizacion.numero} V{version.version}.",
            prioridad="media",
            entidad_tipo="revision_tecnica",
            entidad_id=revision.id,
        )


def _notificar_ejecutivo(revision, tipo, titulo, mensaje, prioridad):
    from apps.notificacion.services import crear_notificacion_unica

    version = revision.cotizacion_version or revision.pedido_version_aceptada.cotizacion_version
    pedido = revision.pedido_version_aceptada.pedido if revision.pedido_version_aceptada_id else None
    solicitud = version.cotizacion.solicitud_comercial
    ejecutivo = solicitud.cuenta_comercial.ejecutivo_asignado
    if ejecutivo is None or not ejecutivo.is_active:
        return
    crear_notificacion_unica(
        usuario=ejecutivo,
        clave_evento=f"revision-tecnica:{revision.id}:{tipo}:{ejecutivo.id}",
        tipo=tipo,
        titulo=titulo,
        mensaje=mensaje,
        prioridad=prioridad,
        entidad_tipo="revision_tecnica",
        entidad_id=revision.id,
    )


def obtener_ultima_evaluacion_viabilidad_detalle(detalle):
    """Obtiene la evaluación automática más reciente de la referencia técnica exacta."""
    from apps.viabilidad.models import EvaluacionViabilidad

    especificacion = getattr(detalle, "especificacion_producto_solicitado_version", None)
    if especificacion:
        evaluaciones_comerciales = especificacion.evaluaciones_comerciales.filter(
            resultado__in=["aprobado", "aprobada", "viable"]
        )
        return EvaluacionViabilidad.objects.filter(
            evaluacion_comercial__in=evaluaciones_comerciales,
            producto_version__isnull=True,
        ).order_by("-created_at", "-id").first()

    producto_version = getattr(detalle, "producto_version", None)
    if producto_version:
        return EvaluacionViabilidad.objects.filter(
            producto_version=producto_version,
            evaluacion_comercial__isnull=True,
        ).order_by("-created_at", "-id").first()
    return None


def _es_producto_nuevo(detalle):
    """True solo si la especificación nueva tiene evaluación automática no_viable.

    Esta función identifica los productos que requieren autorización humana;
    un producto nuevo viable no debe entrar en la revisión del Jefe de Producción.
    """
    evaluacion = obtener_ultima_evaluacion_viabilidad_detalle(detalle)
    return bool(evaluacion and evaluacion.resultado.strip().lower() == "no_viable")


def _copiar_decision_tecnica_igual(revision):
    """Carry approval only when the immutable technical snapshot is identical."""
    version = revision.cotizacion_version
    anteriores = RevisionTecnicaOferta.objects.filter(
        cotizacion_version__cotizacion=version.cotizacion,
        cotizacion_version__version__lt=version.version,
        estado=RevisionTecnicaOferta.Estado.APROBADA,
    ).order_by("-cotizacion_version__version")
    from apps.comercial.models import CotizacionDetalle
    detalles = list(CotizacionDetalle.objects.filter(cotizacion_version=version).select_related(
        "producto_version__producto", "especificacion_producto_solicitado_version__categoria_producto",
    ).prefetch_related("producto_version__especificacion_bolsa", "producto_version__especificacion_bobina",
                        "especificacion_producto_solicitado_version__especificacion_bolsa_version",
                        "especificacion_producto_solicitado_version__especificacion_bobina_version").order_by("id"))
    nuevos = [d for d in detalles if _es_producto_nuevo(d)]
    for detalle in nuevos:
        snapshot = crear_snapshot_tecnico_detalle(detalle)
        anterior = next((r for r in anteriores for e in r.productos.filter(estado=RevisionTecnicaProducto.Estado.APROBADO)
                         if e.especificacion_snapshot == snapshot), None)
        RevisionTecnicaProducto.objects.create(revision=revision, cotizacion_detalle=detalle,
                                                especificacion_snapshot=snapshot,
                                                estado=RevisionTecnicaProducto.Estado.APROBADO if anterior else RevisionTecnicaProducto.Estado.PENDIENTE,
                                                evaluador=anterior.evaluador if anterior else None,
                                                fecha_evaluacion=anterior.fecha_evaluacion if anterior else None)
    if nuevos and revision.productos.count() and not revision.productos.exclude(estado=RevisionTecnicaProducto.Estado.APROBADO).exists():
        revision.estado = RevisionTecnicaOferta.Estado.APROBADA
        revision.fecha_inicio = timezone.now()
        revision.fecha_finalizacion = timezone.now()
        revision.responsable_produccion = revision.productos.first().evaluador
        revision.save(update_fields=["estado", "fecha_inicio", "fecha_finalizacion", "responsable_produccion", "updated_at"])


@transaction.atomic
def crear_revision_tecnica(origen):
    """Create/retrieve a review from a quote version, retaining legacy order support."""
    if isinstance(origen, CotizacionVersion):
        version = CotizacionVersion.objects.select_for_update().select_related(
            "cotizacion__solicitud_comercial__cuenta_comercial"
        ).get(pk=origen.pk)
        detalles = list(version.detalles.select_related(
            "producto_version__producto", "especificacion_producto_solicitado_version__categoria_producto",
        ).prefetch_related("producto_version__especificacion_bolsa", "producto_version__especificacion_bobina",
                            "especificacion_producto_solicitado_version__especificacion_bolsa_version",
                            "especificacion_producto_solicitado_version__especificacion_bobina_version").order_by("id"))
        # Solo los productos cuya última evaluación automática sea no_viable
        # requieren intervención del Jefe de Producción.
        nuevos = [d for d in detalles if _es_producto_nuevo(d)]
        if not nuevos:
            return None
        revision, creada = RevisionTecnicaOferta.objects.get_or_create(
            cotizacion_version=version,
            defaults={"estado": RevisionTecnicaOferta.Estado.PENDIENTE},
        )

        # Sincronizar siempre: una versión en borrador puede recibir nuevos
        # detalles después de haberse creado su revisión técnica.
        existentes = set(
            revision.productos.filter(cotizacion_detalle__isnull=False)
            .values_list("cotizacion_detalle_id", flat=True)
        )
        por_agregar = [detalle for detalle in nuevos if detalle.id not in existentes]

        if creada:
            _copiar_decision_tecnica_igual(revision)
            existentes = set(
                revision.productos.filter(cotizacion_detalle__isnull=False)
                .values_list("cotizacion_detalle_id", flat=True)
            )
            por_agregar = [detalle for detalle in nuevos if detalle.id not in existentes]

        if por_agregar:
            RevisionTecnicaProducto.objects.bulk_create([
                RevisionTecnicaProducto(
                    revision=revision,
                    cotizacion_detalle=detalle,
                    especificacion_snapshot=crear_snapshot_tecnico_detalle(detalle),
                )
                for detalle in por_agregar
            ])

        pendientes = revision.productos.filter(
            estado=RevisionTecnicaProducto.Estado.PENDIENTE
        ).exists()
        observados = revision.productos.filter(
            estado=RevisionTecnicaProducto.Estado.OBSERVADO
        ).exists()

        estado_anterior = revision.estado
        if pendientes:
            revision.estado = RevisionTecnicaOferta.Estado.PENDIENTE
            revision.fecha_finalizacion = None
        elif observados:
            revision.estado = RevisionTecnicaOferta.Estado.OBSERVADA
        elif revision.productos.exists():
            revision.estado = RevisionTecnicaOferta.Estado.APROBADA
            revision.fecha_finalizacion = revision.fecha_finalizacion or timezone.now()

        if revision.estado != estado_anterior or por_agregar:
            revision.save(update_fields=["estado", "fecha_finalizacion", "updated_at"])

        if pendientes and (creada or por_agregar or estado_anterior != RevisionTecnicaOferta.Estado.PENDIENTE):
            _notificar_jefe_produccion(revision)

        return revision

    pedido_version_aceptada = origen
    registro = PedidoVersionAceptada.objects.select_for_update().select_related(
        "pedido", "cotizacion_version__cotizacion__solicitud_comercial__cuenta_comercial"
    ).get(pk=getattr(pedido_version_aceptada, "pk", pedido_version_aceptada))
    revision, creada = RevisionTecnicaOferta.objects.get_or_create(
        pedido_version_aceptada=registro,
        defaults={"estado": RevisionTecnicaOferta.Estado.PENDIENTE},
    )
    if not creada:
        return revision

    detalles = PedidoDetalle.objects.filter(version_aceptada=registro).select_related(
        "producto_version__producto",
        "especificacion_producto_solicitado_version__categoria_producto",
    ).prefetch_related(
        "producto_version__especificacion_bolsa",
        "producto_version__especificacion_bobina",
        "especificacion_producto_solicitado_version__especificacion_bolsa_version",
        "especificacion_producto_solicitado_version__especificacion_bobina_version",
    ).order_by("id")
    if not detalles.exists():
        raise ValidationError("La revisión técnica requiere detalles de pedido de la versión aceptada.")
    RevisionTecnicaProducto.objects.bulk_create([
        RevisionTecnicaProducto(
            revision=revision,
            pedido_detalle=detalle,
            especificacion_snapshot=crear_snapshot_tecnico_detalle(detalle),
        )
        for detalle in detalles if _es_producto_nuevo(detalle)
    ])
    if not revision.productos.exists():
        revision.delete()
        return None
    _notificar_jefe_produccion(revision)
    return revision


@transaction.atomic
def evaluar_producto_revision(evaluacion_id, usuario, estado, observacion=""):
    if estado not in {
        RevisionTecnicaProducto.Estado.APROBADO,
        RevisionTecnicaProducto.Estado.OBSERVADO,
    }:
        raise ValidationError("El resultado debe ser aprobado u observado.")
    observacion = (observacion or "").strip()
    if estado == RevisionTecnicaProducto.Estado.OBSERVADO and not observacion:
        raise ValidationError({"observacion_tecnica": "La observación es obligatoria cuando el producto queda observado."})

    # Lock only this row. Both revision origins are nullable FKs, so joining
    # through either one here makes PostgreSQL reject FOR UPDATE on the
    # nullable side of the resulting outer join.
    evaluacion = RevisionTecnicaProducto.objects.select_for_update().get(pk=evaluacion_id)
    revision = RevisionTecnicaOferta.objects.select_for_update().get(pk=evaluacion.revision_id)
    if evaluacion.estado != RevisionTecnicaProducto.Estado.PENDIENTE:
        raise ValidationError("Este producto ya fue evaluado y la evaluación es inmutable.")
    if revision.cotizacion_version_id:
        if evaluacion.cotizacion_detalle.cotizacion_version_id != revision.cotizacion_version_id:
            raise ValidationError("El producto no pertenece a la versión de cotización de esta revisión.")
        if revision.cotizacion_version.estado != CotizacionVersion.Estado.BORRADOR:
            raise ValidationError("Solo se puede evaluar la versión de cotización en borrador.")
    else:
        if evaluacion.pedido_detalle.version_aceptada_id != revision.pedido_version_aceptada_id:
            raise ValidationError("El producto no pertenece a la versión aceptada de esta revisión.")
        if not revision.pedido_version_aceptada.vigente:
            raise ValidationError("No se puede evaluar una versión técnica histórica.")

    now = timezone.now()
    evaluacion.estado = estado
    evaluacion.observacion_tecnica = observacion
    evaluacion.evaluador = usuario
    evaluacion.fecha_evaluacion = now
    evaluacion.save(update_fields=["estado", "observacion_tecnica", "evaluador", "fecha_evaluacion"])

    productos = revision.productos.all()
    tiene_observados = productos.filter(estado=RevisionTecnicaProducto.Estado.OBSERVADO).exists()
    pendientes = productos.filter(estado=RevisionTecnicaProducto.Estado.PENDIENTE).exists()
    cambio_general = False
    if tiene_observados and revision.estado != RevisionTecnicaOferta.Estado.OBSERVADA:
        revision.estado = RevisionTecnicaOferta.Estado.OBSERVADA
        cambio_general = True
    elif not pendientes and not tiene_observados and revision.estado != RevisionTecnicaOferta.Estado.APROBADA:
        revision.estado = RevisionTecnicaOferta.Estado.APROBADA
        cambio_general = True

    if revision.fecha_inicio is None:
        revision.fecha_inicio = now
    if not pendientes:
        revision.fecha_finalizacion = now
    revision.responsable_produccion = revision.responsable_produccion or usuario
    revision.save(update_fields=[
        "estado", "fecha_inicio", "fecha_finalizacion", "responsable_produccion", "updated_at",
    ])

    if cambio_general and revision.estado == RevisionTecnicaOferta.Estado.OBSERVADA:
        _notificar_ejecutivo(
            revision,
            "revision_tecnica_observada",
            "Producto observado en revisión técnica",
            f"La cotización {revision.cotizacion_version.cotizacion.numero if revision.cotizacion_version_id else revision.pedido_version_aceptada.pedido.numero} tiene productos observados. Consulte el detalle técnico.",
            "alta",
        )
    elif cambio_general and revision.estado == RevisionTecnicaOferta.Estado.APROBADA:
        _notificar_ejecutivo(
            revision,
            "revision_tecnica_aprobada",
            "Revisión técnica aprobada",
            f"Todos los productos de la cotización {revision.cotizacion_version.cotizacion.numero if revision.cotizacion_version_id else revision.pedido_version_aceptada.pedido.numero} fueron aprobados.",
            "media",
        )
    return evaluacion


def revision_tecnica_pedido_aprobada(pedido):
    version = PedidoVersionAceptada.objects.filter(pedido=pedido, vigente=True).first()
    if not version:
        return False
    # New orders inherit the technical decision from their exact accepted quote.
    revision = getattr(version.cotizacion_version, "revision_tecnica", None)
    if not revision:
        revision = getattr(version, "revision_tecnica", None)
    if not revision or revision.estado != RevisionTecnicaOferta.Estado.APROBADA:
        return False
    evaluaciones = revision.productos.all()
    return evaluaciones.exists() and not evaluaciones.exclude(
        estado=RevisionTecnicaProducto.Estado.APROBADO
    ).exists()
