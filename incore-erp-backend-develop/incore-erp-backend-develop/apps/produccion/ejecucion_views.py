"""
API de la pantalla Ejecución: /api/v1/produccion/ejecucion/ (solo lectura).

Las acciones usan los endpoints de `ordenes-produccion` y `producciones-operaciones`.
"""
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.produccion.services import ejecucion_consulta_service as svc
from apps.produccion.services import reporte_service


class EjecucionViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]
    lookup_value_regex = r"\d+"

    def list(self, request):
        """IDs de pedidos en seguimiento con sus etapas y el paso pendiente."""
        return Response(svc.listar(request.user))

    def retrieve(self, request, pk=None):
        """Un ID con sus registros, mermas y máquinas alternativas."""
        data = svc.detalle(int(pk), request.user)
        if data is None:
            return Response(
                {"detail": "El ID no existe o no está en seguimiento productivo."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(data)

    @action(detail=True, methods=["get"])
    def reporte(self, request, pk=None):
        """Reporte de producción: lo que hizo cada área, sus traspasos y dónde están los kg."""
        data = reporte_service.reporte(int(pk), request.user)
        if data is None:
            raise NotFound("El ID no existe o no está en seguimiento productivo.")
        return Response(data)
