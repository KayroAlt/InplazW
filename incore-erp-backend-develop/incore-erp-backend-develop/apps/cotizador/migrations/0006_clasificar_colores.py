"""Clasifica el catálogo inicial: las filas con nombre de color son de baja (PEBD).

Solo completa datos vacíos; no cambia costos ni lo que ya se clasificó a mano.
"""
from django.db import migrations

COLORES_BAJA = [
    "Amarillo", "Azul", "Blanco", "Celeste", "Naranja", "Negro", "Rojo",
    "Rosado andino", "Rosado BB", "Verde bandera", "Verde lechuga", "Cristal",
    "Verde coca", "Lila", "Plateado", "Vino", "Fosforescente", "Café", "Plomo",
]
OTROS = [
    ("Negro alta", "COLOR", "PEAD"),
    ("Alta", "ESPECIAL", "PEAD"),
    ("PP", "ESPECIAL", "PP"),
    ("BOPP", "ESPECIAL", "BOPP"),
]


def clasificar(apps, schema_editor):
    Material = apps.get_model("cotizador", "MaterialCotizador")
    if not Material.objects.filter(nombre__iexact="Verde lechuga").exists():
        Material.objects.filter(nombre="Verde lechiga").update(nombre="Verde lechuga")
    for nombre, categoria, tipo in [(c, "COLOR", "PEBD") for c in COLORES_BAJA] + OTROS:
        filas = Material.objects.filter(nombre=nombre)
        filas.filter(categoria="").update(categoria=categoria)
        filas.filter(tipo_material="").update(tipo_material=tipo)


class Migration(migrations.Migration):

    dependencies = [("cotizador", "0005_calculocotizador_costo_impresion_por_kg_and_more")]

    operations = [migrations.RunPython(clasificar, migrations.RunPython.noop)]
