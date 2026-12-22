"""Read model for the production order and ID portfolio."""

from datetime import date
from decimal import Decimal

from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.comercial.models import Pedido, PedidoDetalle
from apps.produccion.models import (
    OrdenProduccion,
    OrdenRuta,
    ProduccionOperacion,
)


VENTANA_PREVENTIVA_DIAS = 15
RIESGO_ATRASO_DIAS = 3
RIESGO_CRITICO_DIAS = 1
ESTADOS_PEDIDO_SEGUIMIENTO = (
    Pedido.Estado.CONFIRMADO,
    Pedido.Estado.HABILITADO_PRODUCCION,
    Pedido.Estado.EN_PRODUCCION,
    Pedido.Estado.FINALIZADO,
)
NOMBRES_FASE = {
    "extrusion": "Extrusión",
    "flexografia": "Flexografía",
    "confeccion": "Confección",
    "refilado": "Refilado",
}

# Última fase del avance: kg de producto terminado que Almacenes aceptó (NEPA).
FASE_ALMACENES = "almacenes"
NOMBRE_ALMACENES = "Almacenes"


UNIDADES_KG = {"kg", "kgs", "kilo", "kilos", "kilogramo", "kilogramos"}


def es_unidad_kg(unidad):
    return (unidad or "").strip().lower() in UNIDADES_KG


def _decimal(value):
    return Decimal(str(value or 0))


def _optional_decimal(value):
    return None if value in (None, "") else Decimal(str(value))


def _linea_cotizacion_para_detalle(detalle, lineas):
    """Find the quote line matching the saved product and accepted line values."""
    matches = []
    for linea in lineas:
        if detalle.especificacion_producto_solicitado_version_id:
            if linea.especificacion_producto_solicitado_version_id != detalle.especificacion_producto_solicitado_version_id:
                continue
        elif detalle.producto_version_id:
            if linea.producto_version_id != detalle.producto_version_id:
                continue
        else:
            continue
        if _decimal(linea.cantidad) != _decimal(detalle.cantidad):
            continue
        if (linea.venta_por or "") != (detalle.venta_por or ""):
            continue
        if (linea.unidad_comercial or "") != (detalle.unidad_comercial or ""):
            continue
        if _decimal(linea.precio_total) != _decimal(detalle.precio_total):
            continue
        matches.append(linea)
    if len(matches) <= 1:
        return matches[0] if matches else None
    pesos = []
    for linea in matches:
        peso = _optional_decimal(linea.peso_kg)
        if peso is None and linea.peso_unitario_kg is not None:
            peso = _decimal(linea.peso_unitario_kg) * _decimal(detalle.cantidad)
        if peso is None:
            return None
        pesos.append(peso)
    return matches[0] if len(set(pesos)) == 1 else None


def _medidas_comerciales(detalle, lineas_cotizacion=()):
    """Use the accepted order weight, then the matching accepted quote weight."""
    cantidad = _decimal(detalle.cantidad)
    venta_por = (detalle.venta_por or "").lower()
    if venta_por == "kilo":
        return cantidad, None
    unidades = cantidad if venta_por in {"bolsa", "bobina"} else None
    kg = _optional_decimal(detalle.peso_kg)
    if kg is None:
        linea = _linea_cotizacion_para_detalle(detalle, lineas_cotizacion)
        if linea is not None:
            kg = _optional_decimal(linea.peso_kg)
            if kg is None and linea.peso_unitario_kg is not None:
                kg = _decimal(linea.peso_unitario_kg) * cantidad
    return kg, unidades


def _texto(value):
    return str(value) if value not in (None, "") else ""


def _sum_known(pedidos, indicator, field):
    rows = [item for item in pedidos if indicator == "all" or item["indicadores"].get(indicator)]
    if any(item.get(field) is None for item in rows):
        return None
    return str(sum((_decimal(item.get(field)) for item in rows), Decimal("0")))


def _sum_available(pedidos, indicator, field):
    rows = [item for item in pedidos if indicator == "all" or item["indicadores"].get(indicator)]
    known = [item[field] for item in rows if item.get(field) is not None]
    if not known:
        return "0" if not rows else None
    return str(sum((_decimal(value) for value in known), Decimal("0")))


def _avance_ponderado(productos):
    """Weight product progress using one comparable commercial basis per order."""
    if not productos:
        return Decimal("0")
    for basis in ("kg_objetivo", "unidades_objetivo", "importe_bs"):
        if all(item.get(basis) is not None for item in productos):
            weights = [_decimal(item[basis]) for item in productos]
            total = sum(weights, Decimal("0"))
            if total:
                return sum((weight * Decimal(str(item["avance"])) for weight, item in zip(weights, productos)), Decimal("0")) / total
    # Mixed/incomplete commercial bases cannot be added without inventing a unit conversion.
    return sum((Decimal(str(item["avance"])) for item in productos), Decimal("0")) / len(productos)


def _fase_key(value):
    value = (value or "").strip().lower().replace("ó", "o").replace("í", "i")
    for key in NOMBRES_FASE:
        if key in value:
            return key
    return value or "sin_fase"


def _fuente_tecnica(detalle):
    return detalle.producto_version or detalle.especificacion_producto_solicitado_version


def _ruta_comercial(detalle):
    """Resolve the configured commercial route without creating production rows."""
    from apps.viabilidad.services.ruta_service import (
        EspecificacionComercialAmbigua,
        ruta_de_pedido,
    )

    source = _fuente_tecnica(detalle)
    if source is None:
        return []
    try:
        return ruta_de_pedido(source, detalle.ancho_corte)
    except EspecificacionComercialAmbigua:
        return []


def _corte_data(detalle, ordenes):
    """Corte a medida del producto; None si no es una bobina y por lo tanto no se corta."""
    from apps.viabilidad.services.refilado_service import ancho_bobina

    bobina = ancho_bobina(_fuente_tecnica(detalle))
    if bobina is None:
        return None
    return {
        "ancho": str(detalle.ancho_corte) if detalle.ancho_corte is not None else None,
        "ancho_bobina": str(bobina),
        # Con la ruta creada ya no se puede agregar ni quitar Refilado.
        "editable": not any(
            ruta.estado != OrdenRuta.Estado.CANCELADA for orden in ordenes for ruta in orden.rutas.all()
        ),
    }


def _detalle_producto(detalle):
    source = _fuente_tecnica(detalle)
    if source is None:
        name = f"Producto · detalle #{detalle.id}"
        spec = {}
    else:
        category = getattr(source, "categoria_producto", None)
        name = (
            getattr(source, "nombre", "")
            or getattr(getattr(source, "producto", None), "nombre", "")
            or getattr(category, "nombre", "")
            or getattr(source, "codigo", "")
            or f"Producto · detalle #{detalle.id}"
        )
        spec = {
            key: _texto(getattr(source, key, None))
            for key in ("material", "capas", "micraje", "impresion", "ancho", "largo")
            if getattr(source, key, None) not in (None, "")
        }
        bolsa = getattr(source, "especificacion_bolsa", None)
        bobina = getattr(source, "especificacion_bobina", None)
        if hasattr(source, "especificacion_bolsa_version"):
            bolsa = source.especificacion_bolsa_version.first()
        if hasattr(source, "especificacion_bobina_version"):
            bobina = source.especificacion_bobina_version.first()
        dimensions = bolsa or bobina
        if dimensions:
            for key in (
                "ancho_doblado", "ancho_desdoblado", "largo_doblado",
                "largo_desdoblado", "ancho", "fuelle", "tipo_sello",
                "configuracion_pelicula",
            ):
                value = getattr(dimensions, key, None)
                if value not in (None, ""):
                    spec[key] = _texto(value)
    if "impresion" in spec:
        spec["impresion"] = "Sí" if spec["impresion"] == "True" else "No"
    return name, spec


def _producido_en_unidad_comercial(resultado, detalle, kg_por_unidad):
    """Cantidad de un resultado en la unidad en que se vende el ID; None si falta el peso.

    Una etapa puede registrarse en kg (Extrusión) y el ID venderse en bolsas, o al revés.
    """
    cantidad = _decimal(resultado.cantidad)
    if (detalle.venta_por or "").lower() == "kilo":
        peso = _optional_decimal(resultado.peso_obtenido)
        return cantidad if peso is None else peso
    if not es_unidad_kg(resultado.unidad_medida):
        return cantidad
    if es_unidad_kg(detalle.unidad_comercial):
        return cantidad
    return cantidad / kg_por_unidad if kg_por_unidad else None


def _sumar(actual, valor):
    return None if actual is None or valor is None else actual + valor


def _fase_data(clave, nombre, objetivo, producido, terminada):
    """Avance de una etapa. Sin peso para convertir, las cantidades y el avance van en None."""
    if producido is None:
        return {
            "clave": clave, "nombre": nombre, "objetivo": str(objetivo),
            "producido": None, "pendiente": None, "avance": None,
            "estado": "completada" if terminada else "en_proceso",
        }
    producido = min(producido.quantize(Decimal("0.0001")).normalize(), objetivo)
    avance = min(producido / objetivo * 100, Decimal("100")) if objetivo else Decimal("0")
    return {
        "clave": clave,
        "nombre": nombre,
        "objetivo": str(objetivo),
        "producido": format(producido, "f"),
        "pendiente": format(max(objetivo - producido, Decimal("0")), "f"),
        "avance": round(float(avance), 2),
        "estado": "completada" if avance >= 100 else "en_proceso" if producido > 0 else "pendiente",
    }


def _avance_fases(fases):
    """Promedio de las etapas con avance conocido."""
    conocidas = [Decimal(str(fase["avance"])) for fase in fases if fase["avance"] is not None]
    return sum(conocidas, Decimal("0")) / len(conocidas) if conocidas else Decimal("0")


def _fase_almacenes(orden, detalle, objetivo, ratio_kg):
    """
    Producto terminado que Almacenes aceptó del ID (NEPA) y los kg aceptados.

    Los kg pasan a la unidad en que se vende el ID con el peso real de lo producido: si 10.000
    bolsas pesaron 196 kg en lugar de 200, aceptar los 196 kg es aceptar las 10.000 bolsas.
    """
    from apps.produccion.services import wip_service as wip

    operaciones = [
        operacion for ruta in orden.rutas.all() if ruta.estado != OrdenRuta.Estado.CANCELADA
        for operacion in ruta.operaciones.all() if operacion.estado != ProduccionOperacion.Estado.CANCELADA
    ]
    kg, producido, cerrada = Decimal("0"), Decimal("0"), False
    if operaciones:
        ultima = max(operaciones, key=lambda o: (o.orden_ruta_id, o.numero_operacion))
        saldo = wip.saldo_etapa(ultima, False, ratio_kg)
        kg, cerrada = saldo.aceptado, wip.nepa_cerrada(orden, saldo)
        if kg:
            hecho = Decimal("0")
            for resultado in ultima.resultados_produccion.all():
                hecho = _sumar(hecho, _producido_en_unidad_comercial(resultado, detalle, ratio_kg))
            if hecho is not None and saldo.producido:
                producido = hecho * kg / saldo.producido
            else:
                producido = kg / ratio_kg if ratio_kg else None
    return {**_fase_almacenes_data(objetivo, producido, cerrada), "producido_kg": str(kg)}, kg


def _fase_almacenes_data(objetivo, producido, cerrada):
    fase = _fase_data(FASE_ALMACENES, NOMBRE_ALMACENES, objetivo, producido, cerrada)
    if fase["avance"] is None:
        # Sin peso por unidad no hay avance parcial: cuenta cuando Almacenes tiene todo.
        fase["avance"] = 100.0 if cerrada else 0.0
    if cerrada:
        fase["estado"] = "completada"
    return fase


def _id_data(orden, detalle, kg_por_unidad=None):
    operaciones_por_fase = {}
    operaciones = []
    for ruta in orden.rutas.all():
        if ruta.estado == OrdenRuta.Estado.CANCELADA:
            continue
        for operacion in ruta.operaciones.all():
            if operacion.estado == ProduccionOperacion.Estado.CANCELADA:
                continue
            paso = operacion.ruta_operacion.ruta_paso
            key = _fase_key(paso.nombre)
            bucket = operaciones_por_fase.setdefault(
                key,
                {
                    "nombre": NOMBRES_FASE.get(key, paso.nombre),
                    "producido": Decimal("0"),
                    "producido_kg": Decimal("0"),
                    "terminada": True,
                },
            )
            # cantidad_producida is updated only by the execution service when
            # a real ResultadoProduccion is recorded; planned quantities do not count.
            resultados = list(operacion.resultados_produccion.all())
            if resultados:
                for resultado in resultados:
                    bucket["producido"] = _sumar(
                        bucket["producido"],
                        _producido_en_unidad_comercial(resultado, detalle, kg_por_unidad),
                    )
                    kg = _optional_decimal(resultado.peso_obtenido)
                    if kg is None and es_unidad_kg(resultado.unidad_medida):
                        kg = _decimal(resultado.cantidad)
                    bucket["producido_kg"] = _sumar(bucket["producido_kg"], kg)
            else:
                bucket["producido"] = _sumar(bucket["producido"], _decimal(operacion.cantidad_producida))
            bucket["terminada"] &= operacion.estado == ProduccionOperacion.Estado.COMPLETADA
            operaciones.append({
                "id": operacion.id,
                "fase": NOMBRES_FASE.get(key, paso.nombre),
                "estado": operacion.estado,
                "maquina": getattr(operacion.equipo, "nombre", ""),
                "fecha_inicio_real": operacion.fecha_inicio_real.isoformat() if operacion.fecha_inicio_real else None,
                "fecha_fin_real": operacion.fecha_fin_real.isoformat() if operacion.fecha_fin_real else None,
                "cantidad_producida": str(_decimal(operacion.cantidad_producida)),
                "resultados": [
                    {
                        "codigo": resultado.codigo,
                        "cantidad": str(_decimal(resultado.cantidad)),
                        "unidad": resultado.unidad_medida,
                        "peso_obtenido": str(resultado.peso_obtenido) if resultado.peso_obtenido is not None else None,
                        "fecha": resultado.created_at.isoformat(),
                    }
                    for resultado in resultados
                ],
            })

    route_keys = list(operaciones_por_fase)
    # Configured order is sourced from the actual route when available.
    for ruta in orden.rutas.all():
        if ruta.estado == OrdenRuta.Estado.CANCELADA:
            continue
        pasos = [
            paso for paso in ruta.ruta_produccion.pasos.all()
            if paso.estado == "activo"
        ]
        route_keys = [_fase_key(paso.nombre) for paso in sorted(pasos, key=lambda item: item.orden_ejecucion)]
        break
    target = _decimal(orden.cantidad_planificada)
    phases = []
    for key in route_keys:
        fase = operaciones_por_fase.get(key, {})
        nombre = NOMBRES_FASE.get(key, fase.get("nombre", key))
        kg = fase.get("producido_kg", Decimal("0"))
        phases.append({
            **_fase_data(key, nombre, target, fase.get("producido", Decimal("0")), fase.get("terminada", False)),
            # Kg reales registrados en la etapa; None si algún registro no tiene peso.
            "producido_kg": str(kg) if kg is not None else None,
        })
    final_produced = _decimal(phases[-1]["producido"]) if phases else Decimal("0")
    started = any(operation["fecha_inicio_real"] or _decimal(operation["cantidad_producida"]) > 0 for operation in operaciones)
    return {
        "id": orden.id,
        "numero": orden.numero,
        "lote_comercial": orden.lote,
        "numero_registro_lote": orden.numero_registro_lote,
        "estado": orden.estado,
        "objetivo": str(target),
        "producido": str(final_produced),
        "pendiente": str(max(target - final_produced, Decimal("0"))),
        "iniciada": started,
        "ruta": [{"clave": key, "nombre": NOMBRES_FASE.get(key, key)} for key in route_keys],
        "fases": phases,
        "operaciones": operaciones,
    }


def _pedido_data(pedido, hoy):
    productos = []
    for detalle in pedido.detalles.all():
        if detalle.version_aceptada_id and not detalle.version_aceptada.vigente:
            continue
        ordenes = [
            orden for orden in detalle.ordenes_produccion.all()
            if orden.estado != OrdenProduccion.Estado.CANCELADA
        ]
        objetivo = _decimal(detalle.cantidad)
        cotizacion_version = (
            detalle.version_aceptada.cotizacion_version
            if detalle.version_aceptada_id
            else pedido.cotizacion_version
        )
        lineas_cotizacion = cotizacion_version.detalles.all() if cotizacion_version else ()
        kg_objetivo, unidades_objetivo = _medidas_comerciales(detalle, lineas_cotizacion)
        kg_por_unidad = kg_objetivo / objetivo if kg_objetivo and objetivo else None
        ids = [_id_data(orden, detalle, kg_por_unidad) for orden in ordenes]
        kg_aceptados = Decimal("0")
        for orden, id_item in zip(ordenes, ids):
            ratio = min(_decimal(id_item["objetivo"]) / objetivo, Decimal("1")) if objetivo else Decimal("0")
            id_kg_target = kg_objetivo * ratio if kg_objetivo is not None else None
            id_units_target = unidades_objetivo * ratio if unidades_objetivo is not None else None
            id_target = _decimal(id_item["objetivo"])
            fase_almacenes, id_kg_done = _fase_almacenes(
                orden, detalle, id_target, id_kg_target / id_target if id_kg_target and id_target else None,
            )
            kg_aceptados += id_kg_done
            id_units_done = _optional_decimal(fase_almacenes["producido"])
            if id_item["fases"]:
                id_item["fases"].append(fase_almacenes)
            id_item.update({
                "avance": round(float(_avance_fases(id_item["fases"])), 2),
                "kg_objetivo": str(id_kg_target) if id_kg_target is not None else None,
                "kg_terminado": str(min(id_kg_done, id_kg_target)) if id_kg_target is not None else None,
                "kg_pendiente": str(max(id_kg_target - id_kg_done, Decimal("0"))) if id_kg_target is not None else None,
                "unidades_objetivo": str(id_units_target) if id_units_target is not None else None,
                "unidades_terminadas": str(min(id_units_done, id_units_target)) if id_units_done is not None and id_units_target is not None else None,
                "unidades_pendientes": str(max(id_units_target - id_units_done, Decimal("0"))) if id_units_done is not None and id_units_target is not None else None,
            })
        ruta = ids[0]["ruta"] if ids else [
            {"clave": key, "nombre": NOMBRES_FASE.get(key, key)}
            for key in _ruta_comercial(detalle)
        ]
        fases = []
        total_objetivo_ids = sum((_decimal(item["objetivo"]) for item in ids), Decimal("0"))
        for index, fase in enumerate(ruta):
            key = fase["clave"]
            fases_ids = [item["fases"][index] for item in ids if index < len(item["fases"])]
            produced = Decimal("0")
            for fase_id in fases_ids:
                produced = _sumar(produced, _optional_decimal(fase_id["producido"]))
            terminada = total_objetivo_ids >= objetivo and all(f["estado"] == "completada" for f in fases_ids)
            fases.append(_fase_data(key, fase["nombre"], objetivo, produced, terminada))
        producido = _decimal(fases[-1]["producido"]) if fases else Decimal("0")
        # Producto terminado es lo que Almacenes aceptó, no lo que produjo la última etapa.
        aceptado = Decimal("0")
        fases_almacenes = [item["fases"][-1] for item in ids if item["fases"]]
        for fase_id in fases_almacenes:
            aceptado = _sumar(aceptado, _optional_decimal(fase_id["producido"]))
        if fases:
            cerrada = (
                total_objetivo_ids >= objetivo and len(fases_almacenes) == len(ids)
                and all(f["estado"] == "completada" for f in fases_almacenes)
            )
            fases.append(_fase_almacenes_data(objetivo, aceptado, bool(ids) and cerrada))
        kg_terminado = min(kg_aceptados, kg_objetivo) if kg_objetivo is not None else None
        unidades_terminadas = min(aceptado, unidades_objetivo) if aceptado is not None and unidades_objetivo is not None else None
        avance = _avance_fases(fases)
        nombre, especificaciones = _detalle_producto(detalle)
        unidad = detalle.unidad_comercial or getattr(
            getattr(detalle.producto_version, "producto", None), "unidad_medida", ""
        ) or "unidades"
        productos.append({
            "id": detalle.id,
            "nombre": nombre,
            "especificaciones": especificaciones,
            "corte": _corte_data(detalle, ordenes),
            "cantidad_solicitada": str(objetivo),
            "unidad": unidad,
            "objetivo": str(objetivo),
            "producido": str(producido),
            "pendiente": str(max(objetivo - producido, Decimal("0"))),
            "kg_objetivo": str(kg_objetivo) if kg_objetivo is not None else None,
            "kg_terminado": str(kg_terminado) if kg_terminado is not None else None,
            "kg_pendiente": str(max(kg_objetivo - kg_terminado, Decimal("0"))) if kg_objetivo is not None and kg_terminado is not None else None,
            "unidades_objetivo": str(unidades_objetivo) if unidades_objetivo is not None else None,
            "unidades_terminadas": str(unidades_terminadas) if unidades_terminadas is not None else None,
            "unidades_pendientes": str(max(unidades_objetivo - unidades_terminadas, Decimal("0"))) if unidades_objetivo is not None and unidades_terminadas is not None else None,
            "importe_bs": str(_decimal(detalle.precio_total)) if detalle.version_aceptada and detalle.version_aceptada.moneda == "BOB" else None,
            "ruta": ruta,
            "avance": round(float(avance), 2),
            "estado": "finalizado" if fases and all(f["estado"] == "completada" for f in fases) else "en_curso" if any(item["iniciada"] for item in ids) else "pendiente",
            "fases": fases,
            "ids": ids,
            "cantidad_ids": len(ids),
            "cantidad_ids_pendientes": max(objetivo - total_objetivo_ids, Decimal("0")) if ids else objetivo,
        })

    objetivo_total = sum((_decimal(item["objetivo"]) for item in productos), Decimal("0"))
    kg_obj_total = sum((_decimal(item["kg_objetivo"]) for item in productos if item["kg_objetivo"] is not None), Decimal("0"))
    kg_done_total = sum((_decimal(item["kg_terminado"]) for item in productos if item["kg_terminado"] is not None), Decimal("0"))
    kg_target_known = bool(productos) and all(item["kg_objetivo"] is not None for item in productos)
    kg_done_known = all(item["kg_terminado"] is not None for item in productos)
    units_target_known = bool(productos) and all(item["unidades_objetivo"] is not None for item in productos)
    units_done_known = all(item["unidades_terminadas"] is not None for item in productos)
    units_obj_total = sum((_decimal(item["unidades_objetivo"]) for item in productos if item["unidades_objetivo"] is not None), Decimal("0"))
    units_done_total = sum((_decimal(item["unidades_terminadas"]) for item in productos if item["unidades_terminadas"] is not None), Decimal("0"))
    importe_bs = sum((_decimal(item["importe_bs"]) for item in productos if item["importe_bs"] is not None), Decimal("0"))
    importe_known = all(item["importe_bs"] is not None for item in productos)
    producido_total = sum((_decimal(item["producido"]) for item in productos), Decimal("0"))
    avance_total = _avance_ponderado(productos)
    pendiente = max(objetivo_total - producido_total, Decimal("0"))
    terminado = bool(productos) and all(item["estado"] == "finalizado" for item in productos)
    iniciada = not terminado and any(item["estado"] in ("en_curso", "finalizado") for item in productos)
    # Lo ya producido y sin entregar a Almacenes todavía puede atrasarse.
    abierto = bool(productos) and not terminado
    fecha = pedido.fecha_entrega_comprometida.date() if pedido.fecha_entrega_comprometida else None
    dias = (fecha - hoy).days if fecha else None
    atrasado = bool(abierto and dias is not None and dias < 0)
    critico = bool(abierto and dias is not None and 0 <= dias <= RIESGO_CRITICO_DIAS and not iniciada)
    riesgo = bool(abierto and dias is not None and 0 <= dias <= RIESGO_ATRASO_DIAS and not critico)
    en_plazo = bool(abierto and dias is not None and dias > RIESGO_ATRASO_DIAS)
    preventivo = bool(en_plazo and dias <= VENTANA_PREVENTIVA_DIAS)
    cliente = pedido.cuenta_comercial
    cliente_nombre = (
        cliente.nombre_comercial or cliente.razon_social or cliente.alias
        or " ".join(filter(None, [cliente.nombres, cliente.apellido_paterno, cliente.apellido_materno]))
        or f"Cliente {cliente.codigo_cliente}"
    )
    return {
        "id": pedido.id,
        "numero": pedido.numero,
        "cliente": cliente_nombre,
        "cliente_alias": cliente.alias,
        "fecha_entrega": pedido.fecha_entrega_comprometida.isoformat() if pedido.fecha_entrega_comprometida else None,
        "estado_pedido": pedido.estado,
        "estado_seguimiento": "finalizado" if terminado else "atrasado" if atrasado else "riesgo_critico" if critico else "riesgo_atraso" if riesgo else "en_plazo" if en_plazo else "sin_fecha",
        "indicadores": {
            "en_curso": iniciada,
            "atrasado": atrasado,
            "finalizado": terminado,
            "en_plazo": en_plazo,
            "riesgo_atraso": riesgo,
            "riesgo_critico": critico,
            "sin_fecha": fecha is None,
            "preventivo": preventivo,
        },
        "dias_para_entrega": dias,
        "avance": round(float(avance_total), 2),
        "objetivo": str(objetivo_total),
        "producido": str(producido_total),
        "pendiente": str(pendiente),
        "kg_objetivo": str(kg_obj_total) if kg_target_known or any(item["kg_objetivo"] is not None for item in productos) else None,
        "kg_objetivo_completo": kg_target_known,
        "detalles_sin_kg": sum(1 for item in productos if item["kg_objetivo"] is None),
        "kg_objetivo_parcial": str(kg_obj_total),
        "detalles_sin_kg": sum(1 for item in productos if item["kg_objetivo"] is None),
        "kg_terminado": str(kg_done_total) if kg_done_known else None,
        "kg_pendiente": str(max(kg_obj_total - kg_done_total, Decimal("0"))) if kg_target_known and kg_done_known else None,
        "unidades_objetivo": str(units_obj_total) if units_target_known else None,
        "unidades_terminadas": str(units_done_total) if units_done_known else None,
        "unidades_pendientes": str(max(units_obj_total - units_done_total, Decimal("0"))) if units_target_known and units_done_known else None,
        "importe_bs": str(importe_bs) if importe_known else None,
        "cantidad_productos": len(productos),
        "cantidad_ids": sum(item["cantidad_ids"] for item in productos),
        "cantidad_ids_pendientes": sum((item["cantidad_ids_pendientes"] for item in productos), Decimal("0")),
        "productos": productos,
    }


def obtener_cartera_pedidos_ids(params):
    """Return a filtered portfolio and independent delivery/progress indicators."""
    detalle_qs = PedidoDetalle.objects.select_related(
        "version_aceptada",
        "version_aceptada__cotizacion_version",
        "producto_version",
        "especificacion_producto_solicitado_version",
        "especificacion_producto_solicitado_version__categoria_producto",
        "producto_version__producto",
    ).prefetch_related(
        "version_aceptada__cotizacion_version__detalles",
        "producto_version__especificacion_bolsa",
        "producto_version__especificacion_bobina",
        "especificacion_producto_solicitado_version__especificacion_bolsa_version",
        "especificacion_producto_solicitado_version__especificacion_bobina_version",
        Prefetch(
            "ordenes_produccion",
            queryset=OrdenProduccion.objects.exclude(
                estado=OrdenProduccion.Estado.CANCELADA
            ).prefetch_related(
                Prefetch(
                    "rutas",
                    queryset=OrdenRuta.objects.select_related("ruta_produccion").prefetch_related(
                        "ruta_produccion__pasos",
                        Prefetch(
                            "operaciones",
                            queryset=ProduccionOperacion.objects.select_related(
                                "equipo", "ruta_operacion__ruta_paso"
                            ).prefetch_related("resultados_produccion", "mermas", "entregas_emitidas", "entregas_recibidas"),
                        ),
                    ),
                ),
            ).order_by("id"),
        ),
    )
    pedidos_qs = Pedido.objects.filter(estado__in=ESTADOS_PEDIDO_SEGUIMIENTO).select_related(
        "cuenta_comercial", "cotizacion_version"
    ).prefetch_related(
        "cotizacion_version__detalles",
        Prefetch("detalles", queryset=detalle_qs),
    )

    desde = params.get("desde")
    hasta = params.get("hasta")
    for key, value, lookup in (("desde", desde, "fecha_entrega_comprometida__date__gte"), ("hasta", hasta, "fecha_entrega_comprometida__date__lte")):
        if value:
            parsed = date.fromisoformat(value)
            pedidos_qs = pedidos_qs.filter(**{lookup: parsed})
    estado_pedido = params.get("estado_pedido")
    if estado_pedido in Pedido.Estado.values:
        pedidos_qs = pedidos_qs.filter(estado=estado_pedido)
    term = (params.get("search") or "").strip()
    if term:
        pedidos_qs = pedidos_qs.filter(
            Q(numero__icontains=term)
            | Q(cuenta_comercial__nombre_comercial__icontains=term)
            | Q(cuenta_comercial__razon_social__icontains=term)
            | Q(cuenta_comercial__alias__icontains=term)
            | Q(detalles__producto_version__producto__nombre__icontains=term)
            | Q(detalles__especificacion_producto_solicitado_version__categoria_producto__nombre__icontains=term)
            | Q(detalles__ordenes_produccion__numero__icontains=term)
        ).distinct()

    hoy = timezone.localdate()
    pedidos = [_pedido_data(pedido, hoy) for pedido in pedidos_qs.order_by("fecha_entrega_comprometida", "id")]
    summary = {
        key: {
            "pedidos": sum(1 for item in pedidos if indicator == "all" or item["indicadores"].get(indicator)),
            "ids": sum(item["cantidad_ids"] for item in pedidos if indicator == "all" or item["indicadores"].get(indicator)),
            "kg_objetivo": _sum_available(pedidos, indicator, "kg_objetivo_parcial"),
            "kg_objetivo_completo": all(
                item.get("kg_objetivo") is not None
                for item in pedidos
                if indicator == "all" or item["indicadores"].get(indicator)
            ),
            "detalles_sin_kg": sum(
                item["detalles_sin_kg"]
                for item in pedidos
                if indicator == "all" or item["indicadores"].get(indicator)
            ),
            "kg_terminado": _sum_known(pedidos, indicator, "kg_terminado"),
            "kg_pendiente": _sum_known(pedidos, indicator, "kg_pendiente"),
            "unidades_objetivo": _sum_known(pedidos, indicator, "unidades_objetivo"),
            "unidades_terminadas": _sum_known(pedidos, indicator, "unidades_terminadas"),
            "unidades_pendientes": _sum_known(pedidos, indicator, "unidades_pendientes"),
            "importe_bs": _sum_known(pedidos, indicator, "importe_bs"),
        }
        for key, indicator in (
            ("pedidos", "all"), ("en_curso", "en_curso"), ("atrasados", "atrasado"),
            ("finalizados", "finalizado"), ("en_plazo", "en_plazo"),
            ("riesgo_atraso", "riesgo_atraso"), ("riesgo_critico", "riesgo_critico"),
            ("sin_fecha", "sin_fecha"),
        )
    }
    filtro = params.get("filtro")
    filtro_key = {
        "en_curso": "en_curso",
        "atrasados": "atrasado",
        "finalizados": "finalizado",
        "en_plazo": "en_plazo",
        "riesgo_atraso": "riesgo_atraso",
        "riesgo_critico": "riesgo_critico",
        "sin_fecha": "sin_fecha",
    }.get(filtro)
    if filtro_key:
        pedidos = [item for item in pedidos if item["indicadores"][filtro_key]]
    pedido_id = params.get("pedido_id")
    if pedido_id:
        pedidos = [item for item in pedidos if str(item["id"]) == str(pedido_id)]
    return {"resumen": summary, "results": pedidos}
