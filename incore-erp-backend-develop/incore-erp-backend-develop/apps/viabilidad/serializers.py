from rest_framework import serializers
from apps.viabilidad.models import(
 EvaluacionComercial,
 EvaluacionViabilidad,
 EvaluacionProceso,
 ResultadoViabilidad,   
)

class EvaluacionComercialSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        version = attrs.get("especificacion_producto_solicitado_version")
        if self.instance:
            version = version or self.instance.especificacion_producto_solicitado_version
            if version and version.id != self.instance.especificacion_producto_solicitado_version_id:
                raise serializers.ValidationError({
                    "especificacion_producto_solicitado_version": "No se puede reasignar una evaluación histórica a otra versión."
                })
        if version is None:
            raise serializers.ValidationError({
                "especificacion_producto_solicitado_version": "La evaluación comercial debe identificar una versión técnica."
            })
        return attrs

    class Meta:
        model = EvaluacionComercial
        fields = "__all__"

class EvaluacionViabilidadSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        evaluacion_comercial = attrs.get(
            "evaluacion_comercial",
            getattr(self.instance, "evaluacion_comercial", None),
        )
        producto_version = attrs.get(
            "producto_version",
            getattr(self.instance, "producto_version", None),
        )
        if producto_version is not None:
            if evaluacion_comercial is not None:
                raise serializers.ValidationError({
                    "non_field_errors": "La viabilidad debe tener una sola fuente técnica."
                })
            return attrs
        if evaluacion_comercial is None:
            raise serializers.ValidationError({
                "evaluacion_comercial": "La viabilidad debe vincularse con la evaluación comercial de una versión técnica."
            })
        if evaluacion_comercial.especificacion_producto_solicitado_version_id is None:
            raise serializers.ValidationError({
                "evaluacion_comercial": "La evaluación comercial no está vinculada a una versión técnica."
            })
        if evaluacion_comercial.resultado.strip().lower() not in ["aprobado", "aprobada", "viable"]:
            raise serializers.ValidationError({
                "evaluacion_comercial": "La evaluación comercial debe estar aprobada antes de evaluar viabilidad."
            })
        return attrs

    class Meta:
        model = EvaluacionViabilidad
        fields = "__all__"

class EvaluacionProcesoSerializer(serializers.ModelSerializer):
    class Meta:
        model = EvaluacionProceso
        fields = "__all__"
class ResultadoViabilidadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResultadoViabilidad
        fields = "__all__"
