from decimal import Decimal
from django.db import transaction

from rest_framework import serializers
from apps.inventario.models import MateriaPrima
from apps.produccion.models import(
    MermaProduccion,
    OrdenProduccion,
    OrdenProduccionDetalle,
    PlanProduccion,
    PlanDetalle,
    ColaOperacion,
    RutaProduccion,
    PasoRuta,
    RutaOperacion,
    OrdenRuta,
    ProduccionOperacion,
    Dosificacion,
    DosificacionProducto,
    DosificacionDetalle,
    ConsumoProduccion,
    TransferenciaProduccion,
    InsumoFlexografia,
    ResultadoProduccion,
    ParametrosExtrusionOT,
    ParametrosFlexografiaOT,
    ColorParametroFlexografiaOT,
    ParametrosConfeccionOT,
    HistorialCambioParametroOT,
)


DEMASIADO_GRANDE = dict.fromkeys(("max_digits", "max_whole_digits", "max_string_length"), "La cantidad es demasiado grande: revísala.")


class CantidadPositivaField(serializers.DecimalField):
    def __init__(self, **kwargs):
        kwargs.setdefault("max_digits", 12)
        kwargs.setdefault("decimal_places", 2)
        kwargs.setdefault("min_value", Decimal("0.01"))
        kwargs["error_messages"] = {**DEMASIADO_GRANDE, **kwargs.get("error_messages", {})}
        super().__init__(**kwargs)


class UnidadProduccionField(serializers.CharField):
    """Acepta las variantes habituales y devuelve «kg» o «unidad»."""

    UNIDADES = {"unidad", "unidades", "und", "bolsa", "bolsas", "bobina", "bobinas", "pieza", "piezas"}

    def to_internal_value(self, data):
        from apps.produccion.services.pedidos_ids_service import es_unidad_kg

        valor = super().to_internal_value(data)
        if es_unidad_kg(valor):
            return "kg"
        if valor.strip().lower() in self.UNIDADES:
            return "unidad"
        raise serializers.ValidationError("La unidad debe ser «kg» o «unidad».")


class BobinaInputSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=50, required=False, allow_blank=True)
    peso = CantidadPositivaField()
    ancho = CantidadPositivaField(max_digits=10, required=False, allow_null=True)
    diametro = CantidadPositivaField(max_digits=10, required=False, allow_null=True)
    diametro_nucleo = CantidadPositivaField(max_digits=10, required=False, allow_null=True)
    longitud = CantidadPositivaField(required=False, allow_null=True)
    observaciones = serializers.CharField(required=False, allow_blank=True)


class RegistrarProduccionInputSerializer(serializers.Serializer):
    """Datos de un registro de producción. El lote y las bobinas sin código se numeran solos."""

    cantidad = CantidadPositivaField()
    unidad_medida = UnidadProduccionField(default="kg")
    # Kg de lo producido cuando se cuenta en unidades.
    peso_kg = CantidadPositivaField(required=False, allow_null=True)
    # «RES-» + lote debe caber en los 50 caracteres del código de resultado.
    codigo_lote = serializers.CharField(max_length=46, required=False, allow_blank=True, allow_null=True)
    bobinas = BobinaInputSerializer(many=True, required=False, allow_null=True)
    producto_version = serializers.IntegerField(required=False, allow_null=True)
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")
    datos_resultado = serializers.DictField(required=False, default=dict)


class RegistrarMermaInputSerializer(serializers.Serializer):
    cantidad = CantidadPositivaField()
    unidad_medida = UnidadProduccionField(default="kg")
    clasificacion = serializers.ChoiceField(choices=MermaProduccion.Clasificacion.choices)
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_unidad_medida(self, value):
        # En unidades de un producto sin peso, esos kg no aparecían en ninguna cuenta.
        if value != "kg":
            raise serializers.ValidationError("El desperdicio se anota en kg: pésalo.")
        return value


class PesoField(serializers.DecimalField):
    """Peso de balanza en kg, con tres decimales."""

    def __init__(self, **kwargs):
        kwargs.setdefault("max_digits", 10)
        kwargs.setdefault("min_value", Decimal("0"))
        kwargs["error_messages"] = {**DEMASIADO_GRANDE, **kwargs.get("error_messages", {})}
        super().__init__(decimal_places=3, **kwargs)


class RenglonInputSerializer(serializers.Serializer):
    """Común a los renglones de la hoja. Las horas son locales; el servicio les pone la fecha."""

    operadores = serializers.CharField(max_length=200)
    hora_inicio = serializers.TimeField(required=False, allow_null=True, default=None)
    hora_fin = serializers.TimeField(required=False, allow_null=True, default=None)
    scrap_kg = CantidadPositivaField(required=False, allow_null=True, default=None)
    scrap_tipo = serializers.ChoiceField(
        choices=[c for c in MermaProduccion.Clasificacion.choices if c[0] in MermaProduccion.TIPOS_DESPERDICIO],
        required=False, default=MermaProduccion.Clasificacion.MERMA_NORMAL,
    )
    scrap_motivo = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    observaciones = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    # Id del último renglón que mostraba la pantalla: con él se nota si otra persona anotó lo mismo a la vez.
    visto = serializers.IntegerField(min_value=0, required=False, allow_null=True, default=None)


class PesajeInputSerializer(serializers.Serializer):
    """Pesaje de una bobina o paquete. El neto y el número los calcula el servicio."""

    peso_bruto = PesoField(min_value=Decimal("0.001"))
    peso_cono = PesoField(default=Decimal("0"))
    peso_forro = PesoField(default=Decimal("0"))
    etiquetado = serializers.BooleanField(default=False)
    conforme = serializers.BooleanField(default=True)
    defecto = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["conforme"]:
            attrs["defecto"] = ""
        elif not attrs["defecto"]:
            raise serializers.ValidationError({"defecto": "Indique el defecto del producto no conforme."})
        return attrs


class RegistrarPiezaInputSerializer(PesajeInputSerializer, RenglonInputSerializer):
    unidades = serializers.IntegerField(min_value=1, max_value=2_000_000_000, required=False, allow_null=True, default=None)
    bobina_entrada = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")
    peso_entrada = PesoField(min_value=Decimal("0.001"), required=False, allow_null=True, default=None)
    metros = CantidadPositivaField(required=False, allow_null=True, default=None)


class CorteRefiladoInputSerializer(RenglonInputSerializer):
    """Bobina que entra a Refilado y las que salen de ella."""

    scrap_kg = None  # Lo calcula el servicio.
    bobina = serializers.CharField(max_length=30)
    peso = PesoField(min_value=Decimal("0.001"))
    salidas = PesajeInputSerializer(many=True, allow_empty=False, max_length=50)


class BobinaConfeccionadaInputSerializer(RenglonInputSerializer):
    bobina = serializers.CharField(max_length=30)
    # Vacío: saldo de una bobina que ya se anotó con su peso.
    peso = PesoField(min_value=Decimal("0.001"), required=False, allow_null=True, default=None)
    unidades = serializers.IntegerField(min_value=1, max_value=2_000_000_000)


class InsumoFlexografiaSerializer(serializers.ModelSerializer):
    # Pesos iniciales que mostraba la pantalla: si una recepción los cambió, guardar los pisaría.
    tinta_vista = PesoField(required=False, allow_null=True, write_only=True)
    solvente_vista = PesoField(required=False, allow_null=True, write_only=True)

    class Meta:
        model = InsumoFlexografia
        exclude = ["id", "produccion_operacion", "usuario", "updated_at"]
        extra_kwargs = {
            campo: {"min_value": Decimal("0")}
            for campo in ("tinta_inicial", "tinta_final", "solvente_inicial", "solvente_final", "tesa_metros", "raclas_metros")
        }

    def validate(self, attrs):
        for insumo in ("tinta", "solvente"):
            inicial, final = attrs.get(f"{insumo}_inicial"), attrs.get(f"{insumo}_final")
            if final is not None and (inicial is None or final > inicial):
                raise serializers.ValidationError(
                    {f"{insumo}_final": f"El peso final de {insumo} no puede ser mayor que el inicial."}
                )
        return attrs


class MotivoRegistroInputSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=300)


class RegistrarScrapInputSerializer(serializers.Serializer):
    materia_prima_id = serializers.PrimaryKeyRelatedField(queryset=MateriaPrima.objects.all())
    cantidad_entregada = CantidadPositivaField(min_value=Decimal("0"))
    cantidad_utilizada = CantidadPositivaField(min_value=Decimal("0"))
    cantidad_scrap = CantidadPositivaField(min_value=Decimal("0"))
    unidad_medida = serializers.CharField(max_length=30, default="kg")
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")


class CalidadFinalInputSerializer(serializers.Serializer):
    resultado = serializers.ChoiceField(choices=["aprobado", "observado", "rechazado"])
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["resultado"] != "aprobado" and not attrs["observaciones"].strip():
            raise serializers.ValidationError({"observaciones": "Indique el motivo si no se aprueba."})
        return attrs


class ReabrirEtapaInputSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=1000)


class FinalizarEtapaInputSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


class EntregarWipInputSerializer(serializers.Serializer):
    operacion = serializers.IntegerField(min_value=1)
    kg = CantidadPositivaField()
    calidad_por = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    observaciones = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    # Fuera de la ruta. Sin `destino`, va adonde indica la ruta.
    destino = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    area_origen = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    sin_procesar = serializers.BooleanField(required=False, default=False)
    motivo = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    bultos = serializers.IntegerField(min_value=1, max_value=99999, required=False, allow_null=True, default=None)
    kg_merma = CantidadPositivaField(required=False, allow_null=True, default=None)
    # Piezas que se entregan. Vacío: se entrega por kilos.
    bobinas = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=1000, required=False, default=list)


class LineaNepaInputSerializer(serializers.Serializer):
    operacion = serializers.IntegerField(min_value=1)
    area_origen = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    kg = CantidadPositivaField()
    unidades = serializers.IntegerField(min_value=1, max_value=99_999_999)
    bultos = serializers.IntegerField(min_value=1, max_value=99_999)


class EmitirNepaInputSerializer(serializers.Serializer):
    lineas = LineaNepaInputSerializer(many=True, allow_empty=False)
    calidad_por = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    observaciones = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class RecibirNepaInputSerializer(serializers.Serializer):
    recibio = serializers.CharField(max_length=150)


class MermaDePasoInputSerializer(serializers.Serializer):
    operacion = serializers.IntegerField(min_value=1)
    area_origen = serializers.IntegerField(min_value=1)
    sin_procesar = serializers.BooleanField(required=False, default=False)
    kg = CantidadPositivaField()
    motivo = serializers.CharField(max_length=255)


class RecibirWipInputSerializer(serializers.Serializer):
    kg = CantidadPositivaField()
    motivo = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    # Las que llegaron, si faltó alguna. Vacío: llegaron todas.
    bobinas = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=1000, required=False, default=list)


class DevolverWipInputSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=255)


class AclararDiferenciaInputSerializer(serializers.Serializer):
    resultado = serializers.ChoiceField(choices=["retornada", "baja"])
    nota = serializers.CharField(max_length=255)


class HomologarProductoSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["homologar", "rechazar"])
    numero = serializers.CharField(required=False, allow_blank=True, default="", max_length=50)
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["decision"] == "homologar" and not attrs["numero"]:
            raise serializers.ValidationError({"numero": "Indique el número de homologación."})
        if attrs["decision"] == "rechazar" and not attrs["observaciones"]:
            raise serializers.ValidationError({"observaciones": "Indique el motivo del rechazo."})
        return attrs


class OrdenProduccionSerializer(serializers.ModelSerializer):
    @transaction.atomic
    def create(self, validated_data):
        pedido_detalle = validated_data.get("pedido_detalle")
        if pedido_detalle:
            from apps.produccion.services.lote_service import obtener_lote_para_crear_ot

            try:
                numero_registro_lote, lote = obtener_lote_para_crear_ot(pedido_detalle)
            except ValueError as error:
                raise serializers.ValidationError({"lote": str(error)}) from error
            validated_data["numero_registro_lote"] = numero_registro_lote
            validated_data["lote"] = lote
        return super().create(validated_data)

    def validate(self, attrs):
        pedido_detalle = attrs.get(
            "pedido_detalle",
            getattr(self.instance, "pedido_detalle", None),
        )
        evaluacion = attrs.get(
            "evaluacion_viabilidad",
            getattr(self.instance, "evaluacion_viabilidad", None),
        )
        requiere_vinculos = (
            self.instance is None
            or "pedido_detalle" in attrs
            or "evaluacion_viabilidad" in attrs
        )
        if requiere_vinculos and (pedido_detalle is None or evaluacion is None):
            raise serializers.ValidationError(
                "Una orden nueva debe conservar PedidoDetalle y EvaluacionViabilidad; la nulabilidad solo preserva órdenes históricas."
            )
        if pedido_detalle is not None and evaluacion is not None:
            version_id = pedido_detalle.especificacion_producto_solicitado_version_id
            evaluacion_comercial = evaluacion.evaluacion_comercial
            if version_id is not None:
                fuente_coincide = (
                    evaluacion_comercial is not None
                    and evaluacion.producto_version_id is None
                    and evaluacion_comercial.especificacion_producto_solicitado_version_id == version_id
                )
            else:
                fuente_coincide = (
                    pedido_detalle.producto_version_id is not None
                    and evaluacion.producto_version_id == pedido_detalle.producto_version_id
                    and evaluacion_comercial is None
                )
            if (
                not fuente_coincide
                or evaluacion.resultado != "viable"
                or evaluacion.estado_aprobacion != "aprobada"
            ):
                raise serializers.ValidationError(
                    "La orden debe usar la viabilidad aprobada de la versión técnica asociada a su detalle de pedido."
                )
        if self.instance and self.instance.rutas.exists() and (
            pedido_detalle != self.instance.pedido_detalle
            or evaluacion != self.instance.evaluacion_viabilidad
        ):
            raise serializers.ValidationError(
                "No se puede cambiar el pedido o la viabilidad después de crear la ruta productiva."
            )
        return attrs

    class Meta:
        model = OrdenProduccion
        fields = "__all__"
        read_only_fields = [
            "id", "created_at", "updated_at", "estado",
            "jefe_produccion", "fecha_aprobacion_jefe", "observaciones_jefe",
            "estado_revision_comercial", "revisada_comercialmente_por",
            "fecha_revision_comercial", "observaciones_revision_comercial",
            "numero_registro_lote", "lote",
        ]
class OrdenProduccionDetalleSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrdenProduccionDetalle
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
class PlanProduccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanProduccion
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
class PlanDetalleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanDetalle
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
class ColaOperacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ColaOperacion
        fields = "__all__"
        read_only_fields = ["id"]
class RutaProduccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RutaProduccion
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
class PasoRutaSerializer(serializers.ModelSerializer):
    class Meta: 
        model = PasoRuta
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
class RutaOperacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RutaOperacion
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
class OrdenRutaSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrdenRuta
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
class ProduccionOperacionSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        equipo = attrs.get("equipo", getattr(self.instance, "equipo", None))
        resultado = attrs.get(
            "resultado_viabilidad",
            getattr(self.instance, "resultado_viabilidad", None),
        )
        orden_ruta = attrs.get("orden_ruta", getattr(self.instance, "orden_ruta", None))

        if self.instance and (
            equipo != self.instance.equipo
            or resultado != self.instance.resultado_viabilidad
        ):
            raise serializers.ValidationError(
                "La máquina se modifica desde la acción de revisión de producción, que valida alternativas viables y registra la selección."
            )

        if resultado is not None:
            if resultado.resultado != "viable" or equipo is None or resultado.equipo_id != equipo.pk:
                raise serializers.ValidationError(
                    "La máquina debe corresponder a un resultado de viabilidad marcado como viable."
                )
            if (
                orden_ruta is not None
                and resultado.evaluacion_proceso.evaluacion_viabilidad_id
                != orden_ruta.orden_produccion.evaluacion_viabilidad_id
            ):
                raise serializers.ValidationError(
                    "El resultado de viabilidad debe pertenecer a la evaluación asociada a la orden."
                )
        return attrs

    class Meta:
        model = ProduccionOperacion
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

    def create(self, validated_data):
        request = self.context.get("request")
        if request and not request.user.has_perm("produccion.add_produccionoperacion"):
            raise serializers.ValidationError(
                "No tiene permiso para crear operaciones de producción directamente."
            )
        return super().create(validated_data)
class DosificacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dosificacion
        fields = "__all__"
        read_only_fields = ["id", "fecha_creacion", "created_at", "updated_at"]
    
    def validate(self, attrs):
        # Validar que la orden de producción exista
        orden_produccion = attrs.get("orden_produccion")
        if orden_produccion:
            from apps.produccion.models import OrdenProduccion
            if not OrdenProduccion.objects.filter(id=orden_produccion.id).exists():
                raise serializers.ValidationError(
                    {"orden_produccion": "La orden de producción no existe"}
                )
        return attrs


class DosificacionProductoSerializer(serializers.ModelSerializer):
    """Serializer para asociar productos/detalles a una dosificación."""
    
    class Meta:
        model = DosificacionProducto
        fields = "__all__"
        read_only_fields = ["id", "created_at"]
    
    def validate(self, attrs):
        dosificacion = attrs.get("dosificacion")
        orden_produccion_detalle = attrs.get("orden_produccion_detalle")
        
        # Validar que el detalle pertenezca a la misma orden de producción
        if dosificacion and orden_produccion_detalle:
            if dosificacion.orden_produccion_id != orden_produccion_detalle.orden_produccion_id:
                raise serializers.ValidationError(
                    {"orden_produccion_detalle": "El detalle debe pertenecer a la misma orden de producción"}
                )
        
        # Validar compatibilidad de ProductoVersion si hay múltiples detalles
        if dosificacion and orden_produccion_detalle:
            productos_existentes = DosificacionProducto.objects.filter(
                dosificacion=dosificacion
            ).select_related('orden_produccion_detalle__pedido_detalle__producto_version')
            
            if productos_existentes.exists():
                # Obtener ProductoVersion del detalle actual
                producto_version_actual = None
                if orden_produccion_detalle.pedido_detalle:
                    producto_version_actual = (
                        orden_produccion_detalle.pedido_detalle.producto_version or
                        orden_produccion_detalle.pedido_detalle.especificacion_producto_solicitado_version
                    )
                
                # Obtener ProductoVersion de detalles existentes
                for prod_existente in productos_existentes:
                    producto_version_existente = None
                    if prod_existente.orden_produccion_detalle.pedido_detalle:
                        producto_version_existente = (
                            prod_existente.orden_produccion_detalle.pedido_detalle.producto_version or
                            prod_existente.orden_produccion_detalle.pedido_detalle.especificacion_producto_solicitado_version
                        )
                    
                    # Validar que sean compatibles (mismo ProductoVersion)
                    if producto_version_actual and producto_version_existente:
                        if producto_version_actual != producto_version_existente:
                            raise serializers.ValidationError(
                                {"orden_produccion_detalle": "Los detalles deben tener el mismo ProductoVersion para compartir dosificación"}
                            )
        
        return attrs


class DosificacionDetalleSerializer(serializers.ModelSerializer):
    """Serializer para los materiales de una dosificación."""
    
    class Meta:
        model = DosificacionDetalle
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]
    
    def validate(self, attrs):
        # Obtener los materiales enviados o conservar los actuales
        # cuando se actualiza un registro.
        materia_prima = attrs.get("materia_prima",self.instance.materia_prima if self.instance else None)
        pintura = attrs.get("pintura",self.instance.pintura if self.instance else None)
        disolvente = attrs.get("disolvente",self.instance.disolvente if self.instance else None)
        tesa = attrs.get("tesa",self.instance.tesa if self.instance else None)

        # Validar que exactamente un tipo de material esté presente
        materiales = [materia_prima, pintura, disolvente, tesa]

        if sum(material is not None for material in materiales) != 1:
            raise serializers.ValidationError(
                "Debe especificar exactamente un tipo de material: "
                "materia_prima, pintura, disolvente o tesa."
            )

        # Validar cantidad > 0
        cantidad = attrs.get(
            "cantidad",
            self.instance.cantidad if self.instance else None
        )
        if cantidad is not None and cantidad <= 0:
            raise serializers.ValidationError({
                "cantidad": "La cantidad debe ser mayor que 0"
            })

        # Validar porcentaje entre 0 y 100
        porcentaje = attrs.get(
            "porcentaje",
            self.instance.porcentaje if self.instance else None
        )
        if porcentaje is not None and not 0 <= porcentaje <= 100:
            raise serializers.ValidationError({
                "porcentaje": "El porcentaje debe estar entre 0 y 100"
            })

        # Validar materiales duplicados en la misma dosificación
        dosificacion = attrs.get(
            "dosificacion",
            self.instance.dosificacion if self.instance else None
        )

        if dosificacion:
            from apps.produccion.models import DosificacionDetalle

            filters = {}

            if materia_prima is not None:
                filters["materia_prima"] = materia_prima
            elif pintura is not None:
                filters["pintura"] = pintura
            elif disolvente is not None:
                filters["disolvente"] = disolvente
            elif tesa is not None:
                filters["tesa"] = tesa

            queryset = DosificacionDetalle.objects.filter(
                dosificacion=dosificacion,
                **filters
            )

            if self.instance:
                queryset = queryset.exclude(pk=self.instance.pk)

            if queryset.exists():
                raise serializers.ValidationError(
                    "Ya existe este material en la dosificación."
                )

        return attrs


class ConsumoProduccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsumoProduccion
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        campos_material = (
            "materia_prima",
            "pintura",
            "disolvente",
            "tesa",
        )

        materiales = []

        for campo in campos_material:
            valor = attrs.get(
                campo,
                getattr(self.instance, campo, None)
                if self.instance else None
            )
            if valor is not None:
                materiales.append(valor)

        if len(materiales) != 1:
            raise serializers.ValidationError(
                "Debe especificar exactamente un tipo de material: "
                "materia_prima, pintura, disolvente o tesa."
            )

        return attrs


class TransferenciaProduccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferenciaProduccion
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]

class ResultadoProduccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResultadoProduccion
        fields = "__all__"
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

class ParametrosExtrusionOTSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametrosExtrusionOT
        fields = "__all__"
        read_only_fields = ["id", "orden_produccion", "created_at", "updated_at"]


class ColorParametroFlexografiaOTSerializer(serializers.ModelSerializer):
    class Meta:
        model = ColorParametroFlexografiaOT
        fields = [
            "id", "cara", "numero_color", "color", "lpi", "bcm",
            "peso_inicial", "peso_final", "aplicacion", "viscosidad",
        ]
        read_only_fields = ["id"]

    def validate_numero_color(self, value):
        if not 1 <= value <= 6:
            raise serializers.ValidationError("El número de color debe estar entre 1 y 6.")
        return value


class ParametrosFlexografiaOTSerializer(serializers.ModelSerializer):
    detalles_color = ColorParametroFlexografiaOTSerializer(many=True, required=False)

    class Meta:
        model = ParametrosFlexografiaOT
        fields = "__all__"
        read_only_fields = ["id", "orden_produccion", "created_at", "updated_at"]

    def validate_detalles_color(self, rows):
        keys = [(row["cara"], row["numero_color"]) for row in rows]
        if len(keys) != len(set(keys)):
            raise serializers.ValidationError(
                "No se puede repetir el número de color dentro de la misma cara."
            )
        return rows

    @transaction.atomic
    def create(self, validated_data):
        rows = validated_data.pop("detalles_color", [])
        parametros = super().create(validated_data)
        ColorParametroFlexografiaOT.objects.bulk_create([
            ColorParametroFlexografiaOT(parametros_flexografia=parametros, **row)
            for row in rows
        ])
        return parametros

    @transaction.atomic
    def update(self, instance, validated_data):
        rows = validated_data.pop("detalles_color", None)
        instance = super().update(instance, validated_data)
        if rows is not None:
            for row in rows:
                ColorParametroFlexografiaOT.objects.update_or_create(
                    parametros_flexografia=instance,
                    cara=row["cara"],
                    numero_color=row["numero_color"],
                    defaults={key: value for key, value in row.items()
                              if key not in {"cara", "numero_color"}},
                )
        return instance


class ParametrosConfeccionOTSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametrosConfeccionOT
        fields = "__all__"
        read_only_fields = ["id", "orden_produccion", "created_at", "updated_at"]


class HistorialCambioParametroOTSerializer(serializers.ModelSerializer):
    class Meta:
        model = HistorialCambioParametroOT
        fields = "__all__"
        read_only_fields = [
            "id",
            "orden_produccion",
            "area",
            "campo",
            "valor_anterior",
            "valor_nuevo",
            "usuario",
            "observacion",
            "fecha"
        ]
