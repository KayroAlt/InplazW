
from rest_framework import viewsets

from apps.roles.permissions import RolPermission

from apps.calidad.models import (
    ControlCalidad,
    ControlExtrusion,
    ControlFlexografia,
    ControlConfeccion,
    ControlRefilado,
    DetalleControlCalidad,
)

from apps.calidad.serializers import (
    ControlCalidadSerializer,
    ControlExtrusionSerializer,
    ControlConfeccionSerializer,
    ControlFlexografiaSerializer,
    ControlRefiladoSerializer,
    DetalleControlCalidadSerializer,
)


class ControlCalidadViewSet(viewsets.ModelViewSet):
    queryset = ControlCalidad.objects.all()
    serializer_class = ControlCalidadSerializer
    permission_classes = [RolPermission]


class DetalleControlCalidadViewSet(viewsets.ModelViewSet):
    queryset = DetalleControlCalidad.objects.all()
    serializer_class = DetalleControlCalidadSerializer
    permission_classes = [RolPermission]


class ControlExtrusionViewSet(viewsets.ModelViewSet):
    queryset = ControlExtrusion.objects.all()
    serializer_class = ControlExtrusionSerializer
    permission_classes = [RolPermission]


class ControlFlexografiaViewSet(viewsets.ModelViewSet):
    queryset = ControlFlexografia.objects.all()
    serializer_class = ControlFlexografiaSerializer
    permission_classes = [RolPermission]


class ControlConfeccionViewSet(viewsets.ModelViewSet):
    queryset = ControlConfeccion.objects.all()
    serializer_class = ControlConfeccionSerializer
    permission_classes = [RolPermission]


class ControlRefiladoViewSet(viewsets.ModelViewSet):
    queryset = ControlRefilado.objects.all()
    serializer_class = ControlRefiladoSerializer
    permission_classes = [RolPermission]
