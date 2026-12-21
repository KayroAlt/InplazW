from django.contrib import admin

# Register your models here.

from django.contrib import admin

from .models import (
    Equipo,
    Maquinaria,
    AreaProduccion,
    Vehiculo,
    CapacidadExtrusion,
    CapacidadFlexografia,
    CapacidadConfeccion,
)


@admin.register(Equipo)
class EquipoAdmin(admin.ModelAdmin):
    list_display = (
        "codigo",
        "nombre",
        "tipo_equipo",
        "marca",
        "estado",
    )
    list_filter = ("tipo_equipo", "estado")
    search_fields = ("codigo", "nombre", "marca")


@admin.register(Maquinaria)
class MaquinariaAdmin(admin.ModelAdmin):
    list_display = ("equipo", "area_produccion")
    list_filter = ("area_produccion",)
    search_fields = ("equipo__nombre", "equipo__codigo")


@admin.register(AreaProduccion)
class AreaProduccionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "descripcion")
    search_fields = ("nombre",)


@admin.register(Vehiculo)
class VehiculoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "placa", "tipo_vehiculo", "estado")
    list_filter = ("tipo_vehiculo", "estado")
    search_fields = ("nombre", "placa")


@admin.register(CapacidadExtrusion)
class CapacidadExtrusionAdmin(admin.ModelAdmin):
    list_display = (
        "maquinaria",
        "material",
        "ancho_min",
        "ancho_max",
        "micronaje_min",
        "micronaje_max",
        "peso_min",
        "peso_max",
        "kg_h",
    )
    list_filter = ("material",)
    search_fields = ("maquinaria__equipo__nombre",)


@admin.register(CapacidadFlexografia)
class CapacidadFlexografiaAdmin(admin.ModelAdmin):
    list_display = (
        "maquinaria",
        "ancho_min",
        "ancho_max",
        "colores_min",
        "colores_max",
    )
    search_fields = ("maquinaria__equipo__nombre",)


@admin.register(CapacidadConfeccion)
class CapacidadConfeccionAdmin(admin.ModelAdmin):
    list_display = (
        "maquinaria",
        "bobina_ancho_min",
        "bobina_ancho_max",
        "producto_ancho_min",
        "producto_ancho_max",
        "velocidad_unidad_min",
    )
    search_fields = ("maquinaria__equipo__nombre",)

from django.contrib import admin
from .models import Rodillo


@admin.register(Rodillo)
class RodilloAdmin(admin.ModelAdmin):
    list_display = (
        "codigo",
        "identificacion",
        "capacidad_flexografia",
        "medida",
        "unidad",
        "estado",
    )

    list_filter = (
        "capacidad_flexografia",
        "estado",
    )

    search_fields = (
        "codigo",
        "identificacion",
    )

    ordering = ("identificacion", "codigo")
