from django.db import models
from django.contrib.postgres.fields import ArrayField
from django.conf import settings
from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_ancho_doblado
#Es para determinar si es bobina o bolsa 
class ProductoCategoria(models.Model):
    nombre = models.CharField(max_length=100,unique=True)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "producto_categoria"
        verbose_name = "Categoría de producto"
        verbose_name_plural = "Categorías de productos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

class Producto(models.Model):

    class UnidadMedida(models.TextChoices):
        UNIDAD = "unidad", "Unidad"
        ROLLOS = "rollos", "Rollos"
        KG = "kg","Kg"
    
    class EstadoHomologacion(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente de homologación"
        HOMOLOGADO = "homologado", "Homologado"
        RECHAZADO = "rechazado", "Rechazado"
    
    categoria = models.ForeignKey("productos.ProductoCategoria",on_delete=models.PROTECT,related_name="productos",)
    codigo = models.CharField(max_length=50,unique=True,)
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True,)
    unidad_medida = models.CharField(max_length=20, choices=UnidadMedida.choices,)
    pais_origen = models.CharField(max_length=100, blank=True)
    estado = models.BooleanField(default=True)
    estado_homologacion = models.CharField(max_length=20, choices=EstadoHomologacion.choices, default=EstadoHomologacion.PENDIENTE)
    numero_homologacion = models.CharField(max_length=50, unique=True, null=True, blank=True,)
    homologado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="productos_homologados")
    fecha_homologacion = models.DateTimeField(null=True, blank=True)
    observaciones_homologacion = models.TextField(blank=True)
    imagen = models.ImageField(upload_to="productos/", null=True, blank=True,)
    imagen_anverso = models.ImageField(upload_to="productos/anverso/", null=True, blank=True,)
    imagen_reverso = models.ImageField(upload_to="productos/reverso/", null=True, blank=True,)
    subcategoria = models.ForeignKey("productos.ProductoSubcategoria",on_delete=models.PROTECT,related_name="productos",null=True,blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)

    class Meta:
        db_table = "producto"
        verbose_name = "Producto"
        verbose_name_plural = "Productos"
        permissions = [("homologar_producto", "Puede homologar productos")]
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

class ProductoVersion(models.Model):
    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        INACTIVA = "inactiva", "Inactiva"
    
    class TipoImpresion(models.TextChoices):
        CORRIDA = "corrida", "Corrida"
        DIMENSIONADA = "dimensionada", "Dimensionada"
    
    class CaraImpresion(models.TextChoices):
        UNA_CARA = "una_cara", "Una cara",
        DOS_CARAS = "dos_caras", "Dos caras"

    class TipoTratamientoImpresion(models.TextChoices):
        SOLIDO = "solido", "Color sólido"
        DEGRADADO = "degradado", "Degradado"
        TRAMEADO = "trameado", "Trameado"

    producto = models.ForeignKey("productos.Producto", on_delete=models.PROTECT, related_name="versiones",)
    material = models.CharField(max_length=100)
    material_cotizador = models.ForeignKey(
        "cotizador.MaterialCotizador",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="versiones_producto",
    )
    # Estos atributos alimentan las reglas de viabilidad vigentes. Son
    # opcionales para conservar versiones históricas incompletas; el service
    # de evaluación verifica los requeridos antes de evaluarlas.
    capas = models.CharField(max_length=20,choices=[("monocapa", "Monocapa"), ("bicapa", "Bicapa"), ("tricapa", "Tricapa")],null=True,blank=True,)
    cara_impresion = models.CharField(max_length=20,choices=CaraImpresion.choices,null=True,blank=True,)
    tratamiento_impresion = models.CharField(max_length=20,choices=TipoTratamientoImpresion.choices, default=TipoTratamientoImpresion.SOLIDO, blank=True,)
    tipo_impresion = models.CharField(max_length=20,choices=TipoImpresion.choices,blank=True,)
    diseno = models.ForeignKey("recursos.Diseno",on_delete=models.PROTECT,null=True,blank=True,related_name="versiones_producto",)
    apto_alimento = models.BooleanField(default=False,)
    micraje = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    color_bolsa = models.CharField(max_length=100, blank=True)
    impresion = models.BooleanField(default=False,)
    color_impresion = ArrayField(base_field=models.CharField(max_length=50), default=list, blank=True,)
    colores_cara_a = models.PositiveSmallIntegerField(null=True, blank=True)
    colores_cara_b = models.PositiveSmallIntegerField(null=True, blank=True)
    numero_rodillo_cara_a = models.CharField(max_length=50, blank=True, default="")
    numero_rodillo_cara_b = models.CharField(max_length=50, blank=True, default="")
    tipo_impresion_cara_a = models.CharField(max_length=20, choices=TipoImpresion.choices, blank=True, default="")
    tipo_impresion_cara_b = models.CharField(max_length=20, choices=TipoImpresion.choices, blank=True, default="")
    denominacion_arte_cara_a = models.CharField(max_length=150, blank=True, default="")
    denominacion_arte_cara_b = models.CharField(max_length=150, blank=True, default="")
    metros = models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True,)
    refilado = models.CharField(max_length=50,blank=True,default="",)
    laminado = models.CharField(max_length=50,blank=True,default="",)
    medio = models.CharField(max_length=50,blank=True,default="")
    numero_version = models.PositiveIntegerField()
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ACTIVA)
    observaciones = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "producto_version"
        verbose_name = "Versión de producto"
        verbose_name_plural= "Versiones de producto"

        constraints = [
            models.UniqueConstraint(
                fields=["producto", "numero_version"],
                name = "unique_producto_version",
            )
        ]
        ordering = ["producto", "-numero_version"]

    def __str__(self):
        return f"{self.producto} - Versión {self.numero_version}"

class EspecificacionBolsa(models.Model):
    #OneToOneField porque para una vesrsion concreta dle producto se requiere una sola especificacion de bolsa 
    producto_version = models.OneToOneField("productos.ProductoVersion",on_delete=models.PROTECT, related_name="especificacion_bolsa",)
    ancho_doblado = models.DecimalField(max_digits=10,decimal_places=2,)
    ancho_desdoblado = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    largo_doblado = models.DecimalField(max_digits=10,decimal_places=2,)
    largo_desdoblado = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle = models.BooleanField(default=False,)
    fuelle_izquierdo = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle_derecho = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle_inferior = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle_superior = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    tipo_troquel = models.CharField(max_length=100,blank=True,)
    tipo_sello = models.CharField(max_length=100,blank=True,)
    pestana = models.CharField(max_length=100,blank=True,)
    acabado_especial = models.CharField(max_length=100, blank=True, default="")
    otras_caracteristicas = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)

    def save(self, *args, **kwargs):
        from apps.productos.services.bolsa_dimensions import (
            normalizar_y_calcular_dimensiones_bolsa,
        )

        valores = normalizar_y_calcular_dimensiones_bolsa({
            "ancho_desdoblado": self.ancho_desdoblado,
            "largo_desdoblado": self.largo_desdoblado,
            "fuelle": self.fuelle,
            "fuelle_izquierdo": self.fuelle_izquierdo,
            "fuelle_derecho": self.fuelle_derecho,
            "fuelle_inferior": self.fuelle_inferior,
            "fuelle_superior": self.fuelle_superior,
        })

        self.ancho_doblado = valores["ancho_doblado"]
        self.largo_doblado = valores["largo_doblado"]

        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = (
                set(kwargs["update_fields"])
                | {"ancho_doblado", "largo_doblado"}
            )

        return super().save(*args, **kwargs)

    class Meta:
        db_table = "especificacion_bolsa"
        verbose_name = "Especificación de bolsa"
        verbose_name_plural = "Especificaciones de bolsa"

    def __str__(self):
        return f"Especificación - {self.producto_version}"

class EspecificacionBobina(models.Model):
    class ConfiguracionPelicula(models.TextChoices):
        TUBULAR = "tubular", "Tubular"
        CORTE_LATERAL = "corte_lateral", "Corte lateral"
        CORTE_SEPARACION = "corte_separacion", "Corte/separación"

    producto_version = models.OneToOneField("productos.ProductoVersion", on_delete=models.PROTECT, related_name="especificacion_bobina",)
    # `ancho` is the developed width consumed by weight/material calculations.
    ancho = models.DecimalField(max_digits=10,decimal_places=2,)
    ancho_doblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    largo_desdoblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    largo_doblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_izquierdo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_derecho = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_superior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_inferior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    configuracion_pelicula = models.CharField(max_length=30, choices=ConfiguracionPelicula.choices, default=ConfiguracionPelicula.TUBULAR, blank=True)
    diametro = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    diametro_nucleo = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    tipo_nucleo = models.CharField(max_length=100,blank=True,)
    peso = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    longitud = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,)
    otras_caracteristicas = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)

    def save(self, *args, **kwargs):
        from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_dimensiones_bobina

        dimensiones = normalizar_y_calcular_dimensiones_bobina({
            "ancho": self.ancho,
            "largo_desdoblado": self.largo_desdoblado,
            "fuelle_izquierdo": self.fuelle_izquierdo,
            "fuelle_derecho": self.fuelle_derecho,
            "fuelle_superior": self.fuelle_superior,
            "fuelle_inferior": self.fuelle_inferior,
        })
        self.ancho_doblado = dimensiones["ancho_doblado"]
        self.largo_doblado = dimensiones["largo_doblado"]
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"ancho_doblado", "largo_doblado"}
        return super().save(*args, **kwargs)

    class Meta:
        db_table = "especificacion_bobina"
        verbose_name = "Especificación de bobina"
        verbose_name_plural = "Especificaciones de bobina"

    def __str__(self):
        return f"Especificación - {self.producto_version}"

class ProductoSubcategoria(models.Model):
    categoria = models.ForeignKey(ProductoCategoria,on_delete=models.PROTECT,related_name="subcategorias",)
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "producto_subcategoria"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["categoria", "nombre"],
                name="unique_subcategoria_por_categoria",
            )
        ]

    def __str__(self):
        return f"{self.categoria.nombre} - {self.nombre}"

class PresentacionProducto(models.Model):
    producto = models.OneToOneField("productos.Producto",on_delete=models.PROTECT,related_name="presentacion",)
    unidades_por_fajo = models.PositiveIntegerField(default=0)
    fajos_por_bulto = models.PositiveIntegerField(default=0)
    paquetes_por_jaba = models.PositiveIntegerField(default=0)
    jabas_por_bulto = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "presentacion_producto"
        verbose_name = "Presentación de producto"
        verbose_name_plural = "Presentaciones de productos"

    def __str__(self):
        return f"Presentación - {self.producto}"


class FichaTecnica(models.Model):
    """Textos de la ficha técnica que no dependen de la versión del producto."""
    producto = models.OneToOneField("productos.Producto", on_delete=models.CASCADE, related_name="ficha_tecnica")
    marca = models.CharField(max_length=100, blank=True)
    area_cobertura = models.CharField(max_length=150, blank=True)
    presentacion = models.CharField(max_length=50, blank=True)
    contenido_base = models.CharField(max_length=100, blank=True)
    diseno_impresion = models.CharField(max_length=200, blank=True)
    area_impresion = models.CharField(max_length=250, blank=True)
    proteccion_uv = models.TextField(blank=True)
    temperatura = models.TextField(blank=True)
    apilamiento = models.TextField(blank=True)
    danos_mecanicos = models.TextField(blank=True)
    limpieza = models.TextField(blank=True)
    usos = ArrayField(base_field=models.TextField(), default=list, blank=True)
    ventajas = ArrayField(base_field=models.TextField(), default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ficha_tecnica_producto"
        verbose_name = "Ficha técnica"
        verbose_name_plural = "Fichas técnicas"

    def __str__(self):
        return f"Ficha técnica - {self.producto}"

class VersionDiseno(models.Model):
    """Cambio del diseño impreso (1.0 → 1.1): conserva el producto y su número de homologación.

    `desde` es la primera versión técnica con este diseño. Las siguientes, como las que crea el Excel al
    corregir datos, lo mantienen hasta el próximo cambio. Un producto sin registros está en 1.0.
    """
    producto = models.ForeignKey("productos.Producto", on_delete=models.CASCADE, related_name="disenos")
    numero = models.PositiveSmallIntegerField()
    desde = models.OneToOneField("productos.ProductoVersion", on_delete=models.PROTECT, related_name="diseno_iniciado")
    arte = models.ImageField(upload_to="productos/disenos/", blank=True)
    cambio = models.CharField(max_length=500)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    fecha = models.DateTimeField()

    class Meta:
        db_table = "version_diseno_producto"
        verbose_name = "Versión de diseño"
        verbose_name_plural = "Versiones de diseño"
        ordering = ["producto", "-numero"]
        constraints = [
            models.UniqueConstraint(fields=["producto", "numero"], name="unique_version_diseno_producto"),
        ]

    def __str__(self):
        return f"{self.producto} - Diseño {self.etiqueta}"

    @property
    def etiqueta(self):
        return f"1.{self.numero}"
