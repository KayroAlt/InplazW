from apps.comercial.models import HistorialCuentaComercial


def registrar_historial_cuenta(cuenta, usuario, accion, detalle=""):
    """Persist a concise CRM event without copying sensitive field values."""
    return HistorialCuentaComercial.objects.create(
        cuenta_comercial=cuenta,
        usuario=usuario if getattr(usuario, "is_authenticated", False) else None,
        accion=accion,
        detalle=detalle,
    )
