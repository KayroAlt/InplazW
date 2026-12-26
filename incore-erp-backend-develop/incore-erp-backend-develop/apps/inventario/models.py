from decimal import Decimal

from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.conf import settings
# Create your models here.
class Almacen(models.Model):
    codigo = models.CharField(max_length=50, unique=True)
    nombre = models.CharField(max_length=150)
    ubicacion = models.CharField(max_length=200, blank=True)
    descripcion = models.TextField(blank=True)
    estado = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "almacen"
        verbose_name = "Almacén"
        verbose_name_plural = "Almacenes"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

class MateriaPrima(models.Model):
    codigo = models.CharField(max_length=50, unique=True)
    nombre = models.CharField(max_length=150)
    unidad_medida = models.CharField(max_length=30)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    # Ficha del Excel de materias primas. La categoría clasifica para el sufijo R/MB de las mezclas.
    categoria = models.CharField(max_length=60, blank=True, default="")
    subcategoria = models.CharField(max_length=60, blank=True, default="")
    color = models.CharField(max_length=60, blank=True, default="")
    marca = models.CharField(max_length=100, blank=True, default="")
    proveedor = models.CharField(max_length=150, blank=True, default="")
    unidad_compra = models.CharField(max_length=30, blank=True, default="")
    unidad_venta = models.CharField(max_length=30, blank=True, default="")
    granel = models.CharField(max_length=30, blank=True, default="")
    # Lo que dice el Excel: el saldo vigente es la suma de `MovimientoMateria`.
    cantidad_referencia = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    inventario_minimo = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    inventario_maximo = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    # Bs por kg. Vacío mientras no se conozca; solo lo cambia quien tiene `cambiar_costo_materiaprima`.
    costo_kg = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "materia_prima"
        verbose_name = "Materia prima"
        verbose_name_plural = "Materias primas"
        permissions = [("cambiar_costo_materiaprima", "Puede cambiar el costo de las materias primas")]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

class Pintura(models.Model):
    codigo = models.CharField(max_length=50, unique=True)
    nombre = models.CharField(max_length=150)
    color = models.CharField(max_length=100)
    tipo = models.CharField(max_length=100)
    unidad_medida = models.CharField(max_length=30)
    proveedor = models.CharField(max_length=150, blank=True)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "pintura"
        verbose_name = "Pintura"
        verbose_name_plural = "Pinturas"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

class Disolvente(models.Model):
    class Tipo(models.TextChoices):
        ALCOHOL = "alcohol", "Alcohol"
        SOLVENTE = "solvente", "Solvente"
        ACETATO = "acetato", "Acetato"
        
    codigo = models.CharField(max_length=50, unique=True)
    nombre = models.CharField(max_length=150)
    tipo = models.CharField(choices=Tipo.choices, max_length=20)
    unidad_medida = models.CharField(max_length=30)
    proveedor = models.CharField(max_length=150, blank=True)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "disolvente"
        verbose_name = "Disolvente"
        verbose_name_plural = "Disolventes"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

class Inventario(models.Model):
    class Estado(models.TextChoices):
        DISPONIBLE = "disponible", "Disponible"
        AGOTADO = "agotado", "Agotado"
        BLOQUEADO = "bloqueado", "Bloqueado"
    almacen = models.ForeignKey("inventario.Almacen",on_delete=models.PROTECT,related_name="inventarios",)
    producto = models.ForeignKey("productos.Producto",on_delete=models.PROTECT,null=True,blank=True,related_name="inventarios",)
    materia_prima = models.ForeignKey("inventario.MateriaPrima",on_delete=models.PROTECT,null=True,blank=True,related_name="inventarios",)
    pintura = models.ForeignKey("inventario.Pintura",on_delete=models.PROTECT,null=True,blank=True,related_name="inventarios",)
    cantidad = models.DecimalField(max_digits=12,decimal_places=2,default=0,)
    unidad_medida = models.CharField(max_length=30)
    stock_minimo = models.DecimalField(max_digits=12,decimal_places=2,default=0,)
    stock_maximo = models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True,)
    estado = models.CharField(max_length=30, choices=Estado.choices, default=Estado.DISPONIBLE)
    disolvente = models.ForeignKey("inventario.Disolvente", on_delete=models.PROTECT, null=True, blank=True, related_name="inventarios")
    tesa = models.ForeignKey("inventario.Tesa", on_delete=models.PROTECT, null=True, blank=True, related_name="inventarios")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "inventario"
        verbose_name = "Inventario"
        verbose_name_plural = "Inventarios"

class MovimientoInventario(models.Model):
    inventario = models.ForeignKey("inventario.Inventario",on_delete=models.PROTECT,related_name="movimientos",)
    lote_produccion = models.ForeignKey("produccion.LoteProduccion", on_delete=models.PROTECT, null=True, blank=True, related_name="movimientos_inventario")
    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,null=True,blank=True,related_name="movimientos_inventario",)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="movimientos_inventario",)
    despacho_detalle = models.ForeignKey("despacho.DespachoDetalle",on_delete=models.PROTECT,null=True,blank=True,related_name="movimientos_inventario",)
    tipo_movimiento = models.CharField(max_length=30)
    cantidad = models.DecimalField(max_digits=12,decimal_places=2,)
    fecha = models.DateTimeField()
    motivo = models.CharField(max_length=200)
    observaciones = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "movimiento_inventario"
        verbose_name = "Movimiento de inventario"
        verbose_name_plural = "Movimientos de inventario"
        ordering = ["-fecha"]

class Tesa(models.Model):
    codigo = models.CharField(max_length=50, unique=True)
    nombre = models.CharField(max_length=150)
    espesor = models.DecimalField(max_digits=8,decimal_places=3,)
    unidad_medida = models.CharField(max_length=20,default="cm",)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "tesa"
        verbose_name = "TESA"
        verbose_name_plural = "TESA"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class MovimientoMateria(models.Model):
    """Kardex de materias primas, en kg. El saldo es la suma de sus movimientos."""

    class Tipo(models.TextChoices):
        INGRESO = "ingreso", "Ingreso"
        CONSUMO = "consumo", "Salida · preparada"
        AJUSTE = "ajuste", "Ajuste por conteo"

    materia_prima = models.ForeignKey(MateriaPrima, on_delete=models.PROTECT, related_name="movimientos_stock")
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    # Con signo: positivo suma al saldo, negativo resta.
    kg = models.DecimalField(max_digits=12, decimal_places=3)
    # Bs por kg pagado en el ingreso, si se conoce.
    costo_kg = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    preparada = models.ForeignKey("inventario.Preparada", on_delete=models.PROTECT, null=True, blank=True, related_name="consumos")
    observaciones = models.CharField(max_length=255, blank=True, default="")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "movimiento_materia_prima"
        verbose_name = "Movimiento de materia prima"
        verbose_name_plural = "Movimientos de materia prima"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["preparada", "materia_prima"], name="movimiento_materia_consumo_unico"),
            models.CheckConstraint(
                condition=Q(tipo="ingreso", kg__gt=0, preparada__isnull=True)
                | Q(tipo="consumo", kg__lt=0, preparada__isnull=False, costo_kg__isnull=True)
                | (Q(tipo="ajuste", preparada__isnull=True, costo_kg__isnull=True) & ~Q(kg=0)),
                name="movimiento_materia_valido",
            ),
        ]


class MaterialGeneral(models.Model):
    """Nivel superior de las mezclas: material, color y con o sin reprocesado («BD NEGRO C/REP»).

    Agrupa las composiciones (`Mezcla`) del mismo nombre y define cuál es su costo oficial.
    """

    class Politica(models.TextChoices):
        PROMEDIO = "promedio", "Promedio"
        MAXIMO = "maximo", "El más alto"
        MINIMO = "minimo", "El más bajo"
        ULTIMO = "ultimo", "Última preparada"

    nombre = models.CharField(max_length=150)
    politica_costo = models.CharField(max_length=20, choices=Politica.choices, default=Politica.PROMEDIO)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "material_general"
        verbose_name = "Material general"
        verbose_name_plural = "Materiales generales"
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(Lower("nombre"), name="material_general_nombre_unico")]

    def __str__(self):
        return self.nombre


class Mezcla(models.Model):
    """Composición de un material general: materias primas en porcentajes que suman 100."""

    general = models.ForeignKey(MaterialGeneral, on_delete=models.PROTECT, related_name="mezclas")
    codigo = models.CharField(max_length=20, unique=True)
    # Siempre el nombre del material general; lo mantiene mezclado_service.
    nombre = models.CharField(max_length=150)
    activo = models.BooleanField(default=True)
    # Sube cuando cambia la composición; las órdenes guardan la suya.
    version = models.PositiveIntegerField(default=1)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="mezclas_creadas")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mezcla"
        verbose_name = "Mezcla"
        verbose_name_plural = "Mezclas"
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class MezclaComponente(models.Model):
    mezcla = models.ForeignKey(Mezcla, on_delete=models.CASCADE, related_name="componentes")
    materia_prima = models.ForeignKey(MateriaPrima, on_delete=models.PROTECT, related_name="mezclas")
    porcentaje = models.DecimalField(max_digits=6, decimal_places=3)
    posicion = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "mezcla_componente"
        ordering = ["posicion", "id"]
        constraints = [
            models.UniqueConstraint(fields=["mezcla", "materia_prima"], name="mezcla_componente_unico"),
            models.CheckConstraint(condition=Q(porcentaje__gt=0, porcentaje__lte=100), name="mezcla_porcentaje_valido"),
        ]


class MezclaDeOrden(models.Model):
    """Mezcla elegida para abastecer un ID (OrdenProduccion) en Extrusión."""

    orden_produccion = models.OneToOneField("produccion.OrdenProduccion", on_delete=models.CASCADE, related_name="mezcla_asignada")
    mezcla = models.ForeignKey(Mezcla, on_delete=models.PROTECT, related_name="ordenes_asignadas")
    asignado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mezcla_de_orden"


class OrdenMezclado(models.Model):
    """Orden de preparada: kg de una mezcla para una fecha, divididos en cargas de hasta 250 kg."""

    numero = models.CharField(max_length=20, unique=True)
    mezcla = models.ForeignKey(Mezcla, on_delete=models.PROTECT, related_name="ordenes")
    # Copia de la fórmula al crear la orden, junto con `materiales`.
    mezcla_nombre = models.CharField(max_length=180)
    mezcla_version = models.PositiveIntegerField()
    kg_previstos = models.DecimalField(max_digits=12, decimal_places=3)
    fecha_programada = models.DateField()
    observaciones = models.CharField(max_length=255, blank=True, default="")
    motivo_anulacion = models.CharField(max_length=255, blank=True, default="")
    anulado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="ordenes_mezclado")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "orden_mezclado"
        verbose_name = "Orden de preparada"
        verbose_name_plural = "Órdenes de preparada"
        ordering = ["-id"]

    def __str__(self):
        return self.numero


class OrdenMezcladoMaterial(models.Model):
    orden = models.ForeignKey(OrdenMezclado, on_delete=models.CASCADE, related_name="materiales")
    materia_prima = models.ForeignKey(MateriaPrima, on_delete=models.PROTECT, related_name="ordenes_mezclado")
    porcentaje = models.DecimalField(max_digits=6, decimal_places=3)
    posicion = models.PositiveSmallIntegerField(default=0)
    # Costo vigente al crear la orden. Si no había, lo completa el primer costo que se registre.
    costo_kg = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "orden_mezclado_material"
        ordering = ["posicion", "id"]


class Preparada(models.Model):
    """Una carga de la mezcladora."""

    CAPACIDAD_KG = Decimal("250")

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        FINALIZADA = "finalizada", "Finalizada"
        ANULADA = "anulada", "Anulada"

    orden = models.ForeignKey(OrdenMezclado, on_delete=models.CASCADE, related_name="preparadas")
    numero = models.PositiveSmallIntegerField()
    kg_previstos = models.DecimalField(max_digits=12, decimal_places=3)
    kg_reales = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    alistados = models.ManyToManyField(OrdenMezcladoMaterial, blank=True, related_name="+", db_table="preparada_alistado")
    observaciones = models.CharField(max_length=255, blank=True, default="")
    finalizada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="preparadas_finalizadas")
    finalizada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "preparada"
        ordering = ["orden_id", "numero"]
        constraints = [
            models.UniqueConstraint(fields=["orden", "numero"], name="preparada_numero_unico"),
            models.CheckConstraint(condition=Q(kg_previstos__gt=0, kg_previstos__lte=250), name="preparada_carga_maxima"),
            models.CheckConstraint(
                condition=Q(kg_reales__isnull=True) | Q(kg_reales__gt=0, kg_reales__lte=250),
                name="preparada_peso_maximo",
            ),
        ]

    @property
    def codigo(self):
        return f"{self.orden.numero}-{self.numero}"


class DevolucionMezcla(models.Model):
    """Mezcla sobrante de un ID que Extrusión devuelve a Almacenes."""

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Por recibir"
        RECIBIDA = "recibida", "Recibida"
        ANULADA = "anulada", "Anulada"

    numero = models.CharField(max_length=20, unique=True)
    orden_produccion = models.ForeignKey("produccion.OrdenProduccion", on_delete=models.PROTECT, related_name="devoluciones_mezcla")
    mezcla = models.ForeignKey(Mezcla, on_delete=models.PROTECT, related_name="devoluciones")
    kg = models.DecimalField(max_digits=12, decimal_places=3)
    motivo = models.CharField(max_length=255)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    kg_recibidos = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    # Motivo de la diferencia al recibir o de la anulación.
    nota_cierre = models.CharField(max_length=255, blank=True, default="")
    emitida_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    emitida_en = models.DateTimeField(auto_now_add=True)
    cerrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    cerrada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "devolucion_mezcla"
        verbose_name = "Devolución de mezcla"
        verbose_name_plural = "Devoluciones de mezcla"
        ordering = ["-id"]
        permissions = [("recibir_devolucion_mezcla", "Puede recibir devoluciones de mezcla en Almacenes")]
        constraints = [
            models.CheckConstraint(condition=Q(kg__gt=0), name="devolucion_mezcla_kg_positivo"),
            models.CheckConstraint(
                condition=Q(estado="recibida", kg_recibidos__gte=0, kg_recibidos__lte=F("kg"))
                | (~Q(estado="recibida") & Q(kg_recibidos__isnull=True)),
                name="devolucion_mezcla_recepcion",
            ),
        ]


class MovimientoMezcla(models.Model):
    """Kardex de mezclas. Los importes se calculan al leerlo, en orden de registro."""

    class Tipo(models.TextChoices):
        ENTRADA = "entrada", "Ingreso · mezcla preparada"
        SALIDA = "salida", "Salida · entrega a ID"
        ANULACION = "anulacion", "Ingreso · salida anulada"
        DEVOLUCION = "devolucion", "Ingreso · devolución de ID"

    mezcla = models.ForeignKey(Mezcla, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    referencia = models.CharField(max_length=30)
    kg = models.DecimalField(max_digits=12, decimal_places=3)
    preparada = models.OneToOneField(Preparada, on_delete=models.PROTECT, null=True, blank=True, related_name="movimiento")
    orden_produccion = models.ForeignKey("produccion.OrdenProduccion", on_delete=models.PROTECT, null=True, blank=True, related_name="movimientos_mezcla")
    anula = models.OneToOneField("self", on_delete=models.PROTECT, null=True, blank=True, related_name="anulacion")
    devolucion = models.OneToOneField(DevolucionMezcla, on_delete=models.PROTECT, null=True, blank=True, related_name="movimiento")
    observaciones = models.CharField(max_length=255, blank=True, default="")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="movimientos_mezcla")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "movimiento_mezcla"
        verbose_name = "Movimiento de mezcla"
        verbose_name_plural = "Movimientos de mezcla"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(kg__gt=0), name="movimiento_mezcla_kg_positivo"),
            models.CheckConstraint(
                condition=Q(tipo="entrada", preparada__isnull=False, orden_produccion__isnull=True, anula__isnull=True, devolucion__isnull=True)
                | Q(tipo="salida", preparada__isnull=True, orden_produccion__isnull=False, anula__isnull=True, devolucion__isnull=True)
                | Q(tipo="anulacion", preparada__isnull=True, orden_produccion__isnull=False, anula__isnull=False, devolucion__isnull=True)
                | Q(tipo="devolucion", preparada__isnull=True, orden_produccion__isnull=False, anula__isnull=True, devolucion__isnull=False),
                name="movimiento_mezcla_origen",
            ),
        ]


class RecepcionMezcla(models.Model):
    """Confirmación de Extrusión de una entrega. Una salida sin recepción sigue en tránsito."""

    salida = models.OneToOneField(MovimientoMezcla, on_delete=models.PROTECT, related_name="recepcion")
    kg_recibidos = models.DecimalField(max_digits=12, decimal_places=3)
    motivo_diferencia = models.CharField(max_length=255, blank=True, default="")
    recibido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    recibido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "recepcion_mezcla"
        verbose_name = "Recepción de mezcla"
        verbose_name_plural = "Recepciones de mezcla"
        constraints = [models.CheckConstraint(condition=Q(kg_recibidos__gte=0), name="recepcion_mezcla_kg_valido")]


class ArticuloImpresion(models.Model):
    """Una tinta (Pintura) o un solvente (Disolvente) del catálogo; siempre uno de los dos."""

    pintura = models.ForeignKey(Pintura, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    disolvente = models.ForeignKey(Disolvente, on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(pintura__isnull=False, disolvente__isnull=True) | Q(pintura__isnull=True, disolvente__isnull=False),
                name="%(class)s_un_articulo",
            ),
        ]

    @property
    def articulo(self):
        return self.pintura or self.disolvente


class PedidoTintas(models.Model):
    """Tintas y solventes que Flexografía pide a Almacenes para una etapa. Se entrega una sola vez."""

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Por entregar"
        ENTREGADO = "entregado", "En tránsito"
        RECIBIDO = "recibido", "Recibido"
        ANULADO = "anulado", "Anulado"

    numero = models.CharField(max_length=20, unique=True)
    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion", on_delete=models.PROTECT, related_name="pedidos_tintas")
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    observaciones = models.CharField(max_length=255, blank=True, default="")
    pedido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    pedido_en = models.DateTimeField(auto_now_add=True)
    entregado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    entregado_en = models.DateTimeField(null=True, blank=True)
    # Por qué Almacenes entregó menos de lo pedido.
    motivo_entrega = models.CharField(max_length=255, blank=True, default="")
    recibido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    recibido_en = models.DateTimeField(null=True, blank=True)
    # Por qué Flexografía recibió menos de lo entregado.
    motivo_recepcion = models.CharField(max_length=255, blank=True, default="")
    anulado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    motivo_anulacion = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "pedido_tintas"
        verbose_name = "Pedido de tintas"
        verbose_name_plural = "Pedidos de tintas"
        ordering = ["-id"]

    def __str__(self):
        return self.numero


class PedidoTintasLinea(ArticuloImpresion):
    pedido = models.ForeignKey(PedidoTintas, on_delete=models.CASCADE, related_name="lineas")
    camara = models.PositiveSmallIntegerField()
    pedida = models.DecimalField(max_digits=10, decimal_places=2)
    entregada = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    recibida = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # Existencia de la que salió; ahí vuelve si se anula la entrega.
    inventario = models.ForeignKey(Inventario, on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta(ArticuloImpresion.Meta):
        db_table = "pedido_tintas_linea"
        ordering = ["camara", "id"]
        constraints = ArticuloImpresion.Meta.constraints + [
            models.CheckConstraint(condition=Q(camara__gte=1, camara__lte=6), name="pedido_tintas_camara"),
            models.CheckConstraint(condition=Q(pedida__gt=0), name="pedido_tintas_pedida"),
            models.CheckConstraint(
                condition=Q(entregada__isnull=True) | Q(entregada__gte=0, entregada__lte=F("pedida")), name="pedido_tintas_entregada",
            ),
            models.CheckConstraint(
                condition=Q(recibida__isnull=True) | Q(recibida__gte=0, recibida__lte=F("entregada")), name="pedido_tintas_recibida",
            ),
        ]


class DevolucionTintas(ArticuloImpresion):
    """Tinta o solvente sobrante que Flexografía devuelve a Almacenes."""

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Por recibir"
        RECIBIDA = "recibida", "Recibida"
        ANULADA = "anulada", "Anulada"

    numero = models.CharField(max_length=20, unique=True)
    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion", on_delete=models.PROTECT, related_name="devoluciones_tintas")
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)
    motivo = models.CharField(max_length=255)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    recibida = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # Motivo de la diferencia al recibir o de la anulación.
    nota_cierre = models.CharField(max_length=255, blank=True, default="")
    emitida_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    emitida_en = models.DateTimeField(auto_now_add=True)
    cerrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    cerrada_en = models.DateTimeField(null=True, blank=True)

    class Meta(ArticuloImpresion.Meta):
        db_table = "devolucion_tintas"
        verbose_name = "Devolución de tintas"
        verbose_name_plural = "Devoluciones de tintas"
        ordering = ["-id"]
        constraints = ArticuloImpresion.Meta.constraints + [
            models.CheckConstraint(condition=Q(cantidad__gt=0), name="devolucion_tintas_cantidad"),
            models.CheckConstraint(
                condition=Q(estado="recibida", recibida__gte=0, recibida__lte=F("cantidad"))
                | (~Q(estado="recibida") & Q(recibida__isnull=True)),
                name="devolucion_tintas_recepcion",
            ),
        ]
