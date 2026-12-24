"""Versiones del diseño impreso: 1.0 → 1.1 con el mismo número de homologación.

Solo cambia el arte. Otra medida, material o espesor es otro producto, con su propio número.
"""
from io import BytesIO

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from PIL import Image
from rest_framework.exceptions import ValidationError

from apps.productos.models import EspecificacionBobina, EspecificacionBolsa, Producto, ProductoVersion, VersionDiseno
from apps.productos.services import foto_producto_service

EXTENSIONES = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


def _leer_arte(archivo) -> tuple[bytes, str]:
    if archivo.size > foto_producto_service.MAX_BYTES:
        raise ValidationError({"arte": "El arte supera 15 MB."})
    arte = archivo.read()
    if foto_producto_service.problema(arte):
        raise ValidationError({"arte": "No se pudo leer el arte o es una miniatura: usa el original en JPG o PNG."})
    with Image.open(BytesIO(arte)) as imagen:
        extension = EXTENSIONES.get(imagen.format)
    if extension is None:
        raise ValidationError({"arte": "El arte debe ser JPG, PNG o WEBP."})
    return arte, extension


def _copiar(objeto, **cambios):
    """Copia guardada de una fila, con los cambios indicados."""
    datos = {
        campo.attname: getattr(objeto, campo.attname)
        for campo in objeto._meta.concrete_fields if campo.name not in {"id", "created_at", "updated_at"}
    }
    return type(objeto).objects.create(**datos | cambios)


def _registrar_original(producto: Producto) -> None:
    """Guarda la 1.0 en el historial, con la foto que tenía el producto."""
    primera = producto.versiones.order_by("numero_version").first()
    original = VersionDiseno(
        producto=producto, numero=0, desde=primera, cambio="Diseño original",
        fecha=producto.fecha_homologacion or producto.created_at,
    )
    if producto.imagen and producto.imagen.storage.exists(producto.imagen.name):
        with producto.imagen.open("rb") as foto:
            original.arte.save(f"{producto.id}-v0.jpg", ContentFile(foto.read()), save=False)
    original.save()


@transaction.atomic
def cambiar_diseno(producto_id: int, archivo, cambio: str, usuario) -> VersionDiseno:
    """Los pedidos ya hechos siguen con su versión técnica, es decir, con el diseño anterior."""
    producto = Producto.objects.select_for_update().get(pk=producto_id)
    if producto.estado_homologacion != Producto.EstadoHomologacion.HOMOLOGADO:
        raise ValidationError({"producto": "El producto aún no está homologado: cambia su diseño con «Editar»."})
    anterior = producto.versiones.order_by("-numero_version").first()
    if anterior is None or not anterior.impresion:
        raise ValidationError({"producto": "El producto no lleva impresión: no tiene un diseño que cambiar."})
    arte, extension = _leer_arte(archivo)

    if not producto.disenos.exists():
        _registrar_original(producto)
    numero = producto.disenos.order_by("-numero").first().numero + 1

    producto.versiones.filter(estado=ProductoVersion.Estado.ACTIVA).update(estado=ProductoVersion.Estado.INACTIVA)
    version = _copiar(anterior, numero_version=anterior.numero_version + 1, estado=ProductoVersion.Estado.ACTIVA)
    for modelo in (EspecificacionBolsa, EspecificacionBobina):
        if especificacion := modelo.objects.filter(producto_version=anterior).first():
            _copiar(especificacion, producto_version_id=version.id)

    diseno = VersionDiseno(
        producto=producto, numero=numero, desde=version, cambio=cambio, usuario=usuario, fecha=timezone.now(),
    )
    diseno.arte.save(f"{producto.id}-v{numero}.{extension}", ContentFile(arte), save=False)
    diseno.save()
    # La foto anterior mostraría el diseño viejo en la Ficha PDF.
    foto_producto_service.guardar(producto, arte)
    return diseno
