"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import(
    TokenObtainPairView,
    TokenRefreshView,
)
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)

urlpatterns = [
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/schema/swagger-ui/",SpectacularSwaggerView.as_view(url_name="schema"),name="swagger-ui",),
    path("api/schema/redoc/",SpectacularRedocView.as_view(url_name="schema"),name="redoc",),
    path('admin/', admin.site.urls),
    path("api/v1/usuarios/",include("apps.usuarios.urls")),
    path("api/v1/roles/",include("apps.roles.urls")),
    path("api/v1/auth/", include("apps.auth.urls")),
    path("api/v1/productos/", include("apps.productos.urls")),
    path("api/v1/recursos/", include("apps.recursos.urls")),
    path("api/v1/comercial/", include("apps.comercial.urls")),
    path("api/v1/usuarios/", include("apps.usuarios.urls")),
    path("api/v1/viabilidad/",include("apps.viabilidad.urls")),
    path("api/v1/produccion/", include("apps.produccion.urls")),
    path("api/v1/inventario/", include("apps.inventario.urls")),
    path("api/v1/calidad/",include("apps.calidad.urls")),
    path("api/v1/despacho/",include("apps.despacho.urls")),
    path("api/v1/notificacion/",include("apps.notificacion.urls")),
    path("api/v1/token/", TokenObtainPairView.as_view()),
    path("api/v1/token/refresh/", TokenRefreshView.as_view()),
    path("api/v1/cotizador/", include("apps.cotizador.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

