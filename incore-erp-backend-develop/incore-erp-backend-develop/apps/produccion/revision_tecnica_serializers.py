from django.forms.models import model_to_dict
from rest_framework import serializers

from apps.comercial.models import RevisionTecnicaOferta, RevisionTecnicaProducto


def _modelo_dict(instance, exclude=()):
    if instance is None:
        return None
    data = model_to_dict(instance, exclude=list(exclude))
    for field in instance._meta.concrete_fields:
        if field.name in exclude or field.attname in exclude:
            continue
        value = getattr(instance, field.attname)
        if hasattr(value, "isoformat"):
            data[field.name] = value.isoformat()
    return data


class RevisionTecnicaProductoSerializer(serializers.ModelSerializer):
    producto = serializers.SerializerMethodField()

    class Meta:
        model = RevisionTecnicaProducto
        fields = [
            "id", "revision", "cotizacion_detalle", "pedido_detalle", "producto", "estado",
            "observacion_tecnica", "evaluador", "fecha_evaluacion", "created_at",
        ]
        read_only_fields = fields

    def get_producto(self, obj):
        if obj.especificacion_snapshot:
            return obj.especificacion_snapshot
        detalle = obj.cotizacion_detalle or obj.pedido_detalle
        producto_version = detalle.producto_version
        producto = producto_version.producto if producto_version else None
        especificacion = detalle.especificacion_producto_solicitado_version
        if producto_version and producto:
            return {
                "tipo": "catalogo",
                "codigo": producto.codigo,
                "nombre": producto.nombre,
                "descripcion": producto.descripcion,
                "unidad_medida": producto.unidad_medida,
                "estado_homologacion": producto.estado_homologacion,
                "numero_homologacion": producto.numero_homologacion,
                "version": _modelo_dict(producto_version, exclude=("producto",)),
                "especificacion_bolsa": _modelo_dict(
                    getattr(producto_version, "especificacion_bolsa", None),
                    exclude=("producto_version",),
                ),
                "especificacion_bobina": _modelo_dict(
                    getattr(producto_version, "especificacion_bobina", None),
                    exclude=("producto_version",),
                ),
            }
        if especificacion:
            bolsa = especificacion.especificacion_bolsa_version.first()
            bobina = especificacion.especificacion_bobina_version.first()
            return {
                "tipo": "solicitado",
                "codigo": None,
                "nombre": especificacion.categoria_producto.nombre,
                "descripcion": "Especificación solicitada por el cliente",
                "version": _modelo_dict(especificacion, exclude=("especificacion_producto_solicitado", "usuario")),
                "especificacion_bolsa": _modelo_dict(bolsa, exclude=("especificacion_producto_version",)),
                "especificacion_bobina": _modelo_dict(bobina, exclude=("especificacion_producto_version",)),
            }
        return {"tipo": "sin_referencia", "codigo": None, "nombre": "Producto no disponible"}


class RevisionTecnicaOfertaSerializer(serializers.ModelSerializer):
    pedido = serializers.SerializerMethodField()
    cotizacion = serializers.SerializerMethodField()
    version_aceptada = serializers.SerializerMethodField()
    productos = RevisionTecnicaProductoSerializer(many=True, read_only=True)

    class Meta:
        model = RevisionTecnicaOferta
        fields = [
            "id", "cotizacion_version", "pedido_version_aceptada", "pedido", "cotizacion", "version_aceptada",
            "estado", "responsable_produccion", "observacion_general",
            "fecha_inicio", "fecha_finalizacion", "created_at", "updated_at",
            "productos",
        ]
        read_only_fields = fields

    def get_pedido(self, obj):
        if not obj.pedido_version_aceptada_id:
            return None
        pedido = obj.pedido_version_aceptada.pedido
        cuenta = pedido.cuenta_comercial
        cliente = (
            cuenta.nombre_comercial or cuenta.razon_social
            or " ".join(filter(None, [cuenta.nombres, cuenta.apellido_paterno, cuenta.apellido_materno]))
            or cuenta.alias or f"Cliente {cuenta.codigo_cliente}"
        )
        return {"id": pedido.id, "numero": pedido.numero, "estado": pedido.estado, "cliente": cliente}

    def get_version_aceptada(self, obj):
        if not obj.pedido_version_aceptada_id:
            return None
        registro = obj.pedido_version_aceptada
        version = registro.cotizacion_version
        comunicacion = registro.comunicacion_aceptacion
        return {
            "id": version.id,
            "cotizacion": version.cotizacion.numero,
            "numero": version.version,
            "fecha_aceptacion": comunicacion.created_at if comunicacion else None,
            "moneda": registro.moneda,
            "precio_total": str(registro.precio_total),
            "vigente": registro.vigente,
        }

    def get_cotizacion(self, obj):
        version = obj.cotizacion_version or (obj.pedido_version_aceptada.cotizacion_version if obj.pedido_version_aceptada_id else None)
        if not version:
            return None
        cuenta = version.cotizacion.solicitud_comercial.cuenta_comercial
        cliente = (cuenta.nombre_comercial or cuenta.razon_social
                   or " ".join(filter(None, [cuenta.nombres, cuenta.apellido_paterno, cuenta.apellido_materno]))
                   or cuenta.alias or f"Cliente {cuenta.codigo_cliente}")
        return {"id": version.cotizacion_id, "numero": version.cotizacion.numero,
                "version_id": version.id, "version": version.version, "cliente": cliente,
                "moneda": version.moneda, "precio_total": str(version.precio_total),
                "estado": version.estado}
