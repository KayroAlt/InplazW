from rest_framework import serializers
from apps.notificacion.models import Notificacion

class NotificacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notificacion
        fields = "__all__"
        read_only_fields = (
            "id", "usuario", "tipo", "titulo", "mensaje", "prioridad",
            "entidad_tipo", "entidad_id", "clave_evento", "leida",
            "fecha_creacion", "fecha_lectura",
        )
