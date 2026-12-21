from decimal import Decimal

from django.conf import settings
from django.db import migrations, models
import django.core.validators
import django.db.models.deletion


MATERIALES = [
    ("Amarillo", "25.60"), ("Azul", "25.25"), ("Blanco", "26.49"),
    ("Celeste", "25.45"), ("Naranja", "28.70"), ("Negro", "22.38"),
    ("Rojo", "26.24"), ("Rosado andino", "26.68"), ("Rosado BB", "25.91"),
    ("Verde bandera", "25.65"), ("Verde lechiga", "26.14"),
    ("Cristal", "24.72"), ("Verde coca", "26.68"), ("Agrofilm", "32.61"),
    ("PP", "24.37"), ("CRS 200*150", "17.58"), ("Termo", "24.72"),
    ("Repro", "17.94"), ("Alta", "24.43"),
    ("50% virgen y 50% reciclado", "20.01"), ("Negro alta", "23.31"),
    ("Cintas celeste", "25.45"), ("Cinta agro AD", "187.92"),
    ("BOPP", "37.47"), ("Film stretch", "167.00"),
    ("Cintas amarillas", "25.60"), ("E-commerce", "29.62"),
    ("Lila", "28.16"), ("Plateado", "27.39"), ("Vino", "26.47"),
    ("Fosforescente", "32.41"), ("Café", "24.73"), ("Plomo", "16.53"),
    ("Rojo basurero impreso 1 color", "18.46"), ("Refilado", "3.00"),
]

IMPRESIONES = [
    ("Sin impresión", "0.00"),
    ("1 a 2 colores", "2.15"),
    ("3 colores", "5.27"),
    ("4 colores", "7.38"),
    ("Full color", "10.10"),
]

MARGENES = [
    ("Mayorista", "15.00", 1),
    ("Distribuidor", "20.00", 2),
    ("Cliente final", "25.00", 3),
]


def cargar_datos_iniciales(apps, schema_editor):
    Material = apps.get_model("cotizador", "MaterialCotizador")
    Impresion = apps.get_model("cotizador", "TarifaImpresion")
    Parametro = apps.get_model("cotizador", "ParametroCotizador")
    Margen = apps.get_model("cotizador", "MargenComercial")

    for orden, (nombre, costo) in enumerate(MATERIALES, start=1):
        Material.objects.get_or_create(
            nombre=nombre,
            defaults={"costo_por_kg": Decimal(costo), "activo": True, "orden": orden},
        )

    for orden, (nombre, costo) in enumerate(IMPRESIONES, start=1):
        Impresion.objects.get_or_create(
            nombre=nombre,
            defaults={"costo_por_kg": Decimal(costo), "activo": True, "orden": orden},
        )

    parametros = [
        ("mano_obra", "Mano de obra", "6.1500", "Bs/kg", True),
        ("costos_indirectos", "Costos indirectos", "1.3900", "Bs/kg", True),
        ("factor_factura", "Factor de factura", "1.1600", "factor", False),
    ]
    for codigo, nombre, valor, unidad, editable in parametros:
        Parametro.objects.get_or_create(
            codigo=codigo,
            defaults={
                "nombre": nombre,
                "valor": Decimal(valor),
                "unidad": unidad,
                "editable_en_calculo": editable,
                "activo": True,
            },
        )

    for orden, (nombre, porcentaje, _) in enumerate(MARGENES, start=1):
        Margen.objects.get_or_create(
            nombre=nombre,
            defaults={
                "porcentaje": Decimal(porcentaje),
                "activo": True,
                "orden": orden,
            },
        )


def revertir_datos_iniciales(apps, schema_editor):
    # No eliminar configuraciones que puedan haber sido editadas después.
    pass


class Migration(migrations.Migration):
    initial = True

    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="MargenComercial",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=100, unique=True)),
                ("porcentaje", models.DecimalField(decimal_places=2, max_digits=5, validators=[django.core.validators.MinValueValidator(0)])),
                ("activo", models.BooleanField(default=True)),
                ("orden", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "cotizador_margen_comercial", "verbose_name": "Margen comercial", "verbose_name_plural": "Márgenes comerciales", "ordering": ["orden", "porcentaje"]},
        ),
        migrations.CreateModel(
            name="MaterialCotizador",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=150, unique=True)),
                ("costo_por_kg", models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(0)])),
                ("activo", models.BooleanField(default=True)),
                ("orden", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "cotizador_material", "verbose_name": "Material del cotizador", "verbose_name_plural": "Materiales del cotizador", "ordering": ["orden", "nombre"]},
        ),
        migrations.CreateModel(
            name="ParametroCotizador",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("codigo", models.CharField(choices=[("mano_obra", "Mano de obra"), ("costos_indirectos", "Costos indirectos"), ("factor_factura", "Factor de factura")], max_length=40, unique=True)),
                ("nombre", models.CharField(max_length=120)),
                ("valor", models.DecimalField(decimal_places=4, max_digits=12)),
                ("unidad", models.CharField(blank=True, default="", max_length=30)),
                ("editable_en_calculo", models.BooleanField(default=False)),
                ("activo", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "cotizador_parametro", "verbose_name": "Parámetro del cotizador", "verbose_name_plural": "Parámetros del cotizador", "ordering": ["codigo"]},
        ),
        migrations.CreateModel(
            name="TarifaImpresion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=100, unique=True)),
                ("costo_por_kg", models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(0)])),
                ("activo", models.BooleanField(default=True)),
                ("orden", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "cotizador_tarifa_impresion", "verbose_name": "Tarifa de impresión", "verbose_name_plural": "Tarifas de impresión", "ordering": ["orden", "nombre"]},
        ),
        migrations.CreateModel(
            name="CalculoCotizador",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_nombre", models.CharField(blank=True, default="", max_length=200)),
                ("cantidad_kg", models.DecimalField(decimal_places=3, max_digits=12)),
                ("material_nombre", models.CharField(max_length=150)),
                ("material_costo_kg", models.DecimalField(decimal_places=2, max_digits=12)),
                ("impresion_nombre", models.CharField(max_length=100)),
                ("impresion_costo_kg", models.DecimalField(decimal_places=2, max_digits=12)),
                ("margen_nombre", models.CharField(max_length=100)),
                ("margen_porcentaje", models.DecimalField(decimal_places=2, max_digits=5)),
                ("mano_obra_kg", models.DecimalField(decimal_places=4, max_digits=12)),
                ("costos_indirectos_kg", models.DecimalField(decimal_places=4, max_digits=12)),
                ("factura", models.BooleanField(default=False)),
                ("factor_factura", models.DecimalField(decimal_places=4, max_digits=8)),
                ("costo_base_kg", models.DecimalField(decimal_places=4, max_digits=14)),
                ("precio_venta_kg", models.DecimalField(decimal_places=6, max_digits=16)),
                ("precio_total", models.DecimalField(decimal_places=6, max_digits=18)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("margen_comercial", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="calculos", to="cotizador.margencomercial")),
                ("material", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="calculos", to="cotizador.materialcotizador")),
                ("tarifa_impresion", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="calculos", to="cotizador.tarifaimpresion")),
                ("usuario", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="calculos_cotizador", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "cotizador_calculo", "verbose_name": "Cálculo del cotizador", "verbose_name_plural": "Cálculos del cotizador", "ordering": ["-created_at", "-id"]},
        ),
        migrations.RunPython(cargar_datos_iniciales, revertir_datos_iniciales),
    ]
