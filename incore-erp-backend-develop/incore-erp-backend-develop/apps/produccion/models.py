from django.db import models
from django.db.models import Q
from django.core.validators import MaxValueValidator, MinValueValidator
from django.contrib.postgres.fields import ArrayField
from django.utils import timezone
from django.conf import settings

class OrdenProduccion(models.Model):

    class Estado(models.TextChoices):
        PLANIFICADA = "planificada", "Planificada"
        REVISION_JEFE = "revision_jefe", "En revisión por jefe"
        APROBADA_JEFE = "aprobada_jefe", "Aprobada por jefe"
        EN_PROCESO = "en_proceso", "En proceso"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    class Prioridad(models.TextChoices):
        BAJA = "baja", "Baja"
        NORMAL = "normal", "Normal"
        ALTA = "alta", "Alta"
        URGENTE = "urgente", "Urgente"

    class EstadoRevisionComercial(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente de revisión comercial"
        ACEPTADA = "aceptada", "Aceptada por Comercial"
        RECHAZADA = "rechazada", "Rechazada por Comercial"

    # Se mantienen anulables para conservar las órdenes históricas existentes;
    # el flujo actual desde PedidoDetalle valida ambos vínculos en el service.
    pedido_detalle = models.ForeignKey("comercial.PedidoDetalle", on_delete=models.PROTECT, related_name="ordenes_produccion", null=True, blank=True)
    evaluacion_viabilidad = models.ForeignKey("viabilidad.EvaluacionViabilidad",on_delete=models.PROTECT,related_name="ordenes_produccion", null=True, blank=True)
    numero = models.CharField(max_length=50,unique=True,)
    # El registro/lote comercial puede ser compartido por varios IDs de producción.
    # El identificador productivo independiente de cada lote es `numero`.
    numero_registro_lote = models.PositiveBigIntegerField(null=True, blank=True)
    lote = models.CharField(max_length=200, null=True, blank=True)
    cantidad_planificada = models.DecimalField(max_digits=12,decimal_places=2,)
    fecha_inicio_planificada = models.DateTimeField()
    fecha_fin_planificada = models.DateTimeField()
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.PLANIFICADA,)
    prioridad = models.CharField(max_length=20,choices=Prioridad.choices,default=Prioridad.NORMAL,)
    observaciones = models.TextField(blank=True,)
    jefe_produccion = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ordenes_revisadas"
    )
    fecha_aprobacion_jefe = models.DateTimeField(null=True, blank=True)
    observaciones_jefe = models.TextField(blank=True)
    estado_revision_comercial = models.CharField(
        max_length=20,
        choices=EstadoRevisionComercial.choices,
        default=EstadoRevisionComercial.PENDIENTE,
    )
    revisada_comercialmente_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ordenes_revisadas_comercialmente",
    )
    fecha_revision_comercial = models.DateTimeField(null=True, blank=True)
    observaciones_revision_comercial = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "orden_produccion"
        verbose_name = "Orden de producción"
        verbose_name_plural = "Órdenes de producción"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.numero}"


class SecuenciaOrdenProduccion(models.Model):
    """
    Contador transaccional para asignar números correlativos a las OT.
    La fila única se crea mediante la migración 0018.
    """
    clave = models.CharField(max_length=50, unique=True)
    ultimo_numero = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "secuencia_orden_produccion"
        verbose_name = "Secuencia de orden de producción"
        verbose_name_plural = "Secuencias de órdenes de producción"

    def __str__(self):
        return f"{self.clave}: {self.ultimo_numero}"


class OrdenProduccionDetalle(models.Model):

    class Estado(models.TextChoices):
        PROGRAMADA = "programada", "Programada"
        EN_PROCESO = "en_proceso", "En proceso"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    orden_produccion = models.ForeignKey("produccion.OrdenProduccion",on_delete=models.PROTECT,related_name="detalles",)
    pedido_detalle = models.ForeignKey("comercial.PedidoDetalle",on_delete=models.PROTECT,related_name="detalles_produccion",)
    cantidad_programada = models.DecimalField(max_digits=12,decimal_places=2,)
    cantidad_atendida = models.DecimalField(max_digits=12,decimal_places=2,default=0,)
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.PROGRAMADA,)
    observaciones = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "orden_produccion_detalle"
        verbose_name = "Detalle de orden de producción"
        verbose_name_plural = "Detalles de órdenes de producción"

    def __str__(self):
        return f"{self.orden_produccion} - Pedido detalle #{self.pedido_detalle_id}"

class PlanProduccion(models.Model):
    """
    Cronograma semanal de producción de un área (módulo Programación).

    Una semana va de lunes a domingo; el corte operativo es el lunes 07:00
    (hora de Bolivia). «Vigente», «Publicado · futuro» y «Pendiente de cierre»
    no se guardan: se calculan con las fechas a partir del estado `publicado`.
    """

    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        PUBLICADO = "publicado", "Publicado"
        CERRADO = "cerrado", "Cerrado"
        CANCELADO = "cancelado", "Cancelado"

    numero = models.PositiveIntegerField(unique=True, null=True, blank=True)
    area_produccion = models.ForeignKey(
        "recursos.AreaProduccion", on_delete=models.PROTECT,
        related_name="cronogramas", null=True, blank=True,
    )
    fecha_plan = models.DateField()
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_fin = models.DateField(null=True, blank=True)
    version = models.PositiveIntegerField(default=0)
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.BORRADOR,)
    origen = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="siguientes",
        help_text="Cronograma cerrado del que se arrastraron los saldos.",
    )
    observaciones = models.TextField(blank=True,)
    motivo_ultimo_cambio = models.TextField(blank=True, default="")
    evaluacion_cierre = models.JSONField(null=True, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cronogramas_creados",
    )
    publicado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cronogramas_publicados",
    )
    publicado_en = models.DateTimeField(null=True, blank=True)
    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cronogramas_cerrados",
    )
    cerrado_en = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plan_produccion"
        verbose_name = "Plan de producción"
        verbose_name_plural = "Planes de producción"
        ordering = ["-fecha_plan"]
        constraints = [
            models.UniqueConstraint(
                fields=["area_produccion", "fecha_inicio"],
                condition=~Q(estado="cancelado"),
                name="uniq_cronograma_area_semana_activo",
            ),
        ]

    def __str__(self):
        if self.numero:
            return f"Cronograma N° {self.numero} V{self.version}"
        return f"Plan #{self.id} - {self.fecha_plan}"

class PlanDetalle(models.Model):
    """Línea de cronograma: un ID asignado a una máquina con los kg planificados."""

    class Estado(models.TextChoices):
        PROGRAMADO = "programado", "Programado"
        EN_PROCESO = "en_proceso", "En proceso"
        COMPLETADO = "completado", "Completado"
        CANCELADO = "cancelado", "Cancelado"

    plan_produccion = models.ForeignKey("produccion.PlanProduccion",on_delete=models.PROTECT,related_name="detalles",)
    orden_produccion = models.ForeignKey("produccion.OrdenProduccion",on_delete=models.PROTECT,related_name="planes",)
    equipo = models.ForeignKey(
        "recursos.Equipo", on_delete=models.PROTECT, null=True, blank=True,
        related_name="lineas_cronograma",
    )
    # Día opcional dentro de la semana del cronograma.
    fecha_programada = models.DateField(null=True, blank=True)
    # Kilogramos planificados.
    cantidad_programada = models.DecimalField(max_digits=12,decimal_places=2,)
    posicion = models.PositiveIntegerField(default=0)
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.PROGRAMADO,)
    observaciones = models.TextField(blank=True,)

    class Meta:
        db_table = "plan_detalle"
        verbose_name = "Detalle de plan de producción"
        verbose_name_plural = "Detalles de planes de producción"
        ordering = ["posicion", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["plan_produccion", "orden_produccion"],
                name="uniq_cronograma_id",
            ),
        ]

    def __str__(self):
        return f"{self.plan_produccion} - {self.orden_produccion}"


class PlanVersion(models.Model):
    """Copia de un cronograma antes de reprogramarlo (historial de versiones)."""

    plan_produccion = models.ForeignKey(
        "produccion.PlanProduccion", on_delete=models.CASCADE, related_name="versiones",
    )
    version = models.PositiveIntegerField()
    motivo = models.TextField()
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="versiones_cronograma",
    )
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_fin = models.DateField(null=True, blank=True)
    lineas = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plan_version"
        verbose_name = "Versión de cronograma"
        verbose_name_plural = "Versiones de cronograma"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["plan_produccion", "version"], name="uniq_version_cronograma"),
        ]

    def __str__(self):
        return f"{self.plan_produccion} · V{self.version}"


class HabilitacionJornada(models.Model):
    """Kg autorizados para producir un ID en una máquina durante una jornada (07:00 → 07:00).

    Es la «cola de trabajo» del cronograma: el plan semanal no autoriza producción por sí
    solo; cada jornada se habilita una parte del saldo. Lo hecho se calcula con los
    resultados de producción registrados en esa máquina desde el inicio de la jornada.
    """

    class Causa(models.TextChoices):
        RETIRO = "retiro", "Retirado"
        REPROGRAMACION = "reprogramacion", "Versión sustituida"
        CIERRE = "cierre", "Liberado al cierre"

    plan_produccion = models.ForeignKey(
        "produccion.PlanProduccion", on_delete=models.CASCADE, related_name="habilitaciones",
    )
    version = models.PositiveIntegerField()
    referencia = models.CharField(max_length=30)
    jornada = models.DateField()
    orden_produccion = models.ForeignKey(
        "produccion.OrdenProduccion", on_delete=models.PROTECT, related_name="habilitaciones_jornada",
    )
    equipo = models.ForeignKey(
        "recursos.Equipo", on_delete=models.PROTECT, related_name="habilitaciones_jornada",
    )
    kg_habilitados = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="habilitaciones_jornada",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    liberado_en = models.DateTimeField(null=True, blank=True)
    liberado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="habilitaciones_liberadas",
    )
    causa_liberacion = models.CharField(max_length=20, choices=Causa.choices, blank=True)
    motivo_liberacion = models.CharField(max_length=255, blank=True)
    # Orden manual dentro de la máquina; sin valor va al final, por jornada de origen.
    secuencia = models.PositiveIntegerField(null=True, blank=True)
    secuencia_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="habilitaciones_ordenadas",
    )
    secuencia_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "habilitacion_jornada"
        verbose_name = "Habilitación de jornada"
        verbose_name_plural = "Habilitaciones de jornada"
        ordering = ["jornada", "id"]
        indexes = [
            models.Index(fields=["plan_produccion", "jornada"], name="habil_plan_jornada_idx"),
        ]

    def __str__(self):
        return f"{self.referencia} · {self.orden_produccion_id} · {self.jornada}"


class ColaOperacion(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        EN_PROCESO = "en_proceso", "En proceso"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    produccion_operacion = models.OneToOneField("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="cola",)
    posicion = models.PositiveIntegerField()
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.PENDIENTE,)
    fecha_entrada = models.DateTimeField()
    fecha_salida = models.DateTimeField(null=True,blank=True,)
    class Meta:
        db_table = "cola_operacion"
        verbose_name = "Cola de operación"
        verbose_name_plural = "Colas de operaciones"
        ordering = ["posicion"]

    def __str__(self):
        return f"Cola #{self.posicion} - {self.produccion_operacion}"

class RutaProduccion(models.Model):

    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        INACTIVA = "inactiva", "Inactiva"

    codigo = models.CharField(max_length=50,unique=True,)
    nombre = models.CharField(max_length=200,)
    descripcion = models.TextField(blank=True,)
    estado = models.CharField(max_length=20,choices=Estado.choices,default=Estado.ACTIVA,)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ruta_produccion"
        verbose_name = "Ruta de producción"
        verbose_name_plural = "Rutas de producción"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"

class PasoRuta(models.Model):

    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        INACTIVO = "inactivo", "Inactivo"

    ruta_produccion = models.ForeignKey("produccion.RutaProduccion",on_delete=models.PROTECT,related_name="pasos",)
    numero = models.PositiveIntegerField()
    nombre = models.CharField(max_length=200,)
    descripcion = models.TextField(blank=True,)
    orden_ejecucion = models.PositiveIntegerField()
    estado = models.CharField(max_length=20,choices=Estado.choices,default=Estado.ACTIVO,)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "paso_ruta"
        verbose_name = "Paso de ruta"
        verbose_name_plural = "Pasos de ruta"
        ordering = ["orden_ejecucion"]

    def __str__(self):
        return f"{self.ruta_produccion} - Paso {self.numero}"

class RutaOperacion(models.Model):

    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        INACTIVA = "inactiva", "Inactiva"

    ruta_paso = models.ForeignKey("produccion.PasoRuta",on_delete=models.PROTECT,related_name="operaciones",)
    tiempo_estandar_min = models.DecimalField(max_digits=10,decimal_places=2,)
    descripcion = models.TextField(blank=True,)
    orden_ejecucion = models.PositiveIntegerField()
    estado = models.CharField(max_length=20,choices=Estado.choices,default=Estado.ACTIVA,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "ruta_operacion"
        verbose_name = "Operación de ruta"
        verbose_name_plural = "Operaciones de ruta"
        ordering = ["orden_ejecucion"]

    def __str__(self):
        return f"{self.ruta_paso} - Operación {self.orden_ejecucion}"

class OrdenRuta(models.Model):

    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    orden_produccion = models.ForeignKey("produccion.OrdenProduccion",on_delete=models.PROTECT,related_name="rutas",)
    ruta_produccion = models.ForeignKey("produccion.RutaProduccion",on_delete=models.PROTECT,related_name="ordenes",)
    version = models.PositiveIntegerField()
    estado = models.CharField(max_length=20,choices=Estado.choices,default=Estado.ACTIVA,)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "orden_ruta"
        verbose_name = "Ruta de orden de producción"
        verbose_name_plural = "Rutas de órdenes de producción"

    def __str__(self):
        return f"{self.orden_produccion} - {self.ruta_produccion} V{self.version}"

class ProduccionOperacion(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        EN_PROCESO = "en_proceso", "En proceso"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    orden_ruta = models.ForeignKey("produccion.OrdenRuta",on_delete=models.PROTECT,related_name="operaciones",)
    ruta_operacion = models.ForeignKey("produccion.RutaOperacion",on_delete=models.PROTECT,related_name="producciones",)
    resultado_viabilidad = models.ForeignKey("viabilidad.ResultadoViabilidad",on_delete=models.PROTECT,related_name="producciones_operacion",)
    equipo = models.ForeignKey("recursos.Equipo",on_delete=models.PROTECT,related_name="producciones_operacion",)
    numero_operacion = models.PositiveIntegerField()
    fecha_inicio_planificada = models.DateTimeField()
    fecha_inicio_real = models.DateTimeField(null=True,blank=True,)
    fecha_fin_planificada = models.DateTimeField()
    fecha_fin_real = models.DateTimeField(null=True,blank=True,)
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.PENDIENTE,)
    cantidad_producida = models.DecimalField(max_digits=12,decimal_places=2,default=0,)
    observaciones = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "produccion_operacion"
        verbose_name = "Operación de producción"
        verbose_name_plural = "Operaciones de producción"
        ordering = ["numero_operacion"]

    def __str__(self):
        return f"Operación {self.numero_operacion} - {self.orden_ruta}"

class ReaperturaOperacion(models.Model):
    """Etapa que volvió a producción tras un rechazo de la calidad final."""

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="reaperturas",)
    control_calidad = models.OneToOneField("calidad.ControlCalidad",on_delete=models.PROTECT,related_name="reapertura",help_text="Rechazo que originó la reapertura")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="reaperturas_operacion",)
    motivo = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reapertura_operacion"
        verbose_name = "Reapertura de operación"
        verbose_name_plural = "Reaperturas de operación"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Reapertura de {self.produccion_operacion}"


class Dosificacion(models.Model):
    """
    Representa una preparación concreta de materiales para una OrdenProduccion.
    
    Una dosificación agrupa los materiales asignados por el Jefe de Producción
    para una o varias producciones que comparten el mismo ProductoVersion.
    """
    
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        PREPARADA = "preparada", "Preparada"
        ENTREGADA = "entregada", "Entregada"
    
    orden_produccion = models.ForeignKey(
        "produccion.OrdenProduccion",
        on_delete=models.PROTECT,
        related_name="dosificaciones",
    )
    estado = models.CharField(
        max_length=30,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        help_text="Estado de la dosificación"
    )
    observaciones = models.TextField(blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = "dosificacion"
        verbose_name = "Dosificación"
        verbose_name_plural = "Dosificaciones"
        ordering = ["-fecha_creacion"]

    def __str__(self):
        return f"Dosificación #{self.id} - {self.orden_produccion.numero}"


class DosificacionProducto(models.Model):
    """
    Asocia una Dosificacion con uno o varios OrdenProduccionDetalle.
    
    Permite que una misma preparación de materiales se utilice para
    múltiples detalles de producción (producción agrupada).
    """
    dosificacion = models.ForeignKey(
        "produccion.Dosificacion",
        on_delete=models.CASCADE,
        related_name="productos",
    )
    orden_produccion_detalle = models.ForeignKey(
        "produccion.OrdenProduccionDetalle",
        on_delete=models.PROTECT,
        related_name="dosificaciones",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = "dosificacion_producto"
        verbose_name = "Producto de dosificación"
        verbose_name_plural = "Productos de dosificación"
        unique_together = ["dosificacion", "orden_produccion_detalle"]
    
    def __str__(self):
        return f"{self.dosificacion} - {self.orden_produccion_detalle}"


class DosificacionDetalle(models.Model):
    """
    Representa un material específico dentro de una Dosificacion.
    
    Soporta dos tipos de materiales mediante relaciones opcionales:
    - materia_prima: Materia prima básica
    - pintura: Tinta/pintura para impresión    
    """
    dosificacion = models.ForeignKey("produccion.Dosificacion",on_delete=models.CASCADE,related_name="detalles",)
    materia_prima = models.ForeignKey("inventario.MateriaPrima",on_delete=models.PROTECT,related_name="dosificaciones_detalles",null=True,blank=True)
    pintura = models.ForeignKey("inventario.Pintura",on_delete=models.PROTECT,related_name="dosificaciones_detalles",null=True,blank=True)
    tesa = models.ForeignKey("inventario.Tesa", on_delete=models.PROTECT, related_name="dosificaciones_detalles", null=True, blank=True)
    cantidad = models.DecimalField(max_digits=12,decimal_places=2,help_text="Cantidad de material asignada por el Jefe de Producción")
    unidad_medida = models.CharField(
        max_length=30,
        help_text="Unidad de medida (kg, litros, etc)"
    )
    porcentaje = models.DecimalField(max_digits=5,decimal_places=2,null=True,blank=True,help_text="Porcentaje de participación en la mezcla (0-100)")
    observaciones = models.TextField(blank=True)
    disolvente = models.ForeignKey("inventario.Disolvente", on_delete=models.PROTECT, related_name="dosificacion_detalles", null=True, blank=True,)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = "dosificacion_detalle"
        verbose_name = "Detalle de dosificación"
        verbose_name_plural = "Detalles de dosificación"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        materia_prima__isnull=False,
                        pintura__isnull=True,
                        disolvente__isnull=True,
                        tesa__isnull=True,
                    )
                    | Q(
                        materia_prima__isnull=True,
                        pintura__isnull=False,
                        disolvente__isnull=True,
                        tesa__isnull=True,
                    )
                    | Q(
                        materia_prima__isnull=True,
                        pintura__isnull=True,
                        disolvente__isnull=False,
                        tesa__isnull=True,
                    )
                    | Q(
                        materia_prima__isnull=True,
                        pintura__isnull=True,
                        disolvente__isnull=True,
                        tesa__isnull=False,
                    )
                ),
                name="dosificacion_exactamente_un_material",
            ),
        ]

class ConsumoProduccion(models.Model):

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="consumos",)
    materia_prima = models.ForeignKey("inventario.MateriaPrima",on_delete=models.PROTECT,related_name="consumos_produccion", null=True, blank=True,)
    pintura = models.ForeignKey("inventario.Pintura",on_delete=models.PROTECT,related_name="consumos_produccion",null=True,blank=True,)
    disolvente = models.ForeignKey("inventario.Disolvente",on_delete=models.PROTECT,related_name="consumos_produccion",null=True,blank=True,)
    tesa = models.ForeignKey("inventario.Tesa",on_delete=models.PROTECT,related_name="consumos_produccion",null=True,blank=True,)
    cantidad_entregada = models.DecimalField(max_digits=12,decimal_places=2,)
    cantidad_utilizada = models.DecimalField(max_digits=12,decimal_places=2,)
    cantidad_scrap = models.DecimalField(max_digits=12,decimal_places=2,default=0,)
    unidad_medida = models.CharField(max_length=30,)
    observaciones = models.TextField(blank=True,)
    # Vinculación con dosificación para trazabilidad
    dosificacion_detalle = models.ForeignKey(
        "produccion.DosificacionDetalle",
        on_delete=models.PROTECT,
        related_name="consumos",
        null=True,
        blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    
    class Meta:
        db_table = "consumo_produccion"
        verbose_name = "Consumo de producción"
        verbose_name_plural = "Consumos de producción"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        materia_prima__isnull=False,
                        pintura__isnull=True,
                        disolvente__isnull=True,
                        tesa__isnull=True,
                    )
                    | Q(
                        materia_prima__isnull=True,
                        pintura__isnull=False,
                        disolvente__isnull=True,
                        tesa__isnull=True,
                    )
                    | Q(
                        materia_prima__isnull=True,
                        pintura__isnull=True,
                        disolvente__isnull=False,
                        tesa__isnull=True,
                    )
                    | Q(
                        materia_prima__isnull=True,
                        pintura__isnull=True,
                        disolvente__isnull=True,
                        tesa__isnull=False,
                    )
                ),
                name="consumo_exactamente_un_material",
            ),
        ]

    def __str__(self):
        material = (
            self.materia_prima
            or self.pintura
            or self.disolvente
            or self.tesa
            or "Sin material"
        )
        return f"{self.produccion_operacion} - {material}"

class LoteProduccion(models.Model):

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="lotes_produccion",)
    producto_version = models.ForeignKey("productos.ProductoVersion", on_delete=models.PROTECT, related_name="lotes_produccion", null=True, blank=True)
    codigo = models.CharField(max_length=50,unique=True,)
    cantidad_total = models.DecimalField(max_digits=12,decimal_places=2,default=0,)
    unidad_medida = models.CharField(max_length=30,)
    observaciones = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "lote_produccion"
        verbose_name = "Lote de producción"
        verbose_name_plural = "Lotes de producción"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.codigo} - {self.produccion_operacion}"   
         
class ResultadoProduccion(models.Model):

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="resultados_produccion")
    lote = models.ForeignKey("produccion.LoteProduccion",on_delete=models.PROTECT, related_name="resultados", null=True, blank=True)
    codigo = models.CharField(max_length=50, unique=True,)
    cantidad = models.DecimalField(max_digits=12,decimal_places=2,)
    unidad_medida = models.CharField(max_length=30,)

    # ===== EXTRUSIÓN =====

    ancho_obtenido = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    micraje_obtenido = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    material_obtenido = models.CharField(max_length=100,blank=True,)
    color_obtenido = models.CharField(max_length=100,blank=True,)
    olor = models.CharField(max_length=100,blank=True,)
    peso_obtenido = models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True,)

    # ===== FLEXOGRAFÍA =====

    impresion = models.BooleanField(default=False,)
    colores_obtenidos = ArrayField(models.CharField(max_length=50),default=list,blank=True,)
    calidad_color = models.CharField(max_length=100,blank=True,)
    tonalidad = models.CharField(max_length=100,blank=True,)
    diseno = models.CharField(max_length=200,blank=True,)
    posicion_impresion = models.CharField(max_length=50,blank=True,)
    distancia_arriba = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    distancia_abajo = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    distancia_izquierda = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    distancia_derecha = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)

    # ===== CONFECCIÓN =====
    largo_obtenido = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    tipo_sello = models.CharField(max_length=100,blank=True,)
    tipo_troquel = models.CharField(max_length=100,blank=True,)
    observaciones = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "resultado_produccion"
        verbose_name = "Resultado de producción"
        verbose_name_plural = "Resultados de producción"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.codigo} - {self.produccion_operacion}"


    # ===== PARÁMETROS TÉCNICOS DE IMPRESIÓN =====

    pz = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    lpi = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    bcm = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    aplicacion_placa = models.CharField(max_length=150,blank=True,default="",)
    viscosidad = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)

class BobinaProduccion(models.Model):
    """
    Las bobinas son unidades de producción generadas durante una operación. Según la ruta de producción, 
    pueden constituir un producto terminado o ser utilizadas como insumo de una operación posterior.
    """
    
    class Estado(models.TextChoices):
        EN_PRODUCCION = "en_produccion", "En producción"
        TERMINADA = "terminada", "Terminada"
        TRANSFERIDA = "transferida", "Transferida"
        RECHAZADA = "rechazada", "Rechazada"
        EN_ALMACEN = "en_almacen", "En almacén"
    
    class Calidad(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADA = "aprobada", "Aprobada"
        REPROCESAR = "reprocesar", "Reprocesar"
        RECHAZADA = "rechazada", "Rechazada"
    
    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="bobinas",)
    lote = models.ForeignKey("produccion.LoteProduccion",on_delete=models.PROTECT,related_name="bobinas",null=True, blank=True,)
    codigo = models.CharField(max_length=50,unique=True,help_text="Código único de identificación de la bobina")
    # Características físicas
    peso = models.DecimalField(max_digits=12,decimal_places=2,help_text="Peso de la bobina en kg")
    ancho = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,help_text="Ancho de la bobina en mm")
    diametro = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,help_text="Diámetro de la bobina en mm")
    diametro_nucleo = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,help_text="Diámetro del núcleo en mm")
    longitud = models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True,help_text="Longitud de la bobina en metros")
    # Estado y calidad
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.EN_PRODUCCION)
    calidad = models.CharField(max_length=30,choices=Calidad.choices,default=Calidad.PENDIENTE)
    # Referencias a control de calidad
    control_calidad = models.ForeignKey("calidad.ControlCalidad",on_delete=models.PROTECT,null=True,blank=True,related_name="bobinas")
    # Información de transferencia
    operacion_destino = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,null=True,blank=True,related_name="bobinas_recibidas",help_text="Operación a la que fue transferida esta bobina")
    fecha_transferencia = models.DateTimeField(null=True,blank=True,help_text="Fecha en que se transfirió la bobina")
    # Observaciones
    observaciones = models.TextField(blank=True)
    # Fechas
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_terminacion = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = "bobina_produccion"
        verbose_name = "Bobina de producción"
        verbose_name_plural = "Bobinas de producción"
        ordering = ["-fecha_creacion"]
        indexes = [
            models.Index(fields=['codigo']),
            models.Index(fields=['estado']),
            models.Index(fields=['calidad']),
            models.Index(fields=['produccion_operacion']),
        ]
    
    def __str__(self):
        return f"{self.codigo} - {self.peso}kg - {self.get_estado_display()}"
    
    def marcar_terminada(self):
        """Marca la bobina como terminada."""
        from django.utils import timezone
        self.estado = self.Estado.TERMINADA
        self.fecha_terminacion = timezone.now()
        self.save()
    
    def transferir_a(self, operacion_destino):
        """Transfiere la bobina a otra operación."""
        from django.utils import timezone
        self.operacion_destino = operacion_destino
        self.estado = self.Estado.TRANSFERIDA
        self.fecha_transferencia = timezone.now()
        self.save()


class MermaProduccion(models.Model):
    """
    Modelo para registrar mermas (pérdidas) por operación de producción.
    
    Las mermas representan material perdido durante el proceso productivo
    por diferentes razones: arranque, proceso, calidad, etc.
    """

    class Clasificacion(models.TextChoices):
        # Lo que se elige al anotar desperdicio. El color malo va a reciclaje, que solo se cuenta.
        COLOR_MALO = "color_malo", "Color malo"
        RECORTE = "recorte", "Recorte"
        MERMA_NORMAL = "merma_normal", "Merma normal"
        MERMA_EXTRAORDINARIA = "merma_extraordinaria", "Merma extraordinaria"
        PRODUCTO_NO_CONFORME = "producto_no_conforme", "Producto no conforme"
        ERROR_OPERATIVO = "error_operativo", "Error operativo"
        FALLA_TECNICA = "falla_tecnica", "Falla técnica"
        DEFECTO_MATERIA_PRIMA = ("defecto_materia_prima", "Defecto de materia prima",)
        ERROR_PROCEDIMIENTO = ("error_procedimiento","Error de procedimiento",)
        CAUSA_EXTERNA_NO_DETERMINADA = ("causa_externa_no_determinada","Causa externa o no determinada",)
        
    # «Otro» se guarda como merma normal, igual que todo lo anotado antes de que hubiera tipos.
    TIPOS_DESPERDICIO = (Clasificacion.COLOR_MALO, Clasificacion.RECORTE, Clasificacion.MERMA_NORMAL)

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="mermas",)
    clasificacion = models.CharField(max_length=40,choices=Clasificacion.choices,null=True, blank=True, help_text="Clasificación de la desviación registrada")
    cantidad = models.DecimalField(max_digits=12,decimal_places=2,help_text="Cantidad de material perdido (en kg o unidad según proceso)")
    unidad_medida = models.CharField(max_length=30,default="kg",help_text="Unidad de medida de la merma")
    # Referencia opcional a bobina específica si aplica
    bobina = models.ForeignKey("produccion.BobinaProduccion",on_delete=models.PROTECT,null=True,blank=True,related_name="mermas",help_text="Bobina asociada si la merma es específica")
    # Referencia a control de calidad si es merma por calidad
    control_calidad = models.ForeignKey("calidad.ControlCalidad",on_delete=models.PROTECT,null=True,blank=True,related_name="mermas",help_text="Control de calidad que generó la merma")
    # Usuario que registró la merma
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="mermas_registradas")
    # Observaciones y justificación
    observaciones = models.TextField(blank=True,help_text="Descripción detallada de la merma")
    # Fechas
    fecha_registro = models.DateTimeField(auto_now_add=True)
    fecha_merma = models.DateTimeField(help_text="Fecha y hora en que ocurrió la merma")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = "merma_produccion"
        verbose_name = "Merma de producción"
        verbose_name_plural = "Mermas de producción"
        ordering = ["-fecha_registro"]
        indexes = [
            models.Index(fields=['clasificacion']),
            models.Index(fields=['produccion_operacion']),
            models.Index(fields=['fecha_merma']),
        ]
    
    def __str__(self):
        return f"Merma {self.clasificacion} - {self.cantidad} {self.unidad_medida} - {self.produccion_operacion}"

class RegistroAreaBase(models.Model):
    """Lo común a cada renglón de la hoja de trabajo: quién, cuándo, scrap y anulación."""

    operadores = models.CharField(max_length=200,)
    hora_inicio = models.DateTimeField(null=True,blank=True,)
    hora_fin = models.DateTimeField()
    observaciones = models.TextField(blank=True,default="",)
    created_at = models.DateTimeField(auto_now_add=True)
    anulada_en = models.DateTimeField(null=True,blank=True,)
    motivo_anulacion = models.CharField(max_length=300,blank=True,default="",)
    scrap = models.OneToOneField("produccion.MermaProduccion",on_delete=models.PROTECT,related_name="+",null=True,blank=True,help_text="Scrap anotado en el mismo renglón")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+",)
    anulada_por = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+",null=True,blank=True,)

    class Meta:
        abstract = True


class RegistroPieza(RegistroAreaBase):
    """
    Una bobina (Extrusión, Flexografía, Refilado) o un paquete (Confección) que sale de la etapa.

    Guarda el pesaje; los kg que cuentan en avances, cola y WIP son los de `resultado`. Una pieza
    anulada pierde ese resultado y conserva aquí lo que se había escrito.
    """

    class Turno(models.TextChoices):
        DIURNO = "diurno", "Diurno"
        NOCTURNO = "nocturno", "Nocturno"

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="piezas",)
    resultado = models.OneToOneField("produccion.ResultadoProduccion",on_delete=models.PROTECT,related_name="pieza",null=True,blank=True,help_text="Vacío si la pieza se anuló")
    no_conforme = models.OneToOneField("produccion.MermaProduccion",on_delete=models.PROTECT,related_name="+",null=True,blank=True,help_text="Merma que genera una pieza no conforme")
    codigo = models.CharField(max_length=46,unique=True,)
    numero = models.PositiveIntegerField(help_text="Número de bobina o paquete dentro de la etapa")
    turno = models.CharField(max_length=10,choices=Turno.choices,)
    peso_bruto = models.DecimalField(max_digits=12,decimal_places=3,)
    peso_cono = models.DecimalField(max_digits=10,decimal_places=3,default=0,)
    peso_forro = models.DecimalField(max_digits=10,decimal_places=3,default=0,)
    peso_neto = models.DecimalField(max_digits=12,decimal_places=2,)
    unidades = models.PositiveIntegerField(null=True,blank=True,)
    etiquetado = models.BooleanField(default=False,)
    conforme = models.BooleanField(default=True,)
    defecto = models.CharField(max_length=200,blank=True,default="",)
    corte = models.ForeignKey("produccion.CorteRefilado",on_delete=models.PROTECT,related_name="piezas",null=True,blank=True,help_text="Refilado: corte del que salió la bobina")
    # Flexografía: la bobina que entra a imprimirse. Refilado: la que se cortó, con su peso en el corte.
    bobina_entrada = models.CharField(max_length=30,blank=True,default="",)
    peso_entrada = models.DecimalField(max_digits=12,decimal_places=3,null=True,blank=True,)
    metros = models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True,)

    class Meta:
        db_table = "registro_pieza"
        verbose_name = "Pieza registrada"
        verbose_name_plural = "Piezas registradas"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.codigo} - {self.peso_neto} kg"


class BobinaConfeccionada(RegistroAreaBase):
    """Bobina que se convirtió en bolsas. No equivale a un paquete: una bobina da para varios."""

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="bobinas_confeccionadas",)
    bobina = models.CharField(max_length=30,)
    peso = models.DecimalField(max_digits=12,decimal_places=3,null=True,blank=True,help_text="Vacío si es el saldo de una bobina ya pesada")
    unidades = models.PositiveIntegerField(help_text="Bolsas confeccionadas con la bobina")

    class Meta:
        db_table = "bobina_confeccionada"
        verbose_name = "Bobina confeccionada"
        verbose_name_plural = "Bobinas confeccionadas"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.produccion_operacion} - bobina {self.bobina}"


class CorteRefilado(RegistroAreaBase):
    """
    Bobina que entró a Refilado. Las que salieron son sus `piezas`.

    El scrap no se escribe: es lo que entró menos lo que salió.
    """

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="cortes",)
    bobina = models.CharField(max_length=30,)
    peso = models.DecimalField(max_digits=12,decimal_places=3,)

    class Meta:
        db_table = "corte_refilado"
        verbose_name = "Corte de refilado"
        verbose_name_plural = "Cortes de refilado"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.produccion_operacion} - corte de {self.bobina}"


class InsumoFlexografia(models.Model):
    """Configuración e insumos de una cámara de impresión. No descuenta inventario: lo hace la entrega de Almacenes."""

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="insumos_flexografia",)
    camara = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(6)],)
    color = models.CharField(max_length=50,)
    lpi_bcm = models.CharField(max_length=30,blank=True,default="",)
    viscosidad = models.CharField(max_length=30,blank=True,default="",)
    tinta_tipo = models.CharField(max_length=30,blank=True,default="",)
    tinta_estado = models.CharField(max_length=30,blank=True,default="",)
    tinta_inicial = models.DecimalField(max_digits=10,decimal_places=3,null=True,blank=True,)
    tinta_final = models.DecimalField(max_digits=10,decimal_places=3,null=True,blank=True,)
    solvente_tipo = models.CharField(max_length=30,blank=True,default="",)
    solvente_inicial = models.DecimalField(max_digits=10,decimal_places=3,null=True,blank=True,)
    solvente_final = models.DecimalField(max_digits=10,decimal_places=3,null=True,blank=True,)
    tesa_metros = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    raclas_metros = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    obturadores = models.PositiveIntegerField(null=True,blank=True,)
    otros = models.CharField(max_length=200,blank=True,default="",)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+",)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "insumo_flexografia"
        verbose_name = "Insumo de flexografía"
        verbose_name_plural = "Insumos de flexografía"
        ordering = ["camara"]
        constraints = [
            models.UniqueConstraint(fields=["produccion_operacion", "camara"], name="uq_insumo_flexo_camara"),
        ]

    def __str__(self):
        return f"{self.produccion_operacion} - cámara {self.camara}"


class ParadaMaquina(models.Model):
    """Tiempo que la máquina estuvo detenida durante una etapa. Sin `fin`, sigue detenida."""

    produccion_operacion = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="paradas",)
    motivo = models.CharField(max_length=300,)
    inicio = models.DateTimeField(default=timezone.now,)
    fin = models.DateTimeField(null=True,blank=True,)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="paradas_registradas",)
    cerrada_por = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="paradas_cerradas",null=True,blank=True,)

    class Meta:
        db_table = "parada_maquina"
        verbose_name = "Parada de máquina"
        verbose_name_plural = "Paradas de máquina"
        ordering = ["-inicio", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["produccion_operacion"], condition=Q(fin__isnull=True), name="uq_parada_abierta_por_etapa",
            ),
        ]

    def __str__(self):
        return f"{self.produccion_operacion} - {self.motivo}"


class TransferenciaProduccion(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADA = "aprobada", "Aprobada"
        RECHAZADA = "rechazada", "Rechazada"
        COMPLETADA = "completada", "Completada"

    operacion_origen = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="transferencias_origen",)
    operacion_destino = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="transferencias_destino",)
    cantidad_total = models.DecimalField(max_digits=12,decimal_places=2,default=0,)
    unidad_medida = models.CharField(max_length=30,default="kg",)
    estado = models.CharField(max_length=30,choices=Estado.choices,default=Estado.PENDIENTE,)
    control_calidad = models.ForeignKey("calidad.ControlCalidad",on_delete=models.PROTECT,null=True,blank=True,related_name="transferencias_produccion",)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="transferencias_produccion",)
    observaciones = models.TextField(blank=True,)
    fecha_transferencia = models.DateTimeField(null=True,blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)

    class Meta:
        db_table = "transferencia_produccion"
        verbose_name = "Transferencia de producción"
        verbose_name_plural = "Transferencias de producción"
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Transferencia {self.id} - "
            f"{self.operacion_origen} → {self.operacion_destino}"
        )

class DetalleTransferenciaProduccion(models.Model):

    transferencia = models.ForeignKey("produccion.TransferenciaProduccion",on_delete=models.PROTECT,related_name="detalles",)
    bobina = models.ForeignKey("produccion.BobinaProduccion",on_delete=models.PROTECT,related_name="detalles_transferencia",)
    cantidad = models.DecimalField(max_digits=12,decimal_places=2,)
    unidad_medida = models.CharField(max_length=30,default="kg",)
    observaciones = models.TextField(blank=True,)

    class Meta:
        db_table = "detalle_transferencia_produccion"
        verbose_name = "Detalle de transferencia"
        verbose_name_plural = "Detalles de transferencia"
        constraints = [
            models.UniqueConstraint(
                fields=["transferencia", "bobina"],
                name="unique_bobina_transferencia",
            )
        ]

    def __str__(self):
        return (
            f"{self.transferencia} - "
            f"{self.bobina.codigo}"
        )


class NotaNepa(models.Model):
    """
    Nota de entrega de producto terminado a Almacenes: uno o más ID de una misma área.

    Cada ID es una `EntregaProduccion` con sus kg, unidades y bultos. Se emite, se recibe y se
    rechaza completa, así que sus entregas comparten estado, fechas y quien entregó y autorizó.
    """

    numero = models.CharField(max_length=20,unique=True,)
    turno = models.CharField(max_length=10,choices=RegistroPieza.Turno.choices,)
    recibio = models.CharField(max_length=150,blank=True,default="",help_text="Quién la recibió en Almacenes, como referencia. La autoriza quien la cierra")

    class Meta:
        db_table = "nota_nepa"
        verbose_name = "Nota NEPA"
        verbose_name_plural = "Notas NEPA"
        ordering = ["-id"]

    def __str__(self):
        return self.numero


class EntregaProduccion(models.Model):
    """
    Kg que una etapa entrega a otra (WIP) o, si es la última, a Almacenes (NEPA). Puede ser
    parcial: quien recibe trabaja con lo confirmado sin esperar a que se termine el ID.

    en_transito → recibida, con los kg reales, o devuelta, y los kg vuelven al origen.

    Fuera de la ruta: el material puede pasar por cualquier otra área (`area_destino`) y salir de
    ella (`area_origen`), por ejemplo a Refilado por una bobina mal enrollada. Mientras tanto sigue
    a cargo de `operacion_origen`, la etapa que lo produjo o, si es `sin_procesar`, la que lo
    recibió y todavía no lo trabajó. Lo que se pierde en el paso es una entrega «baja».
    """

    class Estado(models.TextChoices):
        EN_TRANSITO = "en_transito", "En tránsito"
        RECIBIDA = "recibida", "Recibida"
        DEVUELTA = "devuelta", "Devuelta"
        BAJA = "baja", "Merma"

    class Diferencia(models.TextChoices):
        PENDIENTE = "pendiente", "Por aclarar"
        RETORNADA = "retornada", "Volvió a producción"
        BAJA = "baja", "Dada de baja"

    # Las entregas de una nota llevan el número de la nota.
    numero = models.CharField(max_length=20,)
    nota = models.ForeignKey("produccion.NotaNepa",on_delete=models.PROTECT,null=True,blank=True,related_name="entregas",help_text="Solo en una NEPA")
    operacion_origen = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,related_name="entregas_emitidas",)
    operacion_destino = models.ForeignKey("produccion.ProduccionOperacion",on_delete=models.PROTECT,null=True,blank=True,related_name="entregas_recibidas",help_text="Vacío, y sin área de destino: entrega de producto terminado a Almacenes (NEPA)")
    area_origen = models.ForeignKey("recursos.AreaProduccion",on_delete=models.PROTECT,null=True,blank=True,related_name="salidas_fuera_de_ruta",help_text="Área de paso de la que sale. Vacío: sale de la propia etapa")
    area_destino = models.ForeignKey("recursos.AreaProduccion",on_delete=models.PROTECT,null=True,blank=True,related_name="entradas_fuera_de_ruta",help_text="Área de paso, fuera de la ruta, que recibe el material")
    sin_procesar = models.BooleanField(default=False,help_text="Material que la etapa recibió y todavía no trabajó")
    motivo_desvio = models.CharField(max_length=255,blank=True,default="",help_text="Por qué el material se mueve fuera de la ruta")
    kg = models.DecimalField(max_digits=12,decimal_places=2,)
    bultos = models.PositiveIntegerField(null=True,blank=True,help_text="Cuántos rollos o paquetes se entregan. Vacío: no se anotó")
    unidades = models.PositiveIntegerField(null=True,blank=True,help_text="Solo en una NEPA: bolsas o rollos que se entregan. Vacío: no se anotó")
    estado = models.CharField(max_length=20,choices=Estado.choices,default=Estado.EN_TRANSITO,)
    calidad_por = models.CharField(max_length=150,blank=True,help_text="Quién dio el visto bueno de Calidad a esta entrega")
    observaciones = models.CharField(max_length=255,blank=True,)
    # Vacío solo en los saldos de apertura creados por la migración 0035.
    entregada_por = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="entregas_produccion",)
    entregada_en = models.DateTimeField(default=timezone.now)
    kg_recibidos = models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True,)
    cerrada_por = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="entregas_produccion_cerradas",)
    cerrada_en = models.DateTimeField(null=True,blank=True,)
    motivo = models.CharField(max_length=255,blank=True,help_text="Motivo de la diferencia al recibir o de la devolución")
    es_apertura = models.BooleanField(default=False,help_text="Saldo de apertura de un ID que ya estaba en curso al activar el WIP")
    # Solo en una NEPA que Almacenes recibió con menos kg.
    diferencia_estado = models.CharField(max_length=20,choices=Diferencia.choices,blank=True,default="",)
    diferencia_nota = models.CharField(max_length=255,blank=True,default="",)
    diferencia_por = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="diferencias_entrega_aclaradas",)
    diferencia_en = models.DateTimeField(null=True,blank=True,)

    class Meta:
        db_table = "entrega_produccion"
        verbose_name = "Entrega entre áreas"
        verbose_name_plural = "Entregas entre áreas"
        ordering = ["-entregada_en", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["numero"],condition=Q(nota__isnull=True),name="entrega_produccion_numero"),
            models.CheckConstraint(condition=Q(kg__gt=0),name="entrega_produccion_kg_positivo"),
            models.CheckConstraint(
                condition=Q(estado="recibida",kg_recibidos__gt=0,kg_recibidos__lte=models.F("kg"))
                | (~Q(estado="recibida") & Q(kg_recibidos__isnull=True)),
                name="entrega_produccion_kg_recibidos",
            ),
            models.CheckConstraint(
                condition=Q(diferencia_estado="")
                | Q(operacion_destino__isnull=True,area_destino__isnull=True,estado="recibida",kg_recibidos__lt=models.F("kg")),
                name="entrega_produccion_diferencia",
            ),
            models.CheckConstraint(
                condition=Q(operacion_destino__isnull=True) | Q(area_destino__isnull=True),
                name="entrega_produccion_un_destino",
            ),
            models.CheckConstraint(
                condition=~Q(estado="baja")
                | Q(area_origen__isnull=False,operacion_destino__isnull=True,area_destino__isnull=True),
                name="entrega_produccion_baja",
            ),
        ]

    @property
    def es_nepa(self) -> bool:
        """Entrega de producto terminado a Almacenes."""
        return self.operacion_destino_id is None and self.area_destino_id is None and self.estado != self.Estado.BAJA

    @property
    def es_reingreso(self) -> bool:
        """Vuelve a la misma etapa que lo tenía a cargo: no es material nuevo."""
        return self.operacion_destino_id == self.operacion_origen_id

    def __str__(self):
        return f"{self.numero} - {self.kg} kg"


class BobinaEntregada(models.Model):
    """Bobina o paquete que va en una entrega. Una entrega por kilos no tiene ninguna."""

    entrega = models.ForeignKey("produccion.EntregaProduccion",on_delete=models.CASCADE,related_name="bobinas",)
    pieza = models.ForeignKey("produccion.RegistroPieza",on_delete=models.PROTECT,related_name="entregas",)
    llego = models.BooleanField(default=True,help_text="Falso si faltó al recibir la entrega")

    class Meta:
        db_table = "bobina_entregada"
        verbose_name = "Bobina entregada"
        verbose_name_plural = "Bobinas entregadas"
        constraints = [models.UniqueConstraint(fields=["entrega","pieza"],name="bobina_entregada_una_vez")]

    def __str__(self):
        return f"{self.entrega} - {self.pieza}"


class ParametrosExtrusionOT(models.Model):
    """Configuración planificada de fabricación para Extrusión en una OT."""
    orden_produccion = models.OneToOneField(
        "produccion.OrdenProduccion",
        on_delete=models.PROTECT,
        related_name="parametros_extrusion",
    )
    material = models.CharField(max_length=100, blank=True, default="")
    ancho_extrusion = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Ancho doblado de la película")
    ancho_desdoblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Ancho desdoblado solicitado")
    micraje = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    metros = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    rodillo = models.ForeignKey(
        "recursos.RodilloExtrusion",
        on_delete=models.PROTECT,
        related_name="parametros_ordenes",
        null=True,
        blank=True,
    )
    tratado = models.CharField(max_length=150, blank=True, default="")
    refilado = models.CharField(max_length=50, blank=True, default="")
    laminado = models.CharField(max_length=50, blank=True, default="")
    medio = models.CharField(max_length=50, blank=True, default="")
    fuelle = models.BooleanField(null=True, blank=True)
    fuelle_izquierdo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_derecho = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_superior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_inferior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    configuracion_pelicula = models.CharField(max_length=30, blank=True, default="")
    diametro_nucleo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tipo_nucleo = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "parametros_extrusion_ot"
        verbose_name = "Parámetros de extrusión de OT"
        verbose_name_plural = "Parámetros de extrusión de OT"

    def __str__(self):
        return f"Extrusión - {self.orden_produccion.numero}"


class ParametrosFlexografiaOT(models.Model):
    """Configuración planificada de impresión para una OT."""

    class TipoTratado(models.TextChoices):
        INTERNO = "interno", "Interno"
        EXTERNO = "externo", "Externo"
        AMBAS = "ambas", "Ambas"

    class TipoTrabajo(models.TextChoices):
        NUEVO = "nuevo", "Nuevo"
        REPETICION = "repeticion", "Repetición"
        CON_CAMBIOS = "con_cambios", "Con cambios"

    class ModalidadImpresion(models.TextChoices):
        SUPERFICIE = "superficie", "Superficie"
        LAMINACION = "laminacion", "Laminación"

    orden_produccion = models.OneToOneField(
        "produccion.OrdenProduccion",
        on_delete=models.PROTECT,
        related_name="parametros_flexografia",
    )
    arte_a = models.ForeignKey(
        "recursos.Diseno", on_delete=models.PROTECT,
        related_name="ordenes_flexografia_arte_a", null=True, blank=True,
    )
    arte_b = models.ForeignKey(
        "recursos.Diseno", on_delete=models.PROTECT,
        related_name="ordenes_flexografia_arte_b", null=True, blank=True,
    )
    colores_impresion = ArrayField(
        base_field=models.CharField(max_length=50), default=list, blank=True,
    )
    cantidad_colores = models.PositiveIntegerField(default=0)
    tratamiento = models.CharField(max_length=20, blank=True, default="")
    metros_min = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    tipo_tratado = models.CharField(
        max_length=20, choices=TipoTratado.choices, blank=True, default="",
    )
    tipo_trabajo = models.CharField(
        max_length=20, choices=TipoTrabajo.choices, blank=True, default="",
    )
    modalidad_impresion = models.CharField(
        max_length=20, choices=ModalidadImpresion.choices, blank=True, default="",
    )
    peso_inicial = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    peso_final = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    fecha = models.DateField(null=True, blank=True)
    observaciones = models.TextField(blank=True, default="")
    rodillo_cara_a = models.ForeignKey(
        "recursos.Rodillo", on_delete=models.PROTECT,
        related_name="ordenes_flexografia_cara_a", null=True, blank=True,
    )
    rodillo_cara_b = models.ForeignKey(
        "recursos.Rodillo", on_delete=models.PROTECT,
        related_name="ordenes_flexografia_cara_b", null=True, blank=True,
    )
    tesa = models.CharField(max_length=150, blank=True, default="")  # Compatibilidad con registros anteriores
    tesa_catalogo = models.ForeignKey(
        "inventario.Tesa", on_delete=models.PROTECT, null=True, blank=True,
        related_name="parametros_flexografia_ot",
    )
    espesor_tesa = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    pintura = models.ForeignKey(
        "inventario.Pintura", on_delete=models.PROTECT,
        related_name="ordenes_flexografia", null=True, blank=True,
    )
    alcohol = models.ForeignKey(
        "inventario.Disolvente", on_delete=models.PROTECT,
        related_name="ordenes_flexografia_alcohol", null=True, blank=True,
    )
    solvente = models.ForeignKey(
        "inventario.Disolvente", on_delete=models.PROTECT,
        related_name="ordenes_flexografia_solvente", null=True, blank=True,
    )
    acetato = models.ForeignKey(
        "inventario.Disolvente", on_delete=models.PROTECT,
        related_name="ordenes_flexografia_acetato", null=True, blank=True,
    )
    espesor_cliche = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    pz = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    lpi = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    bcm = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    aplicacion_placa = models.CharField(max_length=150, blank=True, default="")
    viscosidad = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "parametros_flexografia_ot"
        verbose_name = "Parámetros de flexografía de OT"
        verbose_name_plural = "Parámetros de flexografía de OT"

    def __str__(self):
        return f"Flexografía - {self.orden_produccion.numero}"


class ColorParametroFlexografiaOT(models.Model):
    """Valores independientes de impresión para un color y una cara de la OT."""

    class Cara(models.TextChoices):
        A = "cara_a", "Cara A"
        B = "cara_b", "Cara B"

    parametros_flexografia = models.ForeignKey(
        ParametrosFlexografiaOT,
        on_delete=models.CASCADE,
        related_name="detalles_color",
    )
    cara = models.CharField(max_length=10, choices=Cara.choices, default=Cara.A)
    numero_color = models.PositiveSmallIntegerField()
    color = models.CharField(max_length=50, blank=True, default="")
    lpi = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    bcm = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    peso_inicial = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True, validators=[MinValueValidator(0)])
    peso_final = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True, validators=[MinValueValidator(0)])
    aplicacion = models.CharField(max_length=150, blank=True, default="")
    viscosidad = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])

    class Meta:
        db_table = "color_parametro_flexografia_ot"
        ordering = ["cara", "numero_color"]
        constraints = [
            models.UniqueConstraint(
                fields=["parametros_flexografia", "cara", "numero_color"],
                name="uq_flex_color_face_num",
            ),
            models.CheckConstraint(
                condition=models.Q(numero_color__gte=1, numero_color__lte=6),
                name="ck_flex_color_1_6",
            ),
        ]

    def __str__(self):
        return f"{self.get_cara_display()} · Color {self.numero_color}"


class ParametrosConfeccionOT(models.Model):
    """Configuración planificada de confección para una OT."""
    orden_produccion = models.OneToOneField(
        "produccion.OrdenProduccion",
        on_delete=models.PROTECT,
        related_name="parametros_confeccion",
    )
    tipo_troquel = models.CharField(max_length=100, blank=True, default="")
    tipo_sello = models.CharField(max_length=100, blank=True, default="")
    ancho_confeccion = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    largo_confeccion = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    asa = models.PositiveIntegerField(null=True, blank=True)
    numero_troquel = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "parametros_confeccion_ot"
        verbose_name = "Parámetros de confección de OT"
        verbose_name_plural = "Parámetros de confección de OT"

    def __str__(self):
        return f"Confección - {self.orden_produccion.numero}"


class HistorialCambioParametroOT(models.Model):
    """Trazabilidad de cambios en los parámetros técnicos de una OT."""
    class Area(models.TextChoices):
        EXTRUSION = "extrusion", "Extrusión"
        FLEXOGRAFIA = "flexografia", "Flexografía"
        CONFECCION = "confeccion", "Confección"

    orden_produccion = models.ForeignKey(
        "produccion.OrdenProduccion",
        on_delete=models.PROTECT,
        related_name="historial_parametros",
    )
    area = models.CharField(max_length=20, choices=Area.choices)
    campo = models.CharField(max_length=100)
    valor_anterior = models.JSONField(null=True, blank=True)
    valor_nuevo = models.JSONField(null=True, blank=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="cambios_parametros_ot",
    )
    observacion = models.TextField(blank=True, default="")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "historial_cambio_parametro_ot"
        verbose_name = "Historial de cambio de parámetro de OT"
        verbose_name_plural = "Historial de cambios de parámetros de OT"
        ordering = ["-fecha"]
        indexes = [
            models.Index(fields=["orden_produccion", "area", "fecha"], name="hist_param_ot_orden_area_idx"),
        ]

    def __str__(self):
        return f"{self.orden_produccion.numero} - {self.area} - {self.campo}"


class BorradorRevisionFabricacion(models.Model):
    """Avance temporal de la revisión técnica antes de generar una OT."""
    pedido_detalle = models.OneToOneField(
        "comercial.PedidoDetalle", on_delete=models.PROTECT,
        related_name="borrador_revision_fabricacion",
    )
    numero_registro_lote = models.PositiveBigIntegerField(null=True, blank=True)
    lote = models.CharField(max_length=200, null=True, blank=True)
    datos_revision = models.JSONField(default=dict, blank=True)
    observaciones = models.TextField(blank=True, default="")
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="borradores_revision_fabricacion_creados",
    )
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="borradores_revision_fabricacion_actualizados",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "borrador_revision_fabricacion"
        verbose_name = "Borrador de revisión de fabricación"
        verbose_name_plural = "Borradores de revisión de fabricación"

    def __str__(self):
        return f"Borrador de revisión - PedidoDetalle {self.pedido_detalle_id}"
