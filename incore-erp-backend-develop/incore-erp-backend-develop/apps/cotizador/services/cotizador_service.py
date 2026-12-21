from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.cotizador.models import (
    CalculoCotizador,
    DetalleImpresionCalculo,
    MargenComercial,
    MaterialCotizador,
    ParametroCotizador,
    TarifaImpresion,
)

CERO = Decimal("0")
CIEN = Decimal("100")


def _obtener_parametro(codigo):
    parametro = ParametroCotizador.objects.filter(
        codigo=codigo,
        activo=True,
    ).first()
    if parametro is None:
        raise ValidationError(
            {"parametros": f"No está configurado el parámetro activo '{codigo}'."}
        )
    return parametro


def _decimal_no_negativo(valor, campo):
    try:
        resultado = Decimal(str(valor))
    except Exception:
        raise ValidationError({campo: "Debe ingresar un valor numérico válido."})
    if not resultado.is_finite() or resultado < CERO:
        raise ValidationError({campo: "El valor debe ser un número válido mayor o igual a cero."})
    return resultado


def _obtener_valor_parametro_calculo(*, datos, parametro, campo):
    """
    Obtiene el valor de un parámetro.

    Si se envía un valor personalizado, comprueba que el parámetro
    permita modificaciones durante el cálculo.
    """
    if campo in datos:
        if not parametro.editable_en_calculo:
            raise ValidationError({
                campo: (
                    f"El parámetro '{parametro.nombre}' "
                    "no permite modificaciones durante el cálculo."
                )
            })

        return _decimal_no_negativo(datos[campo], campo)

    return _decimal_no_negativo(parametro.valor, campo)

@transaction.atomic
def calcular_cotizacion(*, datos, usuario):
    """Calcula desde una versión comercial; mantiene compatibilidad con el flujo legado."""
    version = None
    detalles = []
    impresion_total = CERO
    tarifa_legada = None
    tarifas_por_cara = bool(datos.get("tarifas_por_cara"))

    if datos.get("especificacion_producto_version_id"):
        from apps.comercial.models import EspecificacionProductoSolicitadoVersion
        try:
            version = EspecificacionProductoSolicitadoVersion.objects.select_related(
                "material_cotizador", "especificacion_producto_solicitado"
            ).get(pk=datos["especificacion_producto_version_id"])
        except EspecificacionProductoSolicitadoVersion.DoesNotExist:
            raise ValidationError({"especificacion_producto_version_id": "La versión de especificación no existe."})
        material = version.material_cotizador
        if material is None or not material.activo:
            raise ValidationError({"material": "La especificación no tiene un material activo del cotizador."})
        if version.impresion:
            caras = [("A", version.colores_cara_a)]
            if version.cara_impresion == "dos_caras":
                caras.append(("B", version.colores_cara_b))
            for cara, colores in caras:
                if not colores or colores < 1:
                    raise ValidationError({f"colores_cara_{cara.lower()}": f"Debe indicar los colores de la cara {cara}."})
                categoria = str(colores) if colores <= 4 else "FULL"
                try:
                    tarifa = TarifaImpresion.objects.get(categoria_colores=categoria, activo=True)
                except TarifaImpresion.DoesNotExist:
                    raise ValidationError({"tarifas_impresion": f"No existe una tarifa activa configurada para {categoria if categoria == 'FULL' else categoria + ' color(es)'} ."})
                detalles.append((cara, colores, categoria, tarifa))
                impresion_total += tarifa.importe
    else:
        try:
            material = MaterialCotizador.objects.get(pk=datos["material_id"], activo=True)
        except (MaterialCotizador.DoesNotExist, KeyError):
            raise ValidationError({"material_id": "El material no existe o está inactivo."})
        if tarifas_por_cara:
            if datos.get("impresion"):
                caras = [("A", datos.get("colores_cara_a"))]
                if datos.get("cara_impresion") == "dos_caras":
                    caras.append(("B", datos.get("colores_cara_b")))
                for cara, colores in caras:
                    if not colores or colores < 1:
                        raise ValidationError({f"colores_cara_{cara.lower()}": f"Debe indicar los colores de la cara {cara}."})
                    categoria = str(colores) if colores <= 4 else "FULL"
                    try:
                        tarifa = TarifaImpresion.objects.get(categoria_colores=categoria, activo=True)
                    except TarifaImpresion.DoesNotExist:
                        etiqueta = categoria if categoria == "FULL" else f"{categoria} color(es)"
                        raise ValidationError({"tarifas_impresion": f"No existe una tarifa activa configurada para {etiqueta}."})
                    detalles.append((cara, colores, categoria, tarifa))
                    impresion_total += tarifa.importe
        else:
            # Compatibilidad para clientes antiguos que envían tarifa por kg.
            try:
                tarifa_legada = TarifaImpresion.objects.get(pk=datos["tarifa_impresion_id"], activo=True)
            except (TarifaImpresion.DoesNotExist, KeyError):
                raise ValidationError({"tarifa_impresion_id": "La tarifa no existe o está inactiva."})

    try:
        margen = MargenComercial.objects.get(pk=datos["margen_comercial_id"], activo=True)
    except (MargenComercial.DoesNotExist, KeyError):
        raise ValidationError({"margen_comercial_id": "El margen no existe o está inactivo."})

    cantidad = _decimal_no_negativo(datos.get("cantidad_kg"), "cantidad_kg")
    if cantidad <= CERO:
        raise ValidationError({"cantidad_kg": "La cantidad debe ser mayor que cero."})

    parametro_mano_obra = _obtener_parametro(ParametroCotizador.Codigo.MANO_OBRA)
    parametro_indirectos = _obtener_parametro(ParametroCotizador.Codigo.COSTOS_INDIRECTOS)
    parametro_factor = _obtener_parametro(ParametroCotizador.Codigo.FACTOR_FACTURA)
    mano_obra = _obtener_valor_parametro_calculo(datos=datos, parametro=parametro_mano_obra, campo="mano_obra_kg")
    indirectos = _obtener_valor_parametro_calculo(datos=datos, parametro=parametro_indirectos, campo="costos_indirectos_kg")
    factura = bool(datos.get("factura", False))
    factor_factura = parametro_factor.valor

    if version or tarifas_por_cara:
        impresion_por_kg = impresion_total / cantidad
        impresion_nombre = " + ".join(f"Cara {cara}: {tarifa.nombre}" for cara, _, _, tarifa in detalles) or "Sin impresión"
        impresion_snapshot = impresion_por_kg
    else:
        impresion_por_kg = tarifa_legada.costo_por_kg
        impresion_nombre = tarifa_legada.nombre
        impresion_snapshot = tarifa_legada.costo_por_kg

    costo_base = material.costo_por_kg + impresion_por_kg + mano_obra + indirectos
    precio_venta = costo_base * (Decimal("1") + margen.porcentaje / CIEN)
    if factura:
        precio_venta *= factor_factura
    precio_total = precio_venta * cantidad

    calculo = CalculoCotizador.objects.create(
        material=material, tarifa_impresion=tarifa_legada, especificacion_producto_version=version,
        margen_comercial=margen, usuario=usuario,
        cliente_nombre=(datos.get("cliente_nombre") or "").strip(), cantidad_kg=cantidad,
        material_nombre=material.nombre, material_costo_kg=material.costo_por_kg,
        impresion_nombre=impresion_nombre, impresion_costo_kg=impresion_snapshot,
        impresion_total=impresion_total, costo_impresion_por_kg=impresion_por_kg,
        margen_nombre=margen.nombre, margen_porcentaje=margen.porcentaje,
        mano_obra_kg=mano_obra, costos_indirectos_kg=indirectos,
        factura=factura, factor_factura=factor_factura,
        costo_base_kg=costo_base, precio_venta_kg=precio_venta, precio_total=precio_total,
    )
    for cara, colores, categoria, tarifa in detalles:
        DetalleImpresionCalculo.objects.create(
            calculo=calculo, cara=cara, cantidad_colores=colores,
            categoria_tarifa=categoria, tarifa=tarifa,
            tarifa_nombre=tarifa.nombre, importe_aplicado=tarifa.importe,
        )
    return calculo
