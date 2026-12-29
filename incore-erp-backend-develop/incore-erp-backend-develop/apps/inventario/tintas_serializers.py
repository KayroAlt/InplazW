from decimal import Decimal

from rest_framework import serializers

from apps.inventario.models import DevolucionTintas, MovimientoInventario, PedidoTintas, Pintura
from apps.inventario.mezclado_serializers import _usuario
from apps.inventario.services import tintas_service as svc

MINIMO = Decimal("0.01")


class CantidadField(serializers.DecimalField):
    def __init__(self, **kwargs):
        super().__init__(**{"max_digits": 10, "decimal_places": 2, "min_value": MINIMO, **kwargs})


class TextoField(serializers.CharField):
    def __init__(self, **kwargs):
        super().__init__(**{"max_length": 255, "required": False, "allow_blank": True, "default": "", **kwargs})


class ArticuloField(serializers.Field):
    """«tinta-3» o «solvente-5»."""

    def to_internal_value(self, data):
        tipo, _, pk = str(data).partition("-")
        modelo = svc.MODELOS.get(tipo)
        articulo = modelo.objects.filter(pk=pk).first() if modelo and pk.isdecimal() else None
        if articulo is None:
            raise serializers.ValidationError("Ese artículo no existe.")
        return articulo

    def to_representation(self, value):
        return svc.clave_de(value)


class ArticuloEntradaSerializer(serializers.Serializer):
    """`clase`: tipo de tinta (texto libre) o alcohol, solvente o acetato."""

    tipo = serializers.ChoiceField(choices=list(svc.MODELOS))
    codigo = serializers.CharField(max_length=50, required=False, allow_blank=True)
    nombre = serializers.CharField(max_length=150)
    color = serializers.CharField(max_length=100, required=False, allow_blank=True)
    clase = serializers.CharField(max_length=100, required=False, allow_blank=True)
    proveedor = serializers.CharField(max_length=150, required=False, allow_blank=True)
    activo = serializers.BooleanField(required=False)
    saldo = CantidadField(required=False, min_value=0)


class ArticuloEdicionSerializer(ArticuloEntradaSerializer):
    # El tipo no cambia y el saldo se mueve con un ingreso o un ajuste.
    tipo = None
    saldo = None


class IngresoSerializer(serializers.Serializer):
    cantidad = CantidadField()
    observaciones = TextoField()


class AjusteSerializer(serializers.Serializer):
    contado = CantidadField(min_value=0)
    motivo = serializers.CharField(max_length=255)


class LineaPedidoSerializer(serializers.Serializer):
    camara = serializers.IntegerField(min_value=1, max_value=6)
    articulo = ArticuloField()
    cantidad = CantidadField()


class PedidoEntradaSerializer(serializers.Serializer):
    operacion = serializers.IntegerField()
    lineas = LineaPedidoSerializer(many=True, allow_empty=False)
    observaciones = TextoField()


class LineaCantidadSerializer(serializers.Serializer):
    linea = serializers.IntegerField()
    cantidad = CantidadField(min_value=0)


class CantidadesSerializer(serializers.Serializer):
    """Entrega o recepción: una cantidad por línea del pedido."""

    lineas = LineaCantidadSerializer(many=True, allow_empty=False)
    motivo = TextoField()


class RecepcionSerializer(CantidadesSerializer):
    # Líneas que el operador ya había contado en el peso inicial de su cámara.
    incluidas = serializers.ListField(child=serializers.IntegerField(), max_length=50, required=False, default=list)


class DevolucionEntradaSerializer(serializers.Serializer):
    operacion = serializers.IntegerField()
    articulo = ArticuloField()
    cantidad = CantidadField()
    motivo = serializers.CharField(max_length=255)


class DevolucionRecepcionSerializer(serializers.Serializer):
    recibida = CantidadField(min_value=0)
    motivo = TextoField()


# ------------------------------------------------------------------ lectura

def _ref(articulo) -> dict:
    return {
        "clave": svc.clave_de(articulo), "tipo": svc.tipo_de(articulo), "codigo": articulo.codigo, "nombre": articulo.nombre,
        "unidad": articulo.unidad_medida,
    }


def articulo_json(articulo, inventario, otros: Decimal = Decimal("0")) -> dict:
    tinta = isinstance(articulo, Pintura)
    return {
        **_ref(articulo),
        "color": articulo.color if tinta else "",
        "clase": articulo.tipo,
        "clase_label": articulo.tipo if tinta else articulo.get_tipo_display(),
        "proveedor": articulo.proveedor,
        "activo": articulo.activo,
        "saldo": str(inventario.cantidad if inventario else Decimal("0.00")),
        # En otro almacén: no se entrega desde aquí.
        "en_otro_almacen": str(otros),
    }


def _trabajo(operacion) -> dict:
    orden = operacion.orden_ruta.orden_produccion
    return {"operacion": operacion.id, "orden_produccion": {"id": orden.id, "numero": orden.numero}, "maquina": operacion.equipo.codigo}


def _texto(valor) -> str | None:
    return None if valor is None else str(valor)


def pedido_json(p: PedidoTintas) -> dict:
    return {
        "id": p.id,
        "numero": p.numero,
        "estado": p.estado,
        "estado_label": p.get_estado_display(),
        **_trabajo(p.produccion_operacion),
        "observaciones": p.observaciones,
        "pedido_por": _usuario(p.pedido_por),
        "pedido_en": p.pedido_en,
        "entregado_por": _usuario(p.entregado_por),
        "entregado_en": p.entregado_en,
        "motivo_entrega": p.motivo_entrega,
        "recibido_por": _usuario(p.recibido_por),
        "recibido_en": p.recibido_en,
        "motivo_recepcion": p.motivo_recepcion,
        "motivo_anulacion": p.motivo_anulacion,
        "lineas": [
            {
                "id": l.id, "camara": l.camara, "articulo": _ref(l.articulo),
                "pedida": str(l.pedida), "entregada": _texto(l.entregada), "recibida": _texto(l.recibida),
            }
            for l in p.lineas.all()
        ],
    }


def devolucion_json(d: DevolucionTintas) -> dict:
    return {
        "id": d.id,
        "numero": d.numero,
        "estado": d.estado,
        "estado_label": d.get_estado_display(),
        **_trabajo(d.produccion_operacion),
        "articulo": _ref(d.articulo),
        "cantidad": str(d.cantidad),
        "recibida": _texto(d.recibida),
        "motivo": d.motivo,
        "nota_cierre": d.nota_cierre,
        "emitida_por": _usuario(d.emitida_por),
        "emitida_en": d.emitida_en,
    }


def en_area_json(fila: dict) -> dict:
    return {"articulo": _ref(fila["articulo"]), **{c: str(fila[c]) for c in ("recibida", "devuelta", "por_devolver", "sugerida")}}


def movimiento_json(m: MovimientoInventario) -> dict:
    orden = m.produccion_operacion and m.produccion_operacion.orden_ruta.orden_produccion
    return {
        "id": m.id,
        "fecha": m.fecha,
        "articulo": _ref(m.inventario.pintura or m.inventario.disolvente),
        "motivo": m.motivo,
        "observaciones": m.observaciones,
        "orden": orden.numero if orden else None,
        # Negativo en las salidas.
        "cantidad": str(-m.cantidad if m.tipo_movimiento == "salida" else m.cantidad),
        "usuario": _usuario(m.usuario),
    }
