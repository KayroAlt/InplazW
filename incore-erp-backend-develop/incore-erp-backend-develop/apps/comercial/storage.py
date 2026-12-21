from django.conf import settings
from django.core.files.storage import FileSystemStorage


class AlmacenPrivadoCRM(FileSystemStorage):
    """Almacena adjuntos CRM fuera de MEDIA_ROOT para servirlos por API autenticada."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("location", settings.BASE_DIR / "private_media")
        kwargs.setdefault("base_url", None)
        super().__init__(*args, **kwargs)
