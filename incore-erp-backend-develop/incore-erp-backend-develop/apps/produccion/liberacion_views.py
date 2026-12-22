"""
API de la pantalla Aceptar y homologar: /api/v1/produccion/liberacion/ (solo lectura).

Las acciones están en `ordenes-produccion`: revisar-comercialmente,
reenviar-revision-comercial y homologar.
"""
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.produccion.services import liberacion_service as svc


class LiberacionViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    def list(self, request):
        return Response(svc.listar(request.user))
