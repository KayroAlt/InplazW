from rest_framework import viewsets

from apps.despacho.models import (
    Entrega,
    Despacho,
    DespachoDetalle
)
from apps.despacho.serializers import (
    DespachoSerializer,
    DespachoDetalleSerializer,
    EntregaSerializer
)
from apps.roles.permissions import RolPermission


class DespachoViewSet(viewsets.ModelViewSet):
    queryset = Despacho.objects.select_related(
        "pedido",
        "vehiculo",
        "responsable",
    ).all()
    serializer_class = DespachoSerializer
    permission_classes = [RolPermission]


class DespachoDetalleViewSet(viewsets.ModelViewSet):
    queryset = DespachoDetalle.objects.all()
    serializer_class = DespachoDetalleSerializer
    permission_classes = [RolPermission]


class EntregaViewSet(viewsets.ModelViewSet):
    queryset = Entrega.objects.all()
    serializer_class = EntregaSerializer
    permission_classes = [RolPermission]