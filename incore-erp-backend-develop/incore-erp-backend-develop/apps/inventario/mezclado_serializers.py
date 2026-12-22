from decimal import Decimal

from rest_framework import serializers

from apps.inventario.models import MateriaPrima, Mezcla, OrdenMezclado, Preparada
from apps.inventario.services import mezclado_service as svc
from apps.produccion.models import OrdenProduccion

KG_MINIMO = Decimal("0.001")


def _usuario(usuario):
    return (usuario.get_full_name() or usuario.username) if usuario else None


class KgField(serializers.DecimalField):
    def __init__(self, **kwargs):
        super().__init__(max_digits=12, decimal_places=3, min_value=KG_MINIMO, **kwargs)


class ConCostosMixin:
    """Oculta los importes a quien no puede verlos."""

    @property
    def ve_costos(self):
        return self.context.get("ve_costos", False)


class MateriaPrimaMezcladoSerializer(ConCostosMixin, serializers.ModelSerializer):
    class Meta:
        model = MateriaPrima
        fields = [
            "id", "codigo", "nombre", "descripcion", "categoria", "subcategoria", "color", "marca", "proveedor",
            "unidad_medida", "unidad_compra", "unidad_venta", "granel", "cantidad_referencia",
            "inventario_minimo", "inventario_maximo", "activo", "costo_kg",
        ]
        read_only_fields = ["costo_kg"]
        extra_kwargs = {
            "unidad_medida": {"required": False, "default": "kg"},
            "cantidad_referencia": {"min_value": 0},
            "inventario_minimo": {"min_value": 0},
            "inventario_maximo": {"min_value": 0},
        }

    def validate_codigo(self, valor):
        otras = MateriaPrima.objects.filter(codigo__iexact=valor)
        if self.instance:
            otras = otras.exclude(pk=self.instance.pk)
        if otras.exists():
            raise serializers.ValidationError("Ya existe una materia prima con ese código.")
        return valor

    def to_representation(self, instance):
        datos = super().to_representation(instance)
        datos["tipo"] = svc.tipo_categoria(instance.categoria)
        if not self.ve_costos:
            datos["costo_kg"] = None
        return datos


class CostoSerializer(serializers.Serializer):
    costo_kg = serializers.DecimalField(max_digits=12, decimal_places=4, min_value=0, allow_null=True)


class ImportarSerializer(serializers.Serializer):
    archivo = serializers.FileField()
    simular = serializers.BooleanField(default=True)


class ComponenteEntradaSerializer(serializers.Serializer):
    materia_prima = serializers.PrimaryKeyRelatedField(queryset=MateriaPrima.objects.all())
    porcentaje = serializers.DecimalField(max_digits=6, decimal_places=3, min_value=KG_MINIMO, max_value=100)


class MezclaEntradaSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=150)
    activo = serializers.BooleanField(required=False)
    componentes = ComponenteEntradaSerializer(many=True)


class NecesidadEntradaSerializer(serializers.Serializer):
    orden_produccion = serializers.PrimaryKeyRelatedField(queryset=OrdenProduccion.objects.all())
    mezcla = serializers.PrimaryKeyRelatedField(queryset=Mezcla.objects.all())


class LineaOrdenSerializer(serializers.Serializer):
    mezcla = serializers.PrimaryKeyRelatedField(queryset=Mezcla.objects.all())
    kg = KgField()
    observaciones = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class CrearOrdenesSerializer(serializers.Serializer):
    fecha = serializers.DateField()
    lineas = LineaOrdenSerializer(many=True, allow_empty=False)


class MotivoSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=255)


class AlistarSerializer(serializers.Serializer):
    material = serializers.IntegerField()
    listo = serializers.BooleanField()


class FinalizarSerializer(serializers.Serializer):
    kg_reales = KgField()
    observaciones = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class SalidaSerializer(serializers.Serializer):
    orden_produccion = serializers.PrimaryKeyRelatedField(queryset=OrdenProduccion.objects.all())
    kg = KgField()
    observaciones = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


# ------------------------------------------------------------------ lectura

def mezcla_json(mezcla: Mezcla, ve_costos: bool, saldo=None, usos=None) -> dict:
    componentes = list(mezcla.componentes.all())
    costos = [c.materia_prima.costo_kg for c in componentes]
    costo = None
    if ve_costos and componentes and None not in costos:
        costo = sum(c.porcentaje * k for c, k in zip(componentes, costos)) / svc.CIEN
    return {
        "id": mezcla.id,
        "codigo": mezcla.codigo,
        "nombre": mezcla.nombre,
        "nombre_completo": svc.nombre_completo(mezcla.nombre, componentes),
        "activo": mezcla.activo,
        "version": mezcla.version,
        "sin_categoria": [c.materia_prima.nombre for c in componentes if svc.tipo_categoria(c.materia_prima.categoria) is None],
        "componentes": [
            {
                "materia_prima": c.materia_prima_id,
                "codigo": c.materia_prima.codigo,
                "nombre": c.materia_prima.nombre,
                "porcentaje": str(c.porcentaje),
                "costo_kg": str(k) if ve_costos and k is not None else None,
            }
            for c, k in zip(componentes, costos)
        ],
        "costo_kg": svc._texto(costo, "0.0001"),
        "kg_disponibles": svc.texto_kg(saldo or svc.CERO),
        "usos": (usos or {}).get("usos", 0),
        "kg_preparados": svc.texto_kg((usos or {}).get("kg") or svc.CERO),
    }


def orden_json(orden: OrdenMezclado, ve_costos: bool) -> dict:
    materiales = list(orden.materiales.all())
    preparadas = list(orden.preparadas.all())
    porcentajes = [m.porcentaje for m in materiales]
    cargas = []
    totales = [svc.CERO] * len(materiales)
    for p in preparadas:
        kilos = svc.repartir(p.kg_previstos, porcentajes)
        totales = [t + k for t, k in zip(totales, kilos)]
        cargas.append({
            "id": p.id,
            "numero": p.numero,
            "codigo": f"{orden.numero}-{p.numero}",
            "estado": p.estado,
            "kg_previstos": svc.texto_kg(p.kg_previstos),
            "kg_reales": svc.texto_kg(p.kg_reales),
            "diferencia": svc.texto_kg(p.kg_reales - p.kg_previstos) if p.kg_reales is not None else None,
            "kg_materiales": [svc.texto_kg(k) for k in kilos],
            "alistados": [m.id for m in p.alistados.all()],
            "observaciones": p.observaciones,
            "finalizada_por": _usuario(p.finalizada_por),
            "finalizada_en": p.finalizada_en,
        })
    estados = {p.estado for p in preparadas}
    pendiente = Preparada.Estado.PENDIENTE in estados
    finalizada = Preparada.Estado.FINALIZADA in estados
    estado = ("parcial" if finalizada else "programada") if pendiente else ("ejecutada" if finalizada else "anulada")
    return {
        "id": orden.id,
        "numero": orden.numero,
        "mezcla": {"id": orden.mezcla_id, "codigo": orden.mezcla.codigo, "nombre_completo": orden.mezcla_nombre},
        "estado": estado,
        "kg_previstos": svc.texto_kg(orden.kg_previstos),
        "kg_reales": svc.texto_kg(sum((p.kg_reales or svc.CERO for p in preparadas), svc.CERO)),
        "fecha_programada": orden.fecha_programada,
        "creado_en": orden.created_at,
        "creado_por": _usuario(orden.creado_por),
        "observaciones": orden.observaciones,
        "motivo_anulacion": orden.motivo_anulacion,
        "materiales": [
            {
                "id": m.id,
                "codigo": m.materia_prima.codigo,
                "nombre": m.materia_prima.nombre,
                "color": m.materia_prima.color,
                "porcentaje": str(m.porcentaje),
                "kg": svc.texto_kg(t),
                "costo_kg": str(m.costo_kg) if ve_costos and m.costo_kg is not None else None,
            }
            for m, t in zip(materiales, totales)
        ],
        "preparadas": cargas,
    }


def movimiento_json(fila: dict, ve_costos: bool) -> dict:
    m = fila["movimiento"]
    importe, saldo_bs = (fila["importe"], fila["saldo_bs"]) if ve_costos else (None, None)
    return {
        "id": m.id,
        "fecha": m.fecha,
        "mezcla": {"id": m.mezcla_id, "codigo": m.mezcla.codigo, "nombre": m.mezcla.nombre},
        "tipo": m.tipo,
        "tipo_label": m.get_tipo_display(),
        "referencia": m.referencia,
        "orden_produccion": m.orden_produccion and {"id": m.orden_produccion_id, "numero": m.orden_produccion.numero},
        "kg": svc.texto_kg(fila["signo"] * m.kg),
        "costo_kg": svc._texto(None if importe is None else importe / m.kg, "0.0001"),
        "importe_bs": svc._texto(None if importe is None else fila["signo"] * importe, "0.01"),
        "saldo_kg": svc.texto_kg(fila["saldo_kg"]),
        "saldo_bs": svc._texto(saldo_bs, "0.01"),
        "anulada": fila["anulada"],
        "usuario": _usuario(m.usuario),
        "observaciones": m.observaciones,
    }
