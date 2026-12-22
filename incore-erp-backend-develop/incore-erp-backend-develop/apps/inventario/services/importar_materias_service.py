"""Importación del catálogo de materias primas desde Excel (.xlsx)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.db import transaction
from openpyxl import load_workbook

from apps.inventario.models import MateriaPrima
from apps.inventario.services.mezclado_service import MezcladoError, cambiar_costo
from apps.produccion.services.programacion_service import normalizar

MAX_BYTES = 5 * 1024 * 1024
MAX_FILAS = 5000

# Encabezado del Excel (sin tildes ni mayúsculas) → campo.
COLUMNAS = {
    "codigo": "codigo",
    "descripcion": "nombre",
    "categoria": "categoria",
    "subcategoria": "subcategoria",
    "unidad de medida": "unidad_medida",
    "marca": "marca",
    "proveedor": "proveedor",
    "color": "color",
    "unidad de compra": "unidad_compra",
    "unidad de venta": "unidad_venta",
    "costo": "costo_kg",
    "cantidad": "cantidad_referencia",
    "inventario minimo": "inventario_minimo",
    "inventario maximo": "inventario_maximo",
    "granel": "granel",
    "estado": "activo",
}
DECIMALES = {"costo_kg": 4, "cantidad_referencia": 3, "inventario_minimo": 3, "inventario_maximo": 3}


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return str(valor).strip()


def _numero(valor, decimales: int) -> Decimal | None:
    """Acepta números de Excel y textos como «1.234,50» o «30,5»."""
    texto = _texto(valor)
    if not texto:
        return None
    if isinstance(valor, str) and "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    numero = Decimal(texto).quantize(Decimal(1).scaleb(-decimales))
    if not numero.is_finite() or numero < 0 or numero >= Decimal(10) ** (12 - decimales):
        raise InvalidOperation
    return numero


def _leer(archivo) -> tuple[list[dict], list[str], set[str]]:
    if archivo.size > MAX_BYTES:
        raise MezcladoError("El archivo supera 5 MB.")
    try:
        libro = load_workbook(archivo, read_only=True, data_only=True)
        hoja = libro.worksheets[0]
        filas = hoja.iter_rows(values_only=True)
        campos: dict[int, str] = {}
        for _ in range(10):  # el encabezado puede tener un título encima
            candidata = next(filas, None)
            if candidata is None:
                break
            campos = {i: COLUMNAS[c] for i, v in enumerate(candidata) if (c := " ".join(normalizar(_texto(v)).split())) in COLUMNAS}
            if {"codigo", "nombre"} <= set(campos.values()):
                break
            campos = {}
        contenido = [f for _, f in zip(range(MAX_FILAS + 1), filas)]
    except Exception as exc:  # openpyxl lanza tipos distintos según el daño del archivo
        raise MezcladoError("No se pudo leer el archivo. Guárdalo como Excel (.xlsx).") from exc
    if not campos:
        raise MezcladoError("No se encontró la fila de encabezados: se necesitan CODIGO y DESCRIPCION.")
    if len(contenido) > MAX_FILAS:
        raise MezcladoError(f"El archivo supera {MAX_FILAS} filas.")

    registros, errores, vistos = [], [], set()
    for n, fila in enumerate(contenido, start=1):
        crudo = {campo: fila[i] if i < len(fila) else None for i, campo in campos.items()}
        if not any(_texto(v) for v in crudo.values()):
            continue
        codigo = _texto(crudo["codigo"])
        etiqueta = codigo or f"fila {n} de datos"
        registro = {}
        problemas = []
        for campo, valor in crudo.items():
            if campo in DECIMALES:
                try:
                    registro[campo] = _numero(valor, DECIMALES[campo])
                except InvalidOperation:
                    problemas.append(f"{campo.replace('_', ' ')} no es un número válido")
            elif campo == "activo":
                registro[campo] = normalizar(_texto(valor)) not in {"inactivo", "no", "0", "false", "baja"}
            else:
                registro[campo] = _texto(valor)
                largo = MateriaPrima._meta.get_field(campo).max_length
                if len(registro[campo]) > largo:
                    problemas.append(f"{campo.replace('_', ' ')} supera {largo} caracteres")
        if not codigo:
            problemas.append("falta el código")
        elif codigo.lower() in vistos:
            problemas.append("código repetido en el archivo")
        if not registro.get("nombre"):
            problemas.append("falta la descripción")
        vistos.add(codigo.lower())
        if problemas:
            errores.append(f"{etiqueta}: {', '.join(problemas)}.")
        else:
            registros.append(registro)
    return registros, errores, set(campos.values())


@transaction.atomic
def importar(archivo, con_costos: bool, simular: bool) -> dict:
    """Crea o actualiza por código. Las filas con error no se importan y se informan.

    Un costo vacío en el Excel no borra el registrado. Sin permiso de costos, la columna se ignora.
    """
    registros, errores, campos = _leer(archivo)
    existentes = {m.codigo.lower(): m for m in MateriaPrima.objects.select_for_update()}
    nuevas = actualizadas = costos = 0
    for registro in registros:
        costo = registro.pop("costo_kg", None)
        materia = existentes.get(registro["codigo"].lower())
        if materia is None:
            nuevas += 1
        else:
            actualizadas += 1
            registro.pop("codigo")
        aplica_costo = con_costos and costo is not None
        costos += aplica_costo
        if simular:
            continue
        if materia is None:
            registro["unidad_medida"] = registro.get("unidad_medida") or "kg"
            materia = MateriaPrima.objects.create(**registro)
        else:
            if not registro.get("unidad_medida"):
                registro.pop("unidad_medida", None)
            for campo, valor in registro.items():
                setattr(materia, campo, valor)
            materia.save(update_fields=list(registro))
        if aplica_costo:
            cambiar_costo(materia, costo)
    return {
        "simulado": simular, "nuevas": nuevas, "actualizadas": actualizadas, "costos": costos,
        "costos_ignorados": "costo_kg" in campos and not con_costos, "errores": errores,
    }
