from rest_framework import serializers
from apps.calidad.models import (
    ControlCalidad,
    ControlExtrusion,
    ControlFlexografia,
    ControlConfeccion,
    ControlRefilado,
    DetalleControlCalidad,
) 
class ControlCalidadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ControlCalidad
        fields = "__all__"

class DetalleControlCalidadSerializer(serializers.ModelSerializer):
    class Meta:
        model = DetalleControlCalidad
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

class ControlExtrusionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ControlExtrusion
        fields = "__all__"
class ControlFlexografiaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ControlFlexografia
        fields = "__all__"
class ControlConfeccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ControlConfeccion
        fields = "__all__"
class ControlRefiladoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ControlRefilado
        fields = "__all__"