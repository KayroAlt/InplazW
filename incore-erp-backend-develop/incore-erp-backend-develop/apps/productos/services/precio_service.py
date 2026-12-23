"""Costo por color y material, y precio de venta calculado de un producto.

El precio no se guarda: sale del Cotizador cada vez que se consulta.
Las filas del Cotizador con nombre de color son de baja (PEBD). La alta, el PP y
el BOPP usan «<color> alta», «<color> pp»… si existe esa fila y, si no, la general.
"""
from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace

from apps.comercial.services.peso_service import calcular_pesos_detalle
from apps.cotizador.models import MargenComercial, MaterialCotizador, ParametroCotizador, TarifaImpresion
from apps.produccion.services.programacion_service import normalizar
from apps.productos.models import Producto

FILA_GENERAL = {"PEAD": "alta", "PP": "pp", "BOPP": "bopp"}
CERO = Decimal("0")


def _clave(texto) -> str:
    return " ".join(normalizar(texto).split())


def _texto(valor: Decimal, decimales: int) -> str:
    return str(valor.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP))


class Precios:
    """Lee el Cotizador una sola vez para calcular varios productos."""

    def __init__(self):
        activos = list(MaterialCotizador.objects.filter(activo=True))
        self._por_id = {m.id: m for m in activos}
        self._por_nombre = {_clave(m.nombre): m for m in activos}
        self._tarifas = {t.categoria_colores: t.costo_por_kg for t in TarifaImpresion.objects.filter(activo=True)}
        self._parametros = {p.codigo: p.valor for p in ParametroCotizador.objects.filter(activo=True)}
        self._margenes = list(MargenComercial.objects.filter(activo=True))

    def fila_costo(self, material: str | None, color: str | None) -> MaterialCotizador | None:
        tipo, color = (material or "").strip().upper(), _clave(color)
        if tipo in FILA_GENERAL:
            general = FILA_GENERAL[tipo]
            nombres = [f"{color} {general}", general] if color else [general]
        elif tipo == "PEBD" and color:
            nombres = [color]
        else:
            return None
        for nombre in nombres:
            fila = self._por_nombre.get(nombre)
            if fila and fila.tipo_material in ("", tipo):
                return fila
        return None

    def _impresion_kg(self, version) -> tuple[Decimal | None, str]:
        """Misma escala que la oferta: 1 o 2 colores, 3, 4 y full color, por cara."""
        if not version.impresion:
            return CERO, ""
        caras = [("A", version.colores_cara_a)]
        if version.cara_impresion == "dos_caras":
            caras.append(("B", version.colores_cara_b))
        total = CERO
        for cara, colores in caras:
            if not colores:
                return None, f"Falta la cantidad de colores de impresión de la cara {cara}."
            categoria = "1" if colores <= 2 else str(colores) if colores <= 4 else "FULL"
            if categoria not in self._tarifas:
                return None, f"Falta en el Cotizador la tarifa de impresión para {colores} color(es)."
            total += self._tarifas[categoria]
        return total, ""

    @staticmethod
    def _peso_unidad(version) -> tuple[Decimal | None, str]:
        """Kg de una unidad de venta y el nombre de esa unidad."""
        unidad = version.producto.unidad_medida
        if unidad == Producto.UnidadMedida.KG:
            return None, "kg"
        bobina = getattr(version, "especificacion_bobina", None)
        if unidad == Producto.UnidadMedida.ROLLOS and not bobina:
            return None, "rollo"  # rollo de bolsas: no se sabe cuántas trae
        # Con cantidad 1, el servicio descarta las bolsas de menos de 5 g por redondeo del total.
        pesos = calcular_pesos_detalle(SimpleNamespace(producto_version=version), cantidad=1000)
        return (pesos["peso_unitario_kg"] if pesos else None), "rollo" if bobina else "bolsa"

    def calcular(self, version) -> dict:
        fila = self._por_id.get(version.material_cotizador_id) or self.fila_costo(version.material, version.color_bolsa)
        base = {"estado": "pendiente", "motivo": "", "costo_nombre": fila.nombre if fila else None,
                "costo_kg": str(fila.costo_por_kg) if fila else None, "unidad": None, "unidades_por_fajo": 0, "precios": []}
        if fila is None:
            motivo = "El producto no tiene color." if not version.color_bolsa else (
                f"El Cotizador no tiene costo para {version.color_bolsa} de {version.material or 'material sin definir'}.")
            return {**base, "motivo": motivo}
        impresion, motivo = self._impresion_kg(version)
        if impresion is None:
            return {**base, "motivo": motivo}
        faltan = [c for c in ("mano_obra", "costos_indirectos") if c not in self._parametros]
        if faltan or not self._margenes:
            return {**base, "motivo": "Falta configurar la mano de obra, los costos indirectos o los márgenes en el Cotizador."}

        costo = fila.costo_por_kg + impresion + self._parametros["mano_obra"] + self._parametros["costos_indirectos"]
        peso, unidad = self._peso_unidad(version)
        presentacion = getattr(version.producto, "presentacion", None)
        fajo = presentacion.unidades_por_fajo if presentacion and unidad == "bolsa" else 0
        precios = []
        for margen in self._margenes:
            por_kg = costo * (1 + margen.porcentaje / 100)
            precios.append({
                "margen": margen.nombre,
                "porcentaje": str(margen.porcentaje),
                "por_kg": _texto(por_kg, 2),
                "por_unidad": _texto(por_kg * peso, 4) if peso else None,
                "por_fajo": _texto(por_kg * peso * fajo, 2) if peso and fajo else None,
            })
        aviso = "" if peso or unidad == "kg" else f"Sin precio por {unidad}: faltan medidas, espesor o un material con peso conocido."
        return {**base, "estado": "calculado", "motivo": aviso, "unidad": unidad, "unidades_por_fajo": fajo, "precios": precios}
