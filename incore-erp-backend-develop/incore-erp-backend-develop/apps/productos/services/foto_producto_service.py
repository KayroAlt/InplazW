"""Foto del producto: subida desde la pantalla o incrustada en el Excel (columna FOTO DEL PRODUCTO)."""
from __future__ import annotations

import hashlib
from io import BytesIO
from zipfile import ZipFile

from django.core.files.base import ContentFile
from django.db import transaction
from openpyxl import load_workbook
from PIL import Image, ImageOps

from rest_framework.exceptions import ValidationError

from apps.productos.models import Producto

LADO_MINIMO = 80  # por debajo es la miniatura que deja Excel al comprimir: no se distingue el producto
LADO_MAXIMO = 1200
MAX_BYTES = 15 * 1024 * 1024
PREFIJO_EXCEL = "excel-"  # en el nombre del archivo: distingue la foto del Excel de la subida a mano


def leer_fotos(archivo, columna: int) -> dict[int, bytes]:
    """Bytes de la foto por número de fila. La fila es la de la esquina superior de la imagen."""
    archivo.seek(0)
    with ZipFile(archivo) as contenido:
        if not any(nombre.startswith("xl/media/") for nombre in contenido.namelist()):
            return {}
    archivo.seek(0)
    fotos: dict[int, bytes] = {}
    for imagen in load_workbook(archivo).worksheets[0]._images:
        desde = getattr(imagen.anchor, "_from", None)
        if desde is None:
            continue
        hasta = getattr(imagen.anchor, "to", None) or desde
        if desde.col <= columna <= hasta.col:
            fotos.setdefault(desde.row + 1, imagen._data())
    return fotos


def _huella(foto: bytes) -> str:
    return hashlib.sha256(foto).hexdigest()[:16]


def problema(foto: bytes) -> str | None:
    """Por qué la foto no sirve, o None."""
    try:
        with Image.open(BytesIO(foto)) as imagen:
            ancho, alto = imagen.size
            imagen.verify()
    except Exception:  # Pillow lanza tipos distintos según el daño de la imagen
        return "La foto no se pudo leer: usa JPG o PNG."
    if max(ancho, alto) < LADO_MINIMO:
        return f"La foto es una miniatura de {ancho}×{alto} píxeles y no se distingue el producto: usa la original."
    return None


def es_la_misma(producto: Producto, foto: bytes) -> bool:
    return _huella(foto) in (producto.imagen.name or "")


def subida_a_mano(producto: Producto) -> bool:
    return bool(producto.imagen) and f"/{PREFIJO_EXCEL}" not in producto.imagen.name


def subir(producto: Producto, archivo) -> None:
    """Foto elegida en la pantalla. Vale también para productos homologados."""
    if archivo.size > MAX_BYTES:
        raise ValidationError({"foto": "La foto supera 15 MB."})
    foto = archivo.read()
    if motivo := problema(foto):
        raise ValidationError({"foto": motivo})
    guardar(producto, foto)


def guardar(producto: Producto, foto: bytes, prefijo: str = "") -> None:
    """La huella va en el nombre del archivo: así se sabe después si el Excel trae la misma foto."""
    with Image.open(BytesIO(foto)) as original:
        imagen = ImageOps.exif_transpose(original).convert("RGBA")
    imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    fondo = Image.new("RGB", imagen.size, "white")
    fondo.paste(imagen, mask=imagen.getchannel("A"))
    salida = BytesIO()
    fondo.save(salida, "JPEG", quality=88)

    anterior, almacen = producto.imagen.name, producto.imagen.storage
    producto.imagen.save(f"{prefijo}{producto.id}-{_huella(foto)}.jpg", ContentFile(salida.getvalue()), save=False)
    producto.save(update_fields=["imagen", "updated_at"])
    if anterior:
        transaction.on_commit(lambda: almacen.delete(anterior))
