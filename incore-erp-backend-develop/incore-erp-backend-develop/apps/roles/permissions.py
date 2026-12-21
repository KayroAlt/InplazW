from rest_framework.permissions import BasePermission

class RolPermission(BasePermission):
    """
    Autoriza operaciones CRUD según los permisos Django
    asignados al usuario mediante sus roles.
    """

    perms_map = {
        "GET": ["%(app_label)s.view_%(model_name)s"],
        "HEAD": ["%(app_label)s.view_%(model_name)s"],
        "POST": ["%(app_label)s.add_%(model_name)s"],
        "PUT": ["%(app_label)s.change_%(model_name)s"],
        "PATCH": ["%(app_label)s.change_%(model_name)s"],
        "DELETE": ["%(app_label)s.delete_%(model_name)s"],
    }

    def has_permission(self, request, view):

        if not request.user or not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        required_permissions = self.perms_map.get(request.method)

        # Denegar métodos HTTP no contemplados.
        if not required_permissions:
            return False

        #CAMBIO PARA ROL
        queryset = getattr(view, "queryset", None)

        if queryset is not None:
            model = queryset.model
        else:
            model = view.get_queryset().model

        permissions = [
            permission % {
                "app_label": model._meta.app_label,
                "model_name": model._meta.model_name,
            }
            for permission in required_permissions
        ]

        return request.user.has_perms(permissions)




class GestionarPermisosRolPermission(BasePermission):

    def has_permission(self, request, view):

        if not request.user or not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        return request.user.has_perm(
            "roles.manage_role_permissions"
        )

