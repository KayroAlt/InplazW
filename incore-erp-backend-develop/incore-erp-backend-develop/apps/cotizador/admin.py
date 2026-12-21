from django.contrib import admin

from apps.cotizador.models import (
    CalculoCotizador,
    MargenComercial,
    MaterialCotizador,
    ParametroCotizador,
    TarifaImpresion,
)


@admin.register(MaterialCotizador)
class MaterialCotizadorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "costo_por_kg", "activo", "orden", "updated_at")
    list_filter = ("activo",)
    search_fields = ("nombre",)
    ordering = ("orden", "nombre")


@admin.register(TarifaImpresion)
class TarifaImpresionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "costo_por_kg", "activo", "orden", "updated_at")
    list_filter = ("activo",)
    search_fields = ("nombre",)
    ordering = ("orden", "nombre")


@admin.register(ParametroCotizador)
class ParametroCotizadorAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "valor", "unidad", "editable_en_calculo", "activo")
    list_filter = ("activo", "editable_en_calculo")
    readonly_fields = ("codigo",)


@admin.register(MargenComercial)
class MargenComercialAdmin(admin.ModelAdmin):
    list_display = ("nombre", "porcentaje", "activo", "orden")
    list_filter = ("activo",)


@admin.register(CalculoCotizador)
class CalculoCotizadorAdmin(admin.ModelAdmin):
    list_display = ("id", "cliente_nombre", "material_nombre", "cantidad_kg", "precio_venta_kg", "precio_total", "factura", "created_at")
    list_filter = ("factura", "created_at")
    search_fields = ("cliente_nombre", "material_nombre", "usuario__username")
    readonly_fields = tuple(field.name for field in CalculoCotizador._meta.fields)
    date_hierarchy = "created_at"
