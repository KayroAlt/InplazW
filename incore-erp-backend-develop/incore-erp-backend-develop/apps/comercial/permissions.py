from rest_framework.permissions import BasePermission


class IsAuthenticatedAndDenyTechnicalProductionWrites(BasePermission):
    """Technical Production may assess products but not edit commercial specs."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser or request.method in {"GET", "HEAD", "OPTIONS"}:
            return True
        return not user.has_perm("comercial.evaluate_revisiontecnicaoferta")
