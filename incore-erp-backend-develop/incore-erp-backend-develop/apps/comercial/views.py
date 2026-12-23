from django.shortcuts import render
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, OuterRef, Prefetch, Q, Subquery, Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.exceptions import PermissionDenied
from django.http import FileResponse, HttpResponse
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from apps.comercial.models import EspecificacionProductoSolicitadoVersion
from rest_framework.permissions import IsAuthenticated
from apps.comercial.permissions import IsAuthenticatedAndDenyTechnicalProductionWrites
from django.shortcuts import get_object_or_404
from apps.usuarios.pagination import PaginacionERP
from apps.roles.permissions import RolPermission
from apps.produccion.permisos import GestionProduccionPermission

from apps.comercial.models import (
    CuentaComercial,
    ContactoComercial,
    ActividadComercial,
    SolicitudComercial,
    EspecificacionProductoSolicitado,
    EspecificacionBobinaSolicitada,
    EspecificacionBolsaSolicitada,
    VarianteColorSolicitada,
    Comunicacion,
    Cotizacion,
    CotizacionVersion,
    CotizacionDetalle,
    Pedido,
    PedidoDetalle,
    PedidoVersionAceptada,
    CuentaComercialProducto,
    UbicacionCuentaComercial,
    DocumentoCuentaComercial,
    EvidenciaEnvioCotizacion,
)
from apps.comercial.serializers import (
    CuentaComercialSerializer,
    ActividadComercialSerializer,
    SolicitudComercialSerializer,
    EspecificacionProductoSolicitadoSerializer,
    EspecificacionBolsaSolicitadaSerializer,
    EspecificacionBobinaSolicitadaSerializer,
    ComunicacionSerializer,
    CotizacionSerializer,
    CotizacionVersionSerializer,
    CotizacionDetalleSerializer,
    PedidoSerializer,
    PedidoDetalleSerializer,
    CorteAMedidaInputSerializer,
    VarianteColorSolicitadaSerializer,
    CuentaComercialProductoSerializer,
    ContactoComercialSerializer,
    UbicacionCuentaComercialSerializer,
    DocumentoCuentaComercialSerializer,
    HistorialCuentaComercialSerializer,
    CrearCuentaCRMSerializer,
)
from apps.viabilidad.models import EvaluacionViabilidad
from apps.productos.models import Producto, ProductoVersion
from apps.productos.serializers import (
    ProductoCategoriaSerializer,
    ProductoSerializer,
    ProductoVersionSerializer,
    EspecificacionBolsaSerializer,
    EspecificacionBobinaSerializer,
)

from apps.comercial.services.cotizacion_service import (
    crear_cotizacion,
    crear_version_cotizacion,
    agregar_detalle_cotizacion,
    crear_actividad_inicial_solicitud,
    formalizar_cotizacion_desde_wizard,
    FormalizacionCotizacionError,
    aceptar_cotizacion,
    rechazar_cotizacion,
    cerrar_cotizacion,
    enviar_cotizacion,
    sincronizar_ofertas_vencidas,
    actualizar_detalle_cotizacion,
    eliminar_detalle_cotizacion,
    editar_detalle_con_version_tecnica,
)
from apps.comercial.services.pedido_service import (
    crear_pedido_desde_cotizacion,
    crear_detalles_pedido_desde_cotizacion,
    confirmar_pedido,
    obtener_pedido_con_detalles,
)
from apps.comercial.services.cuenta_comercial_service import (
    crear_cuenta_comercial,
    crear_cuenta_crm_completa,
)
from apps.comercial.services.historial_cuenta_service import registrar_historial_cuenta
from apps.comercial.services.dashboard_service import obtener_dashboard_comercial

from apps.comercial.services.pdf_requerimiento_service import (
    obtener_datos_pdf_requerimiento,
    obtener_datos_pdf_requerimiento_pedido_detalle,
)

from apps.comercial.services.pdf_requerimiento_generator import (
    generar_pdf_requerimiento,
)

User = get_user_model()
class CuentaComercialViewSet(viewsets.ModelViewSet):
    queryset = CuentaComercial.objects.all()
    serializer_class = CuentaComercialSerializer
    permission_classes = [IsAuthenticated]
    
    def obtener_ejecutivo_automatico(self):
        usuario = self.request.user

        if usuario.groups.filter(name="Ejecutivo Comercial").exists():
            return usuario

        return None

    def get_queryset(self):
        queryset = super().get_queryset().prefetch_related(
            Prefetch(
                "contactos",
                queryset=ContactoComercial.objects.filter(
                    activo=True
                ).order_by("-es_principal", "nombres"),
                to_attr="contactos_activos",
            )
        )

        # Filtro por estado de la cuenta (se conserva)
        estado = self.request.query_params.get("estado")
        if estado:
            queryset = queryset.filter(estado=estado)

        # Nuevo filtro por etapa CRM
        etapa_crm = self.request.query_params.get("etapa_crm")
        if etapa_crm:
            queryset = queryset.filter(etapa_crm=etapa_crm)

        # Búsqueda general (se conserva)
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(nombre_comercial__icontains=search)
                | Q(alias__icontains=search)
                | Q(razon_social__icontains=search)
                | Q(numero_documento__icontains=search)
                | Q(nombres__icontains=search)
                | Q(apellido_paterno__icontains=search)
                | Q(apellido_materno__icontains=search)
                | Q(contactos__nombres__icontains=search)
                | Q(contactos__apellido_paterno__icontains=search)
                | Q(contactos__apellido_materno__icontains=search)
            ).distinct()

        return queryset

    def perform_create(self, serializer):
        data = serializer.validated_data.copy()
        data["usuario"] = self.request.user

        ejecutivo = self.obtener_ejecutivo_automatico()
        if ejecutivo:
            data["ejecutivo_asignado"] = ejecutivo

        with transaction.atomic():
            serializer.instance = crear_cuenta_comercial(data)
            registrar_historial_cuenta(
                serializer.instance,
                self.request.user,
                "Cuenta creada",
                "Se registró la cuenta comercial.",
            )

    def perform_update(self, serializer):
        account = serializer.instance
        labels = {
            "nombres": "nombres",
            "apellido_paterno": "apellido paterno",
            "apellido_materno": "apellido materno",
            "tipo_persona": "tipo de persona",
            "nombre_comercial": "nombre comercial",
            "razon_social": "razón social",
            "alias": "alias",
            "numero_documento": "número de documento",
            "documento_identidad": "tipo de documento",
            "estado": "estado",
            "etapa_crm": "etapa CRM",
            "telefono": "teléfono",
            "correo": "correo",
            "direccion": "dirección",
            "tipo_relacion": "tipo de relación",
            "fecha_alta": "fecha de alta",
            "codigo_cliente": "código de cliente",
            "ejecutivo_asignado": "ejecutivo asignado",
        }
        changed = []
        for field, value in serializer.validated_data.items():
            current = getattr(account, field)
            current_value = getattr(current, "pk", current)
            new_value = getattr(value, "pk", value)
            if current_value != new_value and field in labels:
                changed.append(labels[field])
        with transaction.atomic():
            account = serializer.save()
            if changed:
                registrar_historial_cuenta(
                    account,
                    self.request.user,
                    "Actualización de ficha",
                    "Se actualizaron: " + ", ".join(changed) + ".",
                )

    @action(detail=False, methods=["post"], url_path="crear-crm")
    def crear_crm(self, request):
        serializer = CrearCuentaCRMSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cuenta_data = serializer.validated_data["cuenta"].copy()

        ejecutivo = self.obtener_ejecutivo_automatico()
        if ejecutivo:
            cuenta_data["ejecutivo_asignado"] = ejecutivo

        with transaction.atomic():
            resultado = crear_cuenta_crm_completa(
                cuenta_data=cuenta_data,
                contactos_data=serializer.validated_data["contactos"],
                ubicaciones_data=serializer.validated_data["ubicaciones"],
                usuario=request.user,
            )

            registrar_historial_cuenta(
                resultado["cuenta"],
                request.user,
                "Cuenta creada",
                "Se registró la cuenta comercial con sus datos iniciales.",
            )

        return Response(
            {
                "cuenta": self.get_serializer(resultado["cuenta"]).data,
                "contactos": ContactoComercialSerializer(
                    resultado["contactos"], many=True
                ).data,
                "ubicaciones": UbicacionCuentaComercialSerializer(
                    resultado["ubicaciones"], many=True
                ).data,
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], url_path="historial")
    def historial(self, request, pk=None):
        cuenta = self.get_object()
        eventos = cuenta.historial_crm.select_related("usuario").all()
        return Response(HistorialCuentaComercialSerializer(eventos, many=True).data)
    
    @action(detail=True, methods=["patch"])
    def desactivar(self, request, pk=None):
        """
        Desactiva una cuenta comercial sin eliminarla.

        Se conserva todo el historial comercial relacionado
        con la cuenta.
        """

        cuenta = self.get_object()

        cuenta.estado = CuentaComercial.Estado.INACTIVO

        cuenta.save(update_fields=["estado"])
        registrar_historial_cuenta(cuenta, request.user, "Cuenta desactivada", "Se desactivó la cuenta comercial.")

        serializer = self.get_serializer(cuenta)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )
        
    @action(detail=True, methods=["patch"])
    def activar(self, request, pk=None):
        cuenta = self.get_object()

        cuenta.estado = CuentaComercial.Estado.CLIENTE
        cuenta.save(update_fields=["estado"])
        registrar_historial_cuenta(cuenta, request.user, "Cuenta activada", "Se activó la cuenta comercial.")

        serializer = self.get_serializer(cuenta)
        return Response(serializer.data, status=status.HTTP_200_OK)

    "Devuelve las relaciones activas producto cliente"
    @action(detail=True, methods=["get"])
    def productos(self, request, pk=None):
        cuenta = self.get_object()

        from apps.productos.services.producto_search_service import (
            obtener_productos_asociados_cliente,
        )

        resultado = obtener_productos_asociados_cliente(
            cuenta_comercial_id=cuenta.id
        )

        return Response(
            resultado,
            status=status.HTTP_200_OK,
        )  

    "Asociar un producto"
    @action(
        detail=True,
        methods=["post"],
        url_path="agregar-producto",
        url_name="agregar-producto",
    )

    def agregar_producto(self, request, pk=None):
        cuenta = self.get_object()
        producto_id = request.data.get("producto")

        if not producto_id:
            return Response(
                {
                    "exito": False,
                    "mensaje": "Debe indicar el producto."
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            producto = Producto.objects.get(
                pk=producto_id
            )
        except Producto.DoesNotExist:
            return Response(
                {
                    "exito": False,
                    "mensaje": "El producto no existe."
                },
                status=status.HTTP_404_NOT_FOUND
            )
        relacion, creada = (
            CuentaComercialProducto.objects.get_or_create(
                cuenta_comercial=cuenta,
                producto=producto,
                defaults={
                    "activo": True
                }
            )
        )

        if not creada:
            if relacion.activo:
                return Response(
                    {
                        "exito": False,
                        "mensaje": (
                            "El producto ya está asociado "
                            "a esta cuenta comercial."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            relacion.activo = True
            relacion.save(update_fields=["activo"])

        serializer = CuentaComercialProductoSerializer(
            relacion
        )

        return Response(
            serializer.data,
            status=(
                status.HTTP_201_CREATED
                if creada
                else status.HTTP_200_OK
            )
        )

class ContactoComercialViewSet(viewsets.ModelViewSet):
    serializer_class = ContactoComercialSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = ContactoComercial.objects.select_related(
            "cuenta_comercial"
        )
        # Filtro opcional por empresa.
        cuenta_id = self.request.query_params.get( "cuenta_comercial")

        if cuenta_id:
            queryset = queryset.filter(cuenta_comercial_id=cuenta_id)

        # Ocultar contactos inactivos por defecto.
        incluir_inactivos = (
            self.request.query_params.get("incluir_inactivos")
            == "true"
        )

        if not incluir_inactivos:
            queryset = queryset.filter(activo=True)

        return queryset.order_by(
            "cuenta_comercial_id",
            "-es_principal",
            "nombres",
        )
    def get_object(self):
        # Para actualizar, permitir encontrar contactos inactivos.
        if self.action in ("update", "partial_update"):
            queryset = ContactoComercial.objects.select_related(
                "cuenta_comercial"
            )

            cuenta_id = self.request.query_params.get("cuenta_comercial")
            if cuenta_id:
                queryset = queryset.filter(
                    cuenta_comercial_id=cuenta_id
                )

            obj = get_object_or_404(
                queryset,
                pk=self.kwargs.get(self.lookup_field, self.kwargs.get("pk")),
            )

            self.check_object_permissions(self.request, obj)
            return obj

        return super().get_object()    

    def _guardar_contacto(self, serializer):
        cuenta_id = serializer.validated_data.get(
            "cuenta_comercial",
            getattr(serializer.instance, "cuenta_comercial", None),
        )

        if cuenta_id is None:
            raise DRFValidationError({
                "cuenta_comercial": "Debes seleccionar una empresa."
            })

        if hasattr(cuenta_id, "pk"):
            cuenta_id = cuenta_id.pk

        with transaction.atomic():
            # Bloquea la cuenta para coordinar cambios de principal
            # en operaciones concurrentes sobre esa empresa.
            from .models import CuentaComercial

            cuenta = CuentaComercial.objects.select_for_update().get(
                pk=cuenta_id
            )

            contacto = serializer.save(cuenta_comercial=cuenta)

            if contacto.es_principal:
                ContactoComercial.objects.filter(
                    cuenta_comercial=cuenta,
                    es_principal=True,
                ).exclude(
                    pk=contacto.pk
                ).update(es_principal=False)

            return contacto

    def perform_create(self, serializer):
        contacto = self._guardar_contacto(serializer)
        registrar_historial_cuenta(
            contacto.cuenta_comercial, self.request.user, "Persona agregada",
            "Se agregó un contacto comercial.",
        )

    def perform_update(self, serializer):
        contacto = self._guardar_contacto(serializer)
        registrar_historial_cuenta(
            contacto.cuenta_comercial, self.request.user, "Persona actualizada",
            "Se actualizaron los datos de un contacto comercial.",
        )

    def perform_destroy(self, instance):
        # Baja lógica: conservar el registro y su historial.
        instance.activo = False
        instance.save(update_fields=["activo", "updated_at"])
        registrar_historial_cuenta(
            instance.cuenta_comercial, self.request.user, "Persona desactivada",
            "Se desactivó un contacto comercial.",
        )


class UbicacionCuentaComercialViewSet(viewsets.ModelViewSet):
    serializer_class = UbicacionCuentaComercialSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = UbicacionCuentaComercial.objects.select_related("cuenta_comercial")
        cuenta_id = self.request.query_params.get("cuenta_comercial")
        if cuenta_id:
            queryset = queryset.filter(cuenta_comercial_id=cuenta_id)
        if self.request.query_params.get("incluir_inactivos") != "true":
            queryset = queryset.filter(activo=True)
        return queryset.order_by("cuenta_comercial_id", "-principal", "alias")

    def _guardar_ubicacion(self, serializer):
        cuenta = serializer.validated_data.get(
            "cuenta_comercial",
            getattr(serializer.instance, "cuenta_comercial", None),
        )
        if cuenta is None:
            raise DRFValidationError({"cuenta_comercial": "Debe seleccionar una cuenta comercial."})
        cuenta_id = cuenta.pk if hasattr(cuenta, "pk") else cuenta
        with transaction.atomic():
            cuenta = CuentaComercial.objects.select_for_update().get(pk=cuenta_id)
            sera_principal = serializer.validated_data.get(
                "principal", getattr(serializer.instance, "principal", False)
            )
            sera_activa = serializer.validated_data.get(
                "activo", getattr(serializer.instance, "activo", True)
            )
            if sera_principal and sera_activa:
                UbicacionCuentaComercial.objects.filter(
                    cuenta_comercial=cuenta,
                    principal=True,
                    activo=True,
                ).exclude(pk=getattr(serializer.instance, "pk", None)).update(principal=False)
            ubicacion = serializer.save(cuenta_comercial=cuenta)
            return ubicacion

    def perform_create(self, serializer):
        ubicacion = self._guardar_ubicacion(serializer)
        registrar_historial_cuenta(
            ubicacion.cuenta_comercial, self.request.user, "Ubicación agregada",
            "Se agregó una ubicación de entrega.",
        )

    def perform_update(self, serializer):
        ubicacion = self._guardar_ubicacion(serializer)
        registrar_historial_cuenta(
            ubicacion.cuenta_comercial, self.request.user, "Ubicación actualizada",
            "Se actualizaron los datos de una ubicación.",
        )

    def perform_destroy(self, instance):
        instance.activo = False
        instance.save(update_fields=["activo", "updated_at"])
        registrar_historial_cuenta(
            instance.cuenta_comercial, self.request.user, "Ubicación desactivada",
            "Se desactivó una ubicación de entrega.",
        )


class DocumentoCuentaComercialViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentoCuentaComercialSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        queryset = DocumentoCuentaComercial.objects.select_related(
            "cuenta_comercial", "creado_por"
        )
        cuenta_id = self.request.query_params.get("cuenta_comercial")
        if cuenta_id:
            queryset = queryset.filter(cuenta_comercial_id=cuenta_id)
        if self.action == "list" and self.request.query_params.get("incluir_inactivos") != "true":
            queryset = queryset.filter(activo=True)
        return queryset.order_by("-created_at", "-id")

    def perform_create(self, serializer):
        from django.utils.text import get_valid_filename

        original_name = get_valid_filename(serializer.validated_data["archivo"].name.split("/")[-1].split("\\")[-1])[:255]
        try:
            with transaction.atomic():
                documento = serializer.save(
                    creado_por=self.request.user,
                    nombre_archivo=original_name or "documento",
                )
                registrar_historial_cuenta(
                    documento.cuenta_comercial,
                    self.request.user,
                    "Documento asociado",
                    f"Se registró un documento de tipo {documento.get_tipo_display()}.",
                )
        except Exception:
            if serializer.instance and serializer.instance.archivo:
                serializer.instance.archivo.delete(save=False)
            raise

    def perform_update(self, serializer):
        was_active = serializer.instance.activo
        documento = serializer.save()
        action = "Documento actualizado"
        if was_active != documento.activo:
            action = "Documento activado" if documento.activo else "Documento desactivado"
        registrar_historial_cuenta(
            documento.cuenta_comercial,
            self.request.user,
            action,
            f"Se actualizó el documento de tipo {documento.get_tipo_display()}.",
        )

    def perform_destroy(self, instance):
        instance.activo = False
        instance.save(update_fields=["activo", "updated_at"])
        registrar_historial_cuenta(
            instance.cuenta_comercial,
            self.request.user,
            "Documento desactivado",
            f"Se desactivó el documento de tipo {instance.get_tipo_display()}.",
        )

    @action(detail=True, methods=["get"], url_path="descargar")
    def descargar(self, request, pk=None):
        documento = self.get_object()
        if not documento.archivo:
            raise DRFValidationError({"archivo": "El documento no tiene un archivo disponible."})
        response = FileResponse(
            documento.archivo.open("rb"),
            as_attachment=True,
            filename=documento.nombre_archivo,
            content_type="application/octet-stream",
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response

class ActividadComercialViewSet(viewsets.ModelViewSet):
    queryset = ActividadComercial.objects.all()
    serializer_class = ActividadComercialSerializer
    permission_classes = [RolPermission]
    
    def get_queryset(self):
        queryset = super().get_queryset()

        cuenta_comercial = self.request.query_params.get("cuenta_comercial")

        if cuenta_comercial:
            queryset = queryset.filter(
                cuenta_comercial_id=cuenta_comercial
            )

        solicitud = self.request.query_params.get("solicitud_comercial")
        cotizacion_version = self.request.query_params.get("cotizacion_version")
        if solicitud:
            queryset = queryset.filter(solicitud_comercial_id=solicitud)
        if cotizacion_version:
            version = CotizacionVersion.objects.filter(pk=cotizacion_version).only("cotizacion_id").first()
            if version:
                queryset = queryset.filter(
                    Q(cotizacion_version_id=cotizacion_version)
                    | Q(cotizaciones_relacionadas_id=version.cotizacion_id)
                ).distinct()
            else:
                queryset = queryset.none()

        # Ordenar por fecha_programada descendente (más reciente primero)
        queryset = queryset.order_by('-fecha_programada')

        return queryset

    def perform_create(self, serializer):
        solicitud = serializer.validated_data.get("solicitud_comercial")
        version = serializer.validated_data.get("cotizacion_version")
        cuenta = serializer.validated_data.get("cuenta_comercial")
        related_quotes = serializer.validated_data.get("cotizaciones_relacionadas", [])
        if version and (
            version.cotizacion.solicitud_comercial.cuenta_comercial_id != cuenta.id
            or (solicitud and version.cotizacion.solicitud_comercial_id != solicitud.id)
        ):
            raise DRFValidationError("La versión de oferta no corresponde al cliente o solicitud seleccionados.")
        if any(quote.solicitud_comercial.cuenta_comercial_id != cuenta.id for quote in related_quotes):
            raise DRFValidationError({"cotizaciones_relacionadas": "Solo puedes relacionar ofertas del mismo cliente."})
        actividad = serializer.save(usuario=self.request.user, estado=ActividadComercial.Estado.PENDIENTE)
        if version:
            actividad.cotizaciones_relacionadas.add(version.cotizacion)

    def perform_update(self, serializer):
        actividad_actual = self.get_object()
        solicitud = serializer.validated_data.get("solicitud_comercial", actividad_actual.solicitud_comercial)
        version = serializer.validated_data.get("cotizacion_version", actividad_actual.cotizacion_version)
        cuenta = serializer.validated_data.get("cuenta_comercial", actividad_actual.cuenta_comercial)
        related_quotes = serializer.validated_data.get(
            "cotizaciones_relacionadas",
            list(actividad_actual.cotizaciones_relacionadas.all()),
        )
        if version and (
            version.cotizacion.solicitud_comercial.cuenta_comercial_id != cuenta.id
            or (solicitud and version.cotizacion.solicitud_comercial_id != solicitud.id)
        ):
            raise DRFValidationError("La versión de oferta no corresponde al cliente o solicitud seleccionados.")
        if any(quote.solicitud_comercial.cuenta_comercial_id != cuenta.id for quote in related_quotes):
            raise DRFValidationError({"cotizaciones_relacionadas": "Solo puedes relacionar ofertas del mismo cliente."})
        actividad = serializer.save()
        if version:
            actividad.cotizaciones_relacionadas.add(version.cotizacion)
        resultado_actividad = (actividad.resultado or "").strip().casefold()
        if (
            actividad.estado == ActividadComercial.Estado.COMPLETADA
            and actividad.cotizacion_version_id
            and resultado_actividad == "solicita cambios"
        ):
            solicitud_oferta = actividad.cotizacion_version.cotizacion.solicitud_comercial
            estados_finales = {
                SolicitudComercial.Estado.CONFIRMADA,
                SolicitudComercial.Estado.RECHAZADA,
                SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA,
                SolicitudComercial.Estado.CANCELADA,
            }
            if solicitud_oferta.estado not in estados_finales:
                solicitud_oferta.estado = SolicitudComercial.Estado.EN_NEGOCIACION
                solicitud_oferta.save(update_fields=["estado", "updated_at"])

class SolicitudComercialViewSet(viewsets.ModelViewSet):
    queryset = SolicitudComercial.objects.all()
    serializer_class = SolicitudComercialSerializer
    permission_classes = [RolPermission]
    
    @action(detail=False, methods=["get"], url_path="dashboard")
    def dashboard(self, request):
        # Keep the existing three-day closure behavior in sync before reading
        # the opportunity snapshot used by the dashboard.
        sincronizar_ofertas_vencidas()

        try:
            data = obtener_dashboard_comercial(request.query_params)
        except ValueError as error:
            print("ERROR DASHBOARD:", str(error))
            raise DRFValidationError({"dashboard": str(error)})

        print("DASHBOARD GENERADO CORRECTAMENTE")
        print("=====================================\n")

        return Response(data)

    def get_queryset(self):
        if getattr(self, "action", None) in {"list", "retrieve"}:
            sincronizar_ofertas_vencidas()
        queryset = super().get_queryset()

        cuenta_comercial = self.request.query_params.get("cuenta_comercial")

        if cuenta_comercial:
            queryset = queryset.filter(
                cuenta_comercial_id=cuenta_comercial
            )

        params = self.request.query_params

        estado = params.get("estado")
        if estado:
            estados_validos = {valor for valor, _ in SolicitudComercial.Estado.choices}
            if estado not in estados_validos:
                raise DRFValidationError({"estado": "El estado indicado no es válido."})
            queryset = queryset.filter(estado=estado)

        departamento = params.get("departamento")
        if departamento:
            departamentos_validos = {
                valor for valor, _ in SolicitudComercial.DepartamentoBolivia.choices
            }
            if departamento not in departamentos_validos:
                raise DRFValidationError({
                    "departamento": "El departamento indicado no es válido."
                })
            queryset = queryset.filter(departamento_entrega=departamento)

        ejecutivo = params.get("ejecutivo")
        if ejecutivo:
            try:
                ejecutivo_id = int(ejecutivo)
                if ejecutivo_id < 1:
                    raise ValueError
            except (TypeError, ValueError):
                raise DRFValidationError({
                    "ejecutivo": "Indique un identificador de ejecutivo válido."
                })
            queryset = queryset.filter(
                cuenta_comercial__ejecutivo_asignado_id=ejecutivo_id
            )

        fechas = {}
        for parametro, operador in (("desde", "gte"), ("hasta", "lt")):
            valor = params.get(parametro)
            if not valor:
                continue
            try:
                dia = date.fromisoformat(valor)
                fechas[parametro] = dia
                if operador == "gte":
                    limite = datetime.combine(dia, time.min)
                else:
                    limite = datetime.combine(dia + timedelta(days=1), time.min)
                limite = timezone.make_aware(limite, timezone.get_current_timezone())
            except (TypeError, ValueError, OverflowError):
                raise DRFValidationError({
                    parametro: "Use una fecha válida con formato AAAA-MM-DD."
                })
            queryset = queryset.filter(**{f"fecha__{operador}": limite})

        if fechas.get("desde") and fechas.get("hasta") and fechas["desde"] > fechas["hasta"]:
            raise DRFValidationError({
                "hasta": "La fecha final debe ser igual o posterior a la fecha inicial."
            })

        montos = {}
        for parametro in ("minimo_bs", "maximo_bs"):
            valor = params.get(parametro)
            if valor in (None, ""):
                continue
            try:
                monto = Decimal(valor)
                if not monto.is_finite() or monto < 0:
                    raise InvalidOperation
            except (InvalidOperation, TypeError, ValueError):
                raise DRFValidationError({
                    parametro: "Indique un monto válido, igual o mayor a cero."
                })
            montos[parametro] = monto

        if (
            "minimo_bs" in montos
            and "maximo_bs" in montos
            and montos["minimo_bs"] > montos["maximo_bs"]
        ):
            raise DRFValidationError({
                "maximo_bs": "El máximo debe ser igual o mayor que el mínimo."
            })

        if montos:
            ultima_version_bs = CotizacionVersion.objects.filter(
                cotizacion__solicitud_comercial=OuterRef("pk"),
                moneda=CotizacionVersion.Moneda.BOB,
            ).order_by(
                "-cotizacion__created_at", "-version", "-id"
            ).values("precio_total")[:1]
            queryset = queryset.annotate(
                ultimo_importe_bs=Subquery(ultima_version_bs)
            )
            if "minimo_bs" in montos:
                queryset = queryset.filter(ultimo_importe_bs__gte=montos["minimo_bs"])
            if "maximo_bs" in montos:
                queryset = queryset.filter(ultimo_importe_bs__lte=montos["maximo_bs"])

        return queryset

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # ============================================================
        # CREAR REQUERIMIENTO
        # ============================================================

        solicitud = serializer.save(
            usuario=request.user,
            estado=SolicitudComercial.Estado.RECIBIDA,
        )

        # ============================================================
        # CREAR ACTIVIDAD AUTOMÁTICA
        # ============================================================

        actividad = crear_actividad_inicial_solicitud(solicitud, request.user)

        # ============================================================
        # RESPUESTA
        # ============================================================

        response_data = serializer.data

        response_data["actividad_creada"] = {
            "id": actividad.id,
            "tipo": actividad.tipo,
            "estado": actividad.estado,
        }

        headers = self.get_success_headers(serializer.data)

        return Response(
            response_data,
            status=status.HTTP_201_CREATED,
            headers=headers,
        )

    @action(detail=True, methods=["get"])
    def detalle(self, request, pk=None):
        solicitud = self.get_object()

        especificacion_producto = (
            EspecificacionProductoSolicitado.objects
            .filter(solicitud_comercial=solicitud)
            .prefetch_related('variantes_color')
            .first()
        )

        especificacion_bolsa = None
        especificacion_bobina = None

        if especificacion_producto:
            especificacion_bolsa = (
                EspecificacionBolsaSolicitada.objects
                .filter(
                    especificacion_producto_solicitado=especificacion_producto
                )
                .first()
            )

            especificacion_bobina = (
                EspecificacionBobinaSolicitada.objects
                .filter(
                    especificacion_producto_solicitado=especificacion_producto
                )
                .first()
            )

        # Los productos del catálogo se asocian a la solicitud por medio de
        # sus detalles de cotización. Mantener una entrada por detalle evita
        # perder líneas comerciales legítimas que compartan ProductoVersion.
        detalles_producto = (
            CotizacionDetalle.objects
            .filter(
                cotizacion_version__cotizacion__solicitud_comercial=solicitud,
            )
            .select_related(
                "cotizacion_version__cotizacion",
                "producto_version__producto__categoria",
                "producto_version__especificacion_bolsa",
                "producto_version__especificacion_bobina",
                "especificacion_producto_solicitado_version",
            )
            .order_by(
                "cotizacion_version__cotizacion_id",
                "cotizacion_version__version",
                "id",
            )
        )
        # Productos asociados a la solicitud mediante los detalles de cotización.
        productos_cotizados = []

        for detalle in detalles_producto:
            version_producto = detalle.producto_version
            version_especificacion = (
                detalle.especificacion_producto_solicitado_version
            )

            # Producto existente del catálogo
            if version_producto:
                producto = version_producto.producto

                productos_cotizados.append({
                    "cotizacion": CotizacionSerializer(
                        detalle.cotizacion_version.cotizacion
                    ).data,

                    "cotizacionVersion": CotizacionVersionSerializer(
                        detalle.cotizacion_version
                    ).data,

                    "cotizacionDetalle": {
                        "id": detalle.id,
                        "cantidad": detalle.cantidad,
                        "costo_estimado": detalle.costo_estimado,
                        "precio_lista": detalle.precio_lista,
                        "descuento_porcentaje": detalle.descuento_porcentaje,
                        "precio_unitario": detalle.precio_unitario,
                        "precio_total": detalle.precio_total,
                        "unidad_comercial": detalle.unidad_comercial,
                        "peso_kg": detalle.peso_kg,
                    },

                    "producto": ProductoSerializer(producto).data,

                    "categoria": ProductoCategoriaSerializer(
                        producto.categoria
                    ).data,

                    "productoVersion": ProductoVersionSerializer(
                        version_producto
                    ).data,

                    "especificacionProductoSolicitadoVersion": None,
                    "resultado_viabilidad": None,

                    "especificacionBolsa": (
                        EspecificacionBolsaSerializer(
                            version_producto.especificacion_bolsa
                        ).data
                        if hasattr(version_producto, "especificacion_bolsa")
                        else None
                    ),

                    "especificacionBobina": (
                        EspecificacionBobinaSerializer(
                            version_producto.especificacion_bobina
                        ).data
                        if hasattr(version_producto, "especificacion_bobina")
                        else None
                    ),
                })

            # Producto nuevo solicitado
            elif version_especificacion:
                bolsa_version = version_especificacion.especificacion_bolsa_version.first()
                bobina_version = version_especificacion.especificacion_bobina_version.first()
                ultima_evaluacion_viabilidad = (
                    EvaluacionViabilidad.objects
                    .filter(
                        evaluacion_comercial__especificacion_producto_solicitado_version=version_especificacion,
                        evaluacion_comercial__resultado__in=["aprobado", "aprobada", "viable"],
                        producto_version__isnull=True,
                    )
                    .order_by("-created_at", "-id")
                    .first()
                )
                productos_cotizados.append({
                    "cotizacion": CotizacionSerializer(
                        detalle.cotizacion_version.cotizacion
                    ).data,

                    "cotizacionVersion": CotizacionVersionSerializer(
                        detalle.cotizacion_version
                    ).data,

                    "cotizacionDetalle": {
                        "id": detalle.id,
                        "cantidad": detalle.cantidad,
                        "costo_estimado": detalle.costo_estimado,
                        "precio_lista": detalle.precio_lista,
                        "descuento_porcentaje": detalle.descuento_porcentaje,
                        "precio_unitario": detalle.precio_unitario,
                        "precio_total": detalle.precio_total,
                        "unidad_comercial": detalle.unidad_comercial,
                        "peso_kg": detalle.peso_kg,
                    },

                    "producto": None,
                    "categoria": None,
                    "productoVersion": None,
                    "resultado_viabilidad": (
                        ultima_evaluacion_viabilidad.resultado
                        if ultima_evaluacion_viabilidad else None
                    ),

                    "especificacionProductoSolicitadoVersion": {
                        "id": version_especificacion.id,
                        "version": version_especificacion.version,
                        "especificacion_producto_solicitado": version_especificacion.especificacion_producto_solicitado_id,
                        "categoria_producto": version_especificacion.categoria_producto_id,
                        "material": version_especificacion.material,
                        "capas": version_especificacion.capas,
                        "apto_alimento": version_especificacion.apto_alimento,
                        "micraje": version_especificacion.micraje,
                        "color_bolsa": version_especificacion.color_bolsa,
                        "impresion": version_especificacion.impresion,
                        "color_impresion": version_especificacion.color_impresion,
                        "archivo_color_impresion": version_especificacion.archivo_color_impresion.url if version_especificacion.archivo_color_impresion else None,
                        "tipo_impresion_cara_a": version_especificacion.tipo_impresion_cara_a,
                        "tipo_impresion_cara_b": version_especificacion.tipo_impresion_cara_b,
                        "colores_cara_a": version_especificacion.colores_cara_a,
                        "colores_cara_b": version_especificacion.colores_cara_b,
                        "numero_rodillo_cara_a": version_especificacion.numero_rodillo_cara_a,
                        "numero_rodillo_cara_b": version_especificacion.numero_rodillo_cara_b,
                        "denominacion_arte_cara_a": version_especificacion.denominacion_arte_cara_a,
                        "denominacion_arte_cara_b": version_especificacion.denominacion_arte_cara_b,
                        "referencia_diseno": version_especificacion.referencia_diseno,
                        "tratamiento_impresion": version_especificacion.tratamiento_impresion,
                        "cara_impresion": version_especificacion.cara_impresion,
                        "posicion_impresion": version_especificacion.posicion_impresion,
                        "distancia_impresion_superior": version_especificacion.distancia_impresion_superior,
                        "distancia_impresion_inferior": version_especificacion.distancia_impresion_inferior,
                        "distancia_impresion_izquierda": version_especificacion.distancia_impresion_izquierda,
                        "distancia_impresion_derecha": version_especificacion.distancia_impresion_derecha,
                        "opacidad": version_especificacion.opacidad,
                        "tratamientos_acabados_especiales": version_especificacion.tratamientos_acabados_especiales,
                        "otras_caracteristicas": version_especificacion.otras_caracteristicas,
                        "especificacionBolsa": ({
                            "ancho_doblado": bolsa_version.ancho_doblado,
                            "ancho_desdoblado": bolsa_version.ancho_desdoblado,
                            "largo_doblado": bolsa_version.largo_doblado,
                            "largo_desdoblado": bolsa_version.largo_desdoblado,
                            "fuelle": bolsa_version.fuelle,
                            "fuelle_izquierdo": bolsa_version.fuelle_izquierdo,
                            "fuelle_derecho": bolsa_version.fuelle_derecho,
                            "fuelle_inferior": bolsa_version.fuelle_inferior,
                            "fuelle_superior": bolsa_version.fuelle_superior,
                            "tipo_troquel": bolsa_version.tipo_troquel,
                            "tipo_sello": bolsa_version.tipo_sello,
                            "pestana": bolsa_version.pestana,
                            "acabado_especial": bolsa_version.acabado_especial,
                            "otras_caracteristicas": bolsa_version.otras_caracteristicas,
                        } if bolsa_version else None),
                        "especificacionBobina": ({
                            "ancho_doblado": bobina_version.ancho_doblado,
                            "ancho_desdoblado": bobina_version.ancho_desdoblado,
                            "largo_doblado": bobina_version.largo_doblado,
                            "largo_desdoblado": bobina_version.largo_desdoblado,
                            "fuelle_izquierdo": bobina_version.fuelle_izquierdo,
                            "fuelle_derecho": bobina_version.fuelle_derecho,
                            "fuelle_superior": bobina_version.fuelle_superior,
                            "fuelle_inferior": bobina_version.fuelle_inferior,
                            "configuracion_pelicula": bobina_version.configuracion_pelicula,
                            "diametro": bobina_version.diametro,
                            "diametro_nucleo": bobina_version.diametro_nucleo,
                            "tipo_nucleo": bobina_version.tipo_nucleo,
                            "peso": bobina_version.peso,
                            "longitud": bobina_version.longitud,
                            "otras_caracteristicas": bobina_version.otras_caracteristicas,
                        } if bobina_version else None),
                    },

                    "especificacionBolsa": None,
                    "especificacionBobina": None,
                })

        return Response({
            "solicitud": SolicitudComercialSerializer(solicitud).data,

            "cuentaComercial": CuentaComercialSerializer(
                solicitud.cuenta_comercial
            ).data,

            "especificacionProducto": (
                EspecificacionProductoSolicitadoSerializer(
                    especificacion_producto
                ).data
                if especificacion_producto
                else None
            ),

            "especificacionBolsa": (
                EspecificacionBolsaSolicitadaSerializer(
                    especificacion_bolsa
                ).data
                if especificacion_bolsa
                else None
            ),

            "especificacionBobina": (
                EspecificacionBobinaSolicitadaSerializer(
                    especificacion_bobina
                ).data
                if especificacion_bobina
                else None
            ),
            "productosCotizados": productos_cotizados,
        })

    @action(detail=True, methods=["post"])
    def crear_nueva_version(self, request, pk=None):
        """Crea nueva versión de especificación cuando cambia requerimiento."""
        from apps.comercial.services.especificacion_service import crear_version_especificacion
        
        especificacion_id = request.data.get(
            "especificacion_producto_solicitado_id"
        )
        #Validar que se indique qué especificación se quiere versionar
        if not especificacion_id:
            return Response(
                {
                    "exito": False,
                    "mensaje": (
                        "Debe indicar "
                        "'especificacion_producto_solicitado_id'."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        resultado = crear_version_especificacion(
            solicitud_id=pk,
            especificacion_producto_solicitado_id=especificacion_id,
            usuario=request.user,
            motivo_cambio=request.data.get("motivo_cambio", ""),
            datos_nuevos=request.data.get("datos_especificacion", {}),
        )
        if resultado["exito"]:
            return Response(
                resultado,
                status=status.HTTP_201_CREATED,
            )

        return Response(
            resultado,
            status=status.HTTP_400_BAD_REQUEST,
        )
    ###########################################
    # RECIBE LA PETICIÓN Y DEVUELVE LA RESPUESTA
    ###########################################
    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):

        datos = obtener_datos_pdf_requerimiento(pk)

        pdf_buffer = generar_pdf_requerimiento(datos)

        response = HttpResponse(
            pdf_buffer.getvalue(),
            content_type="application/pdf",
        )

        response["Content-Disposition"] = (
            f'inline; filename="requerimiento_{pk}.pdf"'
        )

        return response

class EspecificacionProductoSolicitadoViewSet(viewsets.ModelViewSet):
    queryset = EspecificacionProductoSolicitado.objects.all()
    serializer_class = EspecificacionProductoSolicitadoSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    @action(detail=False, methods=["post"], url_path="archivo-color-impresion", parser_classes=[MultiPartParser, FormParser])
    def archivo_color_impresion(self, request):
        archivo = request.FILES.get("archivo")
        if not archivo:
            raise DRFValidationError({"archivo": "Adjunta un archivo PDF."})
        if not archivo.name.lower().endswith(".pdf") or archivo.size > 20 * 1024 * 1024:
            raise DRFValidationError({"archivo": "El archivo debe ser PDF y pesar como máximo 20 MB."})
        if archivo.read(5) != b"%PDF-":
            raise DRFValidationError({"archivo": "El archivo no tiene un encabezado PDF válido."})
        archivo.seek(0)

        version_id = request.data.get("version_id")
        especificacion_id = request.data.get("especificacion_id")
        version = None
        if version_id:
            try:
                version = EspecificacionProductoSolicitadoVersion.objects.select_related("especificacion_producto_solicitado").get(pk=version_id)
            except EspecificacionProductoSolicitadoVersion.DoesNotExist:
                raise DRFValidationError({"version_id": "No existe la versión indicada."})
            especificacion = version.especificacion_producto_solicitado
        elif especificacion_id:
            try:
                especificacion = EspecificacionProductoSolicitado.objects.get(pk=especificacion_id)
            except EspecificacionProductoSolicitado.DoesNotExist:
                raise DRFValidationError({"especificacion_id": "No existe la especificación indicada."})
            version = especificacion.versiones.order_by("-version").first()
        else:
            raise DRFValidationError("Indica version_id o especificacion_id.")

        with transaction.atomic():
            especificacion.archivo_color_impresion = archivo
            especificacion.save(update_fields=["archivo_color_impresion", "updated_at"])
            if version:
                version.archivo_color_impresion = especificacion.archivo_color_impresion
                version.save(update_fields=["archivo_color_impresion"])
        return Response({
            "especificacion_id": especificacion.pk,
            "version_id": version.pk if version else None,
            "archivo_color_impresion": request.build_absolute_uri(especificacion.archivo_color_impresion.url),
        }, status=status.HTTP_200_OK)

    def get_queryset(self):
        queryset = super().get_queryset()

        solicitud = self.request.query_params.get("solicitud")

        if solicitud:
            queryset = queryset.filter(solicitud_comercial_id=solicitud)

        return queryset

    def perform_update(self, serializer):
        if serializer.instance.versiones.exists():
            raise DRFValidationError(
                "La especificación ya tiene versiones; los cambios técnicos deben registrarse mediante crear_nueva_version."
            )
        serializer.save()

    def perform_destroy(self, instance):
        if instance.versiones.exists():
            raise DRFValidationError(
                "No se puede eliminar una especificación que conserva versiones históricas."
            )
        instance.delete()

class EspecificacionBolsaSolicitadaViewSet(viewsets.ModelViewSet):
    queryset = EspecificacionBolsaSolicitada.objects.all()
    serializer_class = EspecificacionBolsaSolicitadaSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    def perform_create(self, serializer):
        especificacion = serializer.validated_data["especificacion_producto_solicitado"]
        if especificacion.versiones.exists():
            raise DRFValidationError(
                "La especificación ya tiene versiones; no se puede añadir una subespecificación general fuera del versionamiento."
            )
        serializer.save()

    def perform_update(self, serializer):
        especificacion_actual = serializer.instance.especificacion_producto_solicitado
        especificacion_destino = serializer.validated_data.get(
            "especificacion_producto_solicitado",
            especificacion_actual,
        )
        if (
            especificacion_actual.versiones.exists()
            or especificacion_destino.versiones.exists()
        ):
            raise DRFValidationError(
                "La especificación ya tiene versiones; los cambios técnicos deben registrarse mediante crear_nueva_version."
            )
        serializer.save()

    def perform_destroy(self, instance):
        if instance.especificacion_producto_solicitado.versiones.exists():
            raise DRFValidationError(
                "No se puede eliminar una subespecificación de una especificación versionada."
            )
        instance.delete()

class EspecificacionBobinaSolicitadaViewSet(viewsets.ModelViewSet):
    queryset = EspecificacionBobinaSolicitada.objects.all()
    serializer_class = EspecificacionBobinaSolicitadaSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    def perform_create(self, serializer):
        especificacion = serializer.validated_data["especificacion_producto_solicitado"]
        if especificacion.versiones.exists():
            raise DRFValidationError(
                "La especificación ya tiene versiones; no se puede añadir una subespecificación general fuera del versionamiento."
            )
        serializer.save()

    def perform_update(self, serializer):
        especificacion_actual = serializer.instance.especificacion_producto_solicitado
        especificacion_destino = serializer.validated_data.get(
            "especificacion_producto_solicitado",
            especificacion_actual,
        )
        if (
            especificacion_actual.versiones.exists()
            or especificacion_destino.versiones.exists()
        ):
            raise DRFValidationError(
                "La especificación ya tiene versiones; los cambios técnicos deben registrarse mediante crear_nueva_version."
            )
        serializer.save()

    def perform_destroy(self, instance):
        if instance.especificacion_producto_solicitado.versiones.exists():
            raise DRFValidationError(
                "No se puede eliminar una subespecificación de una especificación versionada."
            )
        instance.delete()

class VarianteColorSolicitadaViewSet(viewsets.ModelViewSet):
    queryset = VarianteColorSolicitada.objects.all()
    serializer_class = VarianteColorSolicitadaSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

class ComunicacionViewSet(viewsets.ModelViewSet):
    queryset = Comunicacion.objects.all().order_by("created_at")
    serializer_class = ComunicacionSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    def get_queryset(self):
        queryset = super().get_queryset()

        cuenta_comercial = self.request.query_params.get(
            "cuenta_comercial"
        )

        solicitud_comercial = self.request.query_params.get(
            "solicitud_comercial"
        )
        cotizacion_version = self.request.query_params.get("cotizacion_version")

        if cuenta_comercial:
            queryset = queryset.filter(
                solicitud_comercial__cuenta_comercial_id=cuenta_comercial
            )

        if solicitud_comercial:
            queryset = queryset.filter(
                solicitud_comercial_id=solicitud_comercial
            )

        if cotizacion_version:
            queryset = queryset.filter(cotizacion_version_id=cotizacion_version)

        return queryset

    @transaction.atomic
    def perform_create(self, serializer):

        cotizacion_version_id = serializer.validated_data.pop(
            "cotizacion_version_id",
            None,
        )
        actividad_comercial_id = serializer.validated_data.pop(
            "actividad_comercial_id",
            None,
        )

        accion_cotizacion = serializer.validated_data.pop(
            "accion_cotizacion",
            "ninguna",
        )

        archivo_evidencia = serializer.validated_data.pop("evidencia", None)
        crear_recordatorio = serializer.validated_data.pop("recordatorio", False)
        fecha_recordatorio = serializer.validated_data.pop("fecha_recordatorio", None)
        datos_pedido = {
            campo: serializer.validated_data.pop(campo, None)
            for campo in (
                "tipo_evidencia", "codigo_erp", "anticipo_recibido", "dias_credito",
                "referencia_comprobante", "fecha_vencimiento_contrato", "documento_cuenta",
            )
        }
        version = None
        if cotizacion_version_id:
            version = CotizacionVersion.objects.select_related(
                "cotizacion__solicitud_comercial"
            ).filter(pk=cotizacion_version_id).first()
            if not version:
                raise DRFValidationError({"cotizacion_version_id": "La versión de oferta no existe."})
            solicitud_validada = serializer.validated_data["solicitud_comercial"]
            if version.cotizacion.solicitud_comercial_id != solicitud_validada.id:
                raise DRFValidationError({"cotizacion_version_id": "La versión no pertenece a esta solicitud."})
            if accion_cotizacion == "aceptar":
                version = CotizacionVersion.objects.select_for_update().select_related(
                    "cotizacion__solicitud_comercial"
                ).get(pk=version.pk)
                existing_acceptance = Comunicacion.objects.filter(
                    cotizacion_version=version,
                    evento_oferta=Comunicacion.EventoOferta.ACEPTACION,
                ).order_by("-created_at", "-id").first()
                if version.estado == CotizacionVersion.Estado.ACEPTADA and existing_acceptance:
                    serializer.instance = existing_acceptance
                    return
            if accion_cotizacion == "cerrar" and version.cotizacion.estado == Cotizacion.Estado.CERRADA:
                existing_closure = Comunicacion.objects.filter(
                    cotizacion_version=version,
                    evento_oferta=Comunicacion.EventoOferta.CIERRE,
                ).order_by("-created_at", "-id").first()
                if existing_closure:
                    serializer.instance = existing_closure
                    return
        elif accion_cotizacion not in {"ninguna", "negociar"} or archivo_evidencia:
            raise DRFValidationError({"cotizacion_version_id": "Selecciona la versión de oferta para esta acción o evidencia."})

        evento_oferta = {
            "enviar": Comunicacion.EventoOferta.ENVIO,
            "negociar": Comunicacion.EventoOferta.NEGOCIACION,
            "aceptar": Comunicacion.EventoOferta.ACEPTACION,
            "rechazar": Comunicacion.EventoOferta.RECHAZO,
            "cerrar": Comunicacion.EventoOferta.CIERRE,
        }.get(accion_cotizacion, "")

        comunicacion = serializer.save(
            usuario=self.request.user,
            cotizacion_version=version,
            evento_oferta=evento_oferta,
        )

        solicitud = comunicacion.solicitud_comercial

        # ============================================================
        # SOLICITUD → NEGOCIACIÓN
        # ============================================================

        if (
            accion_cotizacion == "negociar"
            and solicitud.estado == SolicitudComercial.Estado.ESPERANDO_RESPUESTA
        ):
            solicitud.estado = SolicitudComercial.Estado.EN_NEGOCIACION
            solicitud.save(update_fields=["estado", "updated_at"])

        # ============================================================
        # ACTIVIDAD → EN PROCESO
        # ============================================================

        ActividadComercial.objects.filter(
            solicitud_comercial=solicitud,
            estado=ActividadComercial.Estado.PENDIENTE,
        ).update(
            estado=ActividadComercial.Estado.EN_PROCESO
        )

        # ============================================================
        # ACCIÓN SOBRE COTIZACIÓN
        # ============================================================

        if accion_cotizacion != "ninguna":
            if not cotizacion_version_id and accion_cotizacion != "negociar":
                raise DRFValidationError({
                    "cotizacion_version_id": (
                        "Debe indicar la versión de cotización "
                        "para realizar esta acción."
                    )
                })

            if accion_cotizacion == "enviar":
                resultado = enviar_cotizacion(
                    cotizacion_version_id=cotizacion_version_id,
                    usuario=self.request.user,
                )

            elif accion_cotizacion == "aceptar":
                resultado = aceptar_cotizacion(
                    cotizacion_version_id=cotizacion_version_id,
                    usuario=self.request.user,
                    observaciones=comunicacion.contenido,
                    comunicacion=comunicacion,
                )
                if resultado.get("exito") and resultado.get("pedido"):
                    pedido = Pedido.objects.select_for_update().get(pk=resultado["pedido"])
                    documento = datos_pedido.get("documento_cuenta")
                    if documento and documento.cuenta_comercial_id != solicitud.cuenta_comercial_id:
                        raise DRFValidationError({"documento_cuenta": "El documento debe pertenecer al cliente de esta solicitud."})
                    if not resultado.get("pedido_reutilizado"):
                        for campo in ("codigo_erp", "anticipo_recibido", "dias_credito"):
                            valor = datos_pedido.get(campo)
                            if valor is not None:
                                setattr(pedido, campo, valor)
                    if documento is not None:
                        pedido.documento_cuenta = documento
                    # When the acceptance is backed by an already registered
                    # contract, keep its reference and expiry on that document
                    # instead of duplicating them on the order.
                    if not resultado.get("pedido_reutilizado"):
                        pedido.referencia_comprobante = (
                            ""
                            if documento and datos_pedido.get("tipo_evidencia") == EvidenciaEnvioCotizacion.TipoEvidencia.CONTRATO
                            else datos_pedido.get("referencia_comprobante") or ""
                        )
                        pedido.fecha_vencimiento_contrato = (
                            None if documento else datos_pedido.get("fecha_vencimiento_contrato")
                        )
                        if documento is not None:
                            pedido.documento_cuenta = documento
                    # A later accepted revision updates only its current delivery
                    # date. The original advance and acceptance evidence remain
                    # untouched on the order and in their historical records.
                    if resultado.get("pedido_reutilizado") and version.fecha_entrega_comprometida:
                        pedido.fecha_entrega_comprometida = timezone.make_aware(
                            datetime.combine(version.fecha_entrega_comprometida, time.min),
                            timezone.get_current_timezone(),
                        )
                    pedido.save()

            elif accion_cotizacion == "rechazar":
                resultado = rechazar_cotizacion(
                    cotizacion_version_id=cotizacion_version_id,
                    usuario=self.request.user,
                    motivo=comunicacion.contenido,
                    motivo_rechazo=comunicacion.motivo_rechazo,
                    comunicacion=comunicacion,
                )

            elif accion_cotizacion == "cerrar":
                resultado = cerrar_cotizacion(
                    cotizacion_id=version.cotizacion_id,
                    usuario=self.request.user,
                    observaciones=comunicacion.contenido,
                    comunicacion=comunicacion,
                )

            elif accion_cotizacion == "negociar":
                # The explicit negotiation event was already persisted above;
                # no quotation status or order is changed by recording it.
                resultado = {"exito": True}

            else:
                raise DRFValidationError({
                    "accion_cotizacion": "Acción no válida."
                })

            if not resultado.get("exito"):
                raise DRFValidationError({
                    "cotizacion": resultado.get(
                        "mensaje",
                        "No se pudo actualizar la cotización."
                    )
                })

            if accion_cotizacion == "enviar" and crear_recordatorio:
                ActividadComercial.objects.create(
                    cuenta_comercial=solicitud.cuenta_comercial,
                    solicitud_comercial=solicitud,
                    cotizacion_version=version,
                    usuario=self.request.user,
                    tipo=ActividadComercial.Tipo.SEGUIMIENTO,
                    descripcion=f"Dar seguimiento al envío de {version.cotizacion.numero} V{version.version}.",
                    fecha_programada=fecha_recordatorio,
                    estado=ActividadComercial.Estado.PENDIENTE,
                    resultado=comunicacion.contenido,
                )

            if accion_cotizacion == "aceptar":
                # Completing the quote follow-up is part of the same atomic
                # operation as recording acceptance and creating its order.
                estados_abiertos = [
                    ActividadComercial.Estado.PENDIENTE,
                    ActividadComercial.Estado.EN_PROCESO,
                ]
                if actividad_comercial_id:
                    actividad = ActividadComercial.objects.select_for_update().filter(
                        pk=actividad_comercial_id,
                        solicitud_comercial=solicitud,
                        estado__in=estados_abiertos,
                    ).first()
                    if not actividad:
                        raise DRFValidationError({
                            "actividad_comercial_id": "La actividad no existe, ya está cerrada o no pertenece a esta solicitud."
                        })
                    seguimientos_abiertos = [actividad]
                else:
                    seguimientos_abiertos = ActividadComercial.objects.select_for_update().filter(
                        solicitud_comercial=solicitud,
                        tipo=ActividadComercial.Tipo.SEGUIMIENTO,
                        estado__in=estados_abiertos,
                    )
                    if cotizacion_version_id:
                        seguimientos_abiertos = seguimientos_abiertos.filter(
                            cotizacion_version_id=cotizacion_version_id
                        )
                fecha_aceptacion = timezone.now()
                for actividad in seguimientos_abiertos:
                    actividad.estado = ActividadComercial.Estado.COMPLETADA
                    actividad.fecha_completada = fecha_aceptacion
                    actividad.resultado = (
                        f"Cotización aceptada. Pedido generado: {resultado.get('pedido')}. "
                        f"{comunicacion.contenido.strip()}"
                    ).strip()
                    actividad.save(update_fields=[
                        "estado", "fecha_completada", "resultado", "updated_at",
                    ])

        if (archivo_evidencia and version) or (accion_cotizacion == "aceptar" and version):
            EvidenciaEnvioCotizacion.objects.create(
                cotizacion_version=version,
                comunicacion=comunicacion,
                usuario=self.request.user,
                tipo_evento={
                    "enviar": EvidenciaEnvioCotizacion.TipoEvento.ENVIO,
                    "aceptar": EvidenciaEnvioCotizacion.TipoEvento.ACEPTACION,
                    "rechazar": EvidenciaEnvioCotizacion.TipoEvento.RECHAZO,
                }.get(accion_cotizacion, EvidenciaEnvioCotizacion.TipoEvento.SEGUIMIENTO),
                tipo_evidencia=datos_pedido.get("tipo_evidencia") or "",
                medio=comunicacion.medio,
                detalle=comunicacion.contenido,
                archivo=archivo_evidencia,
            )

class CotizacionViewSet(viewsets.ModelViewSet):
    queryset = Cotizacion.objects.all()
    serializer_class = CotizacionSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    @action(detail=False, methods=["post"], url_path="calcular-peso")
    def calcular_peso(self, request):
        """Preview weight for catalog products and unsaved product requests."""
        from types import SimpleNamespace
        from decimal import Decimal, InvalidOperation
        from apps.comercial.services.peso_service import calcular_pesos_detalle, formatear_peso

        datos_especificacion = request.data.get("datos_especificacion")
        if datos_especificacion:
            try:
                cantidad = Decimal(str(request.data.get("cantidad")))
                if not cantidad.is_finite() or cantidad <= 0:
                    raise InvalidOperation
            except (InvalidOperation, TypeError, ValueError):
                return Response({"exito": False, "mensaje": "Indique una cantidad válida para calcular el peso."}, status=status.HTTP_400_BAD_REQUEST)
            detalle_temporal = SimpleNamespace(
                producto_version=None,
                especificacion_producto_solicitado_version=None,
                cantidad=cantidad,
            )
            pesos = calcular_pesos_detalle(detalle_temporal, datos_especificacion=datos_especificacion)
            return Response({
                "exito": True,
                "peso_unitario_kg": formatear_peso(pesos["peso_unitario_kg"]) if pesos else None,
                "peso_total_kg": formatear_peso(pesos["peso_total_kg"]) if pesos else None,
            })

        try:
            version = ProductoVersion.objects.select_related(
                "producto__categoria"
            ).get(pk=request.data.get("producto_version_id"))
            cantidad = Decimal(str(request.data.get("cantidad")))
            if not cantidad.is_finite() or cantidad <= 0:
                raise InvalidOperation
        except ProductoVersion.DoesNotExist:
            return Response({"exito": False, "mensaje": "La versión de producto no existe."}, status=status.HTTP_404_NOT_FOUND)
        except (InvalidOperation, TypeError, ValueError):
            return Response({"exito": False, "mensaje": "Indique una cantidad válida para calcular el peso."}, status=status.HTTP_400_BAD_REQUEST)

        detalle_temporal = SimpleNamespace(
            producto_version=version,
            especificacion_producto_solicitado_version=None,
            cantidad=cantidad,
        )
        pesos = calcular_pesos_detalle(detalle_temporal)
        return Response({
            "exito": True,
            "peso_unitario_kg": formatear_peso(pesos["peso_unitario_kg"]) if pesos else None,
            "peso_total_kg": formatear_peso(pesos["peso_total_kg"]) if pesos else None,
        })

    @action(detail=False, methods=["post"], url_path="formalizar-desde-wizard", parser_classes=[MultiPartParser, FormParser, JSONParser])
    def formalizar_desde_wizard(self, request):
        import json
        datos = request.data
        archivo_evidencia = None
        if hasattr(request.data, "get") and request.data.get("payload"):
            try:
                datos = json.loads(request.data.get("payload"))
            except (TypeError, ValueError):
                return Response({"exito": False, "mensaje": "Los datos de formalización no son válidos."}, status=status.HTTP_400_BAD_REQUEST)
            archivo_evidencia = request.FILES.get("evidencia")
            if archivo_evidencia and archivo_evidencia.content_type not in {"image/png", "image/jpeg", "image/webp", "application/pdf"}:
                return Response({"exito": False, "mensaje": "Adjunte un archivo PNG, JPG, WEBP o PDF."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            resultado = formalizar_cotizacion_desde_wizard(datos, request.user, archivo_evidencia)
        except (FormalizacionCotizacionError, ValueError, TypeError) as error:
            return Response(
                {"exito": False, "mensaje": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as error:
            import logging
            logger = logging.getLogger(__name__)

            logger.exception("Error formalizando cotización")

            return Response(
                {
                    "exito": False,
                    "mensaje": str(error),
                    "tipo_error": type(error).__name__,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return Response(resultado, status=status.HTTP_201_CREATED)
    
    @action(detail=False, methods=['post'])
    def crear_desde_solicitud(self, request):
        """Crea una cotización desde una solicitud comercial."""
        solicitud_comercial_id = request.data.get('solicitud_comercial_id')
        fecha_vencimiento = request.data.get('fecha_vencimiento')
        observaciones = request.data.get('observaciones', '')
        producto_version_id = request.data.get('producto_version_id')
        
        resultado = crear_cotizacion(
            solicitud_comercial_id=solicitud_comercial_id,
            usuario=request.user,
            fecha_vencimiento=fecha_vencimiento,
            observaciones=observaciones,
            producto_version_id=producto_version_id,
        )
        
        if resultado['exito']:
            return Response(resultado, status=status.HTTP_201_CREATED)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=["post"])
    def crear_version(self, request, pk=None):
        """Crea una nueva versión de la cotización."""

        moneda = request.data.get("moneda")

        resultado = crear_version_cotizacion(cotizacion_id=pk, usuario=request.user, moneda=moneda,)

        if resultado["exito"]:
            return Response(
                resultado,
                status=status.HTTP_201_CREATED,
            )

        return Response(
            resultado,
            status=status.HTTP_400_BAD_REQUEST,
        )
    @action(detail=True, methods=['post'])
    def cerrar(self, request, pk=None):
        """Cierra una cotización."""
        observaciones = request.data.get('observaciones', '')
            
        resultado = cerrar_cotizacion(
            cotizacion_id=pk,
            usuario=request.user,
            observaciones=observaciones,
        )
            
        if resultado['exito']:
            return Response(resultado)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)

    
class CotizacionVersionViewSet(viewsets.ModelViewSet):
    queryset = CotizacionVersion.objects.all()
    serializer_class = CotizacionVersionSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    def get_queryset(self):
        queryset = super().get_queryset()
        cotizacion_id = self.request.query_params.get("cotizacion")
        if cotizacion_id:
            queryset = queryset.filter(cotizacion_id=cotizacion_id)
        return queryset

    @action(detail=True, methods=["get"], url_path="seguimiento")
    def seguimiento(self, request, pk=None):
        version = self.get_object()
        quote = version.cotizacion

        def nombre_usuario(usuario):
            if not usuario:
                return "Sistema"
            nombre = usuario.get_full_name().strip()
            return nombre or getattr(usuario, "username", "Sistema")

        eventos = []
        versiones = quote.versiones.select_related("creado_por").order_by("created_at", "id")
        for item in versiones:
            eventos.append({
                "id": f"version-{item.id}",
                "categoria": "version",
                "titulo": "Versión creada",
                "fecha": item.created_at,
                "usuario": nombre_usuario(item.creado_por),
                "canal": "",
                "descripcion": f"Se creó la versión V{item.version:02d} como borrador.",
                "version_id": item.id,
                "version_numero": item.version,
                "evidencias": [],
            })

        actividades = ActividadComercial.objects.filter(
            Q(cotizacion_version__cotizacion_id=quote.id)
            | Q(cotizaciones_relacionadas=quote),
            estado=ActividadComercial.Estado.COMPLETADA,
        ).distinct().select_related(
            "usuario", "cotizacion_version"
        ).order_by("fecha_completada", "id")
        
        for actividad in actividades:

            actividad_version = actividad.cotizacion_version
            if not actividad_version or actividad_version.cotizacion_id != quote.id:
                actividad_version = version
            eventos.append({
                "id": f"actividad-{actividad.id}",
                "categoria": "actividad",
                "titulo": actividad.get_tipo_display(),
                "fecha": actividad.fecha_completada or actividad.fecha_programada,
                "usuario": nombre_usuario(actividad.usuario),
                "canal": "",
                "descripcion": actividad.descripcion,
                "resultado": actividad.resultado,
                "estado": actividad.get_estado_display(),
                "fecha_proxima": actividad.fecha_proxima,
                "version_id": actividad_version.id,
                "version_numero": actividad_version.version,
                "evidencias": [],
            })

        comunicaciones = Comunicacion.objects.filter(
            cotizacion_version__cotizacion_id=quote.id
        ).select_related("usuario", "cotizacion_version").prefetch_related("evidencias").order_by("created_at", "id")
        labels_evento = {
            Comunicacion.EventoOferta.ENVIO: "Envío de oferta",
            Comunicacion.EventoOferta.SEGUIMIENTO: "Seguimiento comercial",
            Comunicacion.EventoOferta.ACEPTACION: "Aceptación del cliente",
            Comunicacion.EventoOferta.RECHAZO: "Oferta rechazada",
            Comunicacion.EventoOferta.CIERRE: "Oportunidad cerrada",
        }
        for comunicacion in comunicaciones:
            evidencias = []
            for evidencia in comunicacion.evidencias.all():
                if evidencia.archivo:
                    evidencias.append({
                        "id": evidencia.id,
                        "nombre": evidencia.archivo.name.rsplit("/", 1)[-1],
                    })
            canal = comunicacion.get_medio_display()
            evidencia_registrada = comunicacion.evidencias.exclude(tipo_evidencia="").first()
            if evidencia_registrada:
                canal = f"{canal} · {evidencia_registrada.get_tipo_evidencia_display()}"
            eventos.append({
                "id": f"comunicacion-{comunicacion.id}",
                "categoria": "comunicacion",
                "titulo": (
                    "Respuesta del cliente · negociación"
                    if comunicacion.evento_oferta == Comunicacion.EventoOferta.NEGOCIACION
                    and comunicacion.direccion == Comunicacion.Direccion.ENTRANTE
                    else labels_evento.get(comunicacion.evento_oferta) or comunicacion.get_tipo_display()
                ),
                "fecha": comunicacion.created_at,
                "usuario": nombre_usuario(comunicacion.usuario),
                "canal": canal,
                "descripcion": comunicacion.contenido,
                "version_id": comunicacion.cotizacion_version_id,
                "version_numero": comunicacion.cotizacion_version.version,
                "evidencias": evidencias,
            })

        evidencias_sin_comunicacion = EvidenciaEnvioCotizacion.objects.filter(
            cotizacion_version__cotizacion_id=quote.id,
            comunicacion__isnull=True,
        ).select_related("usuario", "cotizacion_version").order_by("created_at", "id")
        labels_evidencia = {
            EvidenciaEnvioCotizacion.TipoEvento.ENVIO: "Envío de oferta",
            EvidenciaEnvioCotizacion.TipoEvento.SEGUIMIENTO: "Seguimiento comercial",
            EvidenciaEnvioCotizacion.TipoEvento.ACEPTACION: "Aceptación del cliente",
            EvidenciaEnvioCotizacion.TipoEvento.RECHAZO: "Oferta rechazada",
        }
        for evidencia in evidencias_sin_comunicacion:
            eventos.append({
                "id": f"evidencia-{evidencia.id}",
                "categoria": evidencia.tipo_evento,
                "titulo": labels_evidencia.get(evidencia.tipo_evento, "Constancia comercial"),
                "fecha": evidencia.created_at,
                "usuario": nombre_usuario(evidencia.usuario),
                "canal": evidencia.get_medio_display(),
                "descripcion": evidencia.detalle,
                "version_id": evidencia.cotizacion_version_id,
                "version_numero": evidencia.cotizacion_version.version,
                "evidencias": ([{"id": evidencia.id, "nombre": evidencia.archivo.name.rsplit("/", 1)[-1]}] if evidencia.archivo else []),
            })

        eventos.sort(key=lambda evento: evento["fecha"], reverse=True)
        return Response(eventos)

    @action(detail=True, methods=["get"], url_path=r"evidencias/(?P<evidencia_id>[^/.]+)/descargar")
    def descargar_evidencia(self, request, pk=None, evidencia_id=None):
        evidencia = get_object_or_404(
            EvidenciaEnvioCotizacion.objects.select_related("cotizacion_version"),
            pk=evidencia_id,
            cotizacion_version_id=pk,
        )
        if not evidencia.archivo:
            return Response({"detail": "Esta evidencia no tiene archivo adjunto."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(
            evidencia.archivo.open("rb"),
            as_attachment=True,
            filename=evidencia.archivo.name.rsplit("/", 1)[-1],
        )

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        from apps.comercial.services.pdf_cotizacion_service import (
            generar_pdf_cotizacion,
            obtener_datos_pdf_cotizacion,
        )
        datos = obtener_datos_pdf_cotizacion(pk)
        buffer = generar_pdf_cotizacion(datos)
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = (
            f'inline; filename="cotizacion_{datos["cotizacion"].numero}_v{datos["version"].version}.pdf"'
        )
        return response
    
    @action(detail=True, methods=["post"])
    def agregar_detalle(self, request, pk=None):
        """Agrega un detalle a la versión de cotización."""

        especificacion_producto_solicitado_version_id = request.data.get(
            "especificacion_producto_solicitado_version_id"
        )
        producto_version_id = request.data.get(
            "producto_version_id"
        )
        cantidad = request.data.get("cantidad")
        costo_estimado = request.data.get("costo_estimado")
        precio_lista = request.data.get("precio_lista")
        descuento_porcentaje = request.data.get(
            "descuento_porcentaje",
            0,
        )
        unidad_comercial = request.data.get("unidad_comercial", "")
        venta_por = request.data.get(
            "venta_por", CotizacionVersion.VentaPor.BOLSA
        )
        peso_kg = request.data.get("peso_kg")

        resultado = agregar_detalle_cotizacion(
            cotizacion_version_id=pk,
            usuario=request.user,
            especificacion_producto_solicitado_version_id=(
                especificacion_producto_solicitado_version_id
            ),
            producto_version_id=producto_version_id,
            cantidad=cantidad,
            costo_estimado=costo_estimado,
            precio_lista=precio_lista,
            descuento_porcentaje=descuento_porcentaje,
            unidad_comercial=unidad_comercial,
            venta_por=venta_por,
            peso_kg=peso_kg,
        )

        if resultado["exito"]:
            return Response(
                resultado,
                status=status.HTTP_201_CREATED,
            )

        return Response(
            resultado,
            status=status.HTTP_400_BAD_REQUEST,
        )
    
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def enviar(self, request, pk=None):
        """Envía la versión de cotización al cliente."""

        resultado = enviar_cotizacion(
            cotizacion_version_id=pk,
            usuario=request.user,
        )

        if resultado.get("exito") and not Comunicacion.objects.filter(
            cotizacion_version_id=pk,
            evento_oferta=Comunicacion.EventoOferta.ENVIO,
        ).exists():
            version = self.get_object()
            Comunicacion.objects.create(
                solicitud_comercial=version.cotizacion.solicitud_comercial,
                cotizacion_version=version,
                evento_oferta=Comunicacion.EventoOferta.ENVIO,
                usuario=request.user,
                tipo=Comunicacion.Tipo.OTRO,
                medio=Comunicacion.Medio.OTRO,
                direccion=Comunicacion.Direccion.SALIENTE,
                asunto=f"Envío de cotización {version.cotizacion.numero} V{version.version}",
                contenido="Envío de oferta registrado.",
            )

        if resultado["exito"]:
            return Response(resultado)

        return Response(
            resultado,
            status=status.HTTP_400_BAD_REQUEST,
        )


    @action(detail=True, methods=["post"])
    @transaction.atomic
    def aceptar(self, request, pk=None):
        """Registra la aceptación de la cotización por parte del cliente."""

        observaciones = request.data.get("observaciones", "")

        resultado = aceptar_cotizacion(
            cotizacion_version_id=pk,
            usuario=request.user,
            observaciones=observaciones,
        )

        if resultado["exito"]:
            return Response(resultado)

        return Response(
            resultado,
            status=status.HTTP_400_BAD_REQUEST,
        )
    
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def rechazar(self, request, pk=None):
        """Rechaza la versión de cotización."""
        motivo = request.data.get('motivo', '')
        motivo_rechazo = request.data.get('motivo_rechazo', '')
        motivos_validos = {
            value for value, _ in Comunicacion.MotivoRechazo.choices
            if value != Comunicacion.MotivoRechazo.SIN_RESPUESTA
        }
        if not motivo_rechazo and motivo in motivos_validos:
            motivo_rechazo = motivo
            motivo = ""
        elif not motivo_rechazo and motivo:
            # Preserve the legacy free-text contract while classifying its
            # reason in the existing "Otro" bucket.
            motivo_rechazo = Comunicacion.MotivoRechazo.OTRO
        if motivo_rechazo not in motivos_validos:
            raise DRFValidationError({"motivo_rechazo": "Seleccione un motivo válido de rechazo del cliente."})
        
        resultado = rechazar_cotizacion(
            cotizacion_version_id=pk,
            usuario=request.user,
            motivo=motivo,
            motivo_rechazo=motivo_rechazo,
        )
        
        if resultado['exito']:
            return Response(resultado)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
class CotizacionDetalleViewSet(viewsets.ModelViewSet):
    queryset = CotizacionDetalle.objects.all()
    serializer_class = CotizacionDetalleSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    def update(self, request, *args, **kwargs):
        detalle = self.get_object()
        resultado = actualizar_detalle_cotizacion(detalle.id, request.data)
        if not resultado.get("exito"):
            return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
        detalle.refresh_from_db()
        return Response(self.get_serializer(detalle).data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="calcular-peso")
    def calcular_peso(self, request, pk=None):
        """Preview the weight using the current line and unsaved form values."""
        from apps.comercial.services.peso_service import calcular_pesos_detalle, formatear_peso

        detalle = self.get_object()
        if detalle.cotizacion_version.estado != CotizacionVersion.Estado.BORRADOR:
            return Response(
                {"exito": False, "mensaje": "Solo se calcula peso para líneas en borrador."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        pesos = calcular_pesos_detalle(
            detalle,
            cantidad=request.data.get("cantidad"),
            datos_especificacion=request.data.get("datos_especificacion") or {},
        )
        return Response({
            "exito": True,
            "peso_kg": formatear_peso(pesos["peso_total_kg"]) if pesos else None,
            "peso_unitario_kg": formatear_peso(pesos["peso_unitario_kg"]) if pesos else None,
            "peso_total_kg": formatear_peso(pesos["peso_total_kg"]) if pesos else None,
        })

    def destroy(self, request, *args, **kwargs):
        detalle = self.get_object()
        resultado = eliminar_detalle_cotizacion(detalle.id)
        if not resultado.get("exito"):
            return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["patch"], url_path="editar-version")
    def editar_version(self, request, pk=None):
        try:
            resultado = editar_detalle_con_version_tecnica(
                detalle_id=pk,
                datos=request.data,
                usuario=request.user,
            )
        except (FormalizacionCotizacionError, ValueError, TypeError) as error:
            return Response({"exito": False, "mensaje": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        except CotizacionDetalle.DoesNotExist:
            return Response({"exito": False, "mensaje": "La línea de cotización no existe."}, status=status.HTTP_404_NOT_FOUND)
        if not resultado.get("exito"):
            return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultado)

class PedidoViewSet(viewsets.ModelViewSet):
    queryset = Pedido.objects.all()
    serializer_class = PedidoSerializer
    pagination_class = PaginacionERP
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["get"], url_path="seguimiento-produccion")
    def seguimiento_produccion(self, request):
        """Portfolio read model for production progress and production IDs."""
        from apps.produccion.services.pedidos_ids_service import obtener_cartera_pedidos_ids

        try:
            payload = obtener_cartera_pedidos_ids(request.query_params)
        except ValueError as error:
            raise DRFValidationError({"fecha": str(error)}) from error
        results = payload["results"]
        page = self.paginate_queryset(results)
        if page is not None:
            payload["results"] = page
            payload["count"] = len(results)
            payload["next"] = self.paginator.get_next_link()
            payload["previous"] = self.paginator.get_previous_link()
        return Response(payload)

    def create(self, request, *args, **kwargs):
        return Response(
            {"detail": "Los pedidos se generan desde la aceptación de una cotización."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def update(self, request, *args, **kwargs):
        if request.user.has_perm("comercial.evaluate_revisiontecnicaoferta") and not request.user.is_superuser:
            raise PermissionDenied("Producción no puede modificar datos comerciales del pedido.")
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        if request.user.has_perm("comercial.evaluate_revisiontecnicaoferta") and not request.user.is_superuser:
            raise PermissionDenied("Producción no puede modificar datos comerciales del pedido.")
        return super().partial_update(request, *args, **kwargs)

    ESTADOS_CONFIRMADOS = {
        Pedido.Estado.CONFIRMADO,
        Pedido.Estado.HABILITADO_PRODUCCION,
        Pedido.Estado.EN_PRODUCCION,
        Pedido.Estado.FINALIZADO,
    }

    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            "cuenta_comercial",
            "cotizacion_version__cotizacion",
            "cotizacion",
            "aprobado_comercialmente_por",
            "habilitado_produccion_por",
        ).prefetch_related(
            "detalles",
            Prefetch(
                "versiones_aceptadas",
                queryset=PedidoVersionAceptada.objects.select_related(
                    "cotizacion_version__cotizacion", "revision_tecnica",
                ).filter(vigente=True).prefetch_related(
                    Prefetch("detalles", to_attr="detalles_version")
                ),
                to_attr="versiones_aceptadas_actuales",
            ),
        ).order_by("-fecha_pedido", "-id")

        cuenta_comercial = self.request.query_params.get("cuenta_comercial")

        if cuenta_comercial:
            queryset = queryset.filter(
                cuenta_comercial_id=cuenta_comercial
            )

        estado = self.request.query_params.get("estado")
        if estado == "comercial":
            queryset = queryset.filter(estado__in=[
                Pedido.Estado.BORRADOR,
                Pedido.Estado.CONFIRMADO,
                Pedido.Estado.HABILITADO_PRODUCCION,
            ])
        elif estado == "confirmados":
            queryset = queryset.filter(estado__in=self.ESTADOS_CONFIRMADOS)
        elif estado == Pedido.Estado.HABILITADO_PRODUCCION:
            # La bandeja de OT muestra pedidos confirmados, no productos homologados.
            queryset = queryset.filter(estado__in=[
                Pedido.Estado.CONFIRMADO,
                Pedido.Estado.HABILITADO_PRODUCCION,
            ])
        elif estado:
            if estado not in Pedido.Estado.values:
                raise DRFValidationError({"estado": "Seleccione un estado de pedido válido."})
            queryset = queryset.filter(estado=estado)

        desde = self.request.query_params.get("desde")
        hasta = self.request.query_params.get("hasta")
        for key, value, lookup in (
            ("desde", desde, "fecha_pedido__date__gte"),
            ("hasta", hasta, "fecha_pedido__date__lte"),
        ):
            if value:
                try:
                    parsed_date = date.fromisoformat(value)
                except ValueError:
                    raise DRFValidationError({key: "Use una fecha válida con formato AAAA-MM-DD."})
                queryset = queryset.filter(**{lookup: parsed_date})

        termino = (self.request.query_params.get("search") or "").strip()
        if termino:
            queryset = queryset.filter(
                Q(numero__icontains=termino)
                | Q(cuenta_comercial__nombre_comercial__icontains=termino)
                | Q(cuenta_comercial__alias__icontains=termino)
                | Q(cuenta_comercial__razon_social__icontains=termino)
                | Q(cuenta_comercial__nombres__icontains=termino)
                | Q(cuenta_comercial__apellido_paterno__icontains=termino)
                | Q(cuenta_comercial__apellido_materno__icontains=termino)
            ).distinct()

        return queryset

    @action(detail=False, methods=["get"], url_path="resumen")
    def resumen(self, request):
        """Aggregate committed value and recorded advances by order currency."""
        from decimal import Decimal

        queryset = self.get_queryset()
        queryset = queryset.filter(versiones_aceptadas__vigente=True)
        grupos = queryset.order_by().values("versiones_aceptadas__moneda").annotate(
            pedidos=Count("id", distinct=True),
            comprometido=Sum("versiones_aceptadas__precio_total"),
            anticipos=Sum("anticipo_recibido"),
        )
        por_moneda = {}
        for grupo in grupos:
            moneda = grupo["versiones_aceptadas__moneda"]
            comprometido = grupo["comprometido"] or Decimal("0.00")
            anticipos = grupo["anticipos"] or Decimal("0.00")
            saldo = max(comprometido - anticipos, Decimal("0.00"))
            por_moneda[moneda] = {
                "pedidos": grupo["pedidos"],
                "valor_comprometido": str(comprometido),
                "anticipos_recibidos": str(anticipos),
                "saldo_por_cobrar": str(saldo),
                "excedente_anticipo": str(max(anticipos - comprometido, Decimal("0.00"))),
                "alerta_excedente_anticipo": anticipos > comprometido,
            }
        return Response({
            "pedidos_registrados": queryset.count(),
            "por_moneda": por_moneda,
        })
    
    @action(detail=False, methods=['post'])
    @transaction.atomic
    def crear_desde_cotizacion(self, request):
        """Crea un pedido desde una versión de cotización aprobada."""
        cotizacion_version_id = request.data.get('cotizacion_version_id')
        fecha_entrega_comprometida = request.data.get('fecha_entrega_comprometida')
        observaciones = request.data.get('observaciones', '')
        
        resultado = crear_pedido_desde_cotizacion(
            cotizacion_version_id=cotizacion_version_id,
            usuario=request.user,
            fecha_entrega_comprometida=fecha_entrega_comprometida,
            observaciones=observaciones,
        )
        
        if resultado['exito']:
            resultado_detalles = crear_detalles_pedido_desde_cotizacion(
                pedido_id=resultado["pedido"],
                usuario=request.user,
                cotizacion_version_id=cotizacion_version_id,
            )
            if not resultado_detalles.get("exito"):
                return Response(resultado_detalles, status=status.HTTP_400_BAD_REQUEST)
            return Response({**resultado, **resultado_detalles}, status=status.HTTP_201_CREATED)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def crear_detalles_desde_cotizacion(self, request, pk=None):
        """Crea automáticamente los detalles del pedido desde la cotización."""
        resultado = crear_detalles_pedido_desde_cotizacion(
            pedido_id=pk,
            usuario=request.user,
            cotizacion_version_id=request.data.get("cotizacion_version_id"),
        )
        
        if resultado['exito']:
            return Response(resultado)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def confirmar(self, request, pk=None):
        """Confirma el pedido y notifica al Jefe de Producción para generar OT individuales."""
        if not request.user.is_superuser and not request.user.has_perm("comercial.approve_pedido_comercial"):
            raise PermissionDenied("No tiene permiso para aprobar comercialmente este pedido.")
        observaciones = request.data.get('observaciones', '')
        confirmacion_aceptada = request.data.get("confirmacion_aceptada", False)
        if confirmacion_aceptada is not True:
            raise DRFValidationError({
                "confirmacion_aceptada": "Debe aceptar la declaración de revisión para confirmar el pedido."
            })
        
        resultado = confirmar_pedido(
            pedido_id=pk,
            usuario=request.user,
            observaciones=observaciones,
            confirmacion_aceptada=confirmacion_aceptada,
        )
        
        if resultado['exito']:
            return Response(resultado)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="habilitar-produccion")
    def habilitar_produccion(self, request, pk=None):
        """Jefe de Producción enables the approved order; does not create an OP."""
        if not request.user.is_superuser and not request.user.has_perm("comercial.enable_pedido_produccion"):
            raise PermissionDenied("No tiene permiso para habilitar pedidos para Producción.")
        from apps.comercial.services.pedido_service import habilitar_pedido_produccion
        resultado = habilitar_pedido_produccion(
            pedido_id=pk,
            usuario=request.user,
            observaciones=request.data.get("observaciones", ""),
        )
        if resultado.get("exito"):
            return Response(resultado)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def con_detalles(self, request, pk=None):
        """Obtiene el pedido con todos sus detalles."""
        resultado = obtener_pedido_con_detalles(pedido_id=pk)
        return Response(resultado)

class PedidoDetalleViewSet(viewsets.ModelViewSet):
    queryset = PedidoDetalle.objects.all()
    serializer_class = PedidoDetalleSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    @action(
        detail=True, methods=["post"], url_path="corte-a-medida",
        permission_classes=[IsAuthenticated, GestionProduccionPermission],
    )
    def corte_a_medida(self, request, pk=None):
        """Define el ancho final de la bobina, que agrega Refilado a la ruta; `ancho` null lo quita."""
        from apps.produccion.services.corte_service import CorteError, definir_corte

        entrada = CorteAMedidaInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            detalle = definir_corte(self.get_object(), entrada.validated_data["ancho"])
        except CorteError as error:
            return Response({"exito": False, "mensaje": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        mensaje = (
            f"Se cortará a {detalle.ancho_corte.normalize():f} cm: pasa por Refilado."
            if detalle.ancho_corte is not None else "Ya no pasa por Refilado."
        )
        return Response({"exito": True, "mensaje": mensaje})

    @action(
        detail=True,
        methods=["get", "post"],
        url_path="pdf-requerimiento",
        permission_classes=[IsAuthenticated],
    )
    def pdf_requerimiento(self, request, pk=None):
        """Previsualiza la ficha técnica de aprobación de una OT.

        POST puede incluir datos_revision para reflejar los ajustes temporales
        realizados por el JP, sin persistirlos en la especificación original.
        GET se conserva por compatibilidad con los consumidores actuales.
        """
        from django.core.exceptions import ValidationError

        detalle = self.get_object()
        try:
            datos = obtener_datos_pdf_requerimiento_pedido_detalle(detalle.id)
            if request.method == "POST":
                revision = request.data.get("datos_revision", {})
                if not isinstance(revision, dict):
                    raise ValidationError("Los datos de revisión deben ser un objeto.")
                datos["datos_revision"] = revision
                datos["observaciones_revision"] = request.data.get("observaciones", "")
            pdf_buffer = generar_pdf_requerimiento(datos)
        except ValidationError as exc:
            return Response(
                {"exito": False, "mensaje": "; ".join(exc.messages)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        response = HttpResponse(
            pdf_buffer.getvalue(),
            content_type="application/pdf",
        )
        response["Content-Disposition"] = (
            f'inline; filename="ficha_tecnica_aprobacion_ot_{detalle.id}.pdf"'
        )
        return response

    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            "pedido", "version_aceptada", "producto_version__producto",
            "especificacion_producto_solicitado_version",
        ).prefetch_related("evaluaciones_tecnicas")
        incluir_todos = self.request.query_params.get("todos") == "true"
        solo_historicos = self.request.query_params.get("historicos") == "true"
        if solo_historicos:
            return queryset.filter(version_aceptada__vigente=False)
        if not incluir_todos:
            queryset = queryset.filter(
                Q(version_aceptada__vigente=True) | Q(version_aceptada__isnull=True)
            )
        return queryset

    def create(self, request, *args, **kwargs):
        return Response(
            {"detail": "Los detalles de pedido se generan desde la versión de cotización aceptada."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def destroy(self, request, *args, **kwargs):
        detalle = self.get_object()
        if detalle.version_aceptada_id or detalle.ordenes_produccion.exists():
            raise DRFValidationError("Los detalles aceptados o asociados a producción son históricos e inmutables.")
        return super().destroy(request, *args, **kwargs)
