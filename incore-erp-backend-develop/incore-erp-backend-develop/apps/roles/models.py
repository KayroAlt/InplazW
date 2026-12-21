
from django.db import models


class MetaPermisosRoles(models.Model):
    """
    Modelo auxiliar para registrar permisos administrativos
    relacionados con la gestión de roles.
    """

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            (
                "manage_role_permissions",
                "Puede administrar permisos de roles",
            ),
        ]
