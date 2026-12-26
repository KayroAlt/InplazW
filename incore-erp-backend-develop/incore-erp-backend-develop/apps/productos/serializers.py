from rest_framework import serializers
from apps.productos.models import (
    ProductoCategoria,
    Producto, 
    ProductoVersion, 
    EspecificacionBobina, 
    EspecificacionBolsa,
    ProductoSubcategoria,
    PresentacionProducto,
    FichaTecnica,
    VersionDiseno,
    
    )

class ProductoCategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductoCategoria
        fields = [
            "id",
            "nombre",
            "descripcion",
            "activo",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]
class PresentacionProductoSerializer(serializers.ModelSerializer):
    class Meta:
        model = PresentacionProducto
        fields = [
            "id",
            "producto",
            "unidades_por_fajo",
            "fajos_por_bulto",
            "paquetes_por_jaba",
            "jabas_por_bulto",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class FotoProductoSerializer(serializers.Serializer):
    foto = serializers.FileField()


class CambiarDisenoSerializer(serializers.Serializer):
    arte = serializers.FileField()
    cambio = serializers.CharField(max_length=500)


class VersionDisenoSerializer(serializers.ModelSerializer):
    version = serializers.CharField(source="etiqueta", read_only=True)
    usuario = serializers.CharField(source="usuario.username", read_only=True, default=None)

    class Meta:
        model = VersionDiseno
        fields = ["id", "version", "arte", "cambio", "usuario", "fecha"]


class FichaTecnicaSerializer(serializers.ModelSerializer):
    class Meta:
        model = FichaTecnica
        exclude = ["id", "producto", "created_at", "updated_at"]


class ImportarProductosSerializer(serializers.Serializer):
    archivo = serializers.FileField()
    simular = serializers.BooleanField(default=False)


class ProductoSerializer(serializers.ModelSerializer):
    subcategoria_nombre = serializers.CharField(source="subcategoria.nombre", read_only=True, default=None)
    versiones = serializers.SerializerMethodField()
    ficha_tecnica = serializers.SerializerMethodField()
    # Del diseño vigente al original. Vacío: el producto sigue en 1.0.
    disenos = VersionDisenoSerializer(many=True, read_only=True)

    def get_ficha_tecnica(self, obj):
        ficha = getattr(obj, "ficha_tecnica", None)
        return FichaTecnicaSerializer(ficha).data if ficha else None

    def get_versiones(self, obj):
        versiones = sorted(obj.versiones.all(), key=lambda v: -v.numero_version)
        resultado = []
        for version in versiones:
            data = dict(ProductoVersionSerializer(version, context=self.context).data)
            bolsa = getattr(version, "especificacion_bolsa", None)
            bobina = getattr(version, "especificacion_bobina", None)
            data["especificacion_bolsa"] = (
                EspecificacionBolsaSerializer(bolsa, context=self.context).data
                if bolsa else None
            )
            data["especificacion_bobina"] = (
                EspecificacionBobinaSerializer(bobina, context=self.context).data
                if bobina else None
            )
            resultado.append(data)
        return resultado

    presentacion = serializers.SerializerMethodField()

    def get_presentacion(self, obj):
        presentacion = getattr(obj, "presentacion", None)
        return PresentacionProductoSerializer(presentacion).data if presentacion else None

    def validate(self, attrs):
        categoria = attrs.get(
            "categoria",
            getattr(self.instance, "categoria", None),
        )
        subcategoria = attrs.get(
            "subcategoria",
            getattr(self.instance, "subcategoria", None),
        )

        if subcategoria and categoria:
            if subcategoria.categoria_id != categoria.id:
                raise serializers.ValidationError({
                    "subcategoria": (
                        "La subcategoría seleccionada no pertenece "
                        "a la categoría indicada."
                    )
                })

            subcategoria_sin_cambio = (
                self.instance is not None
                and subcategoria.pk == self.instance.subcategoria_id
                and categoria.pk == self.instance.categoria_id
            )
            if not subcategoria.activo and not subcategoria_sin_cambio:
                raise serializers.ValidationError({
                    "subcategoria": (
                        "No se puede asignar una subcategoría inactiva."
                    )
                })

        return attrs

    def create(self, validated_data):
        # El código del catálogo se genera con el mecanismo existente; no es
        # el número de homologación, que debe asignarse en su flujo propio.
        if not validated_data.get("codigo"):
            from apps.productos.services.producto_creation_service import (
                generar_codigo_producto,
            )

            validated_data["codigo"] = generar_codigo_producto()

        # Ningún producto nace homologado, aunque el cliente envíe campos de
        # homologación en la petición de creación.
        validated_data["estado_homologacion"] = Producto.EstadoHomologacion.PENDIENTE
        validated_data["numero_homologacion"] = None
        validated_data["homologado_por"] = None
        validated_data["fecha_homologacion"] = None
        return super().create(validated_data)

    class Meta:
        model = Producto
        fields = [
            "id",
            "categoria",
            "subcategoria",
            "subcategoria_nombre",
            "codigo",
            "nombre",
            "descripcion",
            "imagen",
            "imagen_anverso",
            "imagen_reverso",
            "unidad_medida",
            "pais_origen",
            "estado",
            "versiones",
            "presentacion",
            "ficha_tecnica",
            "disenos",
            "estado_homologacion",
            "numero_homologacion",
            "homologado_por",
            "fecha_homologacion",
            "observaciones_homologacion",
            "created_at",
            "updated_at",
        ]
        # La homologación solo cambia con `homologar_producto_de_orden`, que exige su permiso.
        read_only_fields = [
            "id",
            "estado_homologacion",
            "numero_homologacion",
            "homologado_por",
            "fecha_homologacion",
            "observaciones_homologacion",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "codigo": {"required": False},
        }


class ProductoVersionSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        capas = attrs.get(
            "capas",
            getattr(self.instance, "capas", None),
        )
        impresion = attrs.get(
            "impresion",
            getattr(self.instance, "impresion", False),
        )
        cara_impresion = attrs.get(
            "cara_impresion",
            getattr(self.instance, "cara_impresion", None),
        )
        tratamiento_impresion = attrs.get(
            "tratamiento_impresion",
            getattr(self.instance, "tratamiento_impresion", None),
        )
        colores_cara_a = attrs.get(
            "colores_cara_a",
            getattr(self.instance, "colores_cara_a", None),
        )
        colores_cara_b = attrs.get(
            "colores_cara_b",
            getattr(self.instance, "colores_cara_b", None),
        )
        datos_impresion_enviados = self.instance is None or bool(
            {
                "impresion", "cara_impresion", "colores_cara_a",
                "colores_cara_b", "tipo_impresion_cara_a",
                "tipo_impresion_cara_b", "numero_rodillo_cara_a",
                "numero_rodillo_cara_b", "denominacion_arte_cara_a",
                "denominacion_arte_cara_b",
            }.intersection(attrs)
        )

        errores = {}

        if not capas:
            errores["capas"] = (
                "Indique la cantidad de capas requerida "
                "para evaluar extrusión."
            )

        if impresion:
            faltantes = [
                campo
                for campo, valor in (
                    ("cara_impresion", cara_impresion),
                    ("tratamiento_impresion", tratamiento_impresion),
                )
                if not valor
            ]

            if faltantes:
                errores["impresion"] = (
                    "Para versiones impresas complete: "
                    + ", ".join(faltantes)
                    + "."
                )

            # Las versiones históricas pueden no tener estos datos; se validan
            # cuando se crea una versión nueva o se envían datos de impresión.
            if datos_impresion_enviados:
                colores_faltantes = []
                if not colores_cara_a or colores_cara_a < 1:
                    colores_faltantes.append("colores_cara_a")
                if cara_impresion == ProductoVersion.CaraImpresion.DOS_CARAS:
                    if not colores_cara_b or colores_cara_b < 1:
                        colores_faltantes.append("colores_cara_b")
                if colores_faltantes:
                    errores["impresion_por_cara"] = (
                        "Indique una cantidad de colores mayor que cero para: "
                        + ", ".join(colores_faltantes)
                        + "."
                    )

        if errores:
            raise serializers.ValidationError(errores)

        return attrs

    class Meta:
        model = ProductoVersion
        fields = [
            "id",
            "producto",
            "material",
            "material_cotizador",
            "capas",
            "cara_impresion",
            "tratamiento_impresion",
            "diseno",
            "apto_alimento",
            "micraje",
            "color_bolsa",
            "impresion",
            "color_impresion",
            "colores_cara_a",
            "colores_cara_b",
            "numero_rodillo_cara_a",
            "numero_rodillo_cara_b",
            "tipo_impresion_cara_a",
            "tipo_impresion_cara_b",
            "denominacion_arte_cara_a",
            "denominacion_arte_cara_b",
            "tipo_impresion",
            "metros",
            "refilado",
            "laminado",
            "medio",
            "numero_version",
            "estado",
            "observaciones",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

class EspecificacionBolsaSerializer(serializers.ModelSerializer):
    
    def validate(self, attrs):
        from apps.productos.services.bolsa_dimensions import (
            normalizar_y_calcular_dimensiones_bolsa,
        )
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError

        campos_dimensiones = {
            "ancho_desdoblado",
            "largo_desdoblado",
            "fuelle",
            "fuelle_izquierdo",
            "fuelle_derecho",
            "fuelle_inferior",
            "fuelle_superior",
        }

        # Si es una actualización y no cambió ninguna dimensión,
        # no es necesario recalcular.
        if self.instance and not campos_dimensiones.intersection(attrs):
            return attrs

        # Recuperar los valores actuales para soportar PATCH.
        valores = {
            campo: getattr(self.instance, campo, None)
            for campo in campos_dimensiones
        } if self.instance else {}

        # Sobrescribir con los valores nuevos recibidos.
        valores.update(attrs)

        try:
            calculados = normalizar_y_calcular_dimensiones_bolsa(valores)
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            )

        attrs["ancho_doblado"] = calculados["ancho_doblado"]
        attrs["largo_doblado"] = calculados["largo_doblado"]

        return attrs


    class Meta:
        model = EspecificacionBolsa
        fields = [
           "id",
            "producto_version",
            "ancho_doblado",
            "ancho_desdoblado",
            "largo_doblado",
            "largo_desdoblado",
            "fuelle",
            "fuelle_izquierdo",
            "fuelle_derecho",
            "fuelle_inferior",
            "fuelle_superior",
            "tipo_troquel",
            "tipo_sello",
            "pestana",
            "acabado_especial",
            "otras_caracteristicas",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]
        # Se calculan siempre desde las medidas desdobladas (ver validate).
        extra_kwargs = {
            "ancho_doblado": {"required": False},
            "largo_doblado": {"required": False},
        }

class EspecificacionBobinaSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_dimensiones_bobina
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError

        valores = {
            campo: getattr(self.instance, campo, None)
            for campo in ("ancho", "largo_desdoblado", "fuelle_izquierdo", "fuelle_derecho", "fuelle_superior", "fuelle_inferior")
        } if self.instance else {}
        valores.update(attrs)
        try:
            normalizar_y_calcular_dimensiones_bobina(valores)
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
        return attrs

    class Meta:
        model = EspecificacionBobina
        fields = [
            "id",
            "producto_version",
            "ancho",
            "ancho_doblado",
            "largo_desdoblado",
            "largo_doblado",
            "fuelle_izquierdo",
            "fuelle_derecho",
            "fuelle_superior",
            "fuelle_inferior",
            "configuracion_pelicula",
            "diametro",
            "diametro_nucleo",
            "tipo_nucleo",
            "peso",
            "longitud",
            "otras_caracteristicas",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "ancho_doblado",
            "largo_doblado",
            "created_at",
            "updated_at",
        ]

class ProductoSubcategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductoSubcategoria
        fields = [
            "id",
            "nombre",
            "categoria",
            "descripcion",
        ]
