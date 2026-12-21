
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db import transaction
from django.db.models.deletion import ProtectedError

from apps.roles.permissions import RolPermission

from apps.recursos.models import (
    Equipo,
    Maquinaria,
    Vehiculo,
    AreaProduccion,
    CapacidadExtrusion,
    CapacidadFlexografia,
    CapacidadConfeccion,
    CapacidadRefilado,
    Anilla,
    Rodillo,
    RodilloExtrusion,
    ClicheParte,
    Cliche,
    Diseno,
)

from apps.recursos.serializers import (
    EquipoSerializer,
    VehiculoSerializer,
    MaquinariaSerializer,
    AreaProduccionSerializer,
    CapacidadExtrusionSerializer,
    CapacidadFlexografiaSerializer,
    CapacidadConfeccionSerializer,
    CapacidadRefiladoSerializer,
    AnillaSerializer,
    RodilloSerializer,
    RodilloExtrusionSerializer,
    ClicheSerializer,
    ClicheParteSerializer,
    DisenoSerializer,
)


class EquipoViewSet(viewsets.ModelViewSet):
    queryset = Equipo.objects.all()
    serializer_class = EquipoSerializer
    permission_classes = [RolPermission]


class VehiculoViewSet(viewsets.ModelViewSet):
    queryset = Vehiculo.objects.all()
    serializer_class = VehiculoSerializer
    permission_classes = [RolPermission]


class MaquinariaViewSet(viewsets.ModelViewSet):
    queryset = Maquinaria.objects.all()
    serializer_class = MaquinariaSerializer
    permission_classes = [RolPermission]

    def destroy(self, request, *args, **kwargs):
        maquinaria = self.get_object()

        try:
            with transaction.atomic():

                if Cliche.objects.filter(maquinaria=maquinaria).exists():
                    return Response(
                        {
                            "detail": (
                                "No se puede eliminar esta maquinaria "
                                "porque tiene clichés asociados."
                            )
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                if Anilla.objects.filter(
                    capacidad_extrusion__maquinaria=maquinaria
                ).exists():
                    return Response(
                        {
                            "detail": (
                                "No se puede eliminar esta maquinaria "
                                "porque sus capacidades de extrusión "
                                "tienen anillas asociadas."
                            )
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                if Rodillo.objects.filter(
                    capacidad_flexografia__maquinaria=maquinaria
                ).exists():
                    return Response(
                        {
                            "detail": (
                                "No se puede eliminar esta maquinaria "
                                "porque su capacidad de flexografía "
                                "tiene rodillos asociados."
                            )
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                CapacidadExtrusion.objects.filter(
                    maquinaria=maquinaria
                ).delete()

                CapacidadFlexografia.objects.filter(
                    maquinaria=maquinaria
                ).delete()

                CapacidadConfeccion.objects.filter(
                    maquinaria=maquinaria
                ).delete()

                CapacidadRefilado.objects.filter(
                    maquinaria=maquinaria
                ).delete()

                self.perform_destroy(maquinaria)

            return Response(status=status.HTTP_204_NO_CONTENT)

        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar esta maquinaria porque "
                        "existen otros registros relacionados que "
                        "protegen su información."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )


class AreaProduccionViewSet(viewsets.ModelViewSet):
    queryset = AreaProduccion.objects.all()
    serializer_class = AreaProduccionSerializer
    permission_classes = [RolPermission]


class CapacidadExtrusionViewSet(viewsets.ModelViewSet):
    queryset = CapacidadExtrusion.objects.all()
    serializer_class = CapacidadExtrusionSerializer
    permission_classes = [RolPermission]


class CapacidadFlexografiaViewSet(viewsets.ModelViewSet):
    queryset = CapacidadFlexografia.objects.all()
    serializer_class = CapacidadFlexografiaSerializer
    permission_classes = [RolPermission]


class CapacidadConfeccionViewSet(viewsets.ModelViewSet):
    queryset = CapacidadConfeccion.objects.all()
    serializer_class = CapacidadConfeccionSerializer
    permission_classes = [RolPermission]


class CapacidadRefiladoViewSet(viewsets.ModelViewSet):
    queryset = CapacidadRefilado.objects.all()
    serializer_class = CapacidadRefiladoSerializer
    permission_classes = [RolPermission]


class AnillaViewSet(viewsets.ModelViewSet):
    queryset = Anilla.objects.all()
    serializer_class = AnillaSerializer
    permission_classes = [RolPermission]


class RodilloViewSet(viewsets.ModelViewSet):
    queryset = Rodillo.objects.all()
    serializer_class = RodilloSerializer
    permission_classes = [RolPermission]


class ClicheViewSet(viewsets.ModelViewSet):
    queryset = Cliche.objects.all()
    serializer_class = ClicheSerializer
    permission_classes = [RolPermission]


class ClicheParteViewSet(viewsets.ModelViewSet):
    queryset = ClicheParte.objects.all()
    serializer_class = ClicheParteSerializer
    permission_classes = [RolPermission]


class DisenoViewSet(viewsets.ModelViewSet):
    queryset = Diseno.objects.all()
    serializer_class = DisenoSerializer
    permission_classes = [RolPermission]


class RodilloExtrusionViewSet(viewsets.ModelViewSet):
    queryset = RodilloExtrusion.objects.select_related("capacidad_extrusion").all()
    serializer_class = RodilloExtrusionSerializer
    permission_classes = [RolPermission]
