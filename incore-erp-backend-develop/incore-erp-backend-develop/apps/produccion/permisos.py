"""Quién puede hacer qué en la ejecución de producción.

- Jefe de Producción: crea y aprueba rutas, cambia máquinas, da la calidad final y reabre etapas rechazadas.
- Operador de Producción: inicia, registra producción y merma, y finaliza.
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission

GRUPO_JEFE = "Jefe de Producción"
GRUPO_OPERADOR = "Operador de Producción"


def puede_gestionar(usuario) -> bool:
    if not usuario or not usuario.is_authenticated:
        return False
    return bool(
        usuario.is_superuser
        or usuario.groups.filter(name=GRUPO_JEFE).exists()
        or usuario.has_perm("produccion.change_ordenproduccion")
    )


def puede_ejecutar(usuario) -> bool:
    if not usuario or not usuario.is_authenticated:
        return False
    return bool(
        usuario.groups.filter(name=GRUPO_OPERADOR).exists()
        or usuario.has_perm("produccion.change_produccionoperacion")
        or puede_gestionar(usuario)
    )


class GestionProduccionPermission(BasePermission):
    message = "Solo el Jefe de Producción puede realizar esta acción."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or puede_gestionar(request.user)


class EjecucionProduccionPermission(BasePermission):
    message = "Solo un Operador o el Jefe de Producción puede registrar la ejecución."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or puede_ejecutar(request.user)
