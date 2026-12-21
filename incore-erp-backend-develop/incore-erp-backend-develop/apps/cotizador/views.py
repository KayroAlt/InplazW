
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from apps.cotizador.models import (
    CalculoCotizador,
    MargenComercial,
    MaterialCotizador,
    ParametroCotizador,
    TarifaImpresion,
)
from apps.cotizador.serializers import (
    CalcularCotizacionInputSerializer,
    CalculoCotizadorSerializer,
    MargenComercialSerializer,
    MaterialCotizadorSerializer,
    ParametroCotizadorSerializer,
    TarifaImpresionSerializer,
)
from apps.cotizador.services.cotizador_service import calcular_cotizacion
from apps.roles.permissions import RolPermission


class MaterialCotizadorViewSet(viewsets.ModelViewSet):
    queryset = MaterialCotizador.objects.all()
    serializer_class = MaterialCotizadorSerializer
    permission_classes = [RolPermission]


class TarifaImpresionViewSet(viewsets.ModelViewSet):
    queryset = TarifaImpresion.objects.all()
    serializer_class = TarifaImpresionSerializer
    permission_classes = [RolPermission]


class ParametroCotizadorViewSet(viewsets.ModelViewSet):
    queryset = ParametroCotizador.objects.all()
    serializer_class = ParametroCotizadorSerializer
    permission_classes = [RolPermission]


class MargenComercialViewSet(viewsets.ModelViewSet):
    queryset = MargenComercial.objects.all()
    serializer_class = MargenComercialSerializer
    permission_classes = [RolPermission]


class CalculoCotizadorViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = (
        CalculoCotizador.objects
        .select_related(
            "material",
            "tarifa_impresion",
            "margen_comercial",
            "usuario",
            "especificacion_producto_version",
        )
        .prefetch_related(
            "detalles_impresion",
            "detalles_impresion__tarifa",
        )
    )
    serializer_class = CalculoCotizadorSerializer
    permission_classes = [RolPermission]

    @extend_schema(
        request=CalcularCotizacionInputSerializer,
        responses={201: CalculoCotizadorSerializer},
    )
    @action(detail=False, methods=["post"], url_path="calcular")
    def calcular(self, request):
        entrada = CalcularCotizacionInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            calculo = calcular_cotizacion(
                datos=entrada.validated_data,
                usuario=request.user,
            )
        except DjangoValidationError as error:
            detail = (
                error.message_dict
                if hasattr(error, "message_dict")
                else error.messages
            )
            raise DRFValidationError(detail)

        return Response(
            CalculoCotizadorSerializer(calculo).data,
            status=status.HTTP_201_CREATED,
        )
