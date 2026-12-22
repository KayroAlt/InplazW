from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.db import transaction
import logging
from rest_framework.exceptions import ValidationError
from drf_spectacular.utils import extend_schema

logger = logging.getLogger(__name__)

from apps.produccion.models import (
    OrdenProduccion,
    OrdenProduccionDetalle,
    PlanProduccion,
    PlanDetalle,
    ColaOperacion,
    RutaProduccion,
    PasoRuta,
    RutaOperacion,
    OrdenRuta,
    ProduccionOperacion,
    Dosificacion,
    DosificacionProducto,
    DosificacionDetalle,
    ConsumoProduccion,
    TransferenciaProduccion,
    ResultadoProduccion,
    ParametrosExtrusionOT,
    ParametrosFlexografiaOT,
    ParametrosConfeccionOT,
    HistorialCambioParametroOT,
    BorradorRevisionFabricacion,

)
from apps.calidad.models import (
    ControlCalidad,
)
from apps.produccion.serializers import (
    OrdenProduccionSerializer,
    OrdenProduccionDetalleSerializer,
    PlanProduccionSerializer,
    PlanDetalleSerializer,
    ColaOperacionSerializer,
    RutaProduccionSerializer,
    PasoRutaSerializer,
    RutaOperacionSerializer,
    OrdenRutaSerializer,
    ProduccionOperacionSerializer,
    DosificacionSerializer,
    DosificacionProductoSerializer,
    DosificacionDetalleSerializer,
    ConsumoProduccionSerializer,
    TransferenciaProduccionSerializer,
    ResultadoProduccionSerializer,
    RegistrarProduccionInputSerializer,
    RegistrarMermaInputSerializer,
    RegistrarScrapInputSerializer,
    CalidadFinalInputSerializer,
    FinalizarEtapaInputSerializer,
    ReabrirEtapaInputSerializer,
    HomologarProductoSerializer,
    ParametrosExtrusionOTSerializer,
    ParametrosFlexografiaOTSerializer,
    ParametrosConfeccionOTSerializer,
    HistorialCambioParametroOTSerializer,
)
from apps.produccion.permisos import (
    EjecucionProduccionPermission,
    GestionProduccionPermission,
    puede_gestionar,
)
from apps.calidad.serializers import (
    ControlCalidadSerializer,
)

from apps.produccion.services.ejecucion_produccion_service import (
    iniciar_operacion,
    registrar_produccion,
    registrar_scrap,
    finalizar_operacion,
    reabrir_operacion,
    registrar_merma as registrar_merma_service,
)

from apps.produccion.services.control_produccion_service import (
    crear_control_calidad,
    completar_control_calidad,
    registrar_calidad_final,
    obtener_controles_operacion,
)
from apps.produccion.services.transferencia_produccion_service import (
    aprobar_transferencia,
    crear_transferencia,
    rechazar_transferencia,
    completar_transferencia,
)

from apps.viabilidad.services.produccion_service import (
    crear_orden_produccion_desde_viabilidad,
    crear_orden_produccion_desde_pedido,
    crear_ruta_produccion,
    iniciar_produccion,
)

from apps.produccion.services.orden_produccion_service import (
    completar_orden_produccion,
)
from apps.produccion.services.liberacion_service import homologar_producto_de_orden
from apps.viabilidad.services.revision_comercial_service import (
    reenviar_revision_comercial,
    revisar_orden_produccion_comercial,
)

from apps.produccion.services.dosificacion_service import (
    entregar_dosificacion
)

from apps.produccion.services.parametros_ot_servicio import (
    actualizar_parametros_ot,
)
# ============================================================
# CRUD
# ============================================================

class OrdenProduccionViewSet(viewsets.ModelViewSet):
    queryset = OrdenProduccion.objects.all()
    serializer_class = OrdenProduccionSerializer
    permission_classes = [IsAuthenticated]

    @action(
        detail=False,
        methods=["post"],
        url_path="crear-desde-pedido",
    )
    def crear_desde_pedido(self, request):
        """Crea una OT individual desde un detalle de pedido confirmado."""
        es_jefe_produccion = request.user.groups.filter(name="Jefe de Producción").exists()
        if not request.user.is_superuser and not es_jefe_produccion and not request.user.has_perm("produccion.add_ordenproduccion"):
            raise PermissionDenied("Solo el Jefe de Producción puede generar órdenes de trabajo desde pedidos.")
        try:
            resultado = crear_orden_produccion_desde_pedido(
                pedido_detalle_id=request.data.get("pedido_detalle_id"),
                usuario=request.user,
                observaciones=request.data.get("observaciones", ""),
                cantidad_planificada=request.data.get("cantidad_planificada"),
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

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
    
    @action(
        detail=False,
        methods=["get", "post", "delete"],
        url_path="borrador-revision",
    )
    def borrador_revision(self, request):
        """Consulta, guarda o elimina el avance de revisión técnica de un pedido."""
        es_jefe_produccion = request.user.groups.filter(name="Jefe de Producción").exists()
        if not request.user.is_superuser and not es_jefe_produccion and not request.user.has_perm("produccion.add_ordenproduccion"):
            raise PermissionDenied("Solo el Jefe de Producción puede gestionar borradores de revisión.")

        if request.method in ("GET", "DELETE"):
            pedido_detalle_id = request.query_params.get("pedido_detalle_id")
        else:
            pedido_detalle_id = request.data.get("pedido_detalle_id")
        if not pedido_detalle_id:
            raise ValidationError({"pedido_detalle_id": "Este campo es obligatorio."})

        from apps.comercial.models import PedidoDetalle
        pedido_detalle = get_object_or_404(
            PedidoDetalle.objects.select_related(
                "pedido__cuenta_comercial__ejecutivo_asignado"
            ),
            pk=pedido_detalle_id,
        )

        if request.method == "GET":
            borrador = BorradorRevisionFabricacion.objects.filter(pedido_detalle=pedido_detalle).select_related("actualizado_por").first()
            if not borrador:
                return Response({
                    "existe": False,
                    "datos_revision": {},
                    "observaciones": "",
                    "numero_registro_lote": pedido_detalle.numero_registro_lote,
                    "lote": pedido_detalle.lote,
                })
            return Response({
                "existe": True,
                "id": borrador.id,
                "pedido_detalle_id": pedido_detalle.id,
                "datos_revision": borrador.datos_revision,
                "observaciones": borrador.observaciones,
                "numero_registro_lote": borrador.numero_registro_lote,
                "lote": borrador.lote,
                "actualizado_en": borrador.updated_at,
                "actualizado_por": borrador.actualizado_por.get_full_name() or borrador.actualizado_por.username,
            })

        if request.method == "DELETE":
            BorradorRevisionFabricacion.objects.filter(pedido_detalle=pedido_detalle).delete()
            return Response({"exito": True, "mensaje": "Borrador eliminado."})

        datos_revision = request.data.get("datos_revision")
        observaciones = request.data.get("observaciones", "")
        if not isinstance(datos_revision, dict):
            raise ValidationError({"datos_revision": "Debe enviar un objeto con los datos de revisión."})
        if not isinstance(observaciones, str):
            raise ValidationError({"observaciones": "Debe ser un texto."})

        with transaction.atomic():
            # Serializa los guardados concurrentes del mismo detalle de pedido.
            pedido_detalle = (
                PedidoDetalle.objects.select_for_update(of=("self",))
                .select_related("pedido__cuenta_comercial__ejecutivo_asignado")
                .get(pk=pedido_detalle.pk)
            )
            if pedido_detalle.ordenes_produccion.exists():
                raise ValidationError(
                    "Este pedido ya tiene una OT generada; no admite un borrador de revisión."
                )
            if pedido_detalle.pedido.estado not in ("confirmado", "habilitado_produccion"):
                raise ValidationError(
                    "El pedido debe estar confirmado para guardar la revisión de fabricación."
                )

            borrador = (
                BorradorRevisionFabricacion.objects.select_for_update()
                .filter(pedido_detalle=pedido_detalle)
                .first()
            )
            from apps.produccion.services.lote_service import asegurar_lote_pedido_detalle

            try:
                numero_registro_lote, lote = asegurar_lote_pedido_detalle(pedido_detalle)
            except ValueError as error:
                raise ValidationError(str(error)) from error

            if borrador is None:
                borrador = BorradorRevisionFabricacion.objects.create(
                    pedido_detalle=pedido_detalle,
                    datos_revision=datos_revision,
                    observaciones=observaciones,
                    creado_por=request.user,
                    actualizado_por=request.user,
                    numero_registro_lote=numero_registro_lote,
                    lote=lote,
                )
            else:
                borrador.numero_registro_lote = numero_registro_lote
                borrador.lote = lote
                borrador.datos_revision = datos_revision
                borrador.observaciones = observaciones
                borrador.actualizado_por = request.user
                borrador.save(
                    update_fields=[
                        "datos_revision",
                        "observaciones",
                        "actualizado_por",
                        "numero_registro_lote",
                        "lote",
                        "updated_at",
                    ]
                )

        return Response({
            "exito": True,
            "mensaje": "Avance de revisión guardado correctamente.",
            "id": borrador.id,
            "numero_registro_lote": borrador.numero_registro_lote,
            "lote": borrador.lote,
            "actualizado_en": borrador.updated_at,
        })

    @action(
        detail=True,
        methods=["get"],
        url_path="parametros-ot",
    )
    def parametros_ot(self, request, pk=None):
        """Consulta los parámetros de fabricación de una OT."""

        orden = self.get_object()

        extrusion = ParametrosExtrusionOT.objects.filter(
            orden_produccion=orden
        ).first()

        flexografia = ParametrosFlexografiaOT.objects.filter(
            orden_produccion=orden
        ).prefetch_related("detalles_color").first()

        confeccion = ParametrosConfeccionOT.objects.filter(
            orden_produccion=orden
        ).first()

        return Response({
            "orden_produccion_id": orden.id,
            "numero": orden.numero,
            "estado": orden.estado,
            "extrusion": (
                ParametrosExtrusionOTSerializer(extrusion).data
                if extrusion else None
            ),
            "flexografia": (
                ParametrosFlexografiaOTSerializer(flexografia).data
                if flexografia else None
            ),
            "confeccion": (
                ParametrosConfeccionOTSerializer(confeccion).data
                if confeccion else None
            ),
        })

    @action(
        detail=True,
        methods=["patch"],
        url_path="actualizar-parametros-ot",
    )
    def actualizar_parametros_ot_action(self, request, pk=None):
        """Actualiza los parámetros de un área antes de iniciar producción."""

        es_jefe_produccion = request.user.groups.filter(
            name="Jefe de Producción"
        ).exists()

        if (
            not request.user.is_superuser
            and not es_jefe_produccion
            and not request.user.has_perm(
                "produccion.change_ordenproduccion"
            )
        ):
            raise PermissionDenied(
                "Solo el Jefe de Producción puede modificar los parámetros de OT."
            )

        area = request.data.get("area")
        datos = request.data.get("parametros")
        observacion = request.data.get("observacion", "")

        if not isinstance(datos, dict) or not datos:
            raise ValidationError({
                "parametros": "Debe enviar un objeto con los parámetros que desea modificar."
            })

        resultado = actualizar_parametros_ot(
            orden_produccion_id=pk,
            area=area,
            datos=datos,
            usuario=request.user,
            observacion=observacion,
        )

        modelo_serializer = {
            "extrusion": ParametrosExtrusionOTSerializer,
            "flexografia": ParametrosFlexografiaOTSerializer,
            "confeccion": ParametrosConfeccionOTSerializer,
        }

        serializer_class = modelo_serializer[area]

        return Response({
            "exito": resultado["exito"],
            "mensaje": resultado["mensaje"],
            "parametros": serializer_class(
                resultado["parametros"]
            ).data,
            "cambios": resultado["cambios"],
        }, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["get"],
        url_path="historial-parametros",
    )
    def historial_parametros(self, request, pk=None):
        """Consulta el historial de modificaciones de parámetros de una OT."""

        orden = self.get_object()

        historial = HistorialCambioParametroOT.objects.filter(
            orden_produccion=orden
        ).select_related("usuario").order_by("-fecha")

        serializer = HistorialCambioParametroOTSerializer(
            historial,
            many=True,
        )

        return Response({
            "orden_produccion_id": orden.id,
            "numero": orden.numero,
            "total_cambios": historial.count(),
            "historial": serializer.data,
        })

    @action(
        detail=True,
        methods=["post"],
        url_path="revisar-comercialmente",
    )
    def revisar_comercialmente(self, request, pk=None):
        """La ejecutiva acepta o rechaza individualmente una orden de trabajo."""
        if not request.user.is_superuser and not request.user.has_perm("comercial.approve_pedido_comercial"):
            raise PermissionDenied("No tiene permiso para revisar comercialmente órdenes de trabajo.")

        resultado = revisar_orden_produccion_comercial(
            orden_produccion_id=pk,
            usuario=request.user,
            decision=request.data.get("decision"),
            observaciones=request.data.get("observaciones", ""),
        )
        if resultado.get("exito"):
            return Response(resultado, status=status.HTTP_200_OK)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)

    @action(
        detail=True, methods=["post"], url_path="reenviar-revision-comercial",
        permission_classes=[IsAuthenticated, GestionProduccionPermission])
    def reenviar_revision_comercial(self, request, pk=None):
        """El Jefe de Producción devuelve a Comercial una OT rechazada y ya corregida."""
        resultado = reenviar_revision_comercial(self.get_object().id, request.user)
        return Response(
            resultado,
            status=status.HTTP_200_OK if resultado["exito"] else status.HTTP_400_BAD_REQUEST,
        )

    @action(detail=True, methods=["post"])
    def homologar(self, request, pk=None):
        """Almacenes homologa o rechaza el producto de una OT aceptada por Comercial."""
        if not request.user.has_perm("productos.homologar_producto"):
            raise PermissionDenied("Solo Almacenes puede homologar productos.")
        entrada = HomologarProductoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = homologar_producto_de_orden(self.get_object().id, request.user, **entrada.validated_data)
        return Response(
            resultado,
            status=status.HTTP_200_OK if resultado["exito"] else status.HTTP_400_BAD_REQUEST,
        )

    @action(
        detail=True, methods=["post"], url_path="crear-ruta",
        permission_classes=[IsAuthenticated, GestionProduccionPermission])
    def crear_ruta(self, request, pk=None):
        try:
            resultado = crear_ruta_produccion(
                orden_produccion_id=pk,
                usuario=request.user,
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

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
    @action(
    detail=True,
    methods=["post"],
    url_path="iniciar",
    permission_classes=[IsAuthenticated, EjecucionProduccionPermission],
    )
    def iniciar(self, request, pk=None):
        try:
            resultado = iniciar_produccion(
                    orden_produccion_id=pk,
                    usuario=request.user,
                    observaciones=request.data.get(
                        "observaciones",
                        "",
                    ),
                )

            if resultado["exito"]:
                return Response(
                    resultado,
                    status=status.HTTP_200_OK,
                )

            return Response(
                resultado,
                status=status.HTTP_400_BAD_REQUEST,
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
    @action(
    detail=True,
    methods=["post"],
    url_path="completar",
    permission_classes=[IsAuthenticated, GestionProduccionPermission],
    )
    def completar(self, request, pk=None):
        try:
            resultado = completar_orden_produccion(
                orden_produccion_id=pk,
                usuario=request.user,
            )

            if resultado["exito"]:
                return Response(
                    resultado,
                    status=status.HTTP_200_OK,
                )

            return Response(
                resultado,
                status=status.HTTP_400_BAD_REQUEST,
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["post"])
    def aprobar_jefe(self, request, pk=None):
        """Aprueba la planificación de producción."""
        if not puede_gestionar(request.user):
            raise PermissionDenied("No tiene permiso para aprobar la planificación de producción.")
        from apps.produccion.services.jefe_produccion_service import aprobar_planificacion_jefe
        
        resultado = aprobar_planificacion_jefe(
            orden_produccion_id=pk,
            usuario=request.user,
            observaciones=request.data.get("observaciones", "")
        )
        
        if resultado["exito"]:
            return Response(resultado, status=status.HTTP_200_OK)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)

class OrdenProduccionDetalleViewSet(viewsets.ModelViewSet):
    queryset = OrdenProduccionDetalle.objects.all()
    serializer_class = OrdenProduccionDetalleSerializer
    permission_classes = [IsAuthenticated]


class PlanProduccionViewSet(viewsets.ModelViewSet):
    queryset = PlanProduccion.objects.all()
    serializer_class = PlanProduccionSerializer
    permission_classes = [IsAuthenticated]


class PlanDetalleViewSet(viewsets.ModelViewSet):
    queryset = PlanDetalle.objects.all()
    serializer_class = PlanDetalleSerializer
    permission_classes = [IsAuthenticated]


class ColaOperacionViewSet(viewsets.ModelViewSet):
    queryset = ColaOperacion.objects.all()
    serializer_class = ColaOperacionSerializer
    permission_classes = [IsAuthenticated]


class RutaProduccionViewSet(viewsets.ModelViewSet):
    queryset = RutaProduccion.objects.all()
    serializer_class = RutaProduccionSerializer
    permission_classes = [IsAuthenticated, GestionProduccionPermission]


class PasoRutaViewSet(viewsets.ModelViewSet):
    queryset = PasoRuta.objects.all()
    serializer_class = PasoRutaSerializer
    permission_classes = [IsAuthenticated, GestionProduccionPermission]


class RutaOperacionViewSet(viewsets.ModelViewSet):
    queryset = RutaOperacion.objects.all()
    serializer_class = RutaOperacionSerializer
    permission_classes = [IsAuthenticated, GestionProduccionPermission]


class OrdenRutaViewSet(viewsets.ModelViewSet):
    queryset = OrdenRuta.objects.all()
    serializer_class = OrdenRutaSerializer
    permission_classes = [IsAuthenticated, GestionProduccionPermission]

    @action(
        detail=False,
        methods=["post"],
        url_path="crear-desde-orden",
    )
    def crear_desde_orden(self, request):
        try:
            resultado = crear_ruta_produccion(
                orden_produccion_id=request.data.get(
                    "orden_produccion_id"
                ),
                usuario=request.user,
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

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )


class ProduccionOperacionViewSet(viewsets.ModelViewSet):
    queryset = ProduccionOperacion.objects.all()
    serializer_class = ProduccionOperacionSerializer
    permission_classes = [IsAuthenticated, GestionProduccionPermission]

    # ========================================================
    # EJECUCIÓN DE PRODUCCIÓN
    # ========================================================

    @action(detail=True, methods=["post"])
    def modificar_maquina(self, request, pk=None):
        """Modifica la máquina de una operación (antes de iniciar)."""
        if not puede_gestionar(request.user):
            raise PermissionDenied("No tiene permiso para revisar y modificar máquinas de producción.")
        from apps.produccion.services.jefe_produccion_service import modificar_maquina_operacion
        
        resultado = modificar_maquina_operacion(
            produccion_operacion_id=pk,
            equipo_id=request.data.get("equipo_id"),
            usuario=request.user,
            observaciones=request.data.get("observaciones", "")
        )
        
        if resultado["exito"]:
            return Response(resultado, status=status.HTTP_200_OK)
        return Response(resultado, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="iniciar",
            permission_classes=[IsAuthenticated, EjecucionProduccionPermission])
    def iniciar(self, request, pk=None):
        operacion = self.get_object()

        try:
            resultado = iniciar_operacion(
                produccion_operacion_id=operacion.id,
                usuario=request.user,
            )
            if not resultado.get("exito"):
                return Response(
                    resultado,
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response(
                resultado,
                status=(status.HTTP_200_OK if resultado.get("exito") else status.HTTP_400_BAD_REQUEST),
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @extend_schema(
    request=RegistrarProduccionInputSerializer,
    responses={200: dict},
    )
    @action(detail=True, methods=["post"], url_path="registrar-produccion",
            permission_classes=[IsAuthenticated, EjecucionProduccionPermission])
    def registrar_produccion_action(self, request, pk=None):
        operacion = self.get_object()
        entrada = RegistrarProduccionInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        datos_resultado = dict(datos["datos_resultado"])
        if datos.get("peso_kg") is not None:
            datos_resultado["peso_obtenido"] = datos["peso_kg"]

        try:
            resultado = registrar_produccion(
                produccion_operacion_id=operacion.id,
                usuario=request.user,
                cantidad=datos["cantidad"],
                unidad_medida=datos["unidad_medida"],
                codigo_lote=datos.get("codigo_lote"),
                bobinas=datos.get("bobinas"),
                producto_version=datos.get("producto_version"),
                observaciones=datos["observaciones"],
                datos_resultado=datos_resultado,
            )

            return Response(
                resultado,
                status=(status.HTTP_200_OK if resultado.get("exito") else status.HTTP_400_BAD_REQUEST),
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
    @action(detail=True, methods=["post"], url_path="registrar-scrap",
            permission_classes=[IsAuthenticated, EjecucionProduccionPermission])
    def registrar_scrap_action(self, request, pk=None):
        operacion = self.get_object()

        entrada = RegistrarScrapInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = dict(entrada.validated_data)
        materia_prima = datos.pop("materia_prima_id")

        try:
            resultado = registrar_scrap(
                produccion_operacion_id=operacion.id,
                usuario=request.user,
                materia_prima_id=materia_prima.id,
                **datos,
            )

            return Response(
                resultado,
                status=(
                    status.HTTP_200_OK
                    if resultado.get("exito")
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["post"], url_path="registrar-merma",
            permission_classes=[IsAuthenticated, EjecucionProduccionPermission])
    def registrar_merma(self, request, pk=None):
        operacion = self.get_object()

        entrada = RegistrarMermaInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            resultado = registrar_merma_service(
                produccion_operacion_id=operacion.id,
                usuario=request.user,
                **entrada.validated_data,
            )

            return Response(
                resultado,
                status=(
                    status.HTTP_200_OK
                    if resultado.get("exito")
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["post"], url_path="finalizar",
            permission_classes=[IsAuthenticated, EjecucionProduccionPermission])
    def finalizar(self, request, pk=None):
        operacion = self.get_object()
        entrada = FinalizarEtapaInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            resultado = finalizar_operacion(
                produccion_operacion_id=operacion.id,
                usuario=request.user,
                observaciones=entrada.validated_data["motivo"],
            )

            return Response(
                resultado,
                status=(
                    status.HTTP_200_OK if resultado.get("exito")
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @extend_schema(request=CalidadFinalInputSerializer, responses={201: dict})
    @action(detail=True, methods=["post"], url_path="calidad-final")
    def calidad_final(self, request, pk=None):
        """Calidad final de la etapa. Solo el Jefe de Producción (permiso del viewset)."""
        operacion = self.get_object()
        entrada = CalidadFinalInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = registrar_calidad_final(
            produccion_operacion_id=operacion.id,
            usuario=request.user,
            **entrada.validated_data,
        )
        return Response(
            resultado,
            status=status.HTTP_201_CREATED if resultado["exito"] else status.HTTP_400_BAD_REQUEST,
        )

    @extend_schema(request=ReabrirEtapaInputSerializer, responses={200: dict})
    @action(detail=True, methods=["post"], url_path="reabrir")
    def reabrir(self, request, pk=None):
        """Devuelve a producción una etapa rechazada. Solo el Jefe de Producción (permiso del viewset)."""
        operacion = self.get_object()
        entrada = ReabrirEtapaInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = reabrir_operacion(
            produccion_operacion_id=operacion.id,
            usuario=request.user,
            **entrada.validated_data,
        )
        return Response(
            resultado,
            status=status.HTTP_200_OK if resultado["exito"] else status.HTTP_400_BAD_REQUEST,
        )


class DosificacionViewSet(viewsets.ModelViewSet):
    queryset = Dosificacion.objects.all()
    serializer_class = DosificacionSerializer
    permission_classes = [IsAuthenticated]
    
    def get_serializer_class(self):
        return DosificacionSerializer
    
    @action(detail=True, methods=['get'])
    def detalle_completo(self, request, pk=None):
        """
        Retorna la dosificación con sus productos asociados y materiales.
        """
        dosificacion = self.get_object()
        
        # Obtener productos asociados
        productos = DosificacionProducto.objects.filter(
            dosificacion=dosificacion
        ).select_related(
            'orden_produccion_detalle__pedido_detalle'
        )
        
        productos_data = []
        for prod in productos:
            detalle = prod.orden_produccion_detalle
            pedido_detalle = detalle.pedido_detalle
            
            # Obtener información del producto
            producto_info = {
                'orden_produccion_detalle_id': detalle.id,
                'cantidad_programada': detalle.cantidad_programada,
                'cantidad_atendida': detalle.cantidad_atendida,
            }
            
            if pedido_detalle:
                producto_info.update({
                    'pedido_detalle_id': pedido_detalle.id,
                    'producto_version_id': pedido_detalle.producto_version_id,
                    'especificacion_version_id': pedido_detalle.especificacion_producto_solicitado_version_id,
                })
            
            productos_data.append(producto_info)
        
        # Obtener materiales
        materiales = DosificacionDetalle.objects.filter(
            dosificacion=dosificacion
        )
        
        materiales_data = []
        for mat in materiales:
            material_info = {
                'id': mat.id,
                'cantidad': str(mat.cantidad),
                'unidad_medida': mat.unidad_medida,
                'porcentaje': str(mat.porcentaje) if mat.porcentaje else None,
                'observaciones': mat.observaciones,
            }
            
            if mat.materia_prima:
                material_info['tipo'] = 'materia_prima'
                material_info['material_id'] = mat.materia_prima.id
                material_info['material_nombre'] = mat.materia_prima.nombre
            elif mat.pintura:
                material_info['tipo'] = 'pintura'
                material_info['material_id'] = mat.pintura.id
                material_info['material_nombre'] = mat.pintura.nombre
            elif mat.disolvente:
                material_info['tipo'] = 'disolvente'
                material_info['material_id'] = mat.disolvente.id
                material_info['material_nombre'] = mat.disolvente.nombre
            
            materiales_data.append(material_info)
        
        return Response({
            'id': dosificacion.id,
            'orden_produccion_id': dosificacion.orden_produccion_id,
            'orden_produccion_numero': dosificacion.orden_produccion.numero,
            'estado': dosificacion.estado,
            'observaciones': dosificacion.observaciones,
            'fecha_creacion': dosificacion.fecha_creacion,
            'productos': productos_data,
            'materiales': materiales_data,
        })
    
    @action(detail=True, methods=['post'])
    def agregar_producto(self, request, pk=None):
        """
        Asocia un OrdenProduccionDetalle a esta dosificación.
        """
        dosificacion = self.get_object()
        
        serializer = DosificacionProductoSerializer(data={
            'dosificacion': dosificacion.id,
            'orden_produccion_detalle': request.data.get('orden_produccion_detalle_id')
        })
        
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def agregar_material(self, request, pk=None):
        """
        Agrega un material a esta dosificación.
        """
        dosificacion = self.get_object()
        
        # Validar que la dosificación no esté cerrada
        if dosificacion.estado in [Dosificacion.Estado.PREPARADA, Dosificacion.Estado.ENTREGADA]:
            return Response(
                {'error': 'No se pueden agregar materiales a una dosificación cerrada'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = DosificacionDetalleSerializer(data={
            'dosificacion': dosificacion.id,
            'materia_prima': request.data.get('materia_prima_id'),
            'pintura': request.data.get('pintura_id'),
            'disolvente': request.data.get('disolvente_id'),
            'cantidad': request.data.get('cantidad'),
            'unidad_medida': request.data.get('unidad_medida'),
            'porcentaje': request.data.get('porcentaje'),
            'observaciones': request.data.get('observaciones', ''),
        })
        
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def cambiar_estado(self, request, pk=None):
        """
        Cambia el estado de la dosificación.
        """
        dosificacion = self.get_object()
        nuevo_estado = request.data.get('estado')
        
        if nuevo_estado == Dosificacion.Estado.ENTREGADA:
            return Response(
                {
                    "error": (
                        "No se puede marcar una dosificación como entregada "
                        "mediante cambiar_estado. "
                        "Utilice el endpoint de entrega."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        dosificacion.estado = nuevo_estado
        dosificacion.save()
        
        serializer = DosificacionSerializer(dosificacion)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def entregar(self, request, pk=None):
        """
        Entrega los materiales de la dosificación a producción
        y realiza el descuento correspondiente en inventario.
        """

        try:
            dosificacion = entregar_dosificacion(
                dosificacion_id=pk,
                usuario=request.user,
            )

            serializer = DosificacionSerializer(dosificacion)

            return Response(
                {
                    "exito": True,
                    "mensaje": "Dosificación entregada correctamente.",
                    "dosificacion": serializer.data,
                },
                status=status.HTTP_200_OK,
            )

        except ValidationError as exc:
            return Response(
                {
                    "exito": False,
                    "mensaje": exc.detail,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

class DosificacionProductoViewSet(viewsets.ModelViewSet):
    queryset = DosificacionProducto.objects.all()
    serializer_class = DosificacionProductoSerializer
    permission_classes = [IsAuthenticated]


class DosificacionDetalleViewSet(viewsets.ModelViewSet):
    queryset = DosificacionDetalle.objects.all()
    serializer_class = DosificacionDetalleSerializer
    permission_classes = [IsAuthenticated]


class ConsumoProduccionViewSet(viewsets.ModelViewSet):
    queryset = ConsumoProduccion.objects.all()
    serializer_class = ConsumoProduccionSerializer
    permission_classes = [IsAuthenticated, EjecucionProduccionPermission]


# ============================================================
# CONTROL DE CALIDAD
# ============================================================

class ControlCalidadViewSet(viewsets.ModelViewSet):
    queryset = ControlCalidad.objects.all()
    serializer_class = ControlCalidadSerializer
    permission_classes = [IsAuthenticated, GestionProduccionPermission]

    @action(
        detail=False,
        methods=["post"],
        url_path="crear",
    )
    def crear(self, request):
        try:
            resultado = crear_control_calidad(
                produccion_operacion_id=request.data.get(
                    "produccion_operacion_id"
                ),
                usuario=request.user,
                momento_control=request.data.get(
                    "momento_control"
                ),
                observaciones=request.data.get(
                    "observaciones",
                    "",
                ),
            )

            return Response(
                resultado,
                status=(
                    status.HTTP_201_CREATED if resultado.get("exito")
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["post"],
        url_path="completar",
    )
    def completar(self, request, pk=None):
        try:
            resultado = completar_control_calidad(
                control_calidad_id=pk,
                usuario=request.user,
                resultado=request.data.get("resultado"),
                observaciones=request.data.get(
                    "observaciones",
                    "",
                ),
                tiempo_control=request.data.get(
                    "tiempo_control"
                ),
            )

            return Response(
                resultado,
                status=(
                    status.HTTP_200_OK if resultado.get("exito")
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
    detail=False,
    methods=["get"],
    url_path="por-operacion/(?P<operacion_id>[^/.]+)",
    )
    def por_operacion(self, request, operacion_id=None):
        try:
            resultado = obtener_controles_operacion(
                produccion_operacion_id=operacion_id
            )

            return Response(
                resultado,
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )


# ============================================================
# TRANSFERENCIAS
# ============================================================

class TransferenciaProduccionViewSet(viewsets.ModelViewSet):
    queryset = TransferenciaProduccion.objects.all()
    serializer_class = TransferenciaProduccionSerializer
    permission_classes = [IsAuthenticated, EjecucionProduccionPermission]

    @action(
        detail=False,
        methods=["post"],
        url_path="crear",
    )
    def crear(self, request):
        logger.info(f"DATOS RECIBIDOS: {request.data}")
        logger.info(f"BOBINAS: {request.data.get('bobinas')}")
        try:
            resultado = crear_transferencia(
                usuario=request.user,
                operacion_origen_id=request.data.get(
                    "operacion_origen_id"
                ),
                operacion_destino_id=request.data.get(
                    "operacion_destino_id"
                ),
                bobinas=request.data.get(
                    "bobinas"
                ),
                observaciones=request.data.get(
                    "observaciones",
                    "",
                ),
            )

            return Response(
                resultado,
                status=status.HTTP_201_CREATED,
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["post"],
        url_path="aprobar",
    )
    def aprobar(self, request, pk=None):
        try:
            logger.info(f"PK TRANSFERENCIA: {pk}")
            logger.info(f"DATOS RECIBIDOS: {request.data}")
            logger.info(f"CONTROL CALIDAD: {request.data.get('control_calidad_id')}")
            resultado = aprobar_transferencia(
                transferencia_id=pk,
                usuario=request.user,
                control_calidad_id=request.data.get(
                    "control_calidad_id"
                ),
            )

            return Response(
                resultado,
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["post"],
        url_path="rechazar",
    )
    def rechazar(self, request, pk=None):
        try:
            resultado = rechazar_transferencia(
                transferencia_id=pk,
                usuario=request.user,
                observaciones=request.data.get(
                    "observaciones",
                    "",
                ),
            )

            return Response(
                resultado,
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["post"],
        url_path="completar",
    )
    def completar(self, request, pk=None):
        try:
            resultado = completar_transferencia(
                transferencia_id=pk,
                usuario=request.user,
            )

            return Response(
                resultado,
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
class ResultadoProduccionViewSet(viewsets.ModelViewSet):
    queryset = ResultadoProduccion.objects.all()
    serializer_class = ResultadoProduccionSerializer
    permission_classes = [IsAuthenticated, GestionProduccionPermission]
