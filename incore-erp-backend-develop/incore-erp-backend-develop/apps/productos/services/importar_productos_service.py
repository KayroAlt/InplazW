"""Importación de productos desde Excel (.xlsx).

CODIGO es el número de homologación: lo importado queda homologado con ese número. Un producto
que ya existe recibe lo que cambió en el Excel, como versión técnica nueva, y conserva su número
de homologación. Una celda vacía no borra nada, y el fuelle, el troquel y la pestaña ya registrados
no cambian: solo se completan si faltaban. La columna PRECIO se ignora: el precio sale del color (ver precio_service).
"""
from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from rest_framework.exceptions import ValidationError

from apps.produccion.services.programacion_service import normalizar
from apps.productos.models import (
    EspecificacionBobina,
    EspecificacionBolsa,
    FichaTecnica,
    PresentacionProducto,
    Producto,
    ProductoCategoria,
    ProductoSubcategoria,
    ProductoVersion,
)
from apps.productos.services.bolsa_dimensions import (
    normalizar_y_calcular_dimensiones_bobina,
    normalizar_y_calcular_dimensiones_bolsa,
)
from apps.productos.services import foto_producto_service
from apps.productos.services.precio_service import Precios

MAX_BYTES = 50 * 1024 * 1024  # con las fotos incrustadas
MAX_FILAS = 5000

# Encabezado del Excel → nombre interno. Se comparan sin tildes ni mayúsculas.
COLUMNAS = {
    "CODIGO": "codigo", "DETALLE": "nombre", "CATEGORIA": "categoria", "SUBCATEGORIA": "subcategoria",
    "UNIDAD MEDIDA": "unidad", "COLOR": "color", "MATERIAL": "material",
    "ESTRUCTURA DE CAPAS/LAMINADO": "capas", "ESPESOR": "espesor",
    "ANCHO (DOBLADO)": "ancho_doblado", "ANCHO (DESDOBLADO)": "ancho", "LARGO (DESDOBLADO)": "largo",
    "DESCRIPCION FUELLE": "fuelle", "DESCRIPCION DE TROQUEL": "troquel", "TIPO SELLO": "sello",
    "CONTENIDO": "contenido", "PRESENTACION": "presentacion", "APTO PARA ALIMENTOS": "alimentos",
    "TIPO IMPRESION": "tipo_impresion", "DISEÑO DE IMPRESION": "diseno_colores",
    "COLORES DE IMPRESIÓN": "num_colores", "COLORES CARA POSTERIOR": "num_colores_b", "DISEÑO FRONTAL": "arte_a", "DISEÑO POSTERIOR": "arte_b",
    "DESCRIPCION": "descripcion", "PAIS DE ORIGEN": "pais", "ESTADO": "estado",
    "MARCA": "marca", "AREA DE COBERTURA": "area_cobertura", "CONTENIDO BASE": "contenido_base",
    "DISEÑO IMPRESION": "diseno_impresion", "DIMENSIONES AREA DE IMPRESION": "area_impresion",
    "ALM UV": "proteccion_uv", "ALM TEMPERATURA": "temperatura", "ALM APILAMIENTO": "apilamiento",
    "ALM DAÑOS MECANICOS": "danos_mecanicos", "ALM LIMPIEZA": "limpieza",
    "USO 1": "uso_1", "USO 2": "uso_2", "USO 3": "uso_3",
    "FOTO DEL PRODUCTO": "foto",
    "VENTAJA 1": "ventaja_1", "VENTAJA 2": "ventaja_2", "VENTAJA 3": "ventaja_3",
}
# Campos de la ficha técnica que se copian tal como vienen.
TEXTOS_FICHA = (
    "marca", "area_cobertura", "presentacion", "contenido_base", "area_impresion",
    "proteccion_uv", "temperatura", "apilamiento", "danos_mecanicos", "limpieza",
)
EJEMPLOS = [
    {"codigo": 900001, "nombre": "BLS. PEAD 30x40x20 - BLANCO (Fajo de 100 unidades)", "categoria": "BOLSAS ALTA",
     "subcategoria": "TIPO CAMISETA", "unidad": "BOLSA", "color": "BLANCO", "material": "PEAD", "capas": "MONOCAPA",
     "espesor": "20 Micras", "ancho_doblado": "20 cm", "ancho": "30 cm", "largo": "40 cm", "fuelle": "5 cm a cada lado",
     "troquel": "Tipo camiseta", "sello": "Fondo con pestaña", "contenido": 100, "presentacion": "Fajo",
     "alimentos": "NO", "tipo_impresion": "Dimensionada", "diseno_colores": "LOGO; ROJO", "num_colores": 1,
     "arte_a": "LOGO", "estado": "TRUE", "marca": "INPLAZ SRL", "contenido_base": "BOLSA", "area_impresion": "5 cm a cada lado",
     "uso_1": "Empaque y transporte de productos.", "ventaja_1": "Fácil manipulación."},
    {"codigo": 900002, "nombre": "BOB. PEBD 100x70x100 - NEGRO", "categoria": "ROLLOS BAJA", "subcategoria": "DOBLES DE 70 MICRAS",
     "unidad": "ROLLO", "color": "NEGRO", "material": "PEBD", "capas": "MONOCAPA", "espesor": "70 Micras",
     "ancho": "100 cm", "largo": "100 Metros", "presentacion": "TUBULAR", "alimentos": "NO", "estado": "TRUE"},
]
MATERIALES = ("PEBD", "PEAD", "BOPP", "PP")
TROQUELES = [  # el orden importa: «boutique reforzada» antes que «boutique»
    ("reforzad", "boutique_reforzada"), ("boutique", "boutique"), ("camiseta", "camiseta"), ("camistea", "camiseta"),
    ("solapa", "solapa"), ("adhesiva", "adhesiva"), ("cierre facil", "cierre_facil"), ("doble fondo", "sello_doble_fondo"),
    ("sobre", "sobre"), ("manga", "manga"), ("asa", "asa"), ("bolsa", "plana"), ("plana", "plana"),
]
PROTEGIDOS = ("fuelle", "fuelle_izquierdo", "fuelle_derecho", "fuelle_inferior", "fuelle_superior", "tipo_troquel", "pestana")
NUMERO = r"\d+(?:[.,]\d+)?"
MEDIDAS_NOMBRE = re.compile(rf"({NUMERO})\s*[xX]\s*({NUMERO})(?:\s*[xX]\s*({NUMERO}))?")
FUELLE = re.compile(rf"({NUMERO})\s*(?:cm)?\s*(?:a|de|en|parte)?\s*(?:la\s+)?(?:parte\s+)?(cad[ao] lado|ambos lados|superior|inferior)")


class FilaInvalida(Exception):
    pass


def _clave(valor) -> str:
    return " ".join(normalizar(_texto(valor)).split())


def _sin_ceros(codigo: str) -> str:
    """Excel quita los ceros iniciales: «001234» y 1234 son el mismo código."""
    return codigo.lstrip("0").lower()


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return " ".join(str(valor).split())


def _decimal(texto: str | None) -> Decimal | None:
    if not texto:
        return None
    try:
        return Decimal(texto.replace(",", ".")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _medida(texto: str) -> tuple[Decimal | None, str]:
    """«28,5 cm» → (28.50, "cm"). La unidad queda vacía si no está escrita."""
    hallado = re.match(rf"({NUMERO})\s*([a-zñ]*)", normalizar(texto))
    return (_decimal(hallado[1]), hallado[2]) if hallado else (None, "")


# ── Lectura de una fila ──────────────────────────────────────────────────────

def _tipo(celdas: dict) -> str:
    for texto in (_clave(celdas["categoria"]), _clave(celdas["nombre"])):
        if re.match(r"(rollo|bobina|bob\b)", texto):
            return "bobina"
        if re.match(r"(bolsa|bls\b)", texto):
            return "bolsa"
    raise FilaInvalida("no se reconoce si es bolsa o bobina")


def _material(celdas: dict, avisos: list[str]) -> tuple[str, str, bool]:
    """Devuelve (material, observación, oxobiodegradable)."""
    escrito = _clave(celdas["material"]).upper()
    if not escrito:
        for texto in (celdas["nombre"], celdas["categoria"]):
            palabras = re.split(r"[^A-Z]+", _clave(texto).upper())
            deducido = next((m for m in MATERIALES if m in palabras), None) or (
                "PEAD" if "ALTA" in palabras else "PEBD" if "BAJA" in palabras else None)
            if deducido:
                avisos.append(f"Material {deducido} tomado del nombre o la categoría.")
                return deducido, "", False
        raise FilaInvalida("falta el material")
    material = next((m for m in MATERIALES if escrito.split()[0] == m), None)
    if material is None:
        avisos.append(f"Material «{escrito}» guardado como OTRO.")
        return "OTRO", f"Material: {escrito}", False
    return material, "", "OXOBIODEGRADABLE" in escrito


def _dimensiones(celdas: dict, tipo: str, avisos: list[str]) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    """(ancho, largo o metros, micras). Lo que falta se toma del nombre: bolsa ancho×largo×micras, bobina ancho×micras×metros."""
    if re.search(rf"{NUMERO}\s*[\"”]\s*[xX]", celdas["nombre"]):
        raise FilaInvalida("el nombre tiene las medidas en pulgadas y las columnas en cm; escribe los cm correctos y quita las pulgadas del nombre")
    hallado = MEDIDAS_NOMBRE.search(celdas["nombre"])
    nombre = [_decimal(g) for g in hallado.groups()] if hallado else [None] * 3
    n_ancho, n_largo, n_micras = nombre if tipo == "bolsa" else (nombre[0], nombre[2], nombre[1])

    ancho, u_ancho = _medida(celdas["ancho"])
    largo, u_largo = _medida(celdas["largo"])
    micras, u_micras = _medida(celdas["espesor"])
    if u_ancho not in ("", "cm"):
        raise FilaInvalida(f"ancho desdoblado en «{u_ancho}»; debe estar en cm")
    es_metros = u_largo in ("m", "mts", "metro", "metros")
    if largo is not None and tipo == "bolsa" and u_largo not in ("", "cm"):
        if largo != n_largo:
            raise FilaInvalida(f"largo desdoblado en «{u_largo}»; debe estar en cm")
        avisos.append(f"Largo «{celdas['largo']}» tomado en cm, como dice el nombre.")
    if largo is not None and tipo == "bobina" and u_largo and not es_metros:
        raise FilaInvalida("el largo de la bobina debe estar en metros")
    if micras is not None and u_micras and not u_micras.startswith("micra"):
        if micras != n_micras:
            raise FilaInvalida(f"espesor «{celdas['espesor']}»; debe estar en micras")
        avisos.append(f"Espesor «{celdas['espesor']}» tomado en micras, como dice el nombre.")

    tomados = []
    if ancho is None and n_ancho:
        ancho = n_ancho
        tomados.append("ancho")
    if largo is None and n_largo:
        largo = n_largo
        tomados.append("largo" if tipo == "bolsa" else "metros")
    if micras is None and n_micras:
        micras = n_micras
        tomados.append("espesor")
    if tomados:
        avisos.append(f"Tomado del nombre: {', '.join(tomados)}. Revísalo.")
    if ancho is None or (tipo == "bolsa" and largo is None):
        raise FilaInvalida("faltan las medidas, también en el nombre")
    if largo is None:
        avisos.append("Faltan los metros.")
    if micras is None:
        avisos.append("Falta el espesor.")
    return ancho, largo, micras


def _fuelles(celdas: dict, ancho: Decimal, avisos: list[str]) -> dict:
    texto = normalizar(celdas["fuelle"])
    if not texto:
        return {}
    lados = {}
    for numero, lado in FUELLE.findall(texto):
        medida = _decimal(numero)
        if "lado" in lado:
            lados["fuelle_izquierdo"] = lados["fuelle_derecho"] = medida
        else:
            lados[f"fuelle_{lado}"] = medida
    doblado, _ = _medida(celdas["ancho_doblado"])
    if not lados:
        medida, _ = _medida(texto)
        if medida and doblado and ancho - doblado == 2 * medida:
            lados = {"fuelle_izquierdo": medida, "fuelle_derecho": medida}
        else:
            avisos.append(f"Fuelle «{celdas['fuelle']}» sin lado o medida clara: quedó en observaciones.")
            return {"_nota": f"Fuelle: {celdas['fuelle']}"}
    laterales = lados.get("fuelle_izquierdo", 0) * 2
    if doblado and laterales and ancho - laterales != doblado:
        avisos.append(f"Ancho doblado {doblado} en el Excel; con el fuelle da {ancho - laterales}.")
    return {"fuelle": True, **lados}


def _troquel(celdas: dict, avisos: list[str]) -> str:
    texto = _clave(celdas["troquel"])
    if not texto:
        return ""
    for parte, valor in TROQUELES:
        if parte in texto:
            return valor
    avisos.append(f"Troquel «{celdas['troquel']}» guardado tal como viene.")
    return celdas["troquel"][:100]


def _sello(celdas: dict) -> dict:
    texto = _clave(celdas["sello"])
    if not texto:
        return {}
    if "con pestana" not in texto:
        pestana = "sin_pestana"
    else:
        pestana = "ambas" if "superior" in texto else "inferior"
    return {"tipo_sello": "lateral" if "lateral" in texto else "fondo", "pestana": pestana}


def _impresion(celdas: dict, avisos: list[str]) -> dict:
    colores = int(celdas["num_colores"]) if celdas["num_colores"].isdigit() else 0
    if not (colores or celdas["tipo_impresion"] or celdas["diseno_colores"]):
        return {}
    texto = _clave(celdas["tipo_impresion"])
    tipo = "corrida" if "corrid" in texto else "dimensionada" if "dimension" in texto else ""
    diseno, _, tintas = celdas["diseno_colores"].partition(";")
    # A veces la columna trae una medida («1.5 cm izquierda») en vez de un arte.
    arte_b = "" if re.search(r"\d\s*cm\b", celdas["arte_b"]) else celdas["arte_b"]
    datos = {
        "impresion": True,
        "tipo_impresion": tipo,
        "tipo_impresion_cara_a": tipo,
        "colores_cara_a": colores or None,
        "denominacion_arte_cara_a": (celdas["arte_a"] or diseno)[:150],
        "color_impresion": [t.strip()[:50] for t in re.split(r",|\s+[yY]\s+", tintas) if t.strip()],
    }
    colores_b = int(celdas["num_colores_b"]) if celdas["num_colores_b"].isdigit() else 0
    if arte_b or colores_b:
        datos |= {"cara_impresion": "dos_caras", "tipo_impresion_cara_b": tipo, "denominacion_arte_cara_b": arte_b[:150],
                  "colores_cara_b": colores_b or None}
        if not colores_b:
            avisos.append("Impreso por dos caras: falta la columna COLORES CARA POSTERIOR.")
    if not colores:
        avisos.append("Impreso sin cantidad de colores.")
    return datos


def _ficha_tecnica(celdas: dict) -> dict:
    """Solo lo que la fila trae: una celda vacía no borra lo ya guardado."""
    datos = {c: celdas[c] for c in TEXTOS_FICHA}
    datos["diseno_impresion"] = celdas["diseno_colores"] or celdas["diseno_impresion"]
    for campo in ("marca", "area_cobertura", "presentacion", "contenido_base", "diseno_impresion", "area_impresion"):
        datos[campo] = datos[campo][:FichaTecnica._meta.get_field(campo).max_length]
    datos["usos"] = [celdas[f"uso_{i}"] for i in (1, 2, 3) if celdas[f"uso_{i}"]]
    datos["ventajas"] = [celdas[f"ventaja_{i}"] for i in (1, 2, 3) if celdas[f"ventaja_{i}"]]
    return {c: v for c, v in datos.items() if v}


def _interpretar(celdas: dict, precios: Precios) -> dict:
    """Traduce una fila del Excel a los campos del módulo. Solo incluye lo que la fila trae."""
    avisos: list[str] = []
    if not celdas["codigo"]:
        raise FilaInvalida("falta el código")
    if len(celdas["codigo"]) > 50:
        raise FilaInvalida("el código supera 50 caracteres")
    if not celdas["nombre"]:
        raise FilaInvalida("falta el detalle")
    tipo = _tipo(celdas)
    material, nota_material, oxo = _material(celdas, avisos)
    ancho, largo, micras = _dimensiones(celdas, tipo, avisos)

    unidad = _clave(celdas["unidad"])
    producto = {"nombre": celdas["nombre"][:200]}
    if unidad:
        producto["unidad_medida"] = "kg" if unidad.startswith(("kg", "kilo")) else "rollos" if unidad.startswith("rollo") else "unidad"
    descripcion = celdas["descripcion"]
    if len(celdas["nombre"]) > 200:
        descripcion = f"{celdas['nombre']}\n{descripcion}".strip()
        avisos.append("El detalle supera 200 caracteres: el texto completo quedó en la descripción.")
    if descripcion:
        producto["descripcion"] = descripcion
    if celdas["pais"]:
        producto["pais_origen"] = celdas["pais"].capitalize()[:100]
    if celdas["estado"]:
        producto["estado"] = _clave(celdas["estado"]) not in {"false", "falso", "no", "0", "inactivo", "baja"}

    notas = [nota_material] if nota_material else []
    capas = _clave(celdas["capas"])
    version = {"material": material}
    if capas:
        version["capas"] = "tricapa" if capas.startswith("tri") else "bicapa" if capas.startswith("bi") else "monocapa"
    if "laminado" in capas:
        version["laminado"] = celdas["capas"].capitalize()[:50]
    if micras is not None:
        version["micraje"] = micras
    if celdas["color"]:
        version["color_bolsa"] = celdas["color"].capitalize()[:100]
    else:
        avisos.append("Falta el color.")
    fila_costo = precios.fila_costo(material, celdas["color"])
    if fila_costo:
        version["material_cotizador_id"] = fila_costo.id
    elif celdas["color"]:
        avisos.append(f"Precio pendiente: el Cotizador no tiene costo para {celdas['color'].capitalize()} de {material}.")
    alimentos = _clave(celdas["alimentos"])
    if alimentos:
        version["apto_alimento"] = alimentos == "si"
        if "recomendado" in alimentos:
            notas.append(f"Apto para alimentos: {celdas['alimentos']}")
    version |= _impresion(celdas, avisos)

    if tipo == "bolsa":
        fuelles = _fuelles(celdas, ancho, avisos)
        if nota := fuelles.pop("_nota", None):
            notas.append(nota)
        spec = {"ancho_desdoblado": ancho, "largo_desdoblado": largo, **fuelles, **_sello(celdas)}
        if troquel := _troquel(celdas, avisos):
            spec["tipo_troquel"] = troquel
        if oxo:
            spec["acabado_especial"] = "oxobiodegradable"
    else:
        spec = {"ancho": ancho, "longitud": largo}
        version["metros"] = largo
        if _clave(celdas["presentacion"]) == "tubular":
            spec["configuracion_pelicula"] = "tubular"
    if notas:
        version["observaciones"] = "\n".join(notas)

    del_nombre = re.search(r"(?:fajo|paquete) de (\d+)", _clave(celdas["nombre"]))
    contenido = celdas["contenido"] if celdas["contenido"].isdigit() else del_nombre[1] if del_nombre else ""
    return {
        "tipo": tipo, "codigo": celdas["codigo"], "categoria": celdas["categoria"], "subcategoria": celdas["subcategoria"][:100],
        "producto": producto, "version": version, "spec": spec, "ficha": _ficha_tecnica(celdas),
        "unidades_por_fajo": int(contenido) if tipo == "bolsa" and contenido else None, "avisos": avisos,
    }


def _leer(archivo) -> list[dict]:
    if archivo.size > MAX_BYTES:
        raise ValidationError({"archivo": "El archivo supera 50 MB. Reduce el tamaño de las fotos."})
    encabezados = {_clave(c): campo for c, campo in COLUMNAS.items()}
    campos: dict[int, str] = {}
    try:
        filas = load_workbook(archivo, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)
        for encabezado in range(1, 11):  # el encabezado puede tener un título encima
            candidata = next(filas, None)
            if candidata is None:
                break
            campos = {i: encabezados[c] for i, v in enumerate(candidata) if (c := _clave(v)) in encabezados}
            if {"codigo", "nombre"} <= set(campos.values()):
                break
            campos = {}
        contenido = [f for _, f in zip(range(MAX_FILAS + 1), filas)]
    except Exception as exc:  # openpyxl lanza tipos distintos según el daño del archivo
        raise ValidationError({"archivo": "No se pudo leer el archivo. Guárdalo como Excel (.xlsx)."}) from exc
    if not campos:
        raise ValidationError({"archivo": "No se encontró la fila de encabezados: se necesitan CODIGO y DETALLE."})
    if len(contenido) > MAX_FILAS:
        raise ValidationError({"archivo": f"El archivo supera {MAX_FILAS} filas."})
    columna_foto = next((i for i, campo in campos.items() if campo == "foto"), None)
    fotos = {} if columna_foto is None else foto_producto_service.leer_fotos(archivo, columna_foto)
    registros = []
    for numero, fila in enumerate(contenido, start=encabezado + 1):
        celdas = dict.fromkeys(COLUMNAS.values(), "") | {c: _texto(fila[i]) if i < len(fila) else "" for i, c in campos.items()}
        if any(celdas.values()):
            registros.append(celdas | {"_foto": fotos.get(numero)})
    return registros


# ── Guardado ─────────────────────────────────────────────────────────────────

class _Catalogo:
    """Categorías y subcategorías por nombre, para no consultarlas en cada fila."""

    def __init__(self):
        self.categorias = {_clave(c.nombre): c for c in ProductoCategoria.objects.filter(activo=True).order_by("-id")}
        self.subcategorias = {(s.categoria_id, _clave(s.nombre)): s for s in ProductoSubcategoria.objects.all()}

    def categoria(self, nombre: str, tipo: str) -> ProductoCategoria:
        """La del Excel si existe; si no, la general de bolsas o bobinas (la alta o baja ya está en el material)."""
        for clave in (_clave(nombre), f"{tipo}s", tipo):
            if clave in self.categorias:
                return self.categorias[clave]
        nueva, _ = ProductoCategoria.objects.get_or_create(nombre=f"{tipo.capitalize()}s", defaults={"activo": True})
        self.categorias[_clave(nueva.nombre)] = nueva
        return nueva

    def subcategoria(self, categoria: ProductoCategoria, nombre: str) -> ProductoSubcategoria | None:
        if not nombre:
            return None
        clave = (categoria.id, _clave(nombre))
        if clave not in self.subcategorias:
            self.subcategorias[clave] = ProductoSubcategoria.objects.create(categoria=categoria, nombre=nombre.capitalize())
        return self.subcategorias[clave]


def _validar_dimensiones(tipo: str, spec: dict) -> None:
    validar = normalizar_y_calcular_dimensiones_bolsa if tipo == "bolsa" else normalizar_y_calcular_dimensiones_bobina
    try:
        validar(spec)
    except DjangoValidationError as exc:
        raise FilaInvalida(" ".join(exc.messages).rstrip(".")) from exc


def _campos(modelo, excluir: set[str]) -> list[str]:
    return [f.attname for f in modelo._meta.concrete_fields if f.name not in excluir | {"id", "created_at", "updated_at"}]


def _cambios(objeto, datos: dict) -> bool:
    return any(getattr(objeto, campo) != valor for campo, valor in datos.items())


def _fajo(producto: Producto, unidades: int | None) -> bool:
    if unidades is None:
        return False
    presentacion = PresentacionProducto.objects.filter(producto=producto).first()
    if presentacion and presentacion.unidades_por_fajo == unidades:
        return False
    PresentacionProducto.objects.update_or_create(producto=producto, defaults={"unidades_por_fajo": unidades})
    return True


def _guardar_ficha(producto: Producto, datos: dict) -> bool:
    ficha = FichaTecnica.objects.filter(producto=producto).first()
    if not datos or (ficha and not _cambios(ficha, datos)):
        return False
    FichaTecnica.objects.update_or_create(producto=producto, defaults=datos)
    return True


def _buscar(codigo: str, nombre: str, por_numero: dict[str, Producto], por_codigo: dict[str, Producto]) -> Producto | None:
    """El producto de la fila. El código interno de uno creado a mano puede coincidir con el número de otro."""
    clave = _sin_ceros(codigo)
    if producto := por_numero.get(clave):
        return producto
    producto = por_codigo.get(clave)
    if producto and (producto.numero_homologacion or (
        producto.estado_homologacion != Producto.EstadoHomologacion.HOMOLOGADO and _clave(producto.nombre) != _clave(nombre[:200])
    )):
        raise FilaInvalida(f"el código ya lo usa otro producto del sistema: «{producto.nombre}»")
    return producto


def _homologacion(numero: str, usuario) -> dict:
    return {
        "estado_homologacion": Producto.EstadoHomologacion.HOMOLOGADO, "numero_homologacion": numero,
        "homologado_por": usuario, "fecha_homologacion": timezone.now(),
        "observaciones_homologacion": "Homologado al importar el Excel de productos.",
    }


def _foto_utilizable(celdas: dict, avisos: list[str]) -> bytes | None:
    foto = celdas["_foto"]
    if foto is None:
        if celdas["foto"]:
            avisos.append("La foto está dentro de la celda: cámbiala a «Colocar sobre las celdas» para importarla.")
        return None
    if motivo := foto_producto_service.problema(foto):
        avisos.append(motivo)
        return None
    return foto


def _crear(fila: dict, catalogo: _Catalogo, usuario) -> tuple[Producto, str]:
    modelo = EspecificacionBolsa if fila["tipo"] == "bolsa" else EspecificacionBobina
    _validar_dimensiones(fila["tipo"], fila["spec"])
    categoria = catalogo.categoria(fila["categoria"], fila["tipo"])
    ficha = {"unidad_medida": "rollos" if fila["tipo"] == "bobina" else "unidad"} | fila["producto"]
    producto = Producto.objects.create(
        codigo=fila["codigo"], categoria=categoria,
        subcategoria=catalogo.subcategoria(categoria, fila["subcategoria"]), **ficha,
        **_homologacion(fila["codigo"], usuario))
    datos = {"capas": "monocapa"} | fila["version"]
    if datos.get("impresion"):
        datos.setdefault("cara_impresion", "una_cara")
    version = ProductoVersion.objects.create(producto=producto, numero_version=1, **datos)
    modelo.objects.create(producto_version=version, **fila["spec"])
    _fajo(producto, fila["unidades_por_fajo"])
    _guardar_ficha(producto, fila["ficha"])
    return producto, "nuevo"


def _actualizar(producto: Producto, fila: dict, catalogo: _Catalogo, precios: Precios, usuario) -> str:
    if producto.estado_homologacion == Producto.EstadoHomologacion.RECHAZADO:
        raise FilaInvalida("su homologación fue rechazada en el sistema; resuélvela en Aceptar y homologar")
    modelo = EspecificacionBolsa if fila["tipo"] == "bolsa" else EspecificacionBobina
    relacion = f"especificacion_{fila['tipo']}"
    anterior = producto.versiones.order_by("-numero_version").first()
    spec_anterior = getattr(anterior, relacion, None) if anterior else None
    if anterior and spec_anterior is None and any(
        getattr(anterior, r, None) for r in ("especificacion_bolsa", "especificacion_bobina")
    ):
        raise FilaInvalida("en el sistema está registrado como otro tipo (bolsa o bobina)")

    # Una celda vacía no borra lo que ya se completó en el sistema.
    for grupo in ("version", "spec"):
        fila[grupo] = {c: v for c, v in fila[grupo].items() if v not in (None, "", [])}
    color = fila["version"].get("color_bolsa") or (anterior.color_bolsa if anterior else "")
    costo = precios.fila_costo(fila["version"]["material"], color)
    fila["version"]["material_cotizador_id"] = costo.id if costo else None
    if fila["tipo"] == "bolsa" and spec_anterior:
        registrados = {
            c for c in PROTEGIDOS
            if (spec_anterior.fuelle if c.startswith("fuelle") else getattr(spec_anterior, c))
        }
        if any(fila["spec"].get(c, getattr(spec_anterior, c)) != getattr(spec_anterior, c) for c in registrados):
            fila["avisos"].append("Fuelle, troquel o pestaña distintos en el Excel: se conservan los del sistema.")
        fila["spec"] = {c: v for c, v in fila["spec"].items() if c not in registrados}

    if fila["version"].get("impresion") and not (anterior and anterior.cara_impresion):
        fila["version"].setdefault("cara_impresion", "una_cara")
    version = {c: getattr(anterior, c) for c in _campos(ProductoVersion, {"producto", "numero_version", "estado"})} if anterior else {}
    spec = {c: getattr(spec_anterior, c) for c in _campos(modelo, {"producto_version"})} if spec_anterior else {}
    spec |= fila["spec"]
    _validar_dimensiones(fila["tipo"], spec)

    ficha = dict(fila["producto"])
    categoria = catalogo.categoria(fila["categoria"], fila["tipo"]) if fila["categoria"] else producto.categoria
    ficha["categoria_id"] = categoria.id
    if subcategoria := catalogo.subcategoria(categoria, fila["subcategoria"]):
        ficha["subcategoria_id"] = subcategoria.id
    elif categoria.id != producto.categoria_id:
        ficha["subcategoria_id"] = None

    if not producto.numero_homologacion:
        ficha |= _homologacion(producto.codigo, usuario)
    cambio = _cambios(producto, ficha)
    if cambio:
        for campo, valor in ficha.items():
            setattr(producto, campo, valor)
        producto.save(update_fields=[*ficha, "updated_at"])
    if spec_anterior is None or _cambios(anterior, fila["version"]) or _cambios(spec_anterior, fila["spec"]):
        producto.versiones.filter(estado=ProductoVersion.Estado.ACTIVA).update(estado=ProductoVersion.Estado.INACTIVA)
        nueva = ProductoVersion.objects.create(
            producto=producto, numero_version=anterior.numero_version + 1 if anterior else 1, **version | fila["version"])
        modelo.objects.create(producto_version=nueva, **spec)
        cambio = True
    cambio = _fajo(producto, fila["unidades_por_fajo"]) or cambio
    cambio = _guardar_ficha(producto, fila["ficha"]) or cambio
    return "actualizado" if cambio else "sin_cambios"


@transaction.atomic
def importar(archivo, simular: bool, usuario) -> dict:
    """Con simular=True hace el mismo trabajo y lo deshace al final."""
    filas = _leer(archivo)
    precios, catalogo = Precios(), _Catalogo()
    productos = list(Producto.objects.select_for_update())
    por_codigo = {_sin_ceros(p.codigo): p for p in productos}
    por_numero = {_sin_ceros(p.numero_homologacion): p for p in productos if p.numero_homologacion}
    totales: Counter[str] = Counter()
    vistos: set[str] = set()
    detalle = []
    for celdas in filas:
        clave = _sin_ceros(celdas["codigo"])
        try:
            fila = _interpretar(celdas, precios)
            if clave in vistos:
                raise FilaInvalida("código repetido en el archivo")
            vistos.add(clave)
            producto = _buscar(celdas["codigo"], celdas["nombre"], por_numero, por_codigo)
            if producto:
                estado = _actualizar(producto, fila, catalogo, precios, usuario)
            else:
                producto, estado = _crear(fila, catalogo, usuario)
            foto = _foto_utilizable(celdas, fila["avisos"])
            if foto and foto_producto_service.es_la_misma(producto, foto):
                foto = None
            if foto and foto_producto_service.subida_a_mano(producto):
                fila["avisos"].append("Se conserva la foto subida a mano.")
            elif foto:
                totales["fotos"] += 1
                estado = "actualizado" if estado == "sin_cambios" else estado
                if not simular:
                    foto_producto_service.guardar(producto, foto, foto_producto_service.PREFIJO_EXCEL)
            mensajes = fila["avisos"]
        except FilaInvalida as exc:
            estado, mensajes = "error", [f"{str(exc)[0].upper()}{str(exc)[1:]}."]
        totales[estado] += 1
        if mensajes:
            detalle.append({"codigo": celdas["codigo"], "nombre": celdas["nombre"][:200], "estado": estado, "mensajes": mensajes})
    if simular:
        transaction.set_rollback(True)
    detalle.sort(key=lambda d: d["estado"] != "error")
    return {
        "simulado": simular, "total": len(filas),
        **{e: totales[e] for e in ("nuevo", "actualizado", "sin_cambios", "error", "fotos")},
        "detalle": detalle,
    }


def plantilla() -> bytes:
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Productos"
    ejemplos = libro.create_sheet("Ejemplos")
    for destino in (hoja, ejemplos):
        destino.append(list(COLUMNAS))
        destino.freeze_panes = "A2"
        for celda in destino[1]:
            celda.font = Font(bold=True)
            destino.column_dimensions[celda.column_letter].width = max(14, len(celda.value) + 2)
    for ejemplo in EJEMPLOS:
        ejemplos.append([ejemplo.get(campo) for campo in COLUMNAS.values()])
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
