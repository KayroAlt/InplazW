import decimal
from django.db import models
from django.db.models import Q
from django.core.exceptions import ValidationError
from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from uuid import uuid4
from pathlib import Path
from apps.comercial.storage import AlmacenPrivadoCRM
from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_ancho_doblado

class SecuenciaCuentaComercial(models.Model):
    siguiente = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "secuencia_cuenta_comercial"

    def __str__(self):
        return f"Siguiente: {self.siguiente}"

class ContactoComercial(models.Model):
    cuenta_comercial = models.ForeignKey("comercial.CuentaComercial",on_delete=models.CASCADE,related_name="contactos",)
    nombres = models.CharField(max_length=150)
    apellido_paterno = models.CharField(max_length=100, blank=True)
    apellido_materno = models.CharField(max_length=100, blank=True)
    cargo = models.CharField(max_length=100, blank=True)
    area = models.CharField(max_length=100, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    correo = models.EmailField(blank=True)
    direccion = models.CharField(max_length=300, blank=True)
    es_principal = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "contacto_comercial"
        verbose_name = "Contacto comercial"
        verbose_name_plural = "Contactos comerciales"

    def __str__(self):
        return f"{self.nombres} - {self.cuenta_comercial}"    

# Modelo comercial
class CuentaComercial(models.Model):

    class TipoPersona(models.TextChoices):
        NATURAL = "natural", "Natural"
        JURIDICA = "juridica", "Jurídica"
    class Estado(models.TextChoices):
        PROSPECTO = "prospecto", "Prospecto"
        CLIENTE = "cliente", "Cliente"
        INACTIVO = "inactivo", "Inactivo" #Inactivo creo que no va

    class TipoRelacion(models.TextChoices):
            CLIENTE = "cliente", "Cliente"
            PROVEEDOR = "proveedor", "Proveedor"
            AMBOS   = "ambos", "Ambos"
    class DocumentoIdentidad(models.TextChoices):
        CI = "ci", "CI"
        NIT = "nit", "NIT"
        RUCE = "ruce", "RUCE"
        OTRO = "otro", "OTRO" 
    class EtapaCRM(models.TextChoices):
        CONTACTO = "contacto", "Contacto"
        LEAD = "lead", "Lead"
        OPORTUNIDAD = "oportunidad", "Oportunidad"
        CLIENTE = "cliente", "Cliente"
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="cuentas_comerciales", null=True, blank=True)
    nombres = models.CharField(max_length=150, blank=True)
    apellido_paterno = models.CharField(max_length=100, blank=True)
    apellido_materno = models.CharField(max_length=100, blank=True)
    tipo_persona = models.CharField(max_length=20,choices=TipoPersona.choices)
    razon_social = models.CharField(max_length=200, blank=True)
    nombre_comercial = models.CharField(max_length=200, blank=True, default="")
    alias = models.CharField(max_length=100, blank=True, default="")
    # Empty for historical records until a salesperson classifies them.
    etapa_crm = models.CharField(max_length=20, choices=EtapaCRM.choices, blank=True, default="")
    codigo_cliente = models.PositiveIntegerField(unique=True, null=True, blank=True, verbose_name="Código de cliente", help_text="Código asignado por el sistema de ventas de INPLAZ")
    documento_identidad = models.CharField(max_length=10, choices=DocumentoIdentidad.choices, null=True, blank=True)
    numero_documento = models.CharField(max_length=20, blank=True,)
    telefono = models.CharField(max_length=30,blank=True,)
    correo = models.EmailField(max_length=254,blank=True,)
    direccion = models.CharField(max_length=300,blank=True,)
    estado = models.CharField(max_length=20,choices=Estado.choices,default=Estado.PROSPECTO,)
    tipo_relacion = models.CharField(max_length=20, choices=TipoRelacion.choices, null=True, blank=True)
    ejecutivo_asignado = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cuentas_comerciales_asignadas", null=True, blank=True,)
    fecha_alta = models.DateTimeField() #Fecha efectiva en que la cuenta comercial fue registrada/dada de alta comercialmente.
    created_at = models.DateTimeField(auto_now_add=True,) #Fecha y hora en que se creó físicamente el registro en la base de datos.
    updated_at = models.DateTimeField(auto_now=True,) #Fecha y hora de la última modificación del registro.

    class Meta:
        db_table = "cuenta_comercial"
        verbose_name = "Cuenta comercial"
        verbose_name_plural = "Cuentas comerciales"
    
    def __str__(self):
        return f"{self.nombre_comercial or self.razon_social} - {self.codigo_cliente}"


class UbicacionCuentaComercial(models.Model):
    class Departamento(models.TextChoices):
        LA_PAZ = "LP", "La Paz"
        COCHABAMBA = "CB", "Cochabamba"
        SANTA_CRUZ = "SC", "Santa Cruz"
        ORURO = "OR", "Oruro"
        POTOSI = "PT", "Potosí"
        CHUQUISACA = "CH", "Chuquisaca"
        TARIJA = "TJ", "Tarija"
        BENI = "BN", "Beni"
        PANDO = "PD", "Pando"

    cuenta_comercial = models.ForeignKey(
        CuentaComercial,
        on_delete=models.PROTECT,
        related_name="ubicaciones",
    )
    alias = models.CharField(max_length=120)
    departamento = models.CharField(max_length=2, choices=Departamento.choices)
    ciudad = models.CharField(max_length=120, blank=True, default="")
    direccion = models.CharField(max_length=300, blank=True, default="")
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    principal = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ubicacion_cuenta_comercial"
        verbose_name = "Ubicación de cuenta comercial"
        verbose_name_plural = "Ubicaciones de cuentas comerciales"
        constraints = [
            models.UniqueConstraint(
                fields=["cuenta_comercial"],
                condition=Q(principal=True, activo=True),
                name="uq_ubicacion_principal_activa_cuenta",
            ),
            models.CheckConstraint(
                condition=Q(latitud__isnull=True) | (Q(latitud__gte=-90) & Q(latitud__lte=90)),
                name="ck_ubicacion_latitud_rango",
            ),
            models.CheckConstraint(
                condition=Q(longitud__isnull=True) | (Q(longitud__gte=-180) & Q(longitud__lte=180)),
                name="ck_ubicacion_longitud_rango",
            ),
        ]

    def __str__(self):
        return f"{self.alias} - {self.cuenta_comercial}"


def documento_cuenta_upload_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"comercial/documentos_cuentas/{instance.cuenta_comercial_id}/{uuid4().hex}{extension}"


class DocumentoCuentaComercial(models.Model):
    class Tipo(models.TextChoices):
        CONTRATO = "contrato", "Contrato"
        ORDEN_COMPRA = "orden_compra", "Orden de compra"
        LICITACION = "licitacion", "Licitación"
        OTRO = "otro", "Otro"

    cuenta_comercial = models.ForeignKey(
        CuentaComercial,
        on_delete=models.PROTECT,
        related_name="documentos",
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    referencia = models.CharField(max_length=200, blank=True, default="")
    vigencia_hasta = models.DateField(null=True, blank=True)
    activo = models.BooleanField(default=True)
    archivo = models.FileField(
        upload_to=documento_cuenta_upload_path,
        storage=AlmacenPrivadoCRM(),
    )
    nombre_archivo = models.CharField(max_length=255)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documentos_cuentas_comerciales",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "documento_cuenta_comercial"
        ordering = ["-created_at", "id"]
        verbose_name = "Documento de cuenta comercial"
        verbose_name_plural = "Documentos de cuentas comerciales"

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.cuenta_comercial}"


class HistorialCuentaComercial(models.Model):
    cuenta_comercial = models.ForeignKey(
        CuentaComercial,
        on_delete=models.PROTECT,
        related_name="historial_crm",
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historial_cuentas_comerciales",
    )
    accion = models.CharField(max_length=100)
    detalle = models.TextField(blank=True, default="")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "historial_cuenta_comercial"
        ordering = ["-fecha", "-id"]
        verbose_name = "Evento de historial de cuenta comercial"
        verbose_name_plural = "Historial de cuentas comerciales"

    def __str__(self):
        return f"{self.accion} - {self.cuenta_comercial}"

#ClienteProducto
class CuentaComercialProducto(models.Model):
    cuenta_comercial = models.ForeignKey("comercial.CuentaComercial",on_delete=models.PROTECT,related_name="productos_asociados")
    producto = models.ForeignKey("productos.Producto",on_delete=models.PROTECT,related_name="cuentas_comerciales")
    activo = models.BooleanField(default=True)
    fecha_asignacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cuenta_comercial_producto"
        constraints = [
            models.UniqueConstraint(
                fields=["cuenta_comercial", "producto"],
                name="unique_cuenta_comercial_producto",
            )
        ]
#Actividad Comercial representa que hizo la ejecutiva
class ActividadComercial(models.Model):
    class Tipo(models.TextChoices):
        LLAMADA = "llamada", "Llamada"
        WHATSAPP = "whatsapp", "WhatsApp"
        CORREO = "correo", "Correo"
        REUNION = "reunion", "Reunión"
        VISITA = "visita", "Visita"
        SEGUIMIENTO = "seguimiento", "Seguimiento"
 
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        EN_PROCESO = "en_proceso", "En proceso"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    cuenta_comercial = models.ForeignKey("comercial.CuentaComercial",on_delete=models.PROTECT, related_name="actividades")
    solicitud_comercial = models.ForeignKey("comercial.SolicitudComercial", on_delete=models.PROTECT, related_name="actividades", null=True, blank=True,)
    cotizacion_version = models.ForeignKey("comercial.CotizacionVersion", on_delete=models.SET_NULL, related_name="actividades", null=True, blank=True)
    cotizaciones_relacionadas = models.ManyToManyField("comercial.Cotizacion", related_name="actividades_comerciales", blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="actividades_comerciales",)
    tipo = models.CharField(max_length=30,choices=Tipo.choices,)
    descripcion = models.TextField()
    fecha_programada = models.DateTimeField()
    fecha_proxima = models.DateTimeField(null=True, blank=True)
    fecha_completada = models.DateTimeField(null=True,blank=True,)
    estado = models.CharField( max_length=20,choices=Estado.choices,)
    resultado = models.TextField(null=True,blank=True,)
    observaciones_privadas = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)

    class Meta:
        db_table = "actividad_comercial"
        verbose_name = "Actividad comercial"
        verbose_name_plural = "Actividades comerciales"
        indexes = [
            models.Index(
                fields=[
                    "usuario",
                    "fecha_programada",
                    "estado",
                ],
                name="ix_act_com_resp_fecha_estado",
            ),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.cuenta_comercial}"


class SolicitudComercial(models.Model):

    class TipoLugarEntrega(models.TextChoices):
        CASA_MATRIZ = "casa_matriz", "INPLAZ - Casa Matriz"
        CLIENTE = "cliente", "Ubicación del cliente"
        ENVIO_INTERIOR = "envio_interior", "Envío al interior"
        SUCURSAL = "sucursal", "Recojo en sucursal"


    class DepartamentoBolivia(models.TextChoices):
        LA_PAZ = "LP", "La Paz"
        COCHABAMBA = "CB", "Cochabamba"
        SANTA_CRUZ = "SC", "Santa Cruz"
        ORURO = "OR", "Oruro"
        POTOSI = "PT", "Potosí"
        CHUQUISACA = "CH", "Chuquisaca"
        TARIJA = "TJ", "Tarija"
        BENI = "BN", "Beni"
        PANDO = "PD", "Pando"
    
    class SucursalEntrega(models.TextChoices):
        MONTES = "montes", "Sucursal Av. Montes"
        SANTA_CRUZ = "sucursal_santa_cruz", "Sucursal Santa Cruz"

    class Prioridad(models.TextChoices):
        BAJA = "baja", "Baja"
        NORMAL = "normal", "Normal"
        ALTA = "alta", "Alta"
        URGENTE = "urgente", "Urgente"

    class Estado(models.TextChoices):
        RECIBIDA = "recibida", "Recibida"
        EN_NEGOCIACION = "en_negociacion", "En negociación"
        EN_VIABILIDAD = "en_viabilidad", "En viabilidad"
        APROBADA = "aprobada", "Aprobada"
        ESPERANDO_RESPUESTA = "esperando_respuesta", "Esperando respuesta"
        CONFIRMADA = "confirmada", "Confirmada"
        RECHAZADA = "rechazada", "Rechazada"
        CERRADA_SIN_RESPUESTA = "cerrada_sin_respuesta", "Cerrada sin respuesta"
        VENCIDA = "vencida", "Vencida"
        CONVERTIDA = "convertida", "Convertida"
        CANCELADA = "cancelada", "Cancelada"

    cuenta_comercial = models.ForeignKey("comercial.CuentaComercial",on_delete=models.PROTECT,related_name="solicitudes",)
    #Permite que el frontend conozca todos los contactos asociados.
    contacto = models.ForeignKey("comercial.ContactoComercial",on_delete=models.SET_NULL, null=True, blank=True, related_name="solicitudes",)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="solicitudes_comerciales",)
    fecha = models.DateTimeField()
    descripcion = models.TextField()
    cantidad_unidades = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    cantidad_kg = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True,)
    fecha_entrega = models.DateField(null=True, blank=True,)
    observaciones = models.TextField(blank=True)
    prioridad = models.CharField(max_length=20,choices=Prioridad.choices,)
    estado = models.CharField(max_length=30,choices=Estado.choices,)
    lugar_entrega = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    #ENTREGAS
    tipo_lugar_entrega = models.CharField(max_length=20, choices=TipoLugarEntrega.choices, default=TipoLugarEntrega.CASA_MATRIZ,)
    departamento_entrega = models.CharField(max_length=2, choices=DepartamentoBolivia.choices, blank=True,)
    empresa_transporte = models.CharField(max_length=150, blank=True,)
    sucursal_entrega = models.CharField(max_length=20, choices=SucursalEntrega.choices, blank=True,)
    class Meta:
        db_table = "solicitud_comercial"
        verbose_name = "Solicitud comercial"
        verbose_name_plural = "Solicitudes comerciales"

        indexes = [
            models.Index(
                fields=[
                    "cuenta_comercial",
                    "fecha",
                ],
                name="ix_sol_com_cuenta_fecha",
            ),
        ]

    def __str__(self):
        return f"Solicitud #{self.id} - {self.cuenta_comercial}"

class EspecificacionProductoSolicitado(models.Model):

    class TipoCapa(models.TextChoices):
        MONOCAPA = "monocapa", "Monocapa"
        BICAPA = "bicapa", "Bicapa"
        TRICAPA = "tricapa", "Tricapa"
    class Material(models.TextChoices):
        PEAD = "PEAD", "PEAD"
        PEBD = "PEBD", "PEBD"
        PP = "PP", "PP"
        BOPP = "BOPP", "BOPP"
        OTRO = "OTRO", "Otro"

    class Opacidad(models.TextChoices):
        ALTA = "alta", "Alta"
        MEDIA = "media", "Media"
        BAJA = "baja", "Baja"
    class TipoImpresion(models.TextChoices):
        CORRIDA = "corrida", "Corrida"
        DIMENSIONADA = "dimensionada", "Dimensionada"
    
    class PosicionImpresion(models.TextChoices):
        CENTRADA = "centrada", "Centrada"
        PERSONALIZDA = "personalizada", "Personalizada"

    class CaraImpresion(models.TextChoices):
        UNA_CARA = "una_cara", "Una cara"
        DOS_CARAS = "dos_caras", "Dos caras"

    class TipoTratamientoImpresion(models.TextChoices):
        SOLIDO = "solido", "Color sólido"
        DEGRADADO = "degradado", "Degradado"
        TRAMEADO = "trameado", "Trameado"
    
    class TratamientosAcabadosEspeciales(models.TextChoices):
        FILM_AROMATIZADO = "film_aromatizado", "Film Aromatizado"
        OXOBIODEGRADABLE = "oxobiodegradable", "Oxobiodegradable"
        PERFORADA = "perforada", "Perforada"
        PRECORTE = "precorte", "Precorte"
        ANTIDESLIZANTE = "antideslizante", "Antideslizante"
        PROTECCION_UV = "proteccion_uv", "Protección UV"

    solicitud_comercial = models.ForeignKey("comercial.SolicitudComercial",on_delete=models.PROTECT,related_name="especificaciones_producto",)
    diseno = models.ForeignKey("recursos.Diseno",on_delete=models.PROTECT, null=True, blank=True, related_name="especificaciones_solicitadas")
    capas = models.CharField(max_length=20, choices=TipoCapa.choices, default=TipoCapa.MONOCAPA)
    cara_impresion = models.CharField(max_length=20, choices=CaraImpresion.choices, blank=True,)
    categoria_producto = models.ForeignKey("productos.ProductoCategoria",on_delete=models.PROTECT,related_name="especificaciones_solicitadas",)
    material = models.CharField(max_length=20, choices=Material.choices)
    material_cotizador = models.ForeignKey(
        "cotizador.MaterialCotizador",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="especificaciones_comerciales",
    )
    apto_alimento = models.BooleanField(default=False,)
    micraje = models.DecimalField(max_digits=8,decimal_places=2,null=True,blank=True,)
    color_bolsa = models.CharField(max_length=100,blank=True,)
    impresion = models.BooleanField(default=False,)
    color_impresion = ArrayField(base_field=models.CharField(max_length=50),default=list,blank=True,)
    archivo_color_impresion = models.FileField(upload_to="comercial/archivos_impresion/", null=True, blank=True)
    colores_cara_a = models.PositiveSmallIntegerField(null=True, blank=True,)
    colores_cara_b = models.PositiveSmallIntegerField(null=True, blank=True,)
    tipo_impresion_cara_a = models.CharField(max_length=20,blank=True,choices=TipoImpresion.choices)
    tipo_impresion_cara_b = models.CharField(max_length=20,blank=True,choices=TipoImpresion.choices)
    posicion_impresion = models.CharField(max_length=20,choices=PosicionImpresion.choices,null=True,blank=True,)
    numero_rodillo_cara_a = models.CharField(max_length=50, blank=True,)
    numero_rodillo_cara_b = models.CharField(max_length=50, blank=True,)
    denominacion_arte_cara_a = models.CharField(max_length=150, blank=True,)
    denominacion_arte_cara_b = models.CharField(max_length=150, blank=True,)
    referencia_diseno = models.TextField(blank=True,)
    distancia_impresion_superior = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    distancia_impresion_inferior = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    distancia_impresion_izquierda = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    distancia_impresion_derecha = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    tratamiento_impresion = models.CharField(max_length=20, choices=TipoTratamientoImpresion.choices, default=TipoTratamientoImpresion.SOLIDO,)
    otras_caracteristicas = models.TextField(blank=True,)
    opacidad = models.CharField(max_length=20, choices=Opacidad.choices, blank=True,)
    tratamientos_acabados_especiales = ArrayField(base_field=models.CharField(max_length=30, choices=TratamientosAcabadosEspeciales.choices),default=list,blank=True,)
    producto_version_creado = models.ForeignKey(
        "productos.ProductoVersion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="especificaciones_origen"
    )
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "especificacion_producto_solicitado"
        verbose_name = "Especificación de producto solicitado"
        verbose_name_plural = "Especificaciones de productos solicitados"

    def __str__(self):
        return f"{self.solicitud_comercial} - {self.categoria_producto}"

class EspecificacionProductoSolicitadoVersion(models.Model):
    """Versión de una especificación de producto solicitado.
    
    Mantiene el historial de cambios cuando el cliente modifica el requerimiento.
    Cada versión congela la información tal como fue en ese momento.
    """
    especificacion_producto_solicitado = models.ForeignKey(
        "comercial.EspecificacionProductoSolicitado",
        on_delete=models.PROTECT,
        related_name="versiones"
    )
    version = models.PositiveIntegerField()
    
    # Campos de especificación (copiados de EspecificacionProductoSolicitado)
    diseno = models.ForeignKey("recursos.Diseno", on_delete=models.PROTECT, null=True, blank=True, related_name="versiones_especificaciones")
    capas = models.CharField(max_length=20, choices=EspecificacionProductoSolicitado.TipoCapa.choices)
    cara_impresion = models.CharField(max_length=20, choices=EspecificacionProductoSolicitado.CaraImpresion.choices, blank=True)
    categoria_producto = models.ForeignKey("productos.ProductoCategoria", on_delete=models.PROTECT)
    material = models.CharField(max_length=20, choices=EspecificacionProductoSolicitado.Material.choices)
    material_cotizador = models.ForeignKey(
        "cotizador.MaterialCotizador",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="versiones_especificaciones_comerciales",
    )
    apto_alimento = models.BooleanField(default=False)
    micraje = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    color_bolsa = models.CharField(max_length=100, blank=True)
    impresion = models.BooleanField(default=False)
    color_impresion = ArrayField(base_field=models.CharField(max_length=50), default=list, blank=True)
    archivo_color_impresion = models.FileField(upload_to="comercial/archivos_impresion/", null=True, blank=True)
    colores_cara_a = models.PositiveSmallIntegerField(null=True, blank=True,)
    colores_cara_b = models.PositiveSmallIntegerField(null=True, blank=True,)
    tipo_impresion_cara_a = models.CharField(max_length=20, blank=True, choices=EspecificacionProductoSolicitado.TipoImpresion.choices)
    tipo_impresion_cara_b = models.CharField(max_length=20, blank=True, choices=EspecificacionProductoSolicitado.TipoImpresion.choices)
    posicion_impresion = models.CharField(max_length=20, choices=EspecificacionProductoSolicitado.PosicionImpresion.choices, null=True, blank=True)
    numero_rodillo_cara_a = models.CharField(max_length=50, blank=True,)
    numero_rodillo_cara_b = models.CharField(max_length=50, blank=True,)
    denominacion_arte_cara_a = models.CharField(max_length=150, blank=True,)
    denominacion_arte_cara_b = models.CharField(max_length=150, blank=True,)
    referencia_diseno = models.TextField(blank=True,)
    distancia_impresion_superior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    distancia_impresion_inferior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    distancia_impresion_izquierda = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    distancia_impresion_derecha = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tratamiento_impresion = models.CharField(max_length=20, choices=EspecificacionProductoSolicitado.TipoTratamientoImpresion.choices, default=EspecificacionProductoSolicitado.TipoTratamientoImpresion.SOLIDO)
    otras_caracteristicas = models.TextField(blank=True)
    opacidad = models.CharField(max_length=20, choices=EspecificacionProductoSolicitado.Opacidad.choices, blank=True)
    tratamientos_acabados_especiales = ArrayField(base_field=models.CharField(max_length=30, choices=EspecificacionProductoSolicitado.TratamientosAcabadosEspeciales.choices), default=list, blank=True)
    
    motivo_cambio = models.TextField(blank=True)
    fecha_version = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    
    class Meta:
        db_table = "especificacion_producto_solicitado_version"
        verbose_name = "Versión de especificación de producto solicitado"
        verbose_name_plural = "Versiones de especificaciones de productos solicitados"
        constraints = [
            models.UniqueConstraint(
                fields=["especificacion_producto_solicitado", "version"],
                name="unique_especificacion_version"
            )
        ]
        ordering = ["-version"]
    
    def __str__(self):
        return f"V{self.version} - {self.especificacion_producto_solicitado}"

class EspecificacionBolsaSolicitada(models.Model):

    class TipoTroquel(models.TextChoices):
        PLANA = "plana", "Plana"
        CAMISETA = "camiseta", "Camiseta"
        BOUTIQUE = "boutique", "Boutique"
        BOUTIQUE_REFORZADA = "boutique_reforzada", "Boutique reforzada"
        RINONERA = "rinonera", "Riñonera"
        ASA = "asa", "Asa"
        SOLAPA = "solapa", "Solapa"
        ADHESIVA = "adhesiva", "Adhesiva"
        CIERRE_FACIL = "cierre_facil", "Cierre fácil"
        SELLO_DOBLE_FONDO = "sello_doble_fondo", "Sello doble fondo"

    class TipoSello(models.TextChoices):
        LATERAL = "lateral", "Lateral"
        FONDO = "fondo", "Fondo"
        NINGUNO = "ninguno", "Ninguno"

    class TipoPestana(models.TextChoices):
        SIN_PESTANA = "sin_pestana", "Sin pestaña"
        SUPERIOR = "superior", "Superior"
        INFERIOR = "inferior", "Inferior"
        AMBAS = "ambas", "Superior e inferior"

        
    especificacion_producto_solicitado = models.OneToOneField("comercial.EspecificacionProductoSolicitado", on_delete=models.PROTECT, related_name="especificacion_bolsa",)
    ancho_doblado = models.DecimalField(max_digits=10,decimal_places=2,)
    ancho_desdoblado = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    largo_doblado = models.DecimalField(max_digits=10,decimal_places=2,)
    largo_desdoblado = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle = models.BooleanField(default=False,)
    fuelle_izquierdo = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle_derecho = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle_inferior = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    fuelle_superior = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    tipo_troquel = models.CharField(max_length=100,blank=True, choices=TipoTroquel.choices)
    tipo_sello = models.CharField(max_length=100,blank=False, choices=TipoSello.choices)
    pestana = models.CharField(max_length=20, choices=TipoPestana.choices, default=TipoPestana.SIN_PESTANA,)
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


class EspecificacionBolsaSolicitadaVersion(models.Model):
    """Versión de especificación de bolsa solicitada.
    
    Sincronizada con EspecificacionProductoSolicitadoVersion.
    """
    especificacion_producto_version = models.ForeignKey(
        "comercial.EspecificacionProductoSolicitadoVersion",
        on_delete=models.PROTECT,
        related_name="especificacion_bolsa_version"
    )
    # Campos de especificación (copiados de EspecificacionBolsaSolicitada)
    ancho_doblado = models.DecimalField(max_digits=10, decimal_places=2)
    ancho_desdoblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    largo_doblado = models.DecimalField(max_digits=10, decimal_places=2)
    largo_desdoblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle = models.BooleanField(default=False)
    fuelle_izquierdo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_derecho = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_inferior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_superior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tipo_troquel = models.CharField(max_length=100, blank=True, choices=EspecificacionBolsaSolicitada.TipoTroquel.choices)
    tipo_sello = models.CharField(max_length=100, blank=False, choices=EspecificacionBolsaSolicitada.TipoSello.choices)
    pestana = models.CharField(max_length=20, choices=EspecificacionBolsaSolicitada.TipoPestana.choices, default=EspecificacionBolsaSolicitada.TipoPestana.SIN_PESTANA)
    acabado_especial = models.CharField(max_length=100, blank=True, default="")
    otras_caracteristicas = models.TextField(blank=True)

    def save(self, *args, **kwargs):
        if self._state.adding:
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

        return super().save(*args, **kwargs)

class EspecificacionBobinaSolicitada(models.Model):
    class ConfiguracionPelicula(models.TextChoices):
        TUBULAR = "tubular", "Tubular"
        CORTE_LATERAL = "corte_lateral", "Corte laterial"
        CORTE_SEPARACION = "corte_separacion", "Corete Separación"
    especificacion_producto_solicitado = models.OneToOneField("comercial.EspecificacionProductoSolicitado", on_delete=models.PROTECT, related_name="especificacion_bobina",)
    ancho_doblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    ancho_desdoblado = models.DecimalField(max_digits=10, decimal_places=2,null=True, blank=True)
    largo_doblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    largo_desdoblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_derecho = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_izquierdo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_superior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_inferior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    configuracion_pelicula = models.CharField(max_length=30,choices=ConfiguracionPelicula.choices,blank=True)
    diametro = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    diametro_nucleo = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    tipo_nucleo = models.CharField(max_length=100,blank=True,)
    peso = models.DecimalField(max_digits=10,decimal_places=2,null=True,blank=True,)
    longitud = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,)
    otras_caracteristicas = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)

    def save(self, *args, **kwargs):
        if self.ancho_desdoblado is not None:
            from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_dimensiones_bobina

            dimensiones = normalizar_y_calcular_dimensiones_bobina({
                "ancho_desdoblado": self.ancho_desdoblado,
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
        db_table = "especificacion_bobina_solicitada"
        verbose_name = "Especificación de bobina solicitada"
        verbose_name_plural = "Especificaciones de bobinas solicitadas"

    def __str__(self):
        return f"Especificación - {self.especificacion_producto_solicitado}"

class EspecificacionBobinaSolicitadaVersion(models.Model):
    """Versión de especificación de bobina solicitada.
    
    Sincronizada con EspecificacionProductoSolicitadoVersion.
    """
    class ConfiguracionPelicula(models.TextChoices):
        TUBULAR = "tubular", "Tubular"
        CORTE_LATERAL = "corte_lateral", "Corte laterial"
        CORTE_SEPARACION = "corte_separacion", "Corete Separación"
        
    especificacion_producto_version = models.ForeignKey(
        "comercial.EspecificacionProductoSolicitadoVersion",
        on_delete=models.PROTECT,
        related_name="especificacion_bobina_version"
    )
    # Campos de especificación (copiados de EspecificacionBobinaSolicitada)
    ancho_doblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    ancho_desdoblado = models.DecimalField(max_digits=10, decimal_places=2,null=True, blank=True)
    largo_doblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    largo_desdoblado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_derecho = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_izquierdo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_superior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fuelle_inferior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    diametro = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    configuracion_pelicula = models.CharField(max_length=30,choices=ConfiguracionPelicula.choices,blank=True)
    diametro_nucleo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tipo_nucleo = models.CharField(max_length=100, blank=True)
    peso = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    longitud = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    otras_caracteristicas = models.TextField(blank=True)

    def save(self, *args, **kwargs):
        if self.ancho_desdoblado is not None:
            from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_dimensiones_bobina

            dimensiones = normalizar_y_calcular_dimensiones_bobina({
                "ancho_desdoblado": self.ancho_desdoblado,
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
        db_table = "especificacion_bobina_solicitada_version"
        verbose_name = "Versión de especificación de bobina solicitada"
        verbose_name_plural = "Versiones de especificaciones de bobina solicitada"
    
    def __str__(self):
        return f"Versión bobina - {self.especificacion_producto_version}"

class VarianteColorSolicitada(models.Model):
    especificacion_producto_solicitado = models.ForeignKey(
        "comercial.EspecificacionProductoSolicitado",
        on_delete=models.PROTECT,
        related_name="variantes_color",
    )
    color = models.CharField(max_length=100,)
    cantidad = models.DecimalField(max_digits=10,decimal_places=2,)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "variante_color_solicitada"
        verbose_name = "Variante de color solicitada"
        verbose_name_plural = "Variantes de color solicitadas"

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "especificacion_producto_solicitado",
                    "color",
                ],
                name="unique_color_por_especificacion",
            )
        ]
    def __str__(self):
        return f"{self.color} - {self.cantidad}"



class Comunicacion(models.Model):

    class MotivoRechazo(models.TextChoices):
        PRECIO = "precio", "Precio"
        COMPETENCIA = "competencia", "Competencia"
        PLAZO = "plazo", "Plazo de entrega"
        CARACTERISTICAS = "caracteristicas", "No cumple características"
        SIN_RESPUESTA = "sin_respuesta", "Sin respuesta"
        CANCELACION_CLIENTE = "cancelacion_cliente", "Cancelación del cliente"
        OTRO = "otro", "Otro"  

    class Tipo(models.TextChoices):
        LLAMADA = "llamada", "Llamada"
        CORREO = "correo", "Correo"
        MENSAJE = "mensaje", "Mensaje"
        REUNION = "reunion", "Reunión"
        VISITA = "visita", "Visita"
        OTRO = "otro", "Otro"
    
    class Medio(models.TextChoices):
        TELEFONO = "telefono", "Teléfono"
        EMAIL = "email", "Correo electrónico"
        WHATSAPP = "whatsapp", "WhatsApp"
        PRESENCIAL = "presencial", "Presencial"
        VIDEOLLAMADA = "videollamada", "Videollamada"
        OTRO = "otro", "Otro"
    
    class Direccion(models.TextChoices):
        SALIENTE = "saliente", "Ejecutivo -> Cliente"
        ENTRANTE = "entrante", "Cliente -> Ejecutivo"

    class EventoOferta(models.TextChoices):
        NINGUNO = "", "Sin evento de oferta"
        ENVIO = "envio", "Envío de oferta"
        SEGUIMIENTO = "seguimiento", "Seguimiento"
        NEGOCIACION = "negociacion", "Respuesta de negociación"
        ACEPTACION = "aceptacion", "Aceptación"
        RECHAZO = "rechazo", "Rechazo"
        CIERRE = "cierre", "Cierre"


    solicitud_comercial = models.ForeignKey("comercial.SolicitudComercial",on_delete=models.PROTECT,related_name="comunicaciones",)
    cotizacion_version = models.ForeignKey("comercial.CotizacionVersion", on_delete=models.SET_NULL, related_name="comunicaciones", null=True, blank=True)
    evento_oferta = models.CharField(max_length=20, choices=EventoOferta.choices, blank=True, default="")
    motivo_rechazo = models.CharField(max_length=30, choices=MotivoRechazo.choices, blank=True, default="")
    # Automated opportunity closure has no human actor. Keep the event in the
    # same audit stream while allowing its actor to be absent.
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="comunicaciones_comerciales", null=True, blank=True)
    tipo = models.CharField(max_length=30, choices=Tipo.choices,)
    medio = models.CharField(max_length=30, choices=Medio.choices,)
    direccion = models.CharField(max_length=20, choices=Direccion.choices, null=True, blank=True,)
    asunto = models.CharField(max_length=200,null=True,blank=True,)
    contenido = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)
    class Meta:
        db_table = "comunicacion"
        verbose_name = "Comunicación"
        verbose_name_plural = "Comunicaciones"

        indexes = [
            models.Index(
                fields=[
                    "solicitud_comercial",
                    "created_at",
                ],
                name="ix_com_sol_created_at",
            ),
        ]

    def __str__(self):
        return f"{self.tipo} - {self.solicitud_comercial_id}"

#La cotización representa la propuesta comercial 
# generada para una solicitud y tiene una relación 1:N con SolicitudComercial.
class Cotizacion(models.Model):

    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador",
        ACTIVA = "activa", "Activa",
        CERRADA = "cerrada", "Cerrada"
        ANULADA = "anulada", "Anulada"
    #Usamos PROTECT porque no queremos eliminar una solicitud que tenga cotizaciones históricas asociadas.
    solicitud_comercial = models.ForeignKey("comercial.SolicitudComercial",on_delete=models.PROTECT,related_name="cotizaciones",)
    numero = models.CharField(max_length=50,unique=True,)
    fecha_emision = models.DateTimeField()
    fecha_vencimiento = models.DateField(null=True,blank=True,)
    estado = models.CharField(max_length=20, choices=Estado.choices)
    created_at = models.DateTimeField(auto_now_add=True,)
    updated_at = models.DateTimeField(auto_now=True,)

    class Meta:
        db_table = "cotizacion"
        verbose_name = "Cotización"
        verbose_name_plural = "Cotizaciones"

    def __str__(self):
        return self.numero

class CotizacionVersion(models.Model):
    class Moneda(models.TextChoices):
            BOB = "BOB", "Boliviano"
            USD = "USD", "Dólares"
    class Estado(models.TextChoices):
            BORRADOR = "borrador", "Borrador"
            ENVIADA = "enviada", "Enviada"
            ACEPTADA = "aceptada", "Aceptada"
            RECHAZADA = "rechazada", "Rechazada"
            ANULADA = "anulada", "Anulada"
    class VentaPor(models.TextChoices):
            BOLSA = "bolsa", "Bolsa",
            KILO = "kilo", "Kilo",
            BOBINA = "bobina", "bobina",

    cotizacion = models.ForeignKey("comercial.Cotizacion",on_delete=models.CASCADE,related_name="versiones",)
    version  = models.PositiveIntegerField()
    moneda = models.CharField(max_length=3,choices=Moneda.choices, default=Moneda.BOB)
    precio_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.BORRADOR)
    venta_por = models.CharField(max_length=20, choices=VentaPor.choices, default=VentaPor.BOLSA)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="versiones_cotizacion_creadas")
    forma_pago = models.CharField(max_length=100, blank=True, default="")
    validez_dias = models.PositiveSmallIntegerField(null=True, blank=True)
    plazo_entrega_dias = models.PositiveSmallIntegerField(null=True, blank=True)
    tipo_dias = models.CharField(
        max_length=12,
        choices=[("calendario", "Calendario"), ("habiles", "Hábiles")],
        default="calendario",
    )
    inicio_plazo = models.CharField(
        max_length=20,
        choices=[
            ("confirmacion", "Desde confirmación"),
            ("anticipo", "Desde anticipo"),
            ("emision", "Desde emisión"),
        ],
        default="confirmacion",
    )
    fecha_entrega_comprometida = models.DateField(null=True, blank=True)
    tipo_lugar_entrega = models.CharField(
        max_length=30,
        choices=SolicitudComercial.TipoLugarEntrega.choices,
        default=SolicitudComercial.TipoLugarEntrega.CASA_MATRIZ,
    )
    departamento_destino = models.CharField(
        max_length=2,
        choices=SolicitudComercial.DepartamentoBolivia.choices,
        blank=True,
        default="",
    )
    ciudad_destino = models.CharField(max_length=120, blank=True, default="")
    ubicacion_cliente = models.ForeignKey(
        "comercial.UbicacionCuentaComercial",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cotizaciones_versiones_entrega",
    )
    sucursal_inplaz = models.CharField(max_length=100, blank=True, default="")
    observaciones_comerciales = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotizacion_version"
        verbose_name = "Versión de cotización"
        verbose_name_plural = "Versiones de cotización"

        constraints = [
            models.UniqueConstraint(
                fields=["cotizacion", "version"],
                name="unique_cotizacion_version"
            )
        ]

        ordering = ["cotizacion", "-version"]

    def __str__(self):
        return f"{self.cotizacion} - Versión {self.version}"


class EvidenciaEnvioCotizacion(models.Model):
    class TipoEvento(models.TextChoices):
        ENVIO = "envio", "Envío"
        SEGUIMIENTO = "seguimiento", "Seguimiento"
        ACEPTACION = "aceptacion", "Aceptación"
        RECHAZO = "rechazo", "Rechazo"

    class Medio(models.TextChoices):
        TELEFONO = "telefono", "Teléfono"
        EMAIL = "email", "Correo electrónico"
        WHATSAPP = "whatsapp", "WhatsApp"
        PRESENCIAL = "presencial", "Presencial"
        VIDEOLLAMADA = "videollamada", "Videollamada"
        OTRO = "otro", "Otro"

    class TipoEvidencia(models.TextChoices):
        DEPOSITO = "deposito", "Depósito"
        CONTRATO = "contrato", "Contrato"
        LICITACION = "licitacion", "Licitación"
        ORDEN_COMPRA = "orden_compra", "Orden de compra"
        EMAIL = "email", "Correo"
        WHATSAPP = "whatsapp", "WhatsApp"
        OTRO = "otro", "Otro"

    cotizacion_version = models.ForeignKey(CotizacionVersion, on_delete=models.PROTECT, related_name="evidencias_envio")
    comunicacion = models.ForeignKey("comercial.Comunicacion", on_delete=models.SET_NULL, related_name="evidencias", null=True, blank=True)
    tipo_evento = models.CharField(max_length=20, choices=TipoEvento.choices, default=TipoEvento.ENVIO)
    tipo_evidencia = models.CharField(max_length=20, choices=TipoEvidencia.choices, blank=True, default="")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="evidencias_envio_cotizacion")
    medio = models.CharField(max_length=30, choices=Medio.choices)
    detalle = models.TextField()
    archivo = models.FileField(upload_to="comercial/evidencias_envio/", storage=AlmacenPrivadoCRM(), null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "evidencia_envio_cotizacion"

class CotizacionDetalle(models.Model):
    cotizacion_version = models.ForeignKey("comercial.CotizacionVersion", on_delete=models.PROTECT,related_name="detalles")
    especificacion_producto_solicitado_version = models.ForeignKey(
        "comercial.EspecificacionProductoSolicitadoVersion",
        on_delete=models.PROTECT,
        related_name="detalles_cotizacion",
        null=True,
        blank=True
    )
    producto_version = models.ForeignKey("productos.ProductoVersion", on_delete=models.PROTECT, related_name="detalles_cotizacion_compat", null=True, blank=True)
    costo_estimado = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    precio_lista = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    descuento_porcentaje = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    cantidad = models.DecimalField(max_digits=12, decimal_places=2,)
    precio_unitario = models.DecimalField(max_digits=12,decimal_places=2,)
    precio_total = models.DecimalField(max_digits=12, decimal_places=2,)
    # Unit is stored per line so mixed bag/roll quotes do not inherit the
    # single legacy CotizacionVersion.venta_por value.
    unidad_comercial = models.CharField(max_length=20, blank=True, default="")
    venta_por = models.CharField(
        max_length=20,
        choices=CotizacionVersion.VentaPor.choices,
        default=CotizacionVersion.VentaPor.BOLSA,
    )
    peso_unitario_kg = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    peso_kg = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cotizacion_detalle"
        verbose_name = "Detalle de cotización"
        verbose_name_plural = "Detalles de cotización"
        constraints = [
            models.CheckConstraint(
                condition=Q(especificacion_producto_solicitado_version__isnull=False)
                | Q(producto_version__isnull=False),
                name="cot_detalle_requiere_producto_o_especificacion",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.especificacion_producto_solicitado_version_id and not self.producto_version_id:
            raise ValidationError("Debe asociarse una versión de especificación o una versión de producto.")

    def __str__(self):
        return f"{self.cotizacion_version} - {self.producto_version}"

class Pedido(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        CONFIRMADO = "confirmado", "Confirmado"
        HABILITADO_PRODUCCION = (
            "habilitado_produccion",
            "habilitado para produccion",
        )
        EN_PRODUCCION = "en_produccion", "En producción"
        FINALIZADO = "finalizado", "Finalizado"
        CANCELADO = "cancelado", "Cancelado"

    cotizacion_version = models.ForeignKey("comercial.CotizacionVersion", on_delete=models.PROTECT,related_name="pedidos",)
    # CotizacionVersion is retained as the immutable origin of this order.
    # This one-to-one identifies the quote lineage whose accepted revisions
    # are tracked by PedidoVersionAceptada.
    cotizacion = models.OneToOneField(
        "comercial.Cotizacion",
        on_delete=models.PROTECT,
        related_name="pedido_comercial",
        null=True,
        blank=True,
    )
    cuenta_comercial = models.ForeignKey("comercial.CuentaComercial", on_delete=models.PROTECT, related_name="pedidos")
    numero = models.CharField(max_length=50, unique=True,)
    fecha_pedido = models.DateTimeField()
    estado = models.CharField(max_length=30, choices=Estado.choices,)
    aprobado_comercialmente_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pedidos_aprobados_comercialmente",
        null=True,
        blank=True,
    )
    fecha_aprobacion_comercial = models.DateTimeField(null=True, blank=True)
    observaciones_aprobacion_comercial = models.TextField(blank=True, default="")
    habilitado_produccion_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pedidos_habilitados_produccion",
        null=True,
        blank=True,
    )
    fecha_habilitacion_produccion = models.DateTimeField(null=True, blank=True)
    observaciones_habilitacion_produccion = models.TextField(blank=True, default="")
    fecha_entrega_comprometida = models.DateTimeField()
    observaciones = models.TextField(blank=True)
    codigo_erp = models.CharField(max_length=100, blank=True, default="")
    anticipo_recibido = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    dias_credito = models.PositiveSmallIntegerField(default=0)
    referencia_comprobante = models.CharField(max_length=200, blank=True, default="")
    fecha_vencimiento_contrato = models.DateField(null=True, blank=True)
    documento_cuenta = models.ForeignKey(
        "comercial.DocumentoCuentaComercial",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pedidos",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        db_table = "pedido"
        verbose_name = "Pedido"
        verbose_name_plural = "Pedidos"
        permissions = [
            ("approve_pedido_comercial", "Puede aprobar comercialmente un pedido"),
            ("enable_pedido_produccion", "Puede habilitar un pedido para producción"),
        ]

    def __str__(self):
        return self.numero
    
class PedidoDetalle(models.Model):
    pedido = models.ForeignKey("comercial.Pedido", on_delete=models.PROTECT,related_name="detalles",)
    version_aceptada = models.ForeignKey(
        "comercial.PedidoVersionAceptada",
        on_delete=models.PROTECT,
        related_name="detalles",
        null=True,
        blank=True,
    )
    especificacion_producto_solicitado_version = models.ForeignKey(
        "comercial.EspecificacionProductoSolicitadoVersion",
        on_delete=models.PROTECT,
        related_name="detalles_pedido",
        null=True,
        blank=True
    )
    producto_version = models.ForeignKey("productos.ProductoVersion", on_delete=models.PROTECT, related_name="detalles_pedido_compat", null=True, blank=True)
    cantidad = models.DecimalField(max_digits=12, decimal_places=2,)
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=2,)
    precio_total = models.DecimalField(max_digits=12, decimal_places=2,)
    unidad_comercial = models.CharField(max_length=20, blank=True, default="")
    venta_por = models.CharField(
        max_length=20,
        choices=CotizacionVersion.VentaPor.choices,
        default=CotizacionVersion.VentaPor.BOLSA,
    )
    # Fuente canónica por producto. Los campos equivalentes de borrador y OT
    # conservan una copia para sus flujos y documentos existentes.
    numero_registro_lote = models.PositiveBigIntegerField(null=True, blank=True)
    lote = models.CharField(max_length=200, null=True, blank=True)
    peso_kg = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    ancho_corte = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Ancho final en cm si la bobina se corta a medida. Vacío: no pasa por Refilado.",
    )
    fecha_entrega_comprometida = models.DateTimeField()
    observaciones = models.TextField(blank=True,)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "pedido_detalle"
        verbose_name = "Detalle de pedido"
        verbose_name_plural = "Detalles de pedido"
        constraints = [
            models.UniqueConstraint(
                fields=["numero_registro_lote"],
                condition=Q(numero_registro_lote__isnull=False),
                name="uq_pedido_detalle_registro_lote",
            ),
            models.CheckConstraint(
                condition=(
                    Q(numero_registro_lote__isnull=True, lote__isnull=True)
                    | Q(numero_registro_lote__isnull=False, lote__isnull=False)
                ),
                name="ck_pedido_det_lote_pair",
            ),
            models.CheckConstraint(
                condition=(
                    Q(numero_registro_lote__isnull=True)
                    | Q(numero_registro_lote__gt=0)
                ),
                name="ck_pedido_det_lote_positive",
            ),
            models.CheckConstraint(
                condition=Q(especificacion_producto_solicitado_version__isnull=False)
                | Q(producto_version__isnull=False),
                name="pedido_detalle_requiere_producto_o_especificacion",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.especificacion_producto_solicitado_version_id and not self.producto_version_id:
            raise ValidationError("Debe asociarse una versión de especificación o una versión de producto.")

    def __str__(self):
        return f"{self.pedido} - {self.producto_version}"


class PedidoVersionAceptada(models.Model):
    """Immutable commercial snapshot for one accepted quote revision."""

    pedido = models.ForeignKey(
        "comercial.Pedido",
        on_delete=models.PROTECT,
        related_name="versiones_aceptadas",
    )
    cotizacion_version = models.OneToOneField(
        "comercial.CotizacionVersion",
        on_delete=models.PROTECT,
        related_name="pedido_version_aceptada",
    )
    comunicacion_aceptacion = models.ForeignKey(
        "comercial.Comunicacion",
        on_delete=models.PROTECT,
        related_name="versiones_pedido_aceptadas",
        null=True,
        blank=True,
    )
    moneda = models.CharField(max_length=3, choices=CotizacionVersion.Moneda.choices)
    precio_total = models.DecimalField(max_digits=12, decimal_places=2)
    condiciones_comerciales = models.JSONField(default=dict, blank=True)
    vigente = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "pedido_version_aceptada"
        ordering = ["pedido_id", "cotizacion_version__version"]
        constraints = [
            models.UniqueConstraint(
                fields=["pedido"],
                condition=Q(vigente=True),
                name="uq_ped_version_aceptada_vigente",
            ),
            models.UniqueConstraint(
                fields=["pedido", "cotizacion_version"],
                name="uq_ped_version_aceptada_quote",
            ),
            models.CheckConstraint(
                condition=Q(precio_total__gte=0),
                name="ck_ped_version_aceptada_precio_no_negativo",
            ),
        ]

    def __str__(self):
        return f"{self.pedido} - {self.cotizacion_version}"


class RevisionTecnicaOferta(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        OBSERVADA = "observada", "Observada"
        APROBADA = "aprobada", "Aprobada"

    cotizacion_version = models.OneToOneField("comercial.CotizacionVersion",on_delete=models.PROTECT,related_name="revision_tecnica",null=True,blank=True,)
    pedido_version_aceptada = models.OneToOneField("comercial.PedidoVersionAceptada",on_delete=models.PROTECT,related_name="revision_tecnica",null=True,blank=True,)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    responsable_produccion = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="revisiones_tecnicas_responsables",
        null=True,
        blank=True,
    )
    observacion_general = models.TextField(blank=True, default="")
    fecha_inicio = models.DateTimeField(null=True, blank=True)
    fecha_finalizacion = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "revision_tecnica_oferta"
        ordering = ["-created_at", "-id"]
        permissions = [
            ("evaluate_revisiontecnicaoferta", "Puede evaluar técnicamente productos de una oferta"),
        ]
        constraints = [
        models.CheckConstraint(
            condition=(
                Q(cotizacion_version__isnull=False, pedido_version_aceptada__isnull=True)
                | Q(cotizacion_version__isnull=True, pedido_version_aceptada__isnull=False)
            ),
            name="ck_revision_tecnica_un_solo_origen",
        ),
    ]

    def __str__(self):
        if self.cotizacion_version_id:
            return f"Revisión técnica de {self.cotizacion_version}"

        if self.pedido_version_aceptada_id:
            return f"Revisión técnica de {self.pedido_version_aceptada}"

        return f"Revisión técnica #{self.pk}"


class RevisionTecnicaProducto(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADO = "aprobado", "Aprobado"
        OBSERVADO = "observado", "Observado"

    revision = models.ForeignKey("comercial.RevisionTecnicaOferta",on_delete=models.PROTECT,related_name="productos",)
    cotizacion_detalle = models.ForeignKey("comercial.CotizacionDetalle",on_delete=models.PROTECT,related_name="evaluaciones_tecnicas",null=True,blank=True,)
    pedido_detalle = models.ForeignKey("comercial.PedidoDetalle",on_delete=models.PROTECT,related_name="evaluaciones_tecnicas",null=True,blank=True,)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    observacion_tecnica = models.TextField(blank=True, default="")
    especificacion_snapshot = models.JSONField(default=dict, blank=True)
    evaluador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="evaluaciones_tecnicas_producto",
        null=True,
        blank=True,
    )
    fecha_evaluacion = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "revision_tecnica_producto"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["revision", "cotizacion_detalle"],
                condition=Q(cotizacion_detalle__isnull=False),
                name="uq_revision_tecnica_cotizacion_detalle",
            ),

            models.UniqueConstraint(
                fields=["revision", "pedido_detalle"],
                condition=Q(pedido_detalle__isnull=False),
                name="uq_revision_tecnica_pedido_detalle",
            ),
            models.CheckConstraint(
                condition=(~Q(estado="observado") | ~Q(observacion_tecnica="")),
                name="ck_revision_observado_requiere_texto",
            ),
            models.CheckConstraint(
                condition=(
                    Q(cotizacion_detalle__isnull=False, pedido_detalle__isnull=True)
                    | Q(cotizacion_detalle__isnull=True, pedido_detalle__isnull=False)
                ),
                name="ck_revision_producto_un_solo_detalle",
            ),
        ]
        def __str__(self):
            if self.cotizacion_detalle_id:
                return f"{self.revision} - detalle de cotización {self.cotizacion_detalle_id}"

            if self.pedido_detalle_id:
                return f"{self.revision} - detalle de pedido {self.pedido_detalle_id}"

            return f"{self.revision} - producto #{self.pk}"


    

