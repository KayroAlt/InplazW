from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class MaterialCotizador(models.Model):

    class Categoria(models.TextChoices):
        COLOR = "COLOR", "Color"
        ESPECIAL = "ESPECIAL", "Especial"

    class TipoMaterial(models.TextChoices):
        PEAD = "PEAD", "PEAD"
        PEBD = "PEBD", "PEBD"
        PP = "PP", "PP"
        BOPP = "BOPP", "BOPP"
        OTRO = "OTRO", "Otro"

    nombre = models.CharField(max_length=150, unique=True)
    categoria = models.CharField(max_length=20,choices=Categoria.choices,verbose_name="Categoría",)
    tipo_material = models.CharField(max_length=20,choices=TipoMaterial.choices,blank=True,default="",verbose_name="Tipo de material",)
    costo_por_kg = models.DecimalField(max_digits=12,decimal_places=2,validators=[MinValueValidator(0)],)
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotizador_material"
        verbose_name = "Material del cotizador"
        verbose_name_plural = "Materiales del cotizador"
        ordering = ["orden", "nombre"]

    def __str__(self):
        return f"{self.nombre} - Bs {self.costo_por_kg} por cara"

class TarifaImpresion(models.Model):
    class CategoriaColores(models.TextChoices):
        UN_COLOR = "1", "1 color"
        DOS_COLORES = "2", "2 colores"
        TRES_COLORES = "3", "3 colores"
        CUATRO_COLORES = "4", "4 colores"
        FULL_COLOR = "FULL", "Full Color"

    nombre = models.CharField(max_length=100, unique=True)
    # Importe fijo por cara, configurable por administración.
    importe = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    categoria_colores = models.CharField(max_length=10, choices=CategoriaColores.choices, unique=True, null=True, blank=True)
    # Campo legado: se conserva para no perder el histórico existente.
    costo_por_kg = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)], default=0)
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotizador_tarifa_impresion"
        verbose_name = "Tarifa de impresión"
        verbose_name_plural = "Tarifas de impresión"
        ordering = ["orden", "nombre"]

    def __str__(self):
        return f"{self.nombre} - Bs {self.importe} por cara"


class ParametroCotizador(models.Model):
    class Codigo(models.TextChoices):
        MANO_OBRA = "mano_obra", "Mano de obra"
        COSTOS_INDIRECTOS = "costos_indirectos", "Costos indirectos"
        FACTOR_FACTURA = "factor_factura", "Factor de factura"

    codigo = models.CharField(max_length=40, choices=Codigo.choices, unique=True)
    nombre = models.CharField(max_length=120)
    valor = models.DecimalField(max_digits=12, decimal_places=4)
    unidad = models.CharField(max_length=30, blank=True, default="")
    editable_en_calculo = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotizador_parametro"
        verbose_name = "Parámetro del cotizador"
        verbose_name_plural = "Parámetros del cotizador"
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.nombre}: {self.valor} {self.unidad}".strip()


class MargenComercial(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotizador_margen_comercial"
        verbose_name = "Margen comercial"
        verbose_name_plural = "Márgenes comerciales"
        ordering = ["orden", "porcentaje"]

    def __str__(self):
        return f"{self.nombre} - {self.porcentaje}%"


class CalculoCotizador(models.Model):
    """Registro inmutable de los datos y resultados de un cálculo comercial."""

    material = models.ForeignKey(
        MaterialCotizador,
        on_delete=models.PROTECT,
        related_name="calculos",
    )
    tarifa_impresion = models.ForeignKey(
        TarifaImpresion, on_delete=models.PROTECT, related_name="calculos",
        null=True, blank=True,
    )
    especificacion_producto_version = models.ForeignKey(
        "comercial.EspecificacionProductoSolicitadoVersion",
        on_delete=models.PROTECT, related_name="calculos_cotizador",
        null=True, blank=True,
    )
    impresion_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    costo_impresion_por_kg = models.DecimalField(max_digits=14, decimal_places=6, default=0)
    margen_comercial = models.ForeignKey(
        MargenComercial,
        on_delete=models.PROTECT,
        related_name="calculos",
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="calculos_cotizador",
    )

    cliente_nombre = models.CharField(max_length=200, blank=True, default="")
    cantidad_kg = models.DecimalField(max_digits=12, decimal_places=3)

    # Fotografías de los catálogos y parámetros utilizados al calcular.
    material_nombre = models.CharField(max_length=150)
    material_costo_kg = models.DecimalField(max_digits=12, decimal_places=2)
    impresion_nombre = models.CharField(max_length=100)
    impresion_costo_kg = models.DecimalField(max_digits=12, decimal_places=2)
    margen_nombre = models.CharField(max_length=100)
    margen_porcentaje = models.DecimalField(max_digits=5, decimal_places=2)
    mano_obra_kg = models.DecimalField(max_digits=12, decimal_places=4)
    costos_indirectos_kg = models.DecimalField(max_digits=12, decimal_places=4)
    factura = models.BooleanField(default=False)
    factor_factura = models.DecimalField(max_digits=8, decimal_places=4)

    costo_base_kg = models.DecimalField(max_digits=14, decimal_places=4)
    precio_venta_kg = models.DecimalField(max_digits=16, decimal_places=6)
    precio_total = models.DecimalField(max_digits=18, decimal_places=6)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cotizador_calculo"
        verbose_name = "Cálculo del cotizador"
        verbose_name_plural = "Cálculos del cotizador"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Cálculo #{self.pk} - {self.material_nombre} - {self.cantidad_kg} kg"


class DetalleImpresionCalculo(models.Model):
    class Cara(models.TextChoices):
        A = "A", "Cara A"
        B = "B", "Cara B"

    calculo = models.ForeignKey(CalculoCotizador, on_delete=models.CASCADE, related_name="detalles_impresion")
    cara = models.CharField(max_length=1, choices=Cara.choices)
    cantidad_colores = models.PositiveSmallIntegerField()
    categoria_tarifa = models.CharField(max_length=10)
    tarifa = models.ForeignKey(TarifaImpresion, on_delete=models.PROTECT, related_name="detalles_calculo")
    tarifa_nombre = models.CharField(max_length=100)
    importe_aplicado = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = "cotizador_detalle_impresion"
        ordering = ["cara"]
        constraints = [models.UniqueConstraint(fields=["calculo", "cara"], name="uniq_cotizador_impresion_cara")]
