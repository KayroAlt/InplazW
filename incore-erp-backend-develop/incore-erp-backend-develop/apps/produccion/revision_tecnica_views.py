from django.db.models import Prefetch
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.comercial.models import RevisionTecnicaOferta, RevisionTecnicaProducto
from apps.produccion.revision_tecnica_serializers import (
    RevisionTecnicaOfertaSerializer,
    RevisionTecnicaProductoSerializer,
)
from apps.comercial.services.revision_tecnica_service import evaluar_producto_revision


class RevisionTecnicaOfertaViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RevisionTecnicaOfertaSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = RevisionTecnicaOferta.objects.select_related(
            "cotizacion_version__cotizacion__solicitud_comercial__cuenta_comercial",
            "pedido_version_aceptada__pedido__cuenta_comercial",
            "pedido_version_aceptada__cotizacion_version__cotizacion",
            "pedido_version_aceptada__comunicacion_aceptacion",
            "responsable_produccion",
        ).prefetch_related(
            Prefetch(
                "productos",
                queryset=RevisionTecnicaProducto.objects.select_related(
                    "cotizacion_detalle__producto_version__producto__categoria",
                    "cotizacion_detalle__especificacion_producto_solicitado_version__categoria_producto",
                    "cotizacion_detalle__cotizacion_version",
                    "pedido_detalle__producto_version__producto__categoria",
                    "pedido_detalle__especificacion_producto_solicitado_version__categoria_producto",
                    "pedido_detalle__version_aceptada",
                    "evaluador",
                ).prefetch_related(
                    "pedido_detalle__producto_version__especificacion_bolsa",
                    "pedido_detalle__producto_version__especificacion_bobina",
                    "pedido_detalle__especificacion_producto_solicitado_version__especificacion_bolsa_version",
                    "pedido_detalle__especificacion_producto_solicitado_version__especificacion_bobina_version",
                    "cotizacion_detalle__producto_version__especificacion_bolsa",
                    "cotizacion_detalle__producto_version__especificacion_bobina",
                    "cotizacion_detalle__especificacion_producto_solicitado_version__especificacion_bolsa_version",
                    "cotizacion_detalle__especificacion_producto_solicitado_version__especificacion_bobina_version",
                ),
            ),
        ).order_by("-created_at", "-id")
        pedido_id = self.request.query_params.get("pedido")
        if pedido_id:
            queryset = queryset.filter(pedido_version_aceptada__pedido_id=pedido_id)
        cotizacion_id = self.request.query_params.get("cotizacion")
        if cotizacion_id:
            queryset = queryset.filter(cotizacion_version__cotizacion_id=cotizacion_id)
        cotizacion_version_id = self.request.query_params.get("cotizacion_version")
        if cotizacion_version_id:
            queryset = queryset.filter(cotizacion_version_id=cotizacion_version_id)
        estado = self.request.query_params.get("estado")
        if estado:
            queryset = queryset.filter(estado=estado)
        vigente = self.request.query_params.get("vigente")
        if vigente in {"true", "false"}:
            from django.db.models import Q
            if vigente == "true":
                queryset = queryset.filter(Q(cotizacion_version__isnull=False) | Q(pedido_version_aceptada__vigente=True))
            else:
                queryset = queryset.filter(pedido_version_aceptada__vigente=False)
        return queryset

    def _check_permission(self, request):
        if request.user.is_superuser:
            return
        if not request.user.has_perm("comercial.view_revisiontecnicaoferta"):
            raise PermissionDenied("No tiene permiso para consultar revisiones técnicas.")

    def list(self, request, *args, **kwargs):
        self._check_permission(request)
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        self._check_permission(request)
        return super().retrieve(request, *args, **kwargs)

    @action(detail=False, methods=["get"], url_path="historial")
    def historial(self, request):
        self._check_permission(request)
        pedido_id = request.query_params.get("pedido")
        if not pedido_id:
            raise ValidationError({"pedido": "Indique el pedido para consultar el historial."})
        queryset = self.filter_queryset(self.get_queryset()).filter(
            pedido_version_aceptada__pedido_id=pedido_id
        )
        return Response(self.get_serializer(queryset, many=True).data)


class RevisionTecnicaProductoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RevisionTecnicaProductoSerializer
    permission_classes = [IsAuthenticated]
    queryset = RevisionTecnicaProducto.objects.select_related(
        "revision__pedido_version_aceptada__pedido", "revision__cotizacion_version__cotizacion",
        "cotizacion_detalle__producto_version__producto__categoria",
        "cotizacion_detalle__especificacion_producto_solicitado_version__categoria_producto",
        "pedido_detalle__producto_version__producto__categoria",
        "pedido_detalle__especificacion_producto_solicitado_version__categoria_producto",
        "pedido_detalle__version_aceptada",
        "evaluador",
    ).prefetch_related(
        "pedido_detalle__producto_version__especificacion_bolsa",
        "pedido_detalle__producto_version__especificacion_bobina",
        "pedido_detalle__especificacion_producto_solicitado_version__especificacion_bolsa_version",
        "pedido_detalle__especificacion_producto_solicitado_version__especificacion_bobina_version",
        "cotizacion_detalle__producto_version__especificacion_bolsa",
        "cotizacion_detalle__producto_version__especificacion_bobina",
        "cotizacion_detalle__especificacion_producto_solicitado_version__especificacion_bolsa_version",
        "cotizacion_detalle__especificacion_producto_solicitado_version__especificacion_bobina_version",
    )

    def get_queryset(self):
        queryset = super().get_queryset()
        revision_id = self.request.query_params.get("revision")
        if revision_id:
            queryset = queryset.filter(revision_id=revision_id)
        return queryset

    def _check_permission(self, request):
        if request.user.is_superuser:
            return
        if not request.user.has_perm("comercial.evaluate_revisiontecnicaoferta"):
            raise PermissionDenied("No tiene permiso para evaluar productos de revisiones técnicas.")

    def list(self, request, *args, **kwargs):
        if not request.user.is_superuser and not request.user.has_perm("comercial.view_revisiontecnicaproducto"):
            raise PermissionDenied("No tiene permiso para consultar productos de revisiones técnicas.")
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        if not request.user.is_superuser and not request.user.has_perm("comercial.view_revisiontecnicaproducto"):
            raise PermissionDenied("No tiene permiso para consultar productos de revisiones técnicas.")
        return super().retrieve(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="aprobar")
    def aprobar(self, request, pk=None):
        self._check_permission(request)
        evaluacion = evaluar_producto_revision(
            evaluacion_id=pk,
            usuario=request.user,
            estado=RevisionTecnicaProducto.Estado.APROBADO,
            observacion=request.data.get("observacion_tecnica", ""),
        )
        return Response(self.get_serializer(evaluacion).data)

    @action(detail=True, methods=["post"], url_path="observar")
    def observar(self, request, pk=None):
        self._check_permission(request)
        evaluacion = evaluar_producto_revision(
            evaluacion_id=pk,
            usuario=request.user,
            estado=RevisionTecnicaProducto.Estado.OBSERVADO,
            observacion=request.data.get("observacion_tecnica", ""),
        )
        return Response(self.get_serializer(evaluacion).data)
