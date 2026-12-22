"""Lectura para la pantalla WIP: entregas pendientes, NEPA, movimientos y kardex por ID."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.produccion.models import EntregaProduccion, MermaProduccion
from apps.produccion.permisos import puede_ejecutar
from apps.produccion.services import ejecucion_consulta_service as ejecucion
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_service as wip

POR_PAGINA = 50
TIPOS = ("areas", "nepa")
Estado = EntregaProduccion.Estado
Diferencia = EntregaProduccion.Diferencia


def _entregas():
    return EntregaProduccion.objects.select_related(
        "operacion_origen__orden_ruta__orden_produccion__pedido_detalle__pedido__cuenta_comercial",
        "operacion_origen__ruta_operacion__ruta_paso",
        "operacion_destino__ruta_operacion__ruta_paso",
        "entregada_por", "cerrada_por", "diferencia_por",
    )


def entrega_json(e: EntregaProduccion) -> dict:
    orden = e.operacion_origen.orden_ruta.orden_produccion
    pedido = orden.pedido_detalle.pedido if orden.pedido_detalle_id else None
    diferencia = e.kg - e.kg_recibidos if e.kg_recibidos is not None else None
    return {
        "id": e.id,
        "numero": e.numero,
        "orden_produccion": {"id": orden.id, "numero": orden.numero},
        "cliente": pedido.cuenta_comercial.razon_social if pedido and pedido.cuenta_comercial_id else "",
        "origen": wip.nombre_etapa(e.operacion_origen),
        "destino": wip.nombre_destino(e),
        "es_nepa": e.operacion_destino_id is None,
        "kg": prog._q(e.kg),
        "kg_recibidos": prog._q(e.kg_recibidos),
        "kg_diferencia": prog._q(diferencia) if diferencia else None,
        "estado": e.estado,
        "estado_label": e.get_estado_display(),
        "es_apertura": e.es_apertura,
        "calidad_por": e.calidad_por,
        "observaciones": e.observaciones,
        "motivo": e.motivo,
        "entregada_por": wip.nombre_usuario(e.entregada_por),
        "entregada_en": e.entregada_en,
        "cerrada_por": wip.nombre_usuario(e.cerrada_por),
        "cerrada_en": e.cerrada_en,
        "diferencia_estado": e.diferencia_estado,
        "diferencia_label": e.get_diferencia_estado_display(),
        "diferencia_nota": e.diferencia_nota,
        "diferencia_por": wip.nombre_usuario(e.diferencia_por),
    }


def _listo_json(fila: dict, operacion: dict) -> dict:
    return {
        "operacion": operacion["id"],
        "orden_produccion": fila["orden_produccion"],
        "cliente": (fila["pedido"] or {}).get("cliente", ""),
        "producto": (fila["producto"] or {}).get("nombre") or "",
        "origen": operacion["etapa"],
        "destino": operacion["wip"]["destino"],
        "kg": operacion["wip"]["por_entregar"],
        "requiere_visto_bueno": operacion["wip"]["requiere_visto_bueno"],
    }


def _en_transito(es_nepa: bool) -> list[dict]:
    qs = _entregas().filter(estado=Estado.EN_TRANSITO, operacion_destino__isnull=es_nepa)
    return [entrega_json(e) for e in qs.order_by("entregada_en", "id")]


def entregas(usuario) -> dict:
    """Lo que cada etapa tiene listo para entregar y lo que está por recibir."""
    return {
        "puede_ejecutar": puede_ejecutar(usuario),
        "listos": [
            _listo_json(fila, operacion)
            for fila in ejecucion.listar(usuario)["ids"]
            for operacion in fila["operaciones"]
            if operacion["wip"]["puede_entregar"] and not operacion["wip"]["a_almacenes"]
        ],
        "en_transito": _en_transito(es_nepa=False),
    }


def nepa(usuario) -> dict:
    """Producto terminado de cada ID: por entregar, por recibir en Almacenes y por aclarar."""
    listos = []
    for fila in ejecucion.listar(usuario)["ids"]:
        ultima = fila["operaciones"][-1] if fila["operaciones"] else None
        if ultima and ultima["wip"]["puede_entregar"] and ultima["wip"]["falta_entregar"]:
            listos.append({
                **_listo_json(fila, ultima),
                "pedido": (fila["pedido"] or {}).get("numero", ""),
                "fecha_entrega": (fila["pedido"] or {}).get("fecha_entrega"),
                "kg_objetivo": fila["kg_objetivo"],
                "kg_aceptados": ultima["wip"]["aceptado"],
                "kg_en_transito": ultima["wip"]["en_transito"],
            })
    # Primero lo que vence antes; sin fecha, al final.
    listos.sort(key=lambda x: (x["fecha_entrega"] is None, x["fecha_entrega"] or "", x["orden_produccion"]["id"]))
    diferencias = _entregas().filter(diferencia_estado=Diferencia.PENDIENTE).order_by("cerrada_en", "id")
    return {
        "puede_ejecutar": puede_ejecutar(usuario),
        "listos": listos,
        "en_transito": _en_transito(es_nepa=True),
        "diferencias": [entrega_json(e) for e in diferencias],
    }


def _inicio(dia: date) -> datetime:
    return timezone.make_aware(datetime.combine(dia, time.min))


def movimientos(estado="", desde: date | None = None, hasta: date | None = None, busqueda="", pagina=1, tipo="") -> dict:
    qs = _entregas()
    if tipo:
        qs = qs.filter(operacion_destino__isnull=tipo == "nepa")
    if estado:
        qs = qs.filter(estado=estado)
    if desde:
        qs = qs.filter(entregada_en__gte=_inicio(desde))
    if hasta:
        qs = qs.filter(entregada_en__lt=_inicio(hasta + timedelta(days=1)))
    if busqueda:
        orden = "operacion_origen__orden_ruta__orden_produccion__"
        qs = qs.filter(
            Q(numero__icontains=busqueda) | Q(**{f"{orden}numero__icontains": busqueda})
            | Q(**{f"{orden}pedido_detalle__pedido__cuenta_comercial__razon_social__icontains": busqueda})
        )
    inicio = (pagina - 1) * POR_PAGINA
    return {
        "total": qs.count(),
        "por_pagina": POR_PAGINA,
        "movimientos": [entrega_json(e) for e in qs[inicio:inicio + POR_PAGINA]],
    }


def _lineas(operacion, saldo: wip.SaldoEtapa, ratio) -> list[dict]:
    """
    Entradas y salidas de una etapa con su saldo.

    En la primera etapa entra lo que produce, porque su mezcla se controla en Materiales. En
    las demás entra lo recibido: producir lo transforma y no cambia los kg que hay en el área.
    """
    no_conforme = MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME
    filas = []
    if saldo.es_primera:
        filas += [(r.created_at, "Producción", r.lote.codigo if r.lote else r.codigo, wip.kg_de(r, ratio), 1, r.observaciones)
                  for r in operacion.resultados_produccion.all()]
    for m in operacion.mermas.all():
        # La merma de la primera etapa es mezcla que no llegó a ser producto.
        if m.clasificacion == no_conforme or not saldo.es_primera:
            filas.append((m.fecha_merma, m.get_clasificacion_display() or "Merma", "", wip.kg_de(m, ratio), -1, m.observaciones))
    for e in operacion.entregas_recibidas.all():
        if e.estado == Estado.RECIBIDA:
            filas.append((e.cerrada_en, "Saldo de apertura" if e.es_apertura else "Recepción", e.numero, e.kg_recibidos, 1, e.motivo))
    for e in operacion.entregas_emitidas.all():
        filas.append((e.entregada_en, "Saldo de apertura" if e.es_apertura else "Entrega", e.numero, e.kg, -1, e.observaciones))
        if e.estado == Estado.DEVUELTA:
            filas.append((e.cerrada_en, "Devolución", e.numero, e.kg, 1, e.motivo))
        if e.diferencia_estado == Diferencia.RETORNADA:
            filas.append((e.diferencia_en, "Diferencia devuelta", e.numero, e.kg - e.kg_recibidos, 1, e.diferencia_nota))
    return _con_saldo(filas)


def _almacenes(operacion, saldo: wip.SaldoEtapa) -> dict:
    """Producto terminado que Almacenes aceptó del ID."""
    lineas = _con_saldo([
        (e.cerrada_en, "Saldo de apertura" if e.es_apertura else "Recepción", e.numero, e.kg_recibidos, 1, e.motivo)
        for e in operacion.entregas_emitidas.all() if e.estado == Estado.RECIBIDA and e.operacion_destino_id is None
    ])
    return {
        "aceptado": prog._q(saldo.aceptado),
        "por_recibir": prog._q(saldo.en_transito),
        "por_aclarar": prog._q(saldo.por_aclarar),
        "lineas": lineas,
    }


def _con_saldo(filas) -> list[dict]:
    """Líneas de kardex en orden de fecha con su saldo acumulado."""
    filas.sort(key=lambda f: f[0])
    acumulado, salida = wip.CERO, []
    for fecha, tipo, referencia, kg, signo, nota in filas:
        # Desde un registro sin peso, el saldo deja de conocerse.
        acumulado = None if kg is None or acumulado is None else acumulado + signo * kg
        salida.append({
            "fecha": fecha, "tipo": tipo, "referencia": referencia, "nota": nota,
            "entrada": prog._q(kg) if signo > 0 else None,
            "salida": prog._q(kg) if signo < 0 else None,
            "sin_peso": kg is None,
            "saldo": prog._q(acumulado),
        })
    return salida


def kardex(orden_id: int) -> dict | None:
    ctx = prog.indice_cartera().get(orden_id)
    orden = ejecucion._ordenes([orden_id]).first() if ctx else None
    if orden is None:
        return None
    ruta = next(iter(orden.rutas.all()), None)
    areas, almacenes = [], None
    for i, operacion in enumerate(ruta.operaciones.all() if ruta else []):
        saldo = wip.saldo_etapa(operacion, i == 0, ctx.ratio_kg)
        lineas = _lineas(operacion, saldo, ctx.ratio_kg)
        areas.append({
            "operacion": operacion.id,
            "etapa": wip.nombre_etapa(operacion),
            "es_primera": i == 0,
            "recibido": None if i == 0 else prog._q(saldo.recibido),
            "producido": prog._q(saldo.producido),
            "no_conforme": prog._q(saldo.no_conforme),
            "merma": prog._q(saldo.merma),
            "entregado": prog._q(saldo.entregado),
            "en_transito": prog._q(saldo.en_transito),
            "por_procesar": prog._q(saldo.por_procesar),
            "saldo": lineas[-1]["saldo"] if lineas else "0.00",
            "lineas": lineas,
        })
        almacenes = _almacenes(operacion, saldo)  # Queda el de la última etapa.
    return {**ctx.json_basico(), "areas": areas, "almacenes": almacenes}
