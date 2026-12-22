from decimal import Decimal

from django.db import migrations

UNIDADES_KG = {"kg", "kgs", "kilo", "kilos", "kilogramo", "kilogramos"}


def _kg(filas):
    """Suma en kg; None si algún registro está en unidades y no tiene peso."""
    total = Decimal("0")
    for cantidad, unidad, peso in filas:
        if peso is None and (unidad or "").strip().lower() not in UNIDADES_KG:
            return None
        total += cantidad if peso is None else peso
    return total


def crear_saldos_de_apertura(apps, schema_editor):
    """
    Los ID que ya pasaron de una etapa a otra antes del WIP no tienen entregas. Se registra
    como recibido lo que la etapa anterior produjo conforme, para que su kardex cuadre.

    Una etapa todavía pendiente no se toca: su material queda listo para entregar.
    """
    Operacion = apps.get_model("produccion", "ProduccionOperacion")
    Entrega = apps.get_model("produccion", "EntregaProduccion")
    Secuencia = apps.get_model("produccion", "SecuenciaOrdenProduccion")
    numero = 0
    anterior = None
    operaciones = (
        Operacion.objects.exclude(estado="cancelada").exclude(orden_ruta__estado="cancelada")
        .order_by("orden_ruta_id", "numero_operacion")
    )
    for operacion in operaciones:
        origen = anterior if anterior and anterior.orden_ruta_id == operacion.orden_ruta_id else None
        anterior = operacion
        if origen is None or operacion.estado not in ("en_proceso", "completada"):
            continue
        producido = _kg(origen.resultados_produccion.values_list("cantidad", "unidad_medida", "peso_obtenido"))
        no_conforme = _kg(
            (cantidad, unidad, None) for cantidad, unidad in
            origen.mermas.filter(clasificacion="producto_no_conforme").values_list("cantidad", "unidad_medida")
        )
        if producido is None or no_conforme is None or producido <= no_conforme:
            continue
        numero += 1
        kg = producido - no_conforme
        fecha = operacion.fecha_inicio_real or operacion.created_at
        Entrega.objects.create(
            numero=f"WIP-{numero:05d}", operacion_origen=origen, operacion_destino=operacion, kg=kg,
            kg_recibidos=kg, estado="recibida", entregada_en=fecha, cerrada_en=fecha, es_apertura=True,
        )
    if numero:
        Secuencia.objects.update_or_create(clave="entrega_wip", defaults={"ultimo_numero": numero})


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0034_entrega_produccion"),
    ]

    operations = [
        migrations.RunPython(crear_saldos_de_apertura, migrations.RunPython.noop),
    ]
