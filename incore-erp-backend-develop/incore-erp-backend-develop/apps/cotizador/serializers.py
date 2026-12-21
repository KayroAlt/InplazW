
from rest_framework import serializers

from apps.cotizador.models import (
    CalculoCotizador,
    DetalleImpresionCalculo,
    MargenComercial,
    MaterialCotizador,
    ParametroCotizador,
    TarifaImpresion,
)


class MaterialCotizadorSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaterialCotizador
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        if self.instance is None:
            if not attrs.get("tipo_material"):
                raise serializers.ValidationError({
                    "tipo_material": "Debe seleccionar el tipo de material."
                })

            if not attrs.get("categoria"):
                raise serializers.ValidationError({
                    "categoria": "Debe seleccionar la categoría."
                })

        return attrs


class TarifaImpresionSerializer(serializers.ModelSerializer):
    class Meta:
        model = TarifaImpresion
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")


class ParametroCotizadorSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametroCotizador
        fields = "__all__"
        read_only_fields = ("id", "codigo", "updated_at")


class MargenComercialSerializer(serializers.ModelSerializer):
    class Meta:
        model = MargenComercial
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")


class DetalleImpresionCalculoSerializer(serializers.ModelSerializer):
    class Meta:
        model = DetalleImpresionCalculo
        fields = (
            "id",
            "cara",
            "cantidad_colores",
            "categoria_tarifa",
            "tarifa",
            "tarifa_nombre",
            "importe_aplicado",
        )
        read_only_fields = fields


class CalcularCotizacionInputSerializer(serializers.Serializer):
    especificacion_producto_version_id = serializers.IntegerField(
        min_value=1, required=False
    )
    material_id = serializers.IntegerField(min_value=1, required=False)
    tarifa_impresion_id = serializers.IntegerField(min_value=1, required=False)
    tarifas_por_cara = serializers.BooleanField(required=False, default=False)
    impresion = serializers.BooleanField(required=False, default=False)
    cara_impresion = serializers.ChoiceField(
        choices=("una_cara", "dos_caras"), required=False, default="una_cara"
    )
    colores_cara_a = serializers.IntegerField(min_value=1, max_value=32767, required=False)
    colores_cara_b = serializers.IntegerField(min_value=1, max_value=32767, required=False)
    margen_comercial_id = serializers.IntegerField(min_value=1)
    cantidad_kg = serializers.DecimalField(
        max_digits=12, decimal_places=3, min_value=0
    )
    cliente_nombre = serializers.CharField(
        max_length=200, required=False, allow_blank=True
    )
    mano_obra_kg = serializers.DecimalField(
        max_digits=12, decimal_places=4, min_value=0, required=False
    )
    costos_indirectos_kg = serializers.DecimalField(
        max_digits=12, decimal_places=4, min_value=0, required=False
    )
    factura = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if not attrs.get("especificacion_producto_version_id") and not attrs.get("material_id"):
            raise serializers.ValidationError(
                "Debe indicar la versión de especificación comercial "
                "o un material para el cálculo."
            )
        if not attrs.get("especificacion_producto_version_id") and not attrs.get("tarifas_por_cara") and not attrs.get("tarifa_impresion_id"):
            raise serializers.ValidationError(
                "Debe indicar las tarifas por cara o una tarifa legada."
            )
        if attrs.get("tarifas_por_cara") and attrs.get("impresion"):
            if not attrs.get("colores_cara_a"):
                raise serializers.ValidationError({"colores_cara_a": "Indique los colores de la cara A."})
            if attrs.get("cara_impresion") == "dos_caras" and not attrs.get("colores_cara_b"):
                raise serializers.ValidationError({"colores_cara_b": "Indique los colores de la cara B."})
        return attrs

    def validate_cantidad_kg(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "La cantidad debe ser mayor que cero."
            )
        return value


class CalculoCotizadorSerializer(serializers.ModelSerializer):
    detalles_impresion = DetalleImpresionCalculoSerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = CalculoCotizador
        fields = "__all__"
        read_only_fields = (
            "id",
            "material",
            "tarifa_impresion",
            "margen_comercial",
            "usuario",
            "cliente_nombre",
            "cantidad_kg",
            "material_nombre",
            "material_costo_kg",
            "impresion_nombre",
            "impresion_costo_kg",
            "margen_nombre",
            "margen_porcentaje",
            "mano_obra_kg",
            "costos_indirectos_kg",
            "factura",
            "factor_factura",
            "costo_base_kg",
            "precio_venta_kg",
            "precio_total",
            "created_at",
            "especificacion_producto_version",
            "impresion_total",
            "costo_impresion_por_kg",
            "detalles_impresion",
        )
