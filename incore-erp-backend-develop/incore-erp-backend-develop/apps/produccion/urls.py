#URLS rutas mediante el frontend podrá acceder a las views.

from rest_framework.routers import DefaultRouter

from apps.produccion.views import (
    OrdenProduccionViewSet,
    OrdenProduccionDetalleViewSet,
    PlanProduccionViewSet,
    PlanDetalleViewSet,
    ColaOperacionViewSet,
    RutaProduccionViewSet,
    PasoRutaViewSet,
    RutaOperacionViewSet,
    OrdenRutaViewSet,
    ProduccionOperacionViewSet,
    DosificacionViewSet,
    DosificacionProductoViewSet,
    DosificacionDetalleViewSet,
    ConsumoProduccionViewSet,
    ControlCalidadViewSet,
    TransferenciaProduccionViewSet,
    ResultadoProduccionViewSet,
)
from apps.produccion.ejecucion_views import EjecucionViewSet
from apps.produccion.liberacion_views import LiberacionViewSet
from apps.produccion.programacion_views import CronogramaViewSet
from apps.produccion.registro_views import RegistroViewSet
from apps.produccion.wip_views import NotaNepaViewSet, WipViewSet
from apps.produccion.revision_tecnica_views import (
    RevisionTecnicaOfertaViewSet,
    RevisionTecnicaProductoViewSet,
)

router = DefaultRouter()
router.register(r"ordenes-produccion", OrdenProduccionViewSet,basename="orden-produccion"),
router.register(r"ordenes-produccion-detalles", OrdenProduccionDetalleViewSet,basename="orden-produccion-detalle"),
router.register(r"planes-produccion", PlanProduccionViewSet,basename="plan-produccion"),
router.register(r"planes-detalles", PlanDetalleViewSet,basename="plan-detalle"),
router.register(r"colas-operacion", ColaOperacionViewSet,basename="cola-operacion"),
router.register(r"rutas-produccion", RutaProduccionViewSet,basename="ruta-produccion"),
router.register(r"pasos-ruta", PasoRutaViewSet, basename="paso-ruta"),
router.register(r"rutas-operacion", RutaOperacionViewSet,basename="ruta-operacion"),
router.register(r"ordenes-rutas", OrdenRutaViewSet,basename="orden-ruta"),
router.register(r"producciones-operaciones", ProduccionOperacionViewSet, basename="produccion-operacion")
router.register(r"dosificaciones", DosificacionViewSet, basename="dosificacion"),
router.register(r"dosificaciones-productos", DosificacionProductoViewSet, basename="dosificacion-producto"),
router.register(r"dosificaciones-detalles", DosificacionDetalleViewSet, basename="dosificacion-detalle"),
router.register(r"consumos-produccion", ConsumoProduccionViewSet, basename="consumo-produccion"),
router.register(r"transferencias", TransferenciaProduccionViewSet, basename="transferencia-produccion"),
router.register(r"controles-calidad", ControlCalidadViewSet,basename="control-calidad"),
router.register(r"resultados-produccion", ResultadoProduccionViewSet,basename="resultado-produccion"),
router.register(r"revisiones-tecnicas", RevisionTecnicaOfertaViewSet, basename="revision-tecnica-oferta")
router.register(r"revision-tecnica-productos", RevisionTecnicaProductoViewSet, basename="revision-tecnica-producto")
# Programación: cronogramas semanales por área.
router.register(r"cronogramas", CronogramaViewSet, basename="cronograma")
# Ejecución: lectura de rutas, etapas y registros por ID.
router.register(r"ejecucion", EjecucionViewSet, basename="ejecucion")
# Registro por área: hoja de trabajo del operador en cada etapa.
router.register(r"registro", RegistroViewSet, basename="registro")
# Notas NEPA: van antes de WIP, que comparte la ruta.
router.register(r"wip/notas", NotaNepaViewSet, basename="nota-nepa")
# WIP: entregas entre áreas, movimientos y kardex por ID.
router.register(r"wip", WipViewSet, basename="wip")
router.register(r"liberacion", LiberacionViewSet, basename="liberacion")

urlpatterns = router.urls
