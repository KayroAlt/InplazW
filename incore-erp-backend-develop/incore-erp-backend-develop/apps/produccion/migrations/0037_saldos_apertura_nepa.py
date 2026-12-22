from decimal import Decimal

from django.db import migrations

UNIDADES_KG = {"kg", "kgs", "kilo", "kilos", "kilogramo", "kilogramos"}
CENTESIMA = Decimal("0.01")


def _kg(filas, kg_por_unidad):
    """Suma en kg; None si algún registro está en unidades y no hay peso para convertirlo."""
    total = Decimal("0")
    for cantidad, unidad, peso in filas:
        if peso is None:
            if (unidad or "").strip().lower() in UNIDADES_KG:
                peso = cantidad
            elif kg_por_unidad is None:
                return None
            else:
                peso = (cantidad * kg_por_unidad).quantize(CENTESIMA)
        total += peso
    return total


def crear_saldos_de_apertura(apps, schema_editor):
    """
    Los ID completados antes de la NEPA ya contaban como terminados. Se registra como aceptado
    por Almacenes lo que produjo conforme su última etapa, para que sigan así.

    Los ID en proceso no se tocan: su producto queda listo para entregar.
    """
    Orden = apps.get_model("produccion", "OrdenProduccion")
    Operacion = apps.get_model("produccion", "ProduccionOperacion")
    Entrega = apps.get_model("produccion", "EntregaProduccion")
    Secuencia = apps.get_model("produccion", "SecuenciaOrdenProduccion")
    numero = 0
    for orden in Orden.objects.filter(estado="completada").select_related("pedido_detalle").order_by("id"):
        ultima = (
            Operacion.objects.filter(orden_ruta__orden_produccion=orden)
            .exclude(estado="cancelada").exclude(orden_ruta__estado="cancelada")
            .order_by("-orden_ruta_id", "-numero_operacion").first()
        )
        if ultima is None:
            continue
        detalle = orden.pedido_detalle
        ratio = detalle.peso_kg / detalle.cantidad if detalle and detalle.peso_kg and detalle.cantidad else None
        producido = _kg(ultima.resultados_produccion.values_list("cantidad", "unidad_medida", "peso_obtenido"), ratio)
        no_conforme = _kg(
            (
                (cantidad, unidad, None) for cantidad, unidad in
                ultima.mermas.filter(clasificacion="producto_no_conforme").values_list("cantidad", "unidad_medida")
            ),
            ratio,
        )
        if producido is None or no_conforme is None or producido <= no_conforme:
            continue
        numero += 1
        kg = producido - no_conforme
        fecha = ultima.fecha_fin_real or orden.updated_at
        Entrega.objects.create(
            numero=f"NEPA-{numero:05d}", operacion_origen=ultima, kg=kg, kg_recibidos=kg,
            estado="recibida", entregada_en=fecha, cerrada_en=fecha, es_apertura=True,
        )
    if numero:
        Secuencia.objects.update_or_create(clave="entrega_nepa", defaults={"ultimo_numero": numero})


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0036_nepa"),
    ]

    operations = [
        migrations.RunPython(crear_saldos_de_apertura, migrations.RunPython.noop),
    ]
