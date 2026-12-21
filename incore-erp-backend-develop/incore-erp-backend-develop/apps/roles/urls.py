from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import RoleViewSet, GestionarPermisosRolView, CatalogoPermisosView

router = DefaultRouter()
router.register('', RoleViewSet, basename='roles')

urlpatterns = [
    path('permisos-disponibles/', CatalogoPermisosView.as_view(), name='catalogo-permisos'),
    path('', include(router.urls)),

    # Consultar, asignar, actualizar y eliminar permisos de un rol
    path('<int:role_id>/permisos/', GestionarPermisosRolView.as_view(), name='gestionar_permisos_rol'),
]
