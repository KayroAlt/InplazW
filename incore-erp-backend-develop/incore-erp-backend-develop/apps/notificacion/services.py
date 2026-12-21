from apps.notificacion.models import Notificacion


def crear_notificacion_unica(**datos):
    clave = datos.pop("clave_evento")
    notificacion, _ = Notificacion.objects.get_or_create(
        clave_evento=clave,
        defaults=datos,
    )
    return notificacion
