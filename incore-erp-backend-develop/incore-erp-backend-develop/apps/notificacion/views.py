from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.notificacion.models import Notificacion
from apps.notificacion.serializers import NotificacionSerializer
class NotificacionViewSet(viewsets.ModelViewSet):
    queryset = Notificacion.objects.select_related(
        "usuario",
    ).all()
    serializer_class = NotificacionSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return super().get_queryset().filter(usuario=self.request.user)

    def create(self, request, *args, **kwargs):
        return Response(
            {"detail": "Las notificaciones se crean desde los eventos del sistema."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def update(self, request, *args, **kwargs):
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def partial_update(self, request, *args, **kwargs):
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def destroy(self, request, *args, **kwargs):
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)

    @action(detail=False, methods=["get"], url_path="no-leidas-count")
    def no_leidas_count(self, request):
        return Response({"count": self.get_queryset().filter(leida=False).count()})

    @action(detail=True, methods=["post"], url_path="marcar-leida")
    def marcar_leida(self, request, pk=None):
        notificacion = self.get_object()
        if not notificacion.leida:
            notificacion.leida = True
            notificacion.fecha_lectura = timezone.now()
            notificacion.save(update_fields=["leida", "fecha_lectura"])
        return Response(self.get_serializer(notificacion).data)

    @action(detail=False, methods=["post"], url_path="marcar-todas-leidas")
    def marcar_todas_leidas(self, request):
        ahora = timezone.now()
        actualizadas = self.get_queryset().filter(leida=False).update(
            leida=True,
            fecha_lectura=ahora,
        )
        return Response({"actualizadas": actualizadas})
