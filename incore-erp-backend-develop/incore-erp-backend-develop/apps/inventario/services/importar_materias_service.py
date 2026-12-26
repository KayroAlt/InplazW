"""Importación del catálogo de materias primas y de sus mezclas desde Excel (.xlsx).

La primera hoja son las materias primas. Si el libro trae además las hojas de composiciones y de
componentes, crea o actualiza las mezclas con el código del Excel; se reconocen por sus encabezados.
La cantidad es el saldo inicial: solo entra al stock de las materias primas que aún no tienen movimientos.
"""
from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal, InvalidOperation

from django.db import transaction
from openpyxl import load_workbook

from apps.inventario.models import MateriaPrima, Mezcla, MovimientoMateria
from apps.inventario.services.mezclado_service import MezcladoError, cambiar_costo, guardar_mezcla
from apps.produccion.services.programacion_service import normalizar

MAX_BYTES = 5 * 1024 * 1024
MAX_FILAS = 5000

# Encabezado del Excel (sin tildes, mayúsculas ni el número que a veces lleva al final) → campo.
COLUMNAS = {
    "codigo": "codigo",
    "descripcion": "nombre",
    "categoria": "categoria",
    "subcategoria": "subcategoria",
    "unidad de medida": "unidad_medida",
    "u/medida": "unidad_medida",
    "marca": "marca",
    "proveedor": "proveedor",
    "color": "color",
    "unidad de compra": "unidad_compra",
    "unidad compra": "unidad_compra",
    "unidad de venta": "unidad_venta",
    "unidad venta": "unidad_venta",
    "costo": "costo_kg",
    "cantidad": "cantidad_referencia",
    "inventario minimo": "inventario_minimo",
    "inventario maximo": "inventario_maximo",
    "granel": "granel",
    "estado": "activo",
}
COLUMNAS_COMPOSICION = {"codigo dosificacion": "codigo", "material resultante": "nombre", "estado": "activo"}
COLUMNAS_COMPONENTE = {"codigo dosificacion": "codigo", "codigo mp": "materia", "porcentaje (%)": "porcentaje"}
UNIDADES_KG = {"", "kg", "kilo", "kilos", "kilogramo", "kilogramos"}
SALDO_INICIAL = "Saldo inicial del Excel"
DECIMALES = {"costo_kg": 4, "cantidad_referencia": 3, "inventario_minimo": 3, "inventario_maximo": 3}


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "SI" if valor else "NO"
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


def _activo(valor) -> bool:
    return normalizar(_texto(valor)) not in {"inactivo", "no", "0", "false", "baja"}


def _encabezado(valor) -> str:
    """«DESCRIPCIÓN1» → «descripcion»: Excel numera los encabezados repetidos de una tabla."""
    return re.sub(r"\d+$", "", " ".join(normalizar(_texto(valor)).split())).strip()


def _tabla(hoja, columnas: dict[str, str], obligatorias: set[str]) -> tuple[set[str], list[dict]] | None:
    """Campos presentes y filas de la hoja. None si no tiene las columnas obligatorias."""
    filas = hoja.iter_rows(values_only=True)
    for _ in range(10):  # el encabezado puede tener un título encima
        candidata = next(filas, None)
        if candidata is None:
            return None
        campos: dict[int, str] = {}
        for i, valor in enumerate(candidata):
            campo = columnas.get(_encabezado(valor))
            if campo and campo not in campos.values():
                campos[i] = campo
        if obligatorias <= set(campos.values()):
            break
    else:
        return None
    contenido = [f for _, f in zip(range(MAX_FILAS + 1), filas)]
    if len(contenido) > MAX_FILAS:
        raise MezcladoError(f"El archivo supera {MAX_FILAS} filas.")
    registros = [{campo: fila[i] if i < len(fila) else None for i, campo in campos.items()} for fila in contenido]
    return set(campos.values()), registros


def _abrir(archivo) -> tuple[tuple[set[str], list[dict]], list[dict], list[dict]]:
    """Materias primas, composiciones y componentes tal como están en el libro."""
    if archivo.size > MAX_BYTES:
        raise MezcladoError("El archivo supera 5 MB.")
    try:
        hojas = load_workbook(archivo, read_only=True, data_only=True).worksheets
        materias = _tabla(hojas[0], COLUMNAS, {"codigo", "nombre"})
        composiciones = componentes = None
        for hoja in hojas[1:]:
            tabla = _tabla(hoja, COLUMNAS_COMPONENTE, {"codigo", "materia", "porcentaje"})
            if tabla:
                componentes = componentes or tabla[1]
            elif tabla := _tabla(hoja, COLUMNAS_COMPOSICION, {"codigo", "nombre"}):
                composiciones = composiciones or tabla[1]
    except MezcladoError:
        raise
    except Exception as exc:  # openpyxl lanza tipos distintos según el daño del archivo
        raise MezcladoError("No se pudo leer el archivo. Guárdalo como Excel (.xlsx).") from exc
    if materias is None:
        raise MezcladoError("No se encontró la fila de encabezados: se necesitan CODIGO y DESCRIPCION.")
    return materias, composiciones or [], componentes or []


def _validar_materias(contenido: list[dict]) -> tuple[list[dict], list[str]]:
    registros, errores, vistos = [], [], set()
    for n, crudo in enumerate(contenido, start=1):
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
                registro[campo] = _activo(valor)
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
    return registros, errores


def _importar_materias(registros: list[dict], con_costos: bool, usuario) -> Counter:
    totales: Counter[str] = Counter()
    existentes = {m.codigo.lower(): m for m in MateriaPrima.objects.select_for_update()}
    con_movimientos = set(MovimientoMateria.objects.order_by().values_list("materia_prima_id", flat=True).distinct())
    iniciales = []
    for registro in registros:
        costo = registro.pop("costo_kg", None)
        materia = existentes.get(registro["codigo"].lower())
        if materia is None:
            totales["nuevas"] += 1
            registro["unidad_medida"] = registro.get("unidad_medida") or "kg"
            materia = MateriaPrima.objects.create(**registro)
        else:
            totales["actualizadas"] += 1
            registro.pop("codigo")
            if not registro.get("unidad_medida"):
                registro.pop("unidad_medida", None)
            for campo, valor in registro.items():
                setattr(materia, campo, valor)
            materia.save(update_fields=list(registro))
        if con_costos and costo is not None:
            totales["costos"] += 1
            cambiar_costo(materia, costo)
        cantidad = registro.get("cantidad_referencia")
        if not cantidad:
            continue
        if materia.id in con_movimientos:
            totales["stock_conservado"] += 1
        elif normalizar(materia.unidad_medida) not in UNIDADES_KG:
            totales["stock_otra_unidad"] += 1
        else:
            iniciales.append(MovimientoMateria(
                materia_prima=materia, tipo=MovimientoMateria.Tipo.AJUSTE, kg=cantidad,
                observaciones=SALDO_INICIAL, usuario=usuario,
            ))
    totales["stock"] = len(MovimientoMateria.objects.bulk_create(iniciales))
    return totales


def _importar_mezclas(composiciones: list[dict], componentes: list[dict], usuario, errores: list[str]) -> Counter:
    """Una mezcla por composición, con el código del Excel. Sin cambios en la fórmula no sube la versión."""
    totales: Counter[str] = Counter()
    materias = {m.codigo.lower(): m for m in MateriaPrima.objects.all()}
    existentes = {m.codigo.lower(): m for m in Mezcla.objects.all()}
    formulas: dict[str, list[dict]] = {}
    for fila in componentes:
        formulas.setdefault(_texto(fila["codigo"]).lower(), []).append(fila)
    vistos = set()
    for fila in composiciones:
        codigo, nombre = _texto(fila["codigo"]), _texto(fila["nombre"])
        if not codigo and not nombre:
            continue
        clave = codigo.lower()
        try:
            if not codigo or not nombre:
                raise MezcladoError("falta el código o el material resultante.")
            if len(codigo) > Mezcla._meta.get_field("codigo").max_length:
                raise MezcladoError("el código es demasiado largo.")
            if clave in vistos:
                raise MezcladoError("código repetido en el archivo.")
            vistos.add(clave)
            formula = []
            for c in formulas.get(clave, []):
                materia = materias.get(_texto(c["materia"]).lower())
                if materia is None:
                    raise MezcladoError(f"no existe la materia prima {_texto(c['materia'])}.")
                try:
                    porcentaje = _numero(c["porcentaje"], 3)
                except InvalidOperation:
                    porcentaje = None
                if not porcentaje:
                    raise MezcladoError(f"el porcentaje de {materia.codigo} no es válido.")
                formula.append({"materia_prima": materia, "porcentaje": porcentaje})
            activo = _activo(fila.get("activo"))
            actual = existentes.get(clave)
            guardar_mezcla(usuario, {"codigo": codigo, "nombre": nombre, "activo": activo, "componentes": formula}, actual)
            totales["mezclas_actualizadas" if actual else "mezclas_nuevas"] += 1
        except MezcladoError as exc:
            errores.append(f"Mezcla {codigo or nombre}: {exc}")
    return totales


@transaction.atomic
def importar(archivo, usuario, con_costos: bool, simular: bool) -> dict:
    """Crea o actualiza por código. Las filas con error no se importan y se informan.

    Un costo vacío en el Excel no borra el registrado. Sin permiso de costos, la columna se ignora.
    Con simular=True hace el mismo trabajo y lo deshace al final.
    """
    (campos, contenido), composiciones, componentes = _abrir(archivo)
    registros, errores = _validar_materias(contenido)
    totales = _importar_materias(registros, con_costos, usuario)
    totales += _importar_mezclas(composiciones, componentes, usuario, errores)
    if simular:
        transaction.set_rollback(True)
    claves = ("nuevas", "actualizadas", "costos", "stock", "stock_conservado", "stock_otra_unidad", "mezclas_nuevas", "mezclas_actualizadas")
    return {
        "simulado": simular, **{c: totales[c] for c in claves},
        "costos_ignorados": "costo_kg" in campos and not con_costos, "errores": errores,
    }
