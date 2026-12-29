"""Validadores de entrada del módulo Programación (cronogramas semanales)."""
from decimal import Decimal

from rest_framework import serializers


class LineaCronogramaInputSerializer(serializers.Serializer):
    orden_produccion = serializers.IntegerField(help_text="ID (orden de producción).")
    equipo = serializers.IntegerField(help_text="Máquina del área (recursos.Equipo).")
    cantidad_programada = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01"), help_text="Kg planificados.",
    )
    fecha_programada = serializers.DateField(
        required=False, allow_null=True, help_text="Día opcional dentro de la semana.",
    )
    posicion = serializers.IntegerField(required=False, min_value=0)
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")


class CronogramaCrearSerializer(serializers.Serializer):
    area_produccion = serializers.IntegerField()
    fecha_inicio = serializers.DateField(help_text="Cualquier día de la semana; se usa su lunes.")
    lineas = LineaCronogramaInputSerializer(many=True, required=False, default=list)
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")


class CronogramaEditarSerializer(serializers.Serializer):
    lineas = LineaCronogramaInputSerializer(many=True, required=False)
    observaciones = serializers.CharField(required=False, allow_blank=True)
    # `actualizado_en` del borrador que se tenía en pantalla: si ya cambió, se rechaza.
    visto = serializers.DateTimeField(required=False)


class CronogramaReprogramarSerializer(serializers.Serializer):
    motivo = serializers.CharField()
    lineas = LineaCronogramaInputSerializer(many=True, allow_empty=False)
    observaciones = serializers.CharField(required=False, allow_blank=True)
    # Versión sobre la que se hicieron los cambios: si ya no es la vigente, se rechazan.
    version = serializers.IntegerField(required=False, min_value=0)


class HabilitarLineaSerializer(serializers.Serializer):
    orden_produccion = serializers.IntegerField()
    kg = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


class HabilitarJornadaSerializer(serializers.Serializer):
    jornada = serializers.DateField()
    lineas = HabilitarLineaSerializer(many=True, allow_empty=False)


class ReordenarColaSerializer(serializers.Serializer):
    jornada = serializers.DateField()
    equipo = serializers.IntegerField()
    habilitaciones = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)


class RetirarHabilitacionSerializer(serializers.Serializer):
    """Una habilitación o, si el trabajo se puso en varias jornadas, todas ellas en `habilitaciones`."""

    habilitacion = serializers.IntegerField(required=False)
    habilitaciones = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, required=False)
    motivo = serializers.CharField()

    def validate(self, datos):
        una = datos.pop("habilitacion", None)
        if una is not None:
            datos["habilitaciones"] = [una, *datos.get("habilitaciones", [])]
        if not datos.get("habilitaciones"):
            raise serializers.ValidationError({"habilitacion": "Indica qué trabajo retirar."})
        return datos
