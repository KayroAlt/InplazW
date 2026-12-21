from rest_framework.routers import DefaultRouter

from apps.cotizador.views import (
    CalculoCotizadorViewSet,
    MargenComercialViewSet,
    MaterialCotizadorViewSet,
    ParametroCotizadorViewSet,
    TarifaImpresionViewSet,
)

router = DefaultRouter()
router.register(r"materiales", MaterialCotizadorViewSet, basename="cotizador-material")
router.register(r"tarifas-impresion", TarifaImpresionViewSet, basename="cotizador-tarifa-impresion")
router.register(r"parametros", ParametroCotizadorViewSet, basename="cotizador-parametro")
router.register(r"margenes", MargenComercialViewSet, basename="cotizador-margen")
router.register(r"calculos", CalculoCotizadorViewSet, basename="cotizador-calculo")

urlpatterns = router.urls
