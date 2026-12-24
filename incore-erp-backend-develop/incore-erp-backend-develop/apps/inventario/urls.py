#URLS rutas mediante el frontend podrá acceder a las views.
from rest_framework.routers import DefaultRouter
from apps.inventario.views import (
    AlmacenViewSet,
    MateriaPrimaViewSet,
    PinturaViewSet,
    InventarioViewSet,
    MovimientoInventarioViewSet,
    TesaViewSet,
    DisolventeViewSet,
)
from apps.inventario.mezclado_views import (
    DevolucionMezclaViewSet,
    DistribucionMezclaViewSet,
    KardexMezclaViewSet,
    MateriaPrimaMezcladoViewSet,
    MaterialGeneralViewSet,
    MezclaViewSet,
    NecesidadesMezclaViewSet,
    OrdenMezcladoViewSet,
    PreparadaViewSet,
)
from apps.inventario.tintas_views import (
    ArticuloTintasViewSet,
    DevolucionTintasViewSet,
    PedidoTintasViewSet,
    TintasViewSet,
)

router = DefaultRouter()
router.register(r"almacenes", AlmacenViewSet, basename="almacen")
router.register(r"materias-primas", MateriaPrimaViewSet,basename="materia-prima"),
router.register(r"pinturas", PinturaViewSet,basename="pintura"),
router.register(r"inventarios", InventarioViewSet,basename="inventario"),
router.register(r"movimientos-inventario",MovimientoInventarioViewSet,basename="movimiento-inventario")
router.register(r"tesas", TesaViewSet, basename="tesa")
router.register(r"disolventes", DisolventeViewSet, basename="disolvente")
router.register(r"mezclado/materias-primas", MateriaPrimaMezcladoViewSet, basename="mezclado-materia-prima")
router.register(r"mezclado/generales", MaterialGeneralViewSet, basename="mezclado-general")
router.register(r"mezclado/mezclas", MezclaViewSet, basename="mezclado-mezcla")
router.register(r"mezclado/necesidades", NecesidadesMezclaViewSet, basename="mezclado-necesidad")
router.register(r"mezclado/ordenes", OrdenMezcladoViewSet, basename="mezclado-orden")
router.register(r"mezclado/preparadas", PreparadaViewSet, basename="mezclado-preparada")
router.register(r"mezclado/kardex", KardexMezclaViewSet, basename="mezclado-kardex")
router.register(r"mezclado/distribucion", DistribucionMezclaViewSet, basename="mezclado-distribucion")
router.register(r"mezclado/devoluciones", DevolucionMezclaViewSet, basename="mezclado-devolucion")
# Tintas y solventes: pedido de Flexografía, entrega de Almacenes y devolución.
router.register(r"tintas/articulos", ArticuloTintasViewSet, basename="tintas-articulo")
router.register(r"tintas/pedidos", PedidoTintasViewSet, basename="tintas-pedido")
router.register(r"tintas/devoluciones", DevolucionTintasViewSet, basename="tintas-devolucion")
router.register(r"tintas", TintasViewSet, basename="tintas")

urlpatterns = router.urls
