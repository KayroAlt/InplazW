"""
Servicio para gestión de cotizaciones.

Flujo:
SolicitudComercial → Cotizacion → CotizacionVersion → CotizacionDetalle
"""

from django.db import transaction
from django.db.models import Prefetch, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from apps.comercial.models import (
    SolicitudComercial,
    ActividadComercial,
    Cotizacion,
    CotizacionVersion,
    CotizacionDetalle,
    EvidenciaEnvioCotizacion,
    Comunicacion,
    EspecificacionProductoSolicitadoVersion,
    Pedido,
)
from apps.productos.models import ProductoVersion
from apps.viabilidad.models import EvaluacionViabilidad
from apps.comercial.services.pedido_service import (
    crear_pedido_desde_cotizacion,
    crear_detalles_pedido_desde_cotizacion,
)
from apps.comercial.services.peso_service import calcular_peso_detalle

def calcular_precio_por_kg(importe_total, peso_total):
    """
    Calcula el precio por kilogramo de una línea de cotización.

    Utiliza el importe total después del descuento y el peso total
    calculado para la línea.

    Retorna None cuando no existe un peso válido.
    """
    if importe_total is None or peso_total is None:
        return None

    importe = Decimal(str(importe_total))
    peso = Decimal(str(peso_total))

    if not importe.is_finite() or not peso.is_finite():
        return None

    if peso <= 0 or importe < 0:
        return None

    return (importe / peso).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

def calcular_precio_total_detalle(cantidad, precio_unitario, peso_kg=None):
    """Calcula el importe de una línea usando el peso total cuando existe."""
    cantidad_base = peso_kg if peso_kg not in (None, "") else cantidad
    return (
        Decimal(str(cantidad_base)) * Decimal(str(precio_unitario))
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

ESTADOS_SOLICITUD_TERMINALES = {
    SolicitudComercial.Estado.CONFIRMADA,
    SolicitudComercial.Estado.CONVERTIDA,
    SolicitudComercial.Estado.RECHAZADA,
    SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA,
    SolicitudComercial.Estado.VENCIDA,
    SolicitudComercial.Estado.CANCELADA,
}

def calcular_precio_promedio_por_kg(detalles):
    """
    Calcula el precio promedio ponderado por kg
    de los detalles de una versión de cotización.
    """
    importe_total = Decimal("0.00")
    peso_total = Decimal("0.00")

    for detalle in detalles:
        if detalle.precio_total is None or detalle.peso_kg is None:
            continue

        importe = Decimal(str(detalle.precio_total))
        peso = Decimal(str(detalle.peso_kg))

        if not importe.is_finite() or not peso.is_finite():
            continue

        if importe < 0 or peso <= 0:
            continue

        importe_total += importe
        peso_total += peso

    if peso_total <= 0:
        return None

    return (importe_total / peso_total).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def crear_actividad_inicial_solicitud(solicitud, usuario):
    """Shared creation of the initial follow-up activity for a formal request."""
    return ActividadComercial.objects.create(
        cuenta_comercial=solicitud.cuenta_comercial,
        solicitud_comercial=solicitud,
        usuario=usuario,
        tipo=ActividadComercial.Tipo.SEGUIMIENTO,
        descripcion=f"Seguimiento inicial del requerimiento #{solicitud.id}.",
        fecha_programada=timezone.now(),
        estado=ActividadComercial.Estado.PENDIENTE,
    )


@transaction.atomic
def sincronizar_ofertas_vencidas():
    """Close offers as unanswered after three days from their latest sent version."""
    limite = timezone.now() - timedelta(days=3)
    solicitudes = (
        SolicitudComercial.objects
        .exclude(estado__in=[
            SolicitudComercial.Estado.CONFIRMADA,
            SolicitudComercial.Estado.CONVERTIDA,
            SolicitudComercial.Estado.CANCELADA,
        ])
        .prefetch_related(Prefetch(
            "cotizaciones",
            queryset=Cotizacion.objects.prefetch_related(Prefetch(
                "versiones",
                queryset=CotizacionVersion.objects.order_by("-version").prefetch_related(Prefetch(
                    "comunicaciones",
                    queryset=Comunicacion.objects.filter(
                        Q(evento_oferta__in=[
                            Comunicacion.EventoOferta.ENVIO,
                            Comunicacion.EventoOferta.CIERRE,
                        ])
                        | Q(
                            evento_oferta=Comunicacion.EventoOferta.NEGOCIACION,
                            direccion=Comunicacion.Direccion.ENTRANTE,
                        )
                    ).order_by("-created_at", "-id"),
                    to_attr="eventos_estado_oferta",
                )),
                to_attr="versiones_ordenadas",
            )),
        ))
    )
    cerradas = []
    for solicitud in solicitudes:
        if solicitud.estado != SolicitudComercial.Estado.ESPERANDO_RESPUESTA:
            continue
        cotizaciones = list(solicitud.cotizaciones.all())
        if not cotizaciones:
            continue
        cotizacion = max(cotizaciones, key=lambda item: (item.fecha_emision, item.pk))
        versiones = cotizacion.versiones_ordenadas
        ultima_version = versiones[0] if versiones else None
        if cotizacion.estado == Cotizacion.Estado.CERRADA or not ultima_version or ultima_version.estado != CotizacionVersion.Estado.ENVIADA:
            continue
        eventos = ultima_version.eventos_estado_oferta
        evento_mas_reciente = eventos[0] if eventos else None
        # A negotiation communication after the send means the opportunity is
        # active again. A later send becomes newest and starts a fresh timeout.
        if not evento_mas_reciente or evento_mas_reciente.evento_oferta != Comunicacion.EventoOferta.ENVIO:
            continue
        envio = evento_mas_reciente
        if not envio or envio.created_at > limite:
            continue
        cotizacion.estado = Cotizacion.Estado.CERRADA
        cotizacion.save(update_fields=["estado", "updated_at"])
        if not any(event.evento_oferta == Comunicacion.EventoOferta.CIERRE for event in eventos):
            Comunicacion.objects.create(
                solicitud_comercial=solicitud,
                cotizacion_version=ultima_version,
                evento_oferta=Comunicacion.EventoOferta.CIERRE,
                usuario=None,
                tipo=Comunicacion.Tipo.OTRO,
                medio=Comunicacion.Medio.OTRO,
                asunto=f"Cierre automático de {cotizacion.numero} V{ultima_version.version}",
                contenido="Oferta cerrada automáticamente por falta de respuesta después de tres días.",
            )
        tiene_otra_oferta_abierta = any(
            otra.id != cotizacion.id
            and otra.estado in {Cotizacion.Estado.BORRADOR, Cotizacion.Estado.ACTIVA}
            for otra in cotizaciones
        )
        if not tiene_otra_oferta_abierta:
            solicitud.estado = SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA
            solicitud.updated_at = timezone.now()
            cerradas.append(solicitud)
    if cerradas:
        SolicitudComercial.objects.bulk_update(cerradas, ["estado", "updated_at"])
    return len(cerradas)
from django.core.exceptions import ValidationError

class FormalizacionCotizacionError(Exception):
    pass


def guardar_condiciones_version(version, condiciones):
    if not isinstance(condiciones, dict):
        raise FormalizacionCotizacionError("Las condiciones de la oferta no son válidas.")
    campos = (
        "forma_pago", "validez_dias", "plazo_entrega_dias", "tipo_dias",
        "inicio_plazo", "fecha_entrega_comprometida", "tipo_lugar_entrega",
        "departamento_destino", "ciudad_destino", "sucursal_inplaz",
        "observaciones_comerciales",
    )
    for campo in campos:
        if campo in condiciones:
            setattr(version, campo, condiciones[campo])
    ubicacion_id = condiciones.get("ubicacion_cliente")
    if ubicacion_id:
        from apps.comercial.models import UbicacionCuentaComercial
        ubicacion = UbicacionCuentaComercial.objects.filter(
            pk=ubicacion_id,
            cuenta_comercial_id=version.cotizacion.solicitud_comercial.cuenta_comercial_id,
            activo=True,
        ).first()
        if not ubicacion:
            raise FormalizacionCotizacionError(
                "La ubicación debe pertenecer al cliente de la oferta y estar activa."
            )
        version.ubicacion_cliente = ubicacion
    elif "ubicacion_cliente" in condiciones:
        version.ubicacion_cliente = None
    version.save(update_fields=[*campos, "ubicacion_cliente", "updated_at"])
    if "validez_dias" in condiciones:
        from datetime import timedelta
        quote = version.cotizacion
        quote.fecha_vencimiento = (
            quote.fecha_emision.date() + timedelta(days=version.validez_dias)
            if version.validez_dias is not None
            else None
        )
        quote.save(update_fields=["fecha_vencimiento", "updated_at"])


@transaction.atomic
def formalizar_cotizacion_desde_wizard(datos, usuario, archivo_evidencia=None):
    """Persist one quote with one or more existing/new product lines.

    The singular payload is retained for compatibility with existing callers.
    New product lines remain identified by their requested specification
    version; this operation never creates catalog products or codes.
    """
    from apps.comercial.serializers import (
        SolicitudComercialSerializer,
        EspecificacionProductoSolicitadoSerializer,
        EspecificacionBolsaSolicitadaSerializer,
        EspecificacionBobinaSolicitadaSerializer,
    )
    from apps.comercial.services.especificacion_service import crear_version_especificacion
    from apps.comercial.services.evaluacion_comercial_service import crear_evaluacion_comercial
    from apps.viabilidad.services.viabilidad_service import evaluar_viabilidad_producto
    from apps.viabilidad.models import EvaluacionComercial

    def save_with_serializer(serializer_class, payload, **save_kwargs):
        serializer = serializer_class(data=payload)
        if not serializer.is_valid():
            raise FormalizacionCotizacionError(str(serializer.errors))
        return serializer.save(**save_kwargs)

    cotizacion_version_existente = None
    if datos.get("cotizacion_version_id"):
        try:
            cotizacion_version_existente = CotizacionVersion.objects.select_related(
                "cotizacion__solicitud_comercial"
            ).get(pk=datos["cotizacion_version_id"])
        except CotizacionVersion.DoesNotExist:
            raise FormalizacionCotizacionError("La versión de cotización indicada no existe.")
        if cotizacion_version_existente.estado != CotizacionVersion.Estado.BORRADOR:
            raise FormalizacionCotizacionError("Solo se pueden agregar productos a una versión en borrador.")
        solicitud = cotizacion_version_existente.cotizacion.solicitud_comercial
        cuenta_enviada = (datos.get("solicitud") or {}).get("cuenta_comercial")
        if cuenta_enviada and int(cuenta_enviada) != solicitud.cuenta_comercial_id:
            raise FormalizacionCotizacionError("La versión pertenece a otro cliente.")
    else:
        solicitud_data = dict(datos.get("solicitud") or {})
        solicitud_data.setdefault("estado", SolicitudComercial.Estado.RECIBIDA)
        solicitud = save_with_serializer(
            SolicitudComercialSerializer,
            solicitud_data,
            usuario=usuario,
            estado=SolicitudComercial.Estado.RECIBIDA,
        )
        crear_actividad_inicial_solicitud(solicitud, usuario)

    lineas = datos.get("detalles")
    if lineas is None:
        # Backward compatibility for the original single-product wizard.
        lineas = [{
            "tipo_producto": datos.get("tipo_producto"),
            "producto_version_id": datos.get("producto_version_id"),
            "especificacion": datos.get("especificacion"),
            "especificacion_bolsa": datos.get("especificacion_bolsa"),
            "especificacion_bobina": datos.get("especificacion_bobina"),
            **(datos.get("detalle") or {}),
        }]
    if not isinstance(lineas, list):
        raise FormalizacionCotizacionError("Las líneas de la cotización deben enviarse como una lista.")
    if not lineas and not (cotizacion_version_existente and datos.get("envio")):
        raise FormalizacionCotizacionError("Agregue al menos un producto a la cotización.")

    referencias = []
    resultados_viabilidad = {}
    producto_versiones_validas = []
    for indice, linea_raw in enumerate(lineas, start=1):
        linea = dict(linea_raw or {})
        producto_version_id = linea.get("producto_version_id")
        tiene_especificacion = bool(linea.get("especificacion"))
        if bool(producto_version_id) == tiene_especificacion:
            raise FormalizacionCotizacionError(
                f"La línea {indice} debe contener exactamente un producto existente o una especificación nueva."
            )

        version_especificacion_id = None
        if producto_version_id:
            producto_version = ProductoVersion.objects.get(pk=producto_version_id)
            viabilidad = evaluar_viabilidad_producto(
                especificacion_producto=producto_version,
                usuario=usuario,
            )
            print("=== DEBUG VIABILIDAD COTIZACIÓN ===")
            print("ProductoVersion:", producto_version.id)
            print("Resultado global:", viabilidad.get("viable_global"))
            print("Ruta:", viabilidad.get("ruta"))
            print("Procesos no viables:", viabilidad.get("procesos_no_viables"))
            print("Resultados por proceso:", viabilidad.get("resultados_por_proceso"))
            print("Mensaje:", viabilidad.get("mensaje"))
            if viabilidad.get("exito") is False:
                raise FormalizacionCotizacionError(
                    viabilidad.get("mensaje", f"El producto de la línea {indice} no tiene viabilidad técnica.")
                )
            producto_versiones_validas.append(producto_version_id)
            resultados_viabilidad[str(indice)] = viabilidad
        else:
            especificacion_data = dict(linea.get("especificacion") or {})
            especificacion_data["solicitud_comercial"] = solicitud.id
            especificacion = save_with_serializer(
                EspecificacionProductoSolicitadoSerializer,
                especificacion_data,
            )
            tipo_producto = linea.get("tipo_producto")
            if tipo_producto == "bolsa":
                bolsa_data = dict(linea.get("especificacion_bolsa") or {})
                bolsa_data["especificacion_producto_solicitado"] = especificacion.id
                save_with_serializer(EspecificacionBolsaSolicitadaSerializer, bolsa_data)
            elif tipo_producto == "bobina":
                bobina_data = dict(linea.get("especificacion_bobina") or {})
                bobina_data["especificacion_producto_solicitado"] = especificacion.id
                save_with_serializer(EspecificacionBobinaSolicitadaSerializer, bobina_data)
            else:
                raise FormalizacionCotizacionError(
                    f"Seleccione Bolsa o Bobina para la especificación nueva de la línea {indice}."
                )

            version_result = crear_version_especificacion(
                solicitud_id=solicitud.id,
                especificacion_producto_solicitado_id=especificacion.id,
                usuario=usuario,
                motivo_cambio="Especificación inicial para cotización",
                datos_nuevos={},
            )
            if not version_result.get("exito"):
                raise FormalizacionCotizacionError(
                    version_result.get("mensaje", "No se pudo versionar la especificación.")
                )
            version_especificacion_id = version_result["version_id"]
            evaluacion_result = crear_evaluacion_comercial(
                especificacion_producto_version_id=version_especificacion_id,
                usuario=usuario,
                resultado="aprobada",
                observaciones="Evaluación comercial para cotización.",
            )
            evaluacion = EvaluacionComercial.objects.get(pk=evaluacion_result["evaluacion_comercial"])
            version_especificacion = EspecificacionProductoSolicitadoVersion.objects.get(pk=version_especificacion_id)
            viabilidad = evaluar_viabilidad_producto(
                especificacion_producto=version_especificacion,
                usuario=usuario,
                evaluacion_comercial=evaluacion,
            )
            if viabilidad.get("exito") is False:
                raise FormalizacionCotizacionError(
                    viabilidad.get("mensaje", f"La especificación de la línea {indice} no es viable para cotizar.")
                )
            resultados_viabilidad[str(indice)] = viabilidad
        referencias.append((producto_version_id, version_especificacion_id, linea))

    if cotizacion_version_existente:
        cotizacion_result = {
            "cotizacion": cotizacion_version_existente.cotizacion_id,
            "numero": cotizacion_version_existente.cotizacion.numero,
        }
        version_result = {
            "cotizacion_version": cotizacion_version_existente.id,
            "version": cotizacion_version_existente.version,
        }
    else:
        cotizacion_result = crear_cotizacion(
            solicitud_comercial_id=solicitud.id,
            usuario=usuario,
            fecha_vencimiento=(datos.get("cotizacion") or {}).get("fecha_vencimiento"),
            observaciones=(datos.get("cotizacion") or {}).get("observaciones", ""),
            producto_version_id=producto_versiones_validas[0] if producto_versiones_validas else None,
        )
        if not cotizacion_result.get("exito"):
            raise FormalizacionCotizacionError(cotizacion_result.get("mensaje", "No se pudo crear la cotización."))
        version_result = crear_version_cotizacion(
            cotizacion_id=cotizacion_result["cotizacion"],
            usuario=usuario,
            moneda=(datos.get("cotizacion") or {}).get("moneda", "BOB"),
        )
        if not version_result.get("exito"):
            raise FormalizacionCotizacionError(version_result.get("mensaje", "No se pudo crear la versión de cotización."))

    condiciones = (datos.get("cotizacion") or {}).get("condiciones")
    if condiciones is not None:
        version = CotizacionVersion.objects.select_related(
            "cotizacion__solicitud_comercial"
        ).get(pk=version_result["cotizacion_version"])
        guardar_condiciones_version(version, condiciones)

    detalle_resultados = []
    for indice, (producto_version_id, version_especificacion_id, linea) in enumerate(referencias, start=1):
        detalle_result = agregar_detalle_cotizacion(
            cotizacion_version_id=version_result["cotizacion_version"],
            usuario=usuario,
            especificacion_producto_solicitado_version_id=version_especificacion_id,
            producto_version_id=producto_version_id,
            cantidad=linea.get("cantidad"),
            costo_estimado=linea.get("costo_estimado"),
            precio_lista=linea.get("precio_lista"),
            descuento_porcentaje=linea.get("descuento_porcentaje", 0),
            unidad_comercial=linea.get("unidad_comercial", ""),
            venta_por=linea.get(
                "venta_por", CotizacionVersion.VentaPor.BOLSA
            ),
            peso_unitario_kg=linea.get("peso_unitario_kg"),
            peso_kg=linea.get("peso_kg"),
        )
        if not detalle_result.get("exito"):
            raise FormalizacionCotizacionError(
                f"Línea {indice}: {detalle_result.get('mensaje', 'No se pudo agregar el detalle.')}"
            )
        detalle_resultados.append({
            **detalle_result,
            "numero_linea": indice,
            "evaluacion_viabilidad": getattr(
                resultados_viabilidad.get(str(indice), {}).get("evaluacion_viabilidad"),
                "id",
                None,
            ),
        })

    version = CotizacionVersion.objects.get(pk=version_result["cotizacion_version"])
    from apps.comercial.services.revision_tecnica_service import crear_revision_tecnica
    revision = crear_revision_tecnica(version)
    pendientes_tecnicos = bool(revision and revision.estado != "aprobada")

    envio = datos.get("envio")
    envio_resultado = None
    if envio:
        if pendientes_tecnicos:
            return {
                "exito": True,
                "mensaje": "La cotización quedó como borrador: requiere aprobación técnica antes del envío.",
                "pendiente_aprobacion_tecnica": True,
                "revision_tecnica": revision.id,
                "productos_pendientes_tecnicos": [
                    item.especificacion_snapshot.get("nombre", "Producto nuevo")
                    for item in revision.productos.exclude(estado="aprobado")
                ],
                "solicitud_comercial": solicitud.id,
                "actividad_creada": not bool(cotizacion_version_existente),
                "cotizacion": cotizacion_result["cotizacion"],
                "numero": cotizacion_result["numero"],
                "cotizacion_version": version.id,
                "version": version.version,
                "detalles": detalle_resultados,
                "precio_total": version.precio_total,
                "estado": version.estado,
                "envio": None,
            }
        medio = envio.get("medio")
        detalle_envio = str(envio.get("detalle", "")).strip()
        if medio not in dict(EvidenciaEnvioCotizacion.Medio.choices):
            raise FormalizacionCotizacionError("Seleccione un medio de envío válido.")
        if not detalle_envio:
            raise FormalizacionCotizacionError("Indique el detalle del envío o confirmación.")
        if archivo_evidencia:
            extension = archivo_evidencia.name.rsplit(".", 1)[-1].lower() if "." in archivo_evidencia.name else ""
            if archivo_evidencia.size > 1572864:
                raise FormalizacionCotizacionError("El comprobante no puede superar 1,5 MB.")
            if extension not in {"png", "jpg", "jpeg", "webp", "pdf"}:
                raise FormalizacionCotizacionError("Adjunte un archivo PNG, JPG, WEBP o PDF.")
        version = CotizacionVersion.objects.select_related("cotizacion__solicitud_comercial").get(pk=version_result["cotizacion_version"])
        solicitud_envio = version.cotizacion.solicitud_comercial
        tipo_comunicacion = {
            "telefono": Comunicacion.Tipo.LLAMADA,
            "email": Comunicacion.Tipo.CORREO,
            "whatsapp": Comunicacion.Tipo.MENSAJE,
            "presencial": Comunicacion.Tipo.VISITA,
            "videollamada": Comunicacion.Tipo.REUNION,
            "otro": Comunicacion.Tipo.OTRO,
        }[medio]
        comunicacion = Comunicacion.objects.create(
            solicitud_comercial=solicitud_envio,
            cotizacion_version=version,
            evento_oferta=Comunicacion.EventoOferta.ENVIO,
            usuario=usuario,
            tipo=tipo_comunicacion,
            medio=medio,
            direccion=Comunicacion.Direccion.SALIENTE,
            asunto=f"Envío de cotización {cotizacion_result['numero']} V{version.version}",
            contenido=detalle_envio,
        )
        evidencia = EvidenciaEnvioCotizacion.objects.create(
            cotizacion_version=version,
            comunicacion=comunicacion,
            tipo_evento=EvidenciaEnvioCotizacion.TipoEvento.ENVIO,
            usuario=usuario,
            medio=medio,
            detalle=detalle_envio,
            archivo=archivo_evidencia,
        )
        envio_resultado = {
            "comunicacion": comunicacion.id,
            "evidencia": evidencia.id,
            "medio": medio,
            "detalle": detalle_envio,
            "archivo_nombre": archivo_evidencia.name if archivo_evidencia else None,
        }
        if envio.get("recordatorio"):
            fecha_recordatorio_raw = envio.get("fecha_recordatorio")
            fecha_recordatorio = parse_datetime(fecha_recordatorio_raw) if fecha_recordatorio_raw else None
            if fecha_recordatorio is None:
                raise FormalizacionCotizacionError("Indique una fecha y hora válidas para el recordatorio.")
            if timezone.is_naive(fecha_recordatorio):
                fecha_recordatorio = timezone.make_aware(fecha_recordatorio, timezone.get_current_timezone())
            if fecha_recordatorio <= timezone.now():
                raise FormalizacionCotizacionError("El recordatorio debe programarse para una fecha y hora futuras.")
            actividad_recordatorio = ActividadComercial.objects.create(
                cuenta_comercial=solicitud_envio.cuenta_comercial,
                solicitud_comercial=solicitud_envio,
                cotizacion_version=version,
                usuario=usuario,
                tipo=ActividadComercial.Tipo.SEGUIMIENTO,
                descripcion=f"Dar seguimiento al envío de {cotizacion_result['numero']} V{version.version}.",
                fecha_programada=fecha_recordatorio,
                estado=ActividadComercial.Estado.PENDIENTE,
                resultado=detalle_envio,
            )
            envio_resultado["actividad_recordatorio"] = actividad_recordatorio.id
            envio_resultado["fecha_recordatorio"] = actividad_recordatorio.fecha_programada.isoformat()
        resultado_envio = enviar_cotizacion(version.id, usuario)
        if not resultado_envio.get("exito"):
            raise FormalizacionCotizacionError(resultado_envio.get("mensaje", "No se pudo registrar el envío."))
        envio_resultado["estado"] = resultado_envio.get("estado")

    return {
        "exito": True,
        "solicitud_comercial": solicitud.id,
        "actividad_creada": not bool(cotizacion_version_existente),
        "cotizacion": cotizacion_result["cotizacion"],
        "numero": cotizacion_result["numero"],
        "cotizacion_version": version_result["cotizacion_version"],
        "version": version_result["version"],
        "detalles": detalle_resultados,
        "precio_total": CotizacionVersion.objects.get(pk=version_result["cotizacion_version"]).precio_total,
        "estado": CotizacionVersion.objects.get(pk=version_result["cotizacion_version"]).estado,
        "envio": envio_resultado,
        "pendiente_aprobacion_tecnica": pendientes_tecnicos,
        "revision_tecnica": revision.id if revision else None,
        "productos_pendientes_tecnicos": [
            item.especificacion_snapshot.get("nombre", "Producto nuevo")
            for item in revision.productos.exclude(estado="aprobado")
        ] if pendientes_tecnicos else [],
    }


def _obtener_viabilidad_catalogo_viable(producto_version):
    """Devuelve la evaluación automática más reciente de la versión del catálogo."""
    return (
        EvaluacionViabilidad.objects.filter(
            producto_version=producto_version,
            evaluacion_comercial__isnull=True,
        )
        .order_by("-created_at", "-id")
        .first()
    )


def _validar_version_para_cotizar(version):
    evaluaciones = [
        evaluacion for evaluacion in version.evaluaciones_comerciales.all()
        if evaluacion.resultado.strip().lower() in ["aprobado", "aprobada", "viable"]
    ]
    if not evaluaciones:
        return None, "La versión no tiene evaluación comercial aprobada"
    for evaluacion in evaluaciones:
        if evaluacion.evaluaciones_viabilidad.filter(
            producto_version__isnull=True,
        ).exists():
            return evaluacion, None
    return None, "La versión no tiene una evaluación automática de viabilidad"


@transaction.atomic
def crear_cotizacion(
    solicitud_comercial_id,
    usuario,
    fecha_vencimiento=None,
    observaciones="",
    producto_version_id=None,
):
    """
    Crea una cotización para una solicitud comercial.
    
    Soporta dos escenarios:
    1. Producto nuevo: requiere evaluación comercial y evaluación automática completada.
       Si el resultado es no_viable, se deriva al Jefe de Producción.
    2. Producto existente: requiere evaluación automática completada para la ProductoVersion.
    """
    solicitud = SolicitudComercial.objects.get(id=solicitud_comercial_id)
    
    # ============================================================
    # ESCENARIO 2: Producto existente del catálogo
    # ============================================================
    if producto_version_id:
        try:
            producto_version = ProductoVersion.objects.get(id=producto_version_id)
        except ProductoVersion.DoesNotExist:
            return {
                "exito": False,
                "mensaje": "La versión del producto no existe",
                "solicitud_comercial": solicitud_comercial_id,
            }
        
        # La cotización requiere una evaluación automática completada. El resultado
        # no_viable se deriva a revisión del Jefe de Producción.
        if not _obtener_viabilidad_catalogo_viable(producto_version):
            return {
                "exito": False,
                "mensaje": (
                    "La ProductoVersion no tiene una evaluación automática de viabilidad."
                ),
                "solicitud_comercial": solicitud_comercial_id,
            }
        # ProductoVersion válido, continuar con creación de cotización
    else:
        # ============================================================
        # ESCENARIO 1: Producto nuevo con especificación
        # ============================================================
        especificaciones = solicitud.especificaciones_producto.all()
        if not especificaciones.exists():
            return {
                "exito": False,
                "mensaje": "La solicitud no tiene especificaciones de producto",
                "solicitud_comercial": solicitud_comercial_id,
            }
        
        versiones = EspecificacionProductoSolicitadoVersion.objects.filter(
            especificacion_producto_solicitado__in=especificaciones
        )
        if not any(_validar_version_para_cotizar(version)[0] is not None for version in versiones):
            return {
                "exito": False,
                "mensaje": "La solicitud no tiene una versión con evaluaciones comercial y de viabilidad aprobadas",
                "solicitud_comercial": solicitud_comercial_id,
            }
        
    # Generar número de cotización
    numero_cotizacion = f"OF-00{solicitud.id}"
    
    # Verificar unicidad del número
    if Cotizacion.objects.filter(numero=numero_cotizacion).exists():
        # Si existe, agregar sufijo
        contador = 1
        while Cotizacion.objects.filter(numero=f"{numero_cotizacion}-{contador}").exists():
            contador += 1
        numero_cotizacion = f"{numero_cotizacion}-{contador}"
    
    # Crear cotización
    cotizacion = Cotizacion.objects.create(
        solicitud_comercial=solicitud,
        numero=numero_cotizacion,
        fecha_emision=timezone.now(),
        fecha_vencimiento=fecha_vencimiento,
        estado=Cotizacion.Estado.BORRADOR,
    )

    # The commercial agenda should remind the executive on the quote's
    # validity deadline, rather than on the day the request was registered.
    if cotizacion.fecha_vencimiento:
        vencimiento = cotizacion.fecha_vencimiento
        if isinstance(vencimiento, datetime):
            vencimiento = vencimiento.date()
        elif isinstance(vencimiento, str):
            vencimiento = date.fromisoformat(vencimiento)
        fecha_seguimiento = timezone.make_aware(
            datetime.combine(vencimiento, time.min),
            timezone.get_current_timezone(),
        )
        actividad = solicitud.actividades.filter(
            tipo=ActividadComercial.Tipo.SEGUIMIENTO,
            estado__in=[
                ActividadComercial.Estado.PENDIENTE,
                ActividadComercial.Estado.EN_PROCESO,
            ],
        ).order_by("created_at", "id").first()
        if actividad:
            actividad.fecha_programada = fecha_seguimiento
            actividad.descripcion = f"Seguimiento de cotización {cotizacion.numero}; vence el {vencimiento:%d/%m/%Y}."
            actividad.save(update_fields=["fecha_programada", "descripcion", "updated_at"])
        else:
            ActividadComercial.objects.create(
                cuenta_comercial=solicitud.cuenta_comercial,
                solicitud_comercial=solicitud,
                usuario=usuario,
                tipo=ActividadComercial.Tipo.SEGUIMIENTO,
                descripcion=f"Seguimiento de cotización {cotizacion.numero}; vence el {vencimiento:%d/%m/%Y}.",
                fecha_programada=fecha_seguimiento,
                estado=ActividadComercial.Estado.PENDIENTE,
            )
    
    # Actualizar estado de solicitud
    solicitud.estado = SolicitudComercial.Estado.EN_NEGOCIACION
    solicitud.save(update_fields=["estado", "updated_at"])
    
    return {
        "exito": True,
        "mensaje": "Cotización creada correctamente",
        "cotizacion": cotizacion.id,
        "numero": cotizacion.numero,
        "solicitud_comercial": solicitud_comercial_id,
        "estado_solicitud": solicitud.estado,
    }


@transaction.atomic
def crear_version_cotizacion(
    cotizacion_id,
    usuario,
    moneda=None,
):
    """
    Crea una nueva versión de una cotización o devuelve el borrador
    existente para que el cliente pueda continuar editándolo.

    La versión siempre se crea en estado BORRADOR
    y con precio_total en cero.

    El número de versión es generado automáticamente.
    """

    try:
        cotizacion = Cotizacion.objects.select_for_update().get(id=cotizacion_id)
    except Cotizacion.DoesNotExist:
        return {
            "exito": False,
            "mensaje": "La cotización no existe",
        }

    if cotizacion.estado in [Cotizacion.Estado.CERRADA, Cotizacion.Estado.ANULADA]:
        return {
            "exito": False,
            "mensaje": (
                "No se puede crear una versión de una "
                "cotización cerrada o anulada."
            ),
        }

    # Obtener última versión
    ultima_version = (
        cotizacion.versiones
        .order_by("-version")
        .first()
    )

    primera_aceptada = cotizacion.versiones.filter(
        estado=CotizacionVersion.Estado.ACEPTADA
    ).order_by("version").first()
    if primera_aceptada and moneda and moneda != primera_aceptada.moneda:
        return {
            "exito": False,
            "mensaje": f"Las versiones de esta cotización deben conservar la moneda {primera_aceptada.moneda}.",
        }
    moneda_nueva = (
        primera_aceptada.moneda
        if primera_aceptada
        else (moneda or (ultima_version.moneda if ultima_version else "BOB"))
    )

    from apps.comercial.services.revision_tecnica_service import validar_nueva_version_cotizacion
    validacion_revision = validar_nueva_version_cotizacion(cotizacion)
    if isinstance(validacion_revision, dict) and not validacion_revision.get("exito", True):
        return validacion_revision

    def copiar_contenido_version(origen, destino):
        """Copiar condiciones y carrito completo a otra versión de la oferta."""
        campos_condicion = [
            "forma_pago", "validez_dias", "plazo_entrega_dias", "tipo_dias",
            "inicio_plazo", "fecha_entrega_comprometida", "tipo_lugar_entrega",
            "departamento_destino", "ciudad_destino", "ubicacion_cliente",
            "sucursal_inplaz", "observaciones_comerciales",
        ]
        for campo in campos_condicion:
            setattr(destino, campo, getattr(origen, campo))
        destino.save(update_fields=[*campos_condicion, "updated_at"])

        detalles_origen = list(origen.detalles.all())
        for detalle in detalles_origen:
            CotizacionDetalle.objects.create(
                cotizacion_version=destino,
                especificacion_producto_solicitado_version=detalle.especificacion_producto_solicitado_version,
                producto_version=detalle.producto_version,
                costo_estimado=detalle.costo_estimado,
                precio_lista=detalle.precio_lista,
                descuento_porcentaje=detalle.descuento_porcentaje,
                cantidad=detalle.cantidad,
                precio_unitario=detalle.precio_unitario,
                precio_total=detalle.precio_total,
                unidad_comercial=detalle.unidad_comercial,
                venta_por=detalle.venta_por,
                peso_unitario_kg=detalle.peso_unitario_kg,
                peso_kg=detalle.peso_kg,
            )
        destino.precio_total = sum(
            (detalle.precio_total for detalle in detalles_origen),
            start=0,
        )
        destino.save(update_fields=["precio_total", "updated_at"])

    if ultima_version and ultima_version.estado == CotizacionVersion.Estado.ACEPTADA:
        # A further revision is permitted only when the current technical
        # review is OBSERVADA; validar_nueva_version_cotizacion enforces it.
        pass
    if ultima_version and ultima_version.estado == CotizacionVersion.Estado.BORRADOR:
        # Repara borradores vacíos creados antes de que el carrito se copiara
        # correctamente; los borradores con cambios propios se conservan.
        version_anterior = (
            cotizacion.versiones
            .exclude(pk=ultima_version.pk)
            .order_by("-version")
            .first()
        )
        if (
            version_anterior
            and not ultima_version.detalles.exists()
            and version_anterior.detalles.exists()
        ):
            copiar_contenido_version(version_anterior, ultima_version)

        # Un reintento debe abrir la versión ya creada, no producir una copia.
        return {
            "exito": True,
            "mensaje": "Ya existe una versión en preparación; continúa editándola.",
            "cotizacion_version": ultima_version.id,
            "version": ultima_version.version,
            "cotizacion": cotizacion_id,
            "moneda": ultima_version.moneda,
            "estado": ultima_version.estado,
            "precio_total": float(ultima_version.precio_total),
            "reutilizada": True,
        }

    nuevo_numero_version = (
        1
        if not ultima_version
        else ultima_version.version + 1
    )

    # Crear siempre como BORRADOR
    version = CotizacionVersion.objects.create(
        cotizacion=cotizacion,
        version=nuevo_numero_version,
        moneda=moneda_nueva,
        precio_total=0,
        estado=CotizacionVersion.Estado.BORRADOR,
        venta_por=ultima_version.venta_por if ultima_version else CotizacionVersion.VentaPor.BOLSA,
        creado_por=usuario,
    )

    # Cada versión es una oferta completa; sus líneas se copian como registros
    # independientes para permitir editar el borrador sin alterar el historial.
    if ultima_version:
        copiar_contenido_version(ultima_version, version)

    solicitud = cotizacion.solicitud_comercial
    if solicitud.estado not in ESTADOS_SOLICITUD_TERMINALES:
        solicitud.estado = SolicitudComercial.Estado.EN_NEGOCIACION
        solicitud.save(update_fields=["estado", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Versión de cotización creada correctamente",
        "cotizacion_version": version.id,
        "version": version.version,
        "cotizacion": cotizacion_id,
        "moneda": version.moneda,
        "estado": version.estado,
        "precio_total": float(version.precio_total),
    }


@transaction.atomic
def agregar_detalle_cotizacion(
    cotizacion_version_id,
    usuario,
    especificacion_producto_solicitado_version_id=None,
    producto_version_id=None,
    cantidad=None,
    costo_estimado=None,
    precio_lista=None,
    descuento_porcentaje=0,
    unidad_comercial="",
    venta_por=CotizacionVersion.VentaPor.BOLSA,
    peso_unitario_kg=None,
    peso_kg=None,
):
    """
    Agrega un detalle a una versión de cotización.

    Puede aceptar una especificación de producto versionada
    o una versión de producto existente.

    El backend calcula:
        precio_unitario = precio_lista - descuento
        precio_total = cantidad * precio_unitario
    """

    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

    # ---------------------------------------------------------
    # Obtener versión de cotización
    # ---------------------------------------------------------

    try:
        cotizacion_version = CotizacionVersion.objects.get(
            id=cotizacion_version_id
        )
    except CotizacionVersion.DoesNotExist:
        return {
            "exito": False,
            "mensaje": "La versión de cotización no existe",
        }

    # ---------------------------------------------------------
    # La cotización debe estar en borrador
    # ---------------------------------------------------------

    if cotizacion_version.estado != CotizacionVersion.Estado.BORRADOR:
        return {
            "exito": False,
            "mensaje": (
                "Solo se pueden agregar detalles a una "
                "cotización en borrador"
            ),
        }

    valores_venta_por = [valor for valor, _ in CotizacionVersion.VentaPor.choices]
    if venta_por not in valores_venta_por:
        return {"exito": False, "mensaje": "La modalidad de venta no es válida."}

    # ---------------------------------------------------------
    # Validar datos comerciales
    # ---------------------------------------------------------

    if cantidad is None:
        return {
            "exito": False,
            "mensaje": "La cantidad es obligatoria",
        }

    if precio_lista is None:
        return {
            "exito": False,
            "mensaje": "El precio de lista es obligatorio",
        }

    try:
        cantidad = Decimal(str(cantidad))
        precio_lista = Decimal(str(precio_lista))
        descuento_porcentaje = Decimal(str(descuento_porcentaje or 0))
        costo_estimado = Decimal(str(costo_estimado)) if costo_estimado is not None else None
        peso_kg = Decimal(str(peso_kg)) if peso_kg not in (None, "") else None
        peso_unitario_kg = Decimal(str(peso_unitario_kg)) if peso_unitario_kg not in (None, "") else None
        valores = [cantidad, precio_lista, descuento_porcentaje]
        valores += [valor for valor in (costo_estimado, peso_kg, peso_unitario_kg) if valor is not None]
        if any(not valor.is_finite() for valor in valores):
            raise InvalidOperation
    except (InvalidOperation, TypeError, ValueError):
        return {"exito": False, "mensaje": "Cantidad, precio, descuento, costo o peso deben ser números válidos."}

    # ---------------------------------------------------------
    # Validaciones
    # ---------------------------------------------------------

    if cantidad <= 0:
        return {
            "exito": False,
            "mensaje": "La cantidad debe ser mayor que cero",
        }

    if precio_lista < 0:
        return {
            "exito": False,
            "mensaje": "El precio de lista no puede ser negativo",
        }

    if costo_estimado is not None and costo_estimado < 0:
        return {
            "exito": False,
            "mensaje": "El costo estimado no puede ser negativo",
        }

    if peso_kg is not None and peso_kg <= 0:
        return {"exito": False, "mensaje": "El peso en kg debe ser mayor que cero."}

    if descuento_porcentaje < 0 or descuento_porcentaje > 100:
        return {
            "exito": False,
            "mensaje": (
                "El descuento debe estar entre 0% y 100%"
            ),
        }

    # ---------------------------------------------------------
    # Obtener producto o especificación
    # ---------------------------------------------------------

    producto_version = None
    especificacion_version = None

    if especificacion_producto_solicitado_version_id:

        try:
            especificacion_version = (
                EspecificacionProductoSolicitadoVersion.objects.get(
                    id=especificacion_producto_solicitado_version_id
                )
            )
        except EspecificacionProductoSolicitadoVersion.DoesNotExist:
            return {
                "exito": False,
                "mensaje": "La versión de especificación no existe",
            }

        # Debe pertenecer a la solicitud de la cotización
        if (
            especificacion_version
            .especificacion_producto_solicitado
            .solicitud_comercial_id
            != cotizacion_version
            .cotizacion
            .solicitud_comercial_id
        ):
            return {
                "exito": False,
                "mensaje": (
                    "La versión no pertenece a la solicitud "
                    "de esta cotización"
                ),
            }

        # Debe tener una evaluación automática de esta versión solicitada.
        _, error = _validar_version_para_cotizar(
            especificacion_version
        )

        if error:
            return {
                "exito": False,
                "mensaje": error,
            }

    if producto_version_id:

        try:
            producto_version = ProductoVersion.objects.get(
                id=producto_version_id
            )
        except ProductoVersion.DoesNotExist:
            return {
                "exito": False,
                "mensaje": "La versión del producto no existe",
            }

        # Debe tener una evaluación automática de esta versión del catálogo.
        viabilidad = _obtener_viabilidad_catalogo_viable(producto_version)

        if not viabilidad:
            return {
                "exito": False,
                "mensaje": "La ProductoVersion no tiene una evaluación automática de viabilidad.",
                "solicitud_comercial": solicitud_comercial_id,
            }
                
    # ---------------------------------------------------------
    # Debe existir exactamente una referencia
    # ---------------------------------------------------------

    if especificacion_version and producto_version:
        return {
            "exito": False,
            "mensaje": (
                "Debe proporcionar solo una referencia: "
                "especificación o producto."
            ),
        }

    if not especificacion_version and not producto_version:
        return {
            "exito": False,
            "mensaje": (
                "Debe proporcionar especificación "
                "o producto_version"
            ),
        }

    # ---------------------------------------------------------
    # Calcular precio final
    # ---------------------------------------------------------

    descuento = (
        precio_lista * descuento_porcentaje / Decimal("100")
    )

    precio_unitario = (
        precio_lista - descuento
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    precio_total = (
        cantidad * precio_unitario
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    # ---------------------------------------------------------
    # Crear detalle
    # ---------------------------------------------------------

    detalle = CotizacionDetalle.objects.create(
        cotizacion_version=cotizacion_version,
        especificacion_producto_solicitado_version=(
            especificacion_version
        ),
        producto_version=producto_version,
        cantidad=cantidad,
        costo_estimado=costo_estimado,
        precio_lista=precio_lista,
        descuento_porcentaje=descuento_porcentaje,
        precio_unitario=precio_unitario,
        precio_total=precio_total,
        unidad_comercial=unidad_comercial or "",
        venta_por=venta_por,
        peso_unitario_kg=peso_unitario_kg,
        peso_kg=peso_kg,
    )
    peso_calculado = calcular_peso_detalle(detalle)
    if peso_calculado is not None:
        detalle.peso_kg = peso_calculado
        peso_kg = peso_calculado

    detalle.precio_total = calcular_precio_total_detalle(
        detalle.cantidad,
        detalle.precio_unitario,
        detalle.peso_kg,
    )
    detalle.save(update_fields=["peso_kg", "precio_total", "updated_at"])
    precio_total = detalle.precio_total

    precio_por_kg = calcular_precio_por_kg(
        importe_total=detalle.precio_total,
        peso_total=detalle.peso_kg,
    )

    # ---------------------------------------------------------
    # Actualizar total de la versión
    # ---------------------------------------------------------

    cotizacion_version.precio_total = sum(
        cotizacion_version.detalles.values_list("precio_total", flat=True),
        start=Decimal("0.00"),
    )

    cotizacion_version.save(
        update_fields=[
            "precio_total",
            "updated_at",
        ]
    )

    return {
        "exito": True,
        "mensaje": "Detalle de cotización agregado correctamente",
        "cotizacion_detalle": detalle.id,
        "cotizacion_version": cotizacion_version_id,
        "producto_version": (
            producto_version.id
            if producto_version
            else None
        ),
        "especificacion_version": (
            especificacion_version.id
            if especificacion_version
            else None
        ),
        "cantidad": float(cantidad),
        "costo_estimado": (
            float(costo_estimado)
            if costo_estimado is not None
            else None
        ),
        "precio_lista": float(precio_lista),
        "descuento_porcentaje": float(
            descuento_porcentaje
        ),
        "precio_unitario": float(precio_unitario),
        "precio_total_detalle": float(precio_total),
        "precio_total_version": float(
            cotizacion_version.precio_total
        ),
        "unidad_comercial": unidad_comercial or "",
        "venta_por": detalle.venta_por,
        "peso_kg": float(peso_kg) if peso_kg is not None else None,
        "precio_por_kg": (
            str(precio_por_kg)
            if precio_por_kg is not None
            else None
        ),
    }


@transaction.atomic
def aceptar_cotizacion(
    cotizacion_version_id,
    usuario,
    observaciones="",
    comunicacion=None,
):
    """
    Acepta una versión en preparación o enviada. La aceptación expresa
    también puede recibirse por llamada u otro medio y crea un único pedido.
    """

    try:
        cotizacion_version = (
            CotizacionVersion.objects
            .select_related("cotizacion")
            .select_for_update()
            .get(id=cotizacion_version_id)
        )
    except CotizacionVersion.DoesNotExist:
        return {
            "exito": False,
            "mensaje": "La versión de cotización no existe",
        }

    if cotizacion_version.estado == CotizacionVersion.Estado.ACEPTADA:
        pedido_existente = cotizacion_version.pedidos.order_by("id").first()
        if pedido_existente:
            return {
                "exito": True,
                "mensaje": "La cotización ya estaba aceptada; se conserva el pedido existente.",
                "cotizacion_version": cotizacion_version_id,
                "cotizacion": cotizacion_version.cotizacion_id,
                "estado_version": cotizacion_version.estado,
                "estado_cotizacion": cotizacion_version.cotizacion.estado,
                "pedido": pedido_existente.id,
                "detalles_creados": pedido_existente.detalles.filter(
                    version_aceptada__cotizacion_version=cotizacion_version
                ).count(),
                "ya_aceptada": True,
            }
        return {
            "exito": False,
            "mensaje": "Esta versión figura aceptada pero no tiene pedido asociado; requiere revisión manual antes de continuar.",
            "cotizacion_version": cotizacion_version_id,
        }

    if cotizacion_version.estado not in {
        CotizacionVersion.Estado.BORRADOR,
        CotizacionVersion.Estado.ENVIADA,
        CotizacionVersion.Estado.ACEPTADA,
    }:
        return {
            "exito": False,
            "mensaje": "Solo se pueden aceptar cotizaciones en preparación o enviadas.",
            "estado_actual": cotizacion_version.estado,
        }

    otras_versiones_aceptadas = CotizacionVersion.objects.filter(
        cotizacion_id=cotizacion_version.cotizacion_id,
        estado=CotizacionVersion.Estado.ACEPTADA,
    ).exclude(pk=cotizacion_version.pk)
    ultima_aceptada = otras_versiones_aceptadas.order_by("-version").first()
    pedido_existente = None
    if ultima_aceptada:
        from apps.comercial.services.revision_tecnica_service import validar_nueva_version_cotizacion
        validacion_revision = validar_nueva_version_cotizacion(
            cotizacion_version.cotizacion,
            cotizacion_version,
        )
        if isinstance(validacion_revision, dict) and not validacion_revision.get("exito", True):
            return validacion_revision
        pedido_existente = validacion_revision
        if ultima_aceptada.version >= cotizacion_version.version:
            return {"exito": False, "mensaje": "La nueva versión debe ser posterior a la última versión aceptada."}
        if pedido_existente and pedido_existente.cotizacion_id != cotizacion_version.cotizacion_id:
            return {"exito": False, "mensaje": "La revisión anterior pertenece a otra cotización."}

    if not cotizacion_version.detalles.exists():
        return {
            "exito": False,
            "mensaje": "No se puede aceptar una cotización sin detalles.",
        }

    # Recalcular desde los datos comerciales vigentes antes de congelar
    # el valor aceptado. Esto evita conservar totales calculados con otra
    # base (cantidad en vez de peso total).
    for detalle in cotizacion_version.detalles.all():
        peso_calculado = detalle.peso_kg or calcular_peso_detalle(detalle)
        precio_lista = Decimal(str(detalle.precio_lista or 0))
        descuento = Decimal(str(detalle.descuento_porcentaje or 0))
        precio_unitario = (
            precio_lista * (Decimal("1") - descuento / Decimal("100"))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        precio_total = calcular_precio_total_detalle(
            detalle.cantidad,
            precio_unitario,
            peso_calculado,
        )
        detalle.precio_unitario = precio_unitario
        detalle.precio_total = precio_total
        if peso_calculado is not None:
            detalle.peso_kg = peso_calculado
        detalle.save(update_fields=[
            "precio_unitario",
            "precio_total",
            "peso_kg",
            "updated_at",
        ])

    cotizacion_version.precio_total = sum(
        cotizacion_version.detalles.values_list("precio_total", flat=True),
        start=Decimal("0.00"),
    )
    cotizacion_version.save(update_fields=["precio_total", "updated_at"])

    if cotizacion_version.estado != CotizacionVersion.Estado.ACEPTADA:
        cotizacion_version.estado = CotizacionVersion.Estado.ACEPTADA
        cotizacion_version.save(update_fields=["estado", "updated_at"])

    cotizacion_version.cotizacion.estado = Cotizacion.Estado.ACTIVA
    cotizacion_version.cotizacion.save(update_fields=["estado", "updated_at"])

    if comunicacion is None:
        comunicacion = Comunicacion.objects.filter(
            cotizacion_version=cotizacion_version,
            evento_oferta=Comunicacion.EventoOferta.ACEPTACION,
        ).order_by("-created_at", "-id").first()
    if comunicacion is None:
        comunicacion = Comunicacion.objects.create(
            solicitud_comercial=cotizacion_version.cotizacion.solicitud_comercial,
            cotizacion_version=cotizacion_version,
            evento_oferta=Comunicacion.EventoOferta.ACEPTACION,
            usuario=usuario,
            tipo=Comunicacion.Tipo.OTRO,
            medio=Comunicacion.Medio.OTRO,
            direccion=Comunicacion.Direccion.ENTRANTE,
            asunto=f"Aceptación de cotización {cotizacion_version.cotizacion.numero} V{cotizacion_version.version}",
            contenido=observaciones or "El cliente aceptó la oferta.",
        )

    # Crear automáticamente el pedido
    resultado_pedido = crear_pedido_desde_cotizacion(
        cotizacion_version_id=cotizacion_version_id,
        usuario=usuario,
        observaciones=observaciones,
    )

    if not resultado_pedido["exito"]:
        transaction.set_rollback(True)
        return resultado_pedido

    pedido_id = resultado_pedido["pedido"]

    # Crear los detalles del pedido copiando la cotización
    try:
        resultado_detalles = crear_detalles_pedido_desde_cotizacion(
            pedido_id=pedido_id,
            usuario=usuario,
            cotizacion_version_id=cotizacion_version_id,
        )
    except ValidationError as e:
        # La excepción ya causará rollback de la transacción
        return {
            "exito": False,
            "mensaje": str(e),
        }

    pedido_actual = Pedido.objects.get(pk=pedido_id)
    excedente_anticipo = max(
        pedido_actual.anticipo_recibido - cotizacion_version.precio_total,
        Decimal("0.00"),
    )
    return {
        "exito": True,
        "mensaje": "Cotización aceptada y pedido creado correctamente",
        "cotizacion_version": cotizacion_version_id,
        "cotizacion": cotizacion_version.cotizacion.id,
        "estado_version": cotizacion_version.estado,
        "estado_cotizacion": cotizacion_version.cotizacion.estado,
        "solicitud_comercial": cotizacion_version.cotizacion.solicitud_comercial.id,
        "estado_solicitud": cotizacion_version.cotizacion.solicitud_comercial.estado,
        "pedido": pedido_id,
        "pedido_reutilizado": bool(resultado_pedido.get("ya_existente")),
        "anticipo_preservado": bool(resultado_pedido.get("ya_existente")),
        "excedente_anticipo": str(excedente_anticipo),
        "alerta_excedente_anticipo": excedente_anticipo > 0,
        "detalles_creados": resultado_detalles["detalles_creados"],
        "productos_creados": resultado_detalles.get("productos_creados", []),
    }

@transaction.atomic
def rechazar_cotizacion(
    cotizacion_version_id,
    usuario,
    motivo="",
    motivo_rechazo="",
    comunicacion=None,
):
    """
    Registra el rechazo de una versión de cotización.

    Una cotización solo puede ser rechazada cuando
    previamente fue enviada al cliente.
    """

    try:
        cotizacion_version = (
            CotizacionVersion.objects
            .select_related("cotizacion__solicitud_comercial")
            .get(id=cotizacion_version_id)
        )
    except CotizacionVersion.DoesNotExist:
        return {
            "exito": False,
            "mensaje": "La versión de cotización no existe",
        }

    # Solo una cotización enviada puede ser rechazada
    if cotizacion_version.estado != CotizacionVersion.Estado.ENVIADA:
        return {
            "exito": False,
            "mensaje": (
                "Solo se pueden rechazar cotizaciones "
                "que hayan sido enviadas al cliente."
            ),
            "estado_actual": cotizacion_version.estado,
        }

    # Cambiar estado de la versión
    cotizacion_version.estado = CotizacionVersion.Estado.RECHAZADA

    cotizacion_version.save(
        update_fields=[
            "estado",
            "updated_at",
        ]
    )

    # Both rejection entry points persist the same event shape. The
    # communication modal passes its already-created record; the direct
    # version endpoint lets this service create it.
    if comunicacion is None:
        Comunicacion.objects.create(
            solicitud_comercial=cotizacion_version.cotizacion.solicitud_comercial,
            cotizacion_version=cotizacion_version,
            evento_oferta=Comunicacion.EventoOferta.RECHAZO,
            motivo_rechazo=motivo_rechazo or "",
            usuario=usuario,
            tipo=Comunicacion.Tipo.OTRO,
            medio=Comunicacion.Medio.OTRO,
            direccion=Comunicacion.Direccion.ENTRANTE,
            asunto=f"Rechazo de cotización {cotizacion_version.cotizacion.numero} V{cotizacion_version.version}",
            contenido=motivo or "El cliente rechazó la oferta.",
        )

    # La lista comercial representa el estado de la oportunidad/solicitud,
    # no el estado aislado de una versión. Solo el rechazo de la versión
    # vigente debe cerrar la oportunidad como rechazada; rechazar una versión
    # histórica no debe sobrescribir una negociación posterior.
    version_vigente = cotizacion_version.cotizacion.versiones.order_by("-version").first()
    solicitud = cotizacion_version.cotizacion.solicitud_comercial
    estados_finales = {
        SolicitudComercial.Estado.CONFIRMADA,
        SolicitudComercial.Estado.CONVERTIDA,
        SolicitudComercial.Estado.CANCELADA,
    }
    if version_vigente and version_vigente.id == cotizacion_version.id:
        cotizacion_version.cotizacion.estado = Cotizacion.Estado.CERRADA
        cotizacion_version.cotizacion.save(update_fields=["estado", "updated_at"])
        hay_oferta_abierta = solicitud.cotizaciones.exclude(
            pk=cotizacion_version.cotizacion_id
        ).filter(estado__in=[Cotizacion.Estado.BORRADOR, Cotizacion.Estado.ACTIVA]).exists()
        if not hay_oferta_abierta and solicitud.estado not in estados_finales:
            solicitud.estado = SolicitudComercial.Estado.RECHAZADA
            solicitud.save(update_fields=["estado", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Cotización rechazada correctamente",
        "cotizacion_version": cotizacion_version_id,
        "cotizacion": cotizacion_version.cotizacion.id,
        "estado": cotizacion_version.estado,
        "motivo": motivo,
        "motivo_rechazo": motivo_rechazo or getattr(comunicacion, "motivo_rechazo", ""),
    }


@transaction.atomic
def cerrar_cotizacion(
    cotizacion_id,
    usuario,
    observaciones="",
    comunicacion=None,
):
    """Close an offer without recording a client rejection."""
    try:
        cotizacion = Cotizacion.objects.select_related("solicitud_comercial").get(id=cotizacion_id)
    except Cotizacion.DoesNotExist:
        return {"exito": False, "mensaje": "La cotización no existe."}

    version = cotizacion.versiones.order_by("-version").first()
    cotizacion.estado = Cotizacion.Estado.CERRADA
    cotizacion.save(update_fields=["estado", "updated_at"])
    closure_filter = {"cotizacion_version": version} if version else {
        "solicitud_comercial": cotizacion.solicitud_comercial,
        "cotizacion_version__isnull": True,
    }
    if comunicacion is None and not Comunicacion.objects.filter(
        **closure_filter,
        evento_oferta=Comunicacion.EventoOferta.CIERRE,
    ).exists():
        Comunicacion.objects.create(
            solicitud_comercial=cotizacion.solicitud_comercial,
            cotizacion_version=version,
            evento_oferta=Comunicacion.EventoOferta.CIERRE,
            usuario=usuario,
            tipo=Comunicacion.Tipo.OTRO,
            medio=Comunicacion.Medio.OTRO,
            direccion=Comunicacion.Direccion.SALIENTE,
            asunto=f"Cierre de oportunidad {cotizacion.numero}",
            contenido=observaciones or "Oportunidad cerrada manualmente.",
        )

    hay_oferta_abierta = cotizacion.solicitud_comercial.cotizaciones.exclude(
        pk=cotizacion.pk
    ).filter(estado__in=[Cotizacion.Estado.BORRADOR, Cotizacion.Estado.ACTIVA]).exists()
    if not hay_oferta_abierta and cotizacion.solicitud_comercial.estado not in {
        SolicitudComercial.Estado.CONFIRMADA,
        SolicitudComercial.Estado.CONVERTIDA,
        SolicitudComercial.Estado.CANCELADA,
    }:
        cotizacion.solicitud_comercial.estado = SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA
        cotizacion.solicitud_comercial.save(update_fields=["estado", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Cotización cerrada sin registrar un rechazo.",
        "cotizacion": cotizacion_id,
        "solicitud_comercial": cotizacion.solicitud_comercial_id,
        "cotizacion_version": version.id if version else None,
    }
@transaction.atomic
def enviar_cotizacion(
    cotizacion_version_id,
    usuario,
):
    """
    Envía una versión de cotización al cliente.

    Una vez enviada, la versión deja de estar en borrador
    y ya no puede modificarse.
    """

    try:
        cotizacion_version = (
            CotizacionVersion.objects
            .select_related("cotizacion")
            .get(id=cotizacion_version_id)
        )
    except CotizacionVersion.DoesNotExist:
        return {
            "exito": False,
            "mensaje": "La versión de cotización no existe",
        }

    if cotizacion_version.estado != CotizacionVersion.Estado.BORRADOR:
        return {
            "exito": False,
            "mensaje": (
                "Solo se pueden enviar cotizaciones "
                "que estén en estado borrador."
            ),
            "estado_actual": cotizacion_version.estado,
        }

    if not cotizacion_version.detalles.exists():
        return {
            "exito": False,
            "mensaje": (
                "No se puede enviar una cotización "
                "sin detalles."
            ),
        }

    from apps.comercial.services.revision_tecnica_service import (
        obtener_ultima_evaluacion_viabilidad_detalle,
    )
    from apps.comercial.models import RevisionTecnicaOferta, RevisionTecnicaProducto

    detalles_nuevos = list(
        cotizacion_version.detalles.select_related(
            "producto_version__producto",
            "especificacion_producto_solicitado_version",
        )
    )
    no_viables = []
    sin_evaluacion = []
    for detalle in detalles_nuevos:
        # Solo las especificaciones nuevas solicitadas requieren esta
        # validación. Los productos del catálogo siguen su flujo homologado.
        if not detalle.especificacion_producto_solicitado_version_id:
            continue
        evaluacion = obtener_ultima_evaluacion_viabilidad_detalle(detalle)
        if evaluacion is None:
            sin_evaluacion.append(detalle.id)
            continue
        resultado = (evaluacion.resultado or "").strip().lower()
        if resultado == "no_viable":
            no_viables.append(detalle)
        elif resultado != "viable":
            sin_evaluacion.append(detalle.id)

    if sin_evaluacion:
        return {
            "exito": False,
            "mensaje": "No se puede enviar: falta una evaluación automática de viabilidad válida para todos los productos nuevos.",
            "productos_sin_evaluacion": sin_evaluacion,
        }

    if no_viables:
        revision = RevisionTecnicaOferta.objects.filter(
            cotizacion_version=cotizacion_version
        ).first()
        if not revision:
            return {
                "exito": False,
                "mensaje": "La cotización contiene productos no viables sin revisión técnica. Solicite la revisión al Jefe de Producción.",
                "productos_pendientes": [detalle.id for detalle in no_viables],
            }
        revisadas = {
            item.cotizacion_detalle_id: item.estado
            for item in revision.productos.all()
        }
        faltantes = [
            detalle for detalle in no_viables
            if revisadas.get(detalle.id) != RevisionTecnicaProducto.Estado.APROBADO
        ]
        if faltantes:
            return {
                "exito": False,
                "mensaje": "No se puede enviar: el Jefe de Producción debe aprobar todos los productos no viables.",
                "productos_pendientes": [detalle.id for detalle in faltantes],
            }

    cotizacion_version.estado = CotizacionVersion.Estado.ENVIADA

    cotizacion_version.save(
        update_fields=[
            "estado",
            "updated_at",
        ]
    )

    solicitud = cotizacion_version.cotizacion.solicitud_comercial
    if solicitud.estado not in ESTADOS_SOLICITUD_TERMINALES:
        solicitud.estado = SolicitudComercial.Estado.ESPERANDO_RESPUESTA
        solicitud.save(update_fields=["estado", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Cotización enviada correctamente",
        "cotizacion_version": cotizacion_version_id,
        "estado": cotizacion_version.estado,
        "cotizacion": cotizacion_version.cotizacion.id,
    }


@transaction.atomic
def actualizar_detalle_cotizacion(detalle_id, datos):
    """Update commercial fields on one draft line and recalculate its quote."""
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

    detalle = CotizacionDetalle.objects.select_for_update().select_related(
        "cotizacion_version"
    ).get(pk=detalle_id)
    version = detalle.cotizacion_version
    if version.estado != CotizacionVersion.Estado.BORRADOR:
        return {"exito": False, "mensaje": "Solo se pueden editar detalles de una versión en borrador."}

    try:
        cantidad = Decimal(str(datos.get("cantidad", detalle.cantidad)))
        precio_lista = Decimal(str(datos.get("precio_lista", detalle.precio_lista)))
        descuento = Decimal(str(datos.get("descuento_porcentaje", detalle.descuento_porcentaje)))
        peso_raw = datos.get("peso_kg", detalle.peso_kg)
        peso_kg = Decimal(str(peso_raw)) if peso_raw not in (None, "") else None
        valores = [cantidad, precio_lista, descuento]
        if peso_kg is not None:
            valores.append(peso_kg)
        if any(not valor.is_finite() for valor in valores):
            raise InvalidOperation
    except (InvalidOperation, TypeError, ValueError):
        return {"exito": False, "mensaje": "Cantidad, precio, descuento y peso deben ser números válidos."}
    if cantidad <= 0 or precio_lista < 0 or not Decimal("0") <= descuento <= Decimal("100"):
        return {"exito": False, "mensaje": "Cantidad, precio o descuento inválidos."}
    if peso_kg is not None and peso_kg <= 0:
        return {"exito": False, "mensaje": "El peso en kg debe ser mayor que cero."}

    precio_unitario = (precio_lista * (Decimal("1") - descuento / Decimal("100"))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    peso_calculado = calcular_peso_detalle(detalle, cantidad=cantidad)
    if peso_calculado is not None:
        peso_kg = peso_calculado
    precio_total = calcular_precio_total_detalle(cantidad, precio_unitario, peso_kg)
    detalle.cantidad = cantidad
    detalle.precio_lista = precio_lista
    detalle.descuento_porcentaje = descuento
    detalle.precio_unitario = precio_unitario
    detalle.precio_total = precio_total
    detalle.unidad_comercial = datos.get("unidad_comercial", detalle.unidad_comercial)
    venta_por = datos.get("venta_por", detalle.venta_por)
    valores_venta_por = [valor for valor, _ in CotizacionVersion.VentaPor.choices]
    if venta_por not in valores_venta_por:
        return {"exito": False, "mensaje": "La modalidad de venta no es válida."}
    detalle.venta_por = venta_por
    detalle.peso_kg = peso_kg
    detalle.save(update_fields=[
        "cantidad", "precio_lista", "descuento_porcentaje", "precio_unitario",
        "precio_total", "unidad_comercial", "venta_por", "peso_kg", "updated_at",
    ])
    version.precio_total = sum(
        version.detalles.values_list("precio_total", flat=True),
        start=Decimal("0.00"),
    )
    version.save(update_fields=["precio_total", "updated_at"])

    precio_por_kg = calcular_precio_por_kg(
        importe_total=detalle.precio_total,
        peso_total=detalle.peso_kg,
    )

    return {
        "exito": True,
        "detalle": detalle.id,
        "precio_unitario": precio_unitario,
        "precio_total": precio_total,
        "precio_total_version": version.precio_total,
        "peso_kg": detalle.peso_kg,
        "venta_por": detalle.venta_por,
        "precio_por_kg": (
            str(precio_por_kg)
            if precio_por_kg is not None
            else None
        ),
    }

@transaction.atomic
def eliminar_detalle_cotizacion(detalle_id):
    detalle = CotizacionDetalle.objects.select_for_update().select_related(
        "cotizacion_version"
    ).get(pk=detalle_id)
    version = detalle.cotizacion_version
    if version.estado != CotizacionVersion.Estado.BORRADOR:
        return {"exito": False, "mensaje": "Solo se pueden eliminar detalles de una versión en borrador."}
    detalle.delete()
    from decimal import Decimal
    version.precio_total = sum(
        version.detalles.values_list("precio_total", flat=True),
        start=Decimal("0.00"),
    )
    version.save(update_fields=["precio_total", "updated_at"])
    return {"exito": True, "cotizacion_version": version.id, "precio_total": version.precio_total}


@transaction.atomic
def editar_detalle_con_version_tecnica(detalle_id, datos, usuario):
    """Edit a draft line; technical changes create and evaluate a new spec version."""
    from decimal import Decimal, InvalidOperation
    from apps.comercial.services.especificacion_service import crear_version_especificacion
    from apps.comercial.services.evaluacion_comercial_service import crear_evaluacion_comercial
    from apps.viabilidad.services.viabilidad_service import evaluar_viabilidad_producto
    from apps.viabilidad.models import EvaluacionComercial

    # La especificación es nullable; incluirla en select_related genera un
    # LEFT OUTER JOIN incompatible con FOR UPDATE en PostgreSQL. Se bloquea
    # el detalle y se carga esa relación nullable bajo demanda.
    detalle = CotizacionDetalle.objects.select_for_update().select_related(
        "cotizacion_version"
    ).get(pk=detalle_id)
    if detalle.cotizacion_version.estado != CotizacionVersion.Estado.BORRADOR:
        raise FormalizacionCotizacionError("Solo se puede editar una línea de una versión en borrador.")

    datos_especificacion = datos.get("datos_especificacion") or {}
    version_especificacion = detalle.especificacion_producto_solicitado_version
    if datos_especificacion and not version_especificacion:
        raise FormalizacionCotizacionError(
            "La versión técnica de un producto existente del catálogo no se puede modificar desde una cotización."
        )

    if datos_especificacion:
        try:
            campos_numericos = {
                "especificacion_bolsa": {
                    "ancho_doblado", "ancho_desdoblado", "largo_doblado", "largo_desdoblado",
                    "fuelle_izquierdo", "fuelle_derecho", "fuelle_inferior", "fuelle_superior",
                },
                "especificacion_bobina": {
                    "ancho", "ancho_doblado", "ancho_desdoblado",
                    "largo_doblado", "largo_desdoblado",
                    "fuelle_izquierdo", "fuelle_derecho", "fuelle_superior", "fuelle_inferior",
                    "diametro", "diametro_nucleo", "peso", "longitud",
                },
            }
            campos_positivos = {
                "ancho_doblado", "ancho_desdoblado", "largo_doblado", "largo_desdoblado",
                "fuelle_izquierdo", "fuelle_derecho", "fuelle_inferior", "fuelle_superior",
                "ancho", "ancho_doblado", "ancho_desdoblado",
                "largo_doblado", "largo_desdoblado",
                "diametro", "diametro_nucleo", "peso", "longitud",
            }
            for seccion, permitidos in campos_numericos.items():
                valores = datos_especificacion.get(seccion) or {}
                if not isinstance(valores, dict):
                    raise FormalizacionCotizacionError(f"La sección {seccion} debe ser un objeto.")
                excepciones_bobina = {"tipo_nucleo", "otras_caracteristicas", "configuracion_pelicula"}
                desconocidos = set(valores) - permitidos - ({"fuelle"} if seccion == "especificacion_bolsa" else excepciones_bobina) - ({"tipo_troquel", "tipo_sello", "pestana", "acabado_especial", "otras_caracteristicas"} if seccion == "especificacion_bolsa" else set())
                if desconocidos:
                    raise FormalizacionCotizacionError(f"Campos no editables en {seccion}: {', '.join(sorted(desconocidos))}.")
                obligatorios = {"ancho_doblado", "largo_doblado"} if seccion == "especificacion_bolsa" else {"ancho"}
                for campo in obligatorios.intersection(valores):
                    if valores[campo] in (None, ""):
                        raise FormalizacionCotizacionError(f"La medida {campo} es obligatoria.")
                for campo, valor in valores.items():
                    if campo not in permitidos or valor in (None, ""):
                        continue
                    medida = Decimal(str(valor))
                    fuelle_bobina = seccion == "especificacion_bobina" and campo in {
                        "fuelle_izquierdo", "fuelle_derecho", "fuelle_superior", "fuelle_inferior",
                    }
                    if not medida.is_finite() or (fuelle_bobina and medida < 0) or (campo in campos_positivos and not fuelle_bobina and medida <= 0):
                        raise FormalizacionCotizacionError(f"La medida {campo} debe ser un número válido mayor que cero.")
            raiz_numerica = {campo: datos_especificacion[campo] for campo in (
                "micraje", "distancia_impresion_superior", "distancia_impresion_inferior",
                "distancia_impresion_izquierda", "distancia_impresion_derecha",
            ) if campo in datos_especificacion and datos_especificacion[campo] not in (None, "")}
            for campo, valor in raiz_numerica.items():
                medida = Decimal(str(valor))
                if not medida.is_finite() or (campo == "micraje" and medida <= 0):
                    raise FormalizacionCotizacionError(f"El campo {campo} debe ser numérico y válido.")
        except (InvalidOperation, TypeError, ValueError):
            raise FormalizacionCotizacionError("Las medidas técnicas deben ser números válidos.")

        # A reviewed technical decision is immutable. Put a correction on a new
        # commercial version so the old snapshot and decision remain auditable.
        from apps.comercial.models import RevisionTecnicaOferta, RevisionTecnicaProducto
        revision_actual = RevisionTecnicaOferta.objects.filter(
            cotizacion_version=detalle.cotizacion_version
        ).first()
        debe_versionar_oferta = bool(revision_actual and revision_actual.productos.exclude(
            estado=RevisionTecnicaProducto.Estado.PENDIENTE
        ).exists())
        if debe_versionar_oferta:
            version_anterior = detalle.cotizacion_version
            campos_condicion = (
                "forma_pago", "validez_dias", "plazo_entrega_dias", "tipo_dias", "inicio_plazo",
                "fecha_entrega_comprometida", "tipo_lugar_entrega", "departamento_destino",
                "ciudad_destino", "ubicacion_cliente", "sucursal_inplaz", "observaciones_comerciales",
            )
            nueva_oferta = CotizacionVersion.objects.create(
                cotizacion=version_anterior.cotizacion,
                version=(version_anterior.cotizacion.versiones.order_by("-version").values_list("version", flat=True).first() or 0) + 1,
                moneda=version_anterior.moneda,
                estado=CotizacionVersion.Estado.BORRADOR,
                venta_por=version_anterior.venta_por,
                creado_por=usuario,
                **{campo: getattr(version_anterior, campo) for campo in campos_condicion},
            )
            detalle_nuevo = None
            for detalle_anterior in version_anterior.detalles.order_by("id"):
                copia = CotizacionDetalle.objects.create(
                    cotizacion_version=nueva_oferta,
                    especificacion_producto_solicitado_version=detalle_anterior.especificacion_producto_solicitado_version,
                    producto_version=detalle_anterior.producto_version,
                    costo_estimado=detalle_anterior.costo_estimado,
                    precio_lista=detalle_anterior.precio_lista,
                    descuento_porcentaje=detalle_anterior.descuento_porcentaje,
                    cantidad=detalle_anterior.cantidad,
                    precio_unitario=detalle_anterior.precio_unitario,
                    precio_total=detalle_anterior.precio_total,
                    unidad_comercial=detalle_anterior.unidad_comercial,
                    venta_por=detalle_anterior.venta_por,
                    peso_unitario_kg=detalle_anterior.peso_unitario_kg,
                    peso_kg=detalle_anterior.peso_kg,
                )
                if detalle_anterior.pk == detalle.pk:
                    detalle_nuevo = copia
            nueva_oferta.precio_total = sum(nueva_oferta.detalles.values_list("precio_total", flat=True), start=Decimal("0.00"))
            nueva_oferta.save(update_fields=["precio_total", "updated_at"])
            detalle = detalle_nuevo
        resultado_version = crear_version_especificacion(
            solicitud_id=detalle.cotizacion_version.cotizacion.solicitud_comercial_id,
            especificacion_producto_solicitado_id=version_especificacion.especificacion_producto_solicitado_id,
            usuario=usuario,
            motivo_cambio=datos.get("motivo_cambio") or "Cambio solicitado durante negociación de cotización",
            datos_nuevos=datos_especificacion,
        )
        if not resultado_version.get("exito"):
            raise FormalizacionCotizacionError(resultado_version.get("mensaje", "No se pudo versionar la especificación."))

        nueva_version = EspecificacionProductoSolicitadoVersion.objects.get(pk=resultado_version["version_id"])
        evaluacion_result = crear_evaluacion_comercial(
            especificacion_producto_version_id=nueva_version.id,
            usuario=usuario,
            resultado="aprobada",
            observaciones="Reevaluación comercial posterior a modificación solicitada por el cliente.",
        )
        evaluacion_comercial = EvaluacionComercial.objects.get(pk=evaluacion_result["evaluacion_comercial"])
        viabilidad = evaluar_viabilidad_producto(
            especificacion_producto=nueva_version,
            usuario=usuario,
            evaluacion_comercial=evaluacion_comercial,
        )
        if viabilidad.get("exito") is False:
            raise FormalizacionCotizacionError(
                viabilidad.get("mensaje", "La especificación modificada no es viable para cotizar.")
            )
        detalle.especificacion_producto_solicitado_version = nueva_version
        detalle.save(update_fields=["especificacion_producto_solicitado_version", "updated_at"])

    comercial = {
        field: datos[field]
        for field in (
            "cantidad", "precio_lista", "descuento_porcentaje",
            "unidad_comercial", "venta_por",
        )
        if field in datos
    }

    # Recalcular cuando cambien los datos comerciales o técnicos.
    # Esto garantiza que el peso y el precio por kg correspondan
    # a la última versión de la especificación.
    if comercial or datos_especificacion:
        resultado_comercial = actualizar_detalle_cotizacion(
            detalle.id,
            comercial,
        )

        if not resultado_comercial.get("exito"):
            raise FormalizacionCotizacionError(
                resultado_comercial.get(
                    "mensaje",
                    "No se pudo actualizar la línea."
                )
            )
    detalle.refresh_from_db()
    detalle.cotizacion_version.refresh_from_db()
    if datos_especificacion:
        from apps.comercial.services.revision_tecnica_service import crear_revision_tecnica, crear_snapshot_tecnico_detalle
        if revision_actual and not debe_versionar_oferta:
            evaluacion_pendiente = revision_actual.productos.filter(
                cotizacion_detalle_id=detalle.id,
                estado=RevisionTecnicaProducto.Estado.PENDIENTE,
            ).first()
            if evaluacion_pendiente:
                evaluacion_pendiente.especificacion_snapshot = crear_snapshot_tecnico_detalle(detalle)
                evaluacion_pendiente.save(update_fields=["especificacion_snapshot"])
        else:
            crear_revision_tecnica(detalle.cotizacion_version)

    precio_por_kg = calcular_precio_por_kg(
        importe_total=detalle.precio_total,
        peso_total=detalle.peso_kg,
    )
    
    return {
        "exito": True,
        "cotizacion_detalle": detalle.id,
        "cotizacion_version": detalle.cotizacion_version_id,
        "version": detalle.cotizacion_version.version,
        "especificacion_version": detalle.especificacion_producto_solicitado_version_id,
        "precio_unitario": str(detalle.precio_unitario),
        "precio_total": str(detalle.precio_total),
        "precio_total_version": str(detalle.cotizacion_version.precio_total),
        "peso_kg": str(detalle.peso_kg) if detalle.peso_kg is not None else None,
        "precio_por_kg" :(str(precio_por_kg) if precio_por_kg is not None else None),
    }
