from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from apps.cotizador.models import MaterialCotizador

from apps.comercial.models import (
    ContactoComercial,
    CuentaComercial,
    ActividadComercial,
    SolicitudComercial,
    EspecificacionProductoSolicitado,
    EspecificacionBobinaSolicitada,
    EspecificacionBolsaSolicitada,
    Comunicacion,
    Cotizacion,
    CotizacionVersion,
    CotizacionDetalle,
    Pedido,
    PedidoDetalle,
    VarianteColorSolicitada,
    CuentaComercialProducto,
    UbicacionCuentaComercial,
    DocumentoCuentaComercial,
    HistorialCuentaComercial,
    EvidenciaEnvioCotizacion,
)

class ContactoComercialSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactoComercial
        fields = [
            "id",
            "cuenta_comercial",
            "nombres",
            "apellido_paterno",
            "apellido_materno",
            "cargo",
            "area",
            "telefono",
            "correo",
            "direccion",
            "es_principal",
            "activo",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

class CuentaComercialSerializer(serializers.ModelSerializer):
    ejecutivo_nombre = serializers.CharField(
        source="ejecutivo_asignado.get_full_name",
        read_only=True,
    )
    contacto_principal = serializers.SerializerMethodField()
    contactos = serializers.SerializerMethodField()
    contactos_count = serializers.SerializerMethodField()

    def _contactos_activos(self, obj):
        # The account viewset prefetches active contacts for list and detail
        # responses; keep a fallback for serializer use in other contexts.
        if hasattr(obj, "contactos_activos"):
            return obj.contactos_activos
        return obj.contactos.filter(activo=True).order_by("-es_principal", "nombres")

    def get_contacto_principal(self, obj):
        contacto = next(
            (item for item in self._contactos_activos(obj) if item.es_principal),
            None,
        )
        return ContactoComercialSerializer(contacto).data if contacto else None

    def get_contactos(self, obj):
        return ContactoComercialSerializer(
            self._contactos_activos(obj), 
            many=True).data

    def get_contactos_count(self, obj):
        return len(self._contactos_activos(obj))

    class Meta:
        model = CuentaComercial
        fields = [
             "id",
            "ejecutivo_asignado",
            "ejecutivo_nombre",
            "nombres",
            "apellido_paterno",
            "apellido_materno",
            "tipo_persona",
            "razon_social",
            "nombre_comercial",
            "alias",
            "etapa_crm",
            "codigo_cliente",
            "documento_identidad",
            "numero_documento",
            "telefono",
            "correo",
            "direccion",
            "estado",
            "tipo_relacion",
            "fecha_alta",
            "contacto_principal",
            "contactos",
            "contactos_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "usuario",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            'numero_documento': {'required': False, 'allow_blank': True},
        }


class UbicacionCuentaComercialSerializer(serializers.ModelSerializer):
    class Meta:
        model = UbicacionCuentaComercial
        fields = [
            "id",
            "cuenta_comercial",
            "alias",
            "departamento",
            "ciudad",
            "direccion",
            "latitud",
            "longitud",
            "principal",
            "activo",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class DocumentoCuentaComercialSerializer(serializers.ModelSerializer):
    archivo = serializers.FileField(write_only=True, required=True)
    nombre_archivo = serializers.CharField(read_only=True)
    tiene_archivo = serializers.SerializerMethodField()
    creado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = DocumentoCuentaComercial
        fields = [
            "id", "cuenta_comercial", "tipo", "referencia", "vigencia_hasta",
            "activo", "archivo", "nombre_archivo", "tiene_archivo",
            "creado_por_nombre", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "nombre_archivo", "creado_por_nombre", "created_at", "updated_at"]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            fields["archivo"].read_only = True
        return fields

    def get_tiene_archivo(self, obj):
        return bool(obj.archivo)

    def get_creado_por_nombre(self, obj):
        usuario = obj.creado_por
        if usuario is None:
            return "Usuario no disponible"
        return usuario.get_full_name().strip() or usuario.get_username()

    def validate_archivo(self, archivo):
        max_bytes = getattr(settings, "CRM_DOCUMENTO_MAX_BYTES", 5 * 1024 * 1024)
        if archivo.size > max_bytes:
            raise serializers.ValidationError(
                f"El archivo supera el límite de {max_bytes // (1024 * 1024)} MB."
            )

        extension = Path(archivo.name).suffix.lower()
        signatures = {
            ".pdf": (b"%PDF-",),
            ".png": (b"\x89PNG\r\n\x1a\n",),
            ".jpg": (b"\xff\xd8\xff",),
            ".jpeg": (b"\xff\xd8\xff",),
        }
        if extension not in signatures:
            raise serializers.ValidationError("Solo se permiten archivos PDF, PNG o JPEG.")

        header = archivo.read(8)
        archivo.seek(0)
        if not any(header.startswith(signature) for signature in signatures[extension]):
            raise serializers.ValidationError("El contenido del archivo no coincide con su formato.")
        return archivo


class HistorialCuentaComercialSerializer(serializers.ModelSerializer):
    usuario_nombre = serializers.SerializerMethodField()

    class Meta:
        model = HistorialCuentaComercial
        fields = ["id", "cuenta_comercial", "usuario_nombre", "accion", "detalle", "fecha"]
        read_only_fields = fields

    def get_usuario_nombre(self, obj):
        if obj.usuario is None:
            return "Usuario no disponible"
        return obj.usuario.get_full_name().strip() or obj.usuario.get_username()


class ContactoWizardSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactoComercial
        fields = [
            "nombres", "apellido_paterno", "apellido_materno", "cargo",
            "area", "telefono", "correo", "direccion", "es_principal",
        ]


class UbicacionWizardSerializer(serializers.ModelSerializer):
    class Meta:
        model = UbicacionCuentaComercial
        fields = [
            "alias", "departamento", "ciudad", "direccion", "latitud",
            "longitud", "principal",
        ]


class CrearCuentaCRMSerializer(serializers.Serializer):
    cuenta = CuentaComercialSerializer()
    contactos = ContactoWizardSerializer(many=True, required=False, default=list)
    ubicaciones = UbicacionWizardSerializer(many=True, required=False, default=list)

    def validate_contactos(self, contactos):
        if not contactos:
            return contactos
        principales = [contacto for contacto in contactos if contacto.get("es_principal")]
        if len(principales) > 1:
            raise serializers.ValidationError("Solo una persona puede ser interlocutor principal.")
        if not principales:
            contactos[0]["es_principal"] = True
        return contactos

    def validate_ubicaciones(self, ubicaciones):
        principales = [ubicacion for ubicacion in ubicaciones if ubicacion.get("principal")]
        if len(principales) > 1:
            raise serializers.ValidationError("Solo una ubicación puede ser principal.")
        if ubicaciones and not principales:
            ubicaciones[0]["principal"] = True
        return ubicaciones


class CuentaComercialProductoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CuentaComercialProducto
        fields = [
            "id",
            "cuenta_comercial",
            "producto",
            "activo",
            "fecha_asignacion",
        ]
        read_only_fields = [
            "id",
            "fecha_asignacion",
        ]
class ActividadComercialSerializer(serializers.ModelSerializer):
    cotizaciones_relacionadas = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Cotizacion.objects.all(),
        required=False,
    )
    estado = serializers.CharField(
        required=False,
        default=ActividadComercial.Estado.PENDIENTE,
    )
    class Meta:
        model = ActividadComercial
        fields = [
            "id",
            "cuenta_comercial",
            "solicitud_comercial",
            "cotizacion_version",
            "cotizaciones_relacionadas",
            "usuario",
            "tipo",
            "descripcion",
            "fecha_programada",
            "fecha_proxima",
            "fecha_completada",
            "estado",
            "resultado",
            "observaciones_privadas",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "usuario",
            "created_at",
            "updated_at",
        ]

class SolicitudComercialSerializer(serializers.ModelSerializer):
    codigo_cliente = serializers.IntegerField(
        source="cuenta_comercial.codigo_cliente",
        read_only=True,
    )
    requiere_codigo_cliente = serializers.SerializerMethodField()
    class Meta:
        model = SolicitudComercial
        fields = [
            "id",
            "cuenta_comercial",
            "contacto",
            "fecha",
            "descripcion",
            "prioridad",
            "estado",
            "cantidad_unidades",
            "cantidad_kg",
            "fecha_entrega",
            "observaciones",
            "lugar_entrega",
            "tipo_lugar_entrega",
            "departamento_entrega",
            "empresa_transporte",
            "sucursal_entrega",
            "codigo_cliente",
            "requiere_codigo_cliente",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "estado",
            "usuario",
            "created_at",
            "updated_at",
        ]

    def get_requiere_codigo_cliente(self, obj):
        return (
            obj.estado == SolicitudComercial.Estado.CONFIRMADA
            and obj.cuenta_comercial.codigo_cliente is None
        )

    def validate(self, attrs):
        attrs = super().validate(attrs)

        cuenta = attrs.get(
            "cuenta_comercial",
            getattr(self.instance, "cuenta_comercial", None)
        )

        contacto = attrs.get(
            "contacto",
            getattr(self.instance, "contacto", None)
        )

        if contacto:
            if not cuenta or contacto.cuenta_comercial_id != cuenta.id:
                raise serializers.ValidationError({
                    "contacto": (
                        "El contacto no pertenece a la empresa seleccionada."
                    )
                })

            if not contacto.activo:
                raise serializers.ValidationError({
                    "contacto": "El contacto seleccionado está inactivo."
                })

        return attrs
        
class VarianteColorSolicitadaSerializer(serializers.ModelSerializer):
    class Meta:
        model = VarianteColorSolicitada
        fields = [
            "id",
            "especificacion_producto_solicitado",
            "color",
            "cantidad",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class EspecificacionProductoSolicitadoSerializer(serializers.ModelSerializer):
    material_cotizador = serializers.PrimaryKeyRelatedField(
        queryset=MaterialCotizador.objects.filter(activo=True),
        required=False,
        allow_null=True,
    )
    material = serializers.ChoiceField(
        choices=EspecificacionProductoSolicitado.Material.choices,
        required=False,
    )

    variantes_color = VarianteColorSolicitadaSerializer(
        many=True,
        read_only=True,
    )

    cara_impresion = serializers.ChoiceField(
        choices=EspecificacionProductoSolicitado.CaraImpresion.choices,
        required=False,
        allow_null=True,
        allow_blank=True,
    )

    class Meta:
        model = EspecificacionProductoSolicitado
        fields = [
            "id",
            "solicitud_comercial",
            "categoria_producto",
            "material",
            "material_cotizador",
            "apto_alimento",
            "micraje",
            "capas",
            "color_bolsa",
            "impresion",
            "color_impresion",
            "archivo_color_impresion",
            "tipo_impresion_cara_a",
            "tipo_impresion_cara_b",
            "numero_rodillo_cara_a",
            "numero_rodillo_cara_b",
            "denominacion_arte_cara_a",
            "denominacion_arte_cara_b",
            "referencia_diseno",
            "otras_caracteristicas",
            "opacidad",
            "tratamientos_acabados_especiales",
            "posicion_impresion",
            "variantes_color",
            "cara_impresion",
            "colores_cara_a",
            "colores_cara_b",
            "tratamiento_impresion",
            "distancia_impresion_superior",
            "distancia_impresion_inferior",
            "distancia_impresion_izquierda",
            "distancia_impresion_derecha",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        attrs = super().validate(attrs)

        # Cuando Comercial selecciona un material del Cotizador, el backend
        # determina los campos que ya consumen los servicios de viabilidad.
        # Si no se envía material_cotizador, se conserva el comportamiento
        # anterior para productos existentes y clientes API legacy.
        if "material_cotizador" in attrs and attrs["material_cotizador"] is not None:
            material_cotizador = attrs["material_cotizador"]
            if not material_cotizador.tipo_material:
                raise serializers.ValidationError({
                    "material_cotizador": (
                        "El material seleccionado no tiene un tipo de plástico configurado."
                    )
                })
            if material_cotizador.tipo_material not in dict(
                EspecificacionProductoSolicitado.Material.choices
            ):
                raise serializers.ValidationError({
                    "material_cotizador": (
                        "El tipo de plástico del material seleccionado no es válido para Comercial."
                    )
                })
            attrs["material"] = material_cotizador.tipo_material
            attrs["color_bolsa"] = material_cotizador.nombre

        if not attrs.get("material") and self.instance is None:
            raise serializers.ValidationError({
                "material": "Debe seleccionar un tipo de material o un material del Cotizador."
            })

        impresion = attrs.get("impresion", False)
        cara_impresion = attrs.get("cara_impresion")

        if not impresion:
            attrs["cara_impresion"] = ""

        elif not cara_impresion:
            raise serializers.ValidationError({
                "cara_impresion": (
                    "Debe seleccionar la cara de impresión "
                    "cuando el producto tiene impresión."
                )
            })

        return attrs


class EspecificacionBolsaSolicitadaSerializer(serializers.ModelSerializer):
    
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

        # En actualizaciones, recalcular solamente si cambió
        # alguna dimensión o configuración de fuelles.
        if self.instance and not campos_dimensiones.intersection(attrs):
            return attrs

        # Recuperar valores existentes para soportar PATCH.
        valores = {
            campo: getattr(self.instance, campo, None)
            for campo in campos_dimensiones
        } if self.instance else {}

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
        model = EspecificacionBolsaSolicitada
        fields = [
            "id",
            "especificacion_producto_solicitado",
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
        
class EspecificacionBobinaSolicitadaSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_dimensiones_bobina
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError

        fields = (
            "ancho_desdoblado", "largo_desdoblado", "fuelle_izquierdo",
            "fuelle_derecho", "fuelle_superior", "fuelle_inferior",
        )
        values = {field: getattr(self.instance, field, None) for field in fields} if self.instance else {}
        values.update(attrs)
        has_dimensional_input = any(field in attrs for field in fields)
        if values.get("ancho_desdoblado") in (None, "") and not has_dimensional_input:
            return attrs
        try:
            normalizar_y_calcular_dimensiones_bobina(values)
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
        return attrs

    class Meta:
        model = EspecificacionBobinaSolicitada
        fields = [
            "id",
            "configuracion_pelicula",
            "especificacion_producto_solicitado",
            "ancho_doblado",
            "ancho_desdoblado",
            "largo_doblado",
            "largo_desdoblado",
            "fuelle_izquierdo",
            "fuelle_derecho",
            "fuelle_superior",
            "fuelle_inferior",
            "diametro",
            "diametro_nucleo",
            "longitud",
            "tipo_nucleo",
            "peso",
            "otras_caracteristicas",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

class ComunicacionSerializer(serializers.ModelSerializer):

    actividad_comercial_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        write_only=True,
    )

    cotizacion_version_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        write_only=True,
    )

    accion_cotizacion = serializers.ChoiceField(
        choices=[
            ("ninguna", "Ninguna"),
            ("negociar", "Respuesta del cliente relacionada con negociación"),
            ("enviar", "Enviar cotización"),
            ("aceptar", "Aceptar cotización"),
            ("rechazar", "Rechazar cotización"),
            ("cerrar", "Cerrar oportunidad"),
        ],
        required=False,
        default="ninguna",
        write_only=True,
    )

    recordatorio = serializers.BooleanField(required=False, default=False, write_only=True)
    fecha_recordatorio = serializers.DateTimeField(required=False, allow_null=True, write_only=True)

    evidencia = serializers.FileField(required=False, allow_null=True, write_only=True)
    tipo_evidencia = serializers.ChoiceField(
        choices=EvidenciaEnvioCotizacion.TipoEvidencia.choices,
        required=False,
        write_only=True,
    )
    codigo_erp = serializers.CharField(max_length=100, required=False, allow_blank=True, write_only=True)
    anticipo_recibido = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, min_value=0, write_only=True)
    dias_credito = serializers.IntegerField(min_value=0, max_value=32767, required=False, write_only=True)
    referencia_comprobante = serializers.CharField(max_length=200, required=False, allow_blank=True, write_only=True)
    fecha_vencimiento_contrato = serializers.DateField(required=False, allow_null=True, write_only=True)
    documento_cuenta = serializers.PrimaryKeyRelatedField(
        queryset=DocumentoCuentaComercial.objects.filter(activo=True),
        required=False,
        allow_null=True,
        write_only=True,
    )
    motivo_rechazo = serializers.ChoiceField(choices=Comunicacion.MotivoRechazo.choices,required=False,allow_blank=True,)

    class Meta:
        model = Comunicacion
        fields = [
            "id",
            "solicitud_comercial",
            "usuario",
            "tipo",
            "medio",
            "direccion",
            "asunto",
            "contenido",
            "cotizacion_version",
            "evento_oferta",
            "evidencia",
            "tipo_evidencia",
            "codigo_erp",
            "anticipo_recibido",
            "dias_credito",
            "referencia_comprobante",
            "fecha_vencimiento_contrato",
            "documento_cuenta",
            "cotizacion_version_id",
            "actividad_comercial_id",
            "accion_cotizacion",
            "recordatorio",
            "fecha_recordatorio",
            "motivo_rechazo",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "usuario",
            "cotizacion_version",
            "evento_oferta",
            "created_at",
            "updated_at",
        ]

    def validate_evidencia(self, archivo):
        if not archivo:
            return archivo
        if archivo.size > 1572864:
            raise serializers.ValidationError("El comprobante no puede superar 1,5 MB.")
        extension = archivo.name.rsplit(".", 1)[-1].lower() if "." in archivo.name else ""
        if extension not in {"png", "jpg", "jpeg", "webp", "pdf"}:
            raise serializers.ValidationError("Adjunte un archivo PNG, JPG, WEBP o PDF.")
        if archivo.content_type not in {"image/png", "image/jpeg", "image/webp", "application/pdf"}:
            raise serializers.ValidationError("El tipo de contenido del comprobante no está permitido.")
        return archivo

    def validate(self, attrs):
        accion = attrs.get("accion_cotizacion", "ninguna")
        recordatorio = attrs.get("recordatorio", False)
        fecha_recordatorio = attrs.get("fecha_recordatorio")
        if recordatorio:
            if accion != "enviar":
                raise serializers.ValidationError({"recordatorio": "El recordatorio solo se admite al registrar el envío de una cotización."})
            if not fecha_recordatorio:
                raise serializers.ValidationError({"fecha_recordatorio": "Indique la fecha y hora del recordatorio."})
            if fecha_recordatorio <= timezone.now():
                raise serializers.ValidationError({"fecha_recordatorio": "El recordatorio debe programarse para una fecha y hora futuras."})
        elif fecha_recordatorio:
            raise serializers.ValidationError({"fecha_recordatorio": "Active el recordatorio para indicar una fecha y hora."})
        solicitud = attrs.get("solicitud_comercial")
        documento = attrs.get("documento_cuenta")
        if accion == "negociar" and attrs.get("direccion") != Comunicacion.Direccion.ENTRANTE:
            raise serializers.ValidationError({
                "direccion": "Una respuesta de negociación debe ser entrante (Cliente → Ejecutivo)."
            })
        if accion == "aceptar":
            if not attrs.get("codigo_erp", "").strip():
                raise serializers.ValidationError({"codigo_erp": "El código ERP es obligatorio para generar el pedido."})
            if not attrs.get("tipo_evidencia"):
                raise serializers.ValidationError({"tipo_evidencia": "Seleccione el tipo de evidencia de aceptación."})
            version_id = attrs.get("cotizacion_version_id")
            version = CotizacionVersion.objects.filter(pk=version_id).first() if version_id else None
            pedido_previo = bool(
                version and Pedido.objects.filter(cotizacion_id=version.cotizacion_id).exists()
            )
            if version and not pedido_previo and attrs.get("anticipo_recibido", 0) > version.precio_total:
                raise serializers.ValidationError({"anticipo_recibido": "El anticipo no puede superar el total final de la cotización."})
            if documento and solicitud and documento.cuenta_comercial_id != solicitud.cuenta_comercial_id:
                raise serializers.ValidationError({"documento_cuenta": "El documento debe pertenecer al cliente de esta solicitud."})
        elif any(key in attrs for key in (
            "tipo_evidencia", "codigo_erp", "anticipo_recibido", "dias_credito",
            "referencia_comprobante", "fecha_vencimiento_contrato", "documento_cuenta",
        )):
            raise serializers.ValidationError("Los datos de pedido solo se aceptan al registrar la aceptación de una cotización.")

        if accion == "rechazar":
            if not attrs.get("motivo_rechazo"):
                raise serializers.ValidationError({
                    "motivo_rechazo": "Seleccione el motivo del rechazo del cliente."
                })
            if attrs.get("motivo_rechazo") == Comunicacion.MotivoRechazo.SIN_RESPUESTA:
                raise serializers.ValidationError({
                    "motivo_rechazo": "La falta de respuesta se registra como cierre, no como rechazo del cliente."
                })

        elif attrs.get("motivo_rechazo"):
            raise serializers.ValidationError({
                "motivo_rechazo": "El motivo solo se admite al rechazar una cotización."
            })

        return attrs

class CotizacionSerializer (serializers.ModelSerializer):
    class Meta:
        model = Cotizacion
        fields = [
            "id",
            "solicitud_comercial",
            "numero",
            "fecha_emision",
            "fecha_vencimiento",
            "estado",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

class CotizacionDetalleSerializer(serializers.ModelSerializer):

    precio_por_kg = serializers.SerializerMethodField()

    def get_precio_por_kg(self, obj):
        from apps.comercial.services.cotizacion_service import (
            calcular_precio_por_kg,
        )

        valor = calcular_precio_por_kg(
            importe_total=obj.precio_total,
            peso_total=obj.peso_kg,
        )

        return str(valor) if valor is not None else None
    
    def validate(self, attrs):
        especificacion = attrs.get(
            "especificacion_producto_solicitado_version",
            getattr(
                self.instance,
                "especificacion_producto_solicitado_version",
                None,
            ),
        )

        producto = attrs.get(
            "producto_version",
            getattr(self.instance, "producto_version", None),
        )

        # Every line points to exactly one technical identity.
        if (especificacion is None) == (producto is None):
            raise serializers.ValidationError(
                "Debe asociarse exactamente una versión de especificación "
                "o una versión de producto."
            )

        cotizacion_version = attrs.get(
            "cotizacion_version",
            getattr(self.instance, "cotizacion_version", None),
        )

        # Solo se puede modificar una cotización en borrador
        if (
            cotizacion_version
            and cotizacion_version.estado
            != CotizacionVersion.Estado.BORRADOR
        ):
            raise serializers.ValidationError({
                "cotizacion_version":
                    "No se pueden modificar los detalles de una "
                    "cotización que ya salió de borrador."
            })

        # Validación de cantidad
        cantidad = attrs.get(
            "cantidad",
            getattr(self.instance, "cantidad", None),
        )

        if cantidad is not None and cantidad <= 0:
            raise serializers.ValidationError({
                "cantidad": "La cantidad debe ser mayor que cero."
            })

        # Validación de precio de lista
        precio_lista = attrs.get(
            "precio_lista",
            getattr(self.instance, "precio_lista", None),
        )

        if precio_lista is not None and precio_lista < 0:
            raise serializers.ValidationError({
                "precio_lista": "El precio de lista no puede ser negativo."
            })

        # Validación del descuento
        descuento = attrs.get(
            "descuento_porcentaje",
            getattr(self.instance, "descuento_porcentaje", 0),
        )

        if descuento < 0 or descuento > 100:
            raise serializers.ValidationError({
                "descuento_porcentaje":
                    "El descuento debe estar entre 0% y 100%."
            })

        # Validación de pertenencia de la especificación
        if especificacion is not None:

            if (
                cotizacion_version
                and especificacion.especificacion_producto_solicitado.solicitud_comercial_id
                != cotizacion_version.cotizacion.solicitud_comercial_id
            ):
                raise serializers.ValidationError({
                    "especificacion_producto_solicitado_version":
                        "La versión no pertenece a la solicitud "
                        "de la cotización."
                })

            from apps.comercial.services.cotizacion_service import (
                _validar_version_para_cotizar,
            )

            _, error = _validar_version_para_cotizar(especificacion)

            if error:
                raise serializers.ValidationError({
                    "especificacion_producto_solicitado_version": error
                })

        return attrs

    class Meta:
        model = CotizacionDetalle

        fields = [
            "id",
            "cotizacion_version",
            "especificacion_producto_solicitado_version",
            "producto_version",
            "cantidad",
            "costo_estimado",
            "precio_lista",
            "descuento_porcentaje",
            "precio_unitario",
            "precio_total",
            "unidad_comercial",
            "venta_por",
            "peso_unitario_kg",
            "peso_kg",
            "precio_por_kg",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "precio_unitario",
            "precio_total",
            "precio_por_kg",
            "created_at",
            "updated_at",
        ]
class CotizacionVersionSerializer(serializers.ModelSerializer):
    detalles = CotizacionDetalleSerializer(
        many=True,
        read_only=True,
    )

    precio_promedio_por_kg = serializers.SerializerMethodField()

    def get_precio_promedio_por_kg(self, obj):
        from apps.comercial.services.cotizacion_service import(
            calcular_precio_promedio_por_kg
        )
        valor = calcular_precio_promedio_por_kg(
            obj.detalles.all()
        )
        return str(valor) if valor is not None else None

    class Meta:
        model = CotizacionVersion
        fields = [
            "id",
            "cotizacion",
            "version",
            "moneda",
            "precio_total",
            "precio_promedio_por_kg",
            "estado",
            "venta_por",
            "creado_por",
            "forma_pago",
            "validez_dias",
            "plazo_entrega_dias",
            "tipo_dias",
            "inicio_plazo",
            "fecha_entrega_comprometida",
            "tipo_lugar_entrega",
            "departamento_destino",
            "ciudad_destino",
            "ubicacion_cliente",
            "sucursal_inplaz",
            "observaciones_comerciales",
            "detalles",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "version",
            "precio_total",
            "estado",
            "creado_por",
            "created_at",
            "updated_at",
        ]

    def validate_ubicacion_cliente(self, ubicacion):
        if ubicacion is None:
            return ubicacion
        cotizacion = getattr(self.instance, "cotizacion", None)
        if not cotizacion or (
            ubicacion.cuenta_comercial_id
            != cotizacion.solicitud_comercial.cuenta_comercial_id
        ) or not ubicacion.activo:
            raise serializers.ValidationError(
                "Seleccione una ubicación activa que pertenezca al cliente de la oferta."
            )
        return ubicacion

    def validate(self, attrs):
        cotizacion = attrs.get("cotizacion") or getattr(self.instance, "cotizacion", None)
        if self.instance and cotizacion != self.instance.cotizacion:
            raise serializers.ValidationError({"cotizacion": "Una versión no puede cambiar de cotización."})
        if cotizacion:
            primera_version = cotizacion.versiones.order_by("version", "id").first()
            moneda = attrs.get("moneda", getattr(self.instance, "moneda", None))
            if primera_version and moneda != primera_version.moneda:
                raise serializers.ValidationError({"moneda": f"Las versiones deben conservar la moneda {primera_version.moneda}."})
        if self.instance and self.instance.estado != CotizacionVersion.Estado.BORRADOR and attrs:
            raise serializers.ValidationError("Las versiones enviadas o aceptadas son inmutables.")
        return attrs

    def update(self, instance, validated_data):
        validity_was_sent = "validez_dias" in validated_data
        version = super().update(instance, validated_data)
        if validity_was_sent:
            from datetime import timedelta
            quote = version.cotizacion
            days = version.validez_dias
            quote.fecha_vencimiento = (
                quote.fecha_emision.date() + timedelta(days=days)
                if days is not None
                else None
            )
            quote.save(update_fields=["fecha_vencimiento", "updated_at"])
        return version
        
class PedidoSerializer(serializers.ModelSerializer):
    cliente_nombre = serializers.SerializerMethodField()
    cliente_alias = serializers.CharField(source="cuenta_comercial.alias", read_only=True)
    cotizacion_numero = serializers.CharField(source="cotizacion.numero", read_only=True)
    version_numero = serializers.SerializerMethodField()
    version_cotizacion_vigente = serializers.SerializerMethodField()
    estado_revision_tecnica = serializers.SerializerMethodField()
    puede_confirmar_comercialmente = serializers.SerializerMethodField()
    moneda = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()
    excedente_anticipo = serializers.SerializerMethodField()
    alerta_excedente_anticipo = serializers.SerializerMethodField()
    productos_count = serializers.SerializerMethodField()

    def _version_actual(self, obj):
        if hasattr(obj, "versiones_aceptadas_actuales"):
            return next(iter(obj.versiones_aceptadas_actuales), None)
        return obj.versiones_aceptadas.select_related("cotizacion_version").filter(vigente=True).first()

    def get_version_numero(self, obj):
        version = self._version_actual(obj)
        return version.cotizacion_version.version if version else obj.cotizacion_version.version

    def get_version_cotizacion_vigente(self, obj):
        version = self._version_actual(obj)
        return version.cotizacion_version_id if version else obj.cotizacion_version_id

    def get_estado_revision_tecnica(self, obj):
        version = self._version_actual(obj)
        revision = getattr(version, "revision_tecnica", None) if version else None
        return revision.estado if revision else None
    def get_puede_confirmar_comercialmente(self, obj):
        """Habilita confirmación si no hay no_viables o ya fueron aprobados por Producción."""
        from apps.comercial.services.revision_tecnica_service import (
            _es_producto_nuevo as _requiere_revision_jefe,
            revision_tecnica_pedido_aprobada,
        )

        if obj.estado != Pedido.Estado.BORRADOR:
            return False
        version = self._version_actual(obj)
        if not version:
            return False
        detalles = list(version.detalles.all())
        if not detalles:
            return False
        requiere_revision = any(_requiere_revision_jefe(detalle) for detalle in detalles)
        return not requiere_revision or revision_tecnica_pedido_aprobada(obj)

    def get_moneda(self, obj):
        version = self._version_actual(obj)
        return version.moneda if version else obj.cotizacion_version.moneda

    def get_subtotal(self, obj):
        version = self._version_actual(obj)
        return str(version.precio_total if version else obj.cotizacion_version.precio_total)

    def get_excedente_anticipo(self, obj):
        from decimal import Decimal
        version = self._version_actual(obj)
        total = version.precio_total if version else obj.cotizacion_version.precio_total
        return str(max(obj.anticipo_recibido - total, Decimal("0.00")))

    def get_alerta_excedente_anticipo(self, obj):
        from decimal import Decimal
        version = self._version_actual(obj)
        total = version.precio_total if version else obj.cotizacion_version.precio_total
        return obj.anticipo_recibido > total

    def get_cliente_nombre(self, obj):
        cuenta = obj.cuenta_comercial
        return (
            cuenta.nombre_comercial
            or cuenta.razon_social
            or " ".join(filter(None, [cuenta.nombres, cuenta.apellido_paterno, cuenta.apellido_materno]))
            or cuenta.alias
            or f"Cliente {cuenta.codigo_cliente}"
        )

    def get_productos_count(self, obj):
        version = self._version_actual(obj)
        if version:
            if hasattr(version, "detalles_version"):
                return len(version.detalles_version)
            return version.detalles.count()
        if hasattr(obj, "productos_count"):
            return obj.productos_count
        return len(obj.detalles.all())

    def validate(self, attrs):
        cuenta = attrs.get("cuenta_comercial", getattr(self.instance, "cuenta_comercial", None))
        documento = attrs.get("documento_cuenta", getattr(self.instance, "documento_cuenta", None))
        if documento and cuenta and documento.cuenta_comercial_id != cuenta.id:
            raise serializers.ValidationError({"documento_cuenta": "El documento debe pertenecer al cliente del pedido."})
        return attrs

    class Meta:
        model = Pedido
        fields = [
            "id",
            "cotizacion_version",
            "cotizacion",
            "cuenta_comercial",
            "numero",
            "fecha_pedido",
            "estado",
            "fecha_entrega_comprometida",
            "observaciones",
            "codigo_erp",
            "anticipo_recibido",
            "dias_credito",
            "referencia_comprobante",
            "fecha_vencimiento_contrato",
            "documento_cuenta",
            "cliente_nombre",
            "cliente_alias",
            "cotizacion_numero",
            "version_numero",
            "version_cotizacion_vigente",
            "estado_revision_tecnica",
            "moneda",
            "subtotal",
            "excedente_anticipo",
            "alerta_excedente_anticipo",
            "aprobado_comercialmente_por",
            "fecha_aprobacion_comercial",
            "observaciones_aprobacion_comercial",
            "habilitado_produccion_por",
            "fecha_habilitacion_produccion",
            "observaciones_habilitacion_produccion",
            "productos_count",
            "puede_confirmar_comercialmente",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "cotizacion_version",
            "cotizacion",
            "anticipo_recibido",
            "estado",
            "aprobado_comercialmente_por",
            "fecha_aprobacion_comercial",
            "observaciones_aprobacion_comercial",
            "habilitado_produccion_por",
            "fecha_habilitacion_produccion",
            "observaciones_habilitacion_produccion",
            "created_at",
            "updated_at",
        ]

class CorteAMedidaInputSerializer(serializers.Serializer):
    ancho = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"), allow_null=True)


class PedidoDetalleSerializer(serializers.ModelSerializer):
    es_vigente = serializers.SerializerMethodField()
    es_historico = serializers.SerializerMethodField()
    especificacion_snapshot = serializers.SerializerMethodField()
    peso_unitario_kg = serializers.SerializerMethodField()

    def get_peso_unitario_kg(self, obj):
        """Recupera el peso unitario desde el detalle de la cotización aceptada."""
        if not obj.version_aceptada_id:
            return None
        detalles = obj.version_aceptada.cotizacion_version.detalles.all()
        if obj.especificacion_producto_solicitado_version_id:
            detalle = detalles.filter(
                especificacion_producto_solicitado_version_id=obj.especificacion_producto_solicitado_version_id
            ).first()
        elif obj.producto_version_id:
            detalle = detalles.filter(producto_version_id=obj.producto_version_id).first()
        else:
            detalle = None
        return detalle.peso_unitario_kg if detalle else None

    def get_es_vigente(self, obj):
        return bool(obj.version_aceptada_id and obj.version_aceptada.vigente)

    def get_es_historico(self, obj):
        return bool(obj.version_aceptada_id and not obj.version_aceptada.vigente)

    
    def get_especificacion_snapshot(self, obj):
        evaluaciones = list(obj.evaluaciones_tecnicas.all())

        if evaluaciones and evaluaciones[0].especificacion_snapshot:
            return evaluaciones[0].especificacion_snapshot

        from apps.comercial.services.revision_tecnica_service import (
            crear_snapshot_tecnico_detalle,
        )

        return crear_snapshot_tecnico_detalle(obj)


    def validate(self, attrs):
        if self.instance and self.instance.version_aceptada_id:
            raise serializers.ValidationError(
                "Los detalles de una versión aceptada son inmutables; gestione cambios mediante una nueva versión de cotización."
            )
        especificacion = attrs.get(
            "especificacion_producto_solicitado_version",
            getattr(self.instance, "especificacion_producto_solicitado_version", None),
        )
        producto = attrs.get("producto_version", getattr(self.instance, "producto_version", None))
        if especificacion is None and producto is None:
            raise serializers.ValidationError("Debe asociarse una versión de especificación o una versión de producto.")
        pedido = attrs.get("pedido", getattr(self.instance, "pedido", None))
        if pedido:
            cotizacion_version = pedido.cotizacion_version
            if cotizacion_version.estado != "aceptada":
                raise serializers.ValidationError({"pedido": "El detalle debe corresponder a una cotización aceptada."})
            detalle_valido = cotizacion_version.detalles.filter(
                especificacion_producto_solicitado_version=especificacion,
                producto_version=producto,
            ).exists()
            if not detalle_valido:
                raise serializers.ValidationError("El detalle debe conservar los vínculos del detalle cotizado y aceptado.")
        if self.instance and self.instance.ordenes_produccion.exists():
            if (
                especificacion != self.instance.especificacion_producto_solicitado_version
                or producto != self.instance.producto_version
            ):
                raise serializers.ValidationError("No se pueden cambiar los vínculos de un detalle que ya tiene producción asociada.")
        return attrs

    class Meta:
        model = PedidoDetalle
        fields = [
            "id",
            "pedido",
            "version_aceptada",
            "es_vigente",
            "es_historico",
            "especificacion_snapshot",
            "especificacion_producto_solicitado_version",
            "producto_version",
            "cantidad",
            "unidad_comercial",
            "venta_por",
            "numero_registro_lote",
            "lote",
            "peso_kg",
            "peso_unitario_kg",
            "ancho_corte",
            "precio_unitario",
            "precio_total",
            "fecha_entrega_comprometida",
            "observaciones",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "version_aceptada",
            "numero_registro_lote",
            "lote",
            "peso_unitario_kg",
            "es_vigente",
            "es_historico",
            "created_at",
            "updated_at",
        ]
