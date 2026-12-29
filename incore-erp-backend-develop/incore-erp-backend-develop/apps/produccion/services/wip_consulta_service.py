"""Lectura para las pantallas WIP y NEPA: entregas pendientes, comprobantes, recorrido de un ID e inventario por área."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, F, Prefetch, Q, Sum
from django.utils import timezone

from apps.produccion.models import (
    EntregaProduccion,
    MermaProduccion,
    NotaNepa,
    OrdenProduccion,
    OrdenRuta,
    PasoRuta,
    ProduccionOperacion,
)
from apps.produccion.permisos import puede_ejecutar
from apps.produccion.services import bobinas_service as piezas
from apps.produccion.services import ejecucion_consulta_service as ejecucion
from apps.produccion.services import nota_nepa_service as nepas
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_service as wip
from apps.produccion.services.formato import nombre_cliente, nombre_desperdicio
from apps.recursos.models import AreaProduccion

POR_PAGINA = 50
TIPOS = ("areas", "nepa")
DIAS_KARDEX = 366
ES_NEPA = Q(operacion_destino__isnull=True, area_destino__isnull=True) & ~Q(estado=EntregaProduccion.Estado.BAJA)
Estado = EntregaProduccion.Estado
Diferencia = EntregaProduccion.Diferencia


def _entregas():
    return EntregaProduccion.objects.select_related(
        "operacion_origen__orden_ruta__orden_produccion__pedido_detalle__pedido__cuenta_comercial",
        "operacion_origen__ruta_operacion__ruta_paso",
        "operacion_destino__ruta_operacion__ruta_paso",
        "area_origen", "area_destino", "entregada_por", "cerrada_por", "diferencia_por",
    ).prefetch_related("bobinas__pieza")


def entrega_json(e: EntregaProduccion, indice: dict) -> dict:
    orden = e.operacion_origen.orden_ruta.orden_produccion
    pedido = orden.pedido_detalle.pedido if orden.pedido_detalle_id else None
    diferencia = e.kg - e.kg_recibidos if e.kg_recibidos is not None else None
    return {
        "id": e.id,
        "numero": e.numero,
        "orden_produccion": {"id": orden.id, "numero": orden.numero},
        "cliente": nombre_cliente(pedido),
        "origen": wip.nombre_origen(e),
        "destino": wip.nombre_destino(e),
        "producto": _producto(indice, orden.id),
        "pedido": pedido.numero if pedido else "",
        "es_nepa": e.es_nepa,
        "sin_procesar": e.sin_procesar,
        "motivo_desvio": e.motivo_desvio,
        "kg": prog._q(e.kg),
        "bultos": e.bultos,
        "nota": e.nota_id,
        "unidades": e.unidades,
        "bobinas": piezas.de_entrega(e),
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


def _producto(indice: dict, orden_id: int) -> str:
    ctx = indice.get(orden_id)
    return (ctx.producto.get("nombre") if ctx else "") or ""


def _entregas_json(entregas) -> list[dict]:
    entregas = list(entregas)
    indice = prog.indice_cartera() if entregas else {}
    return [entrega_json(e, indice) for e in entregas]


def comprobante(entrega_id: int) -> dict | None:
    entrega = _entregas().filter(id=entrega_id).first()
    if entrega is None:
        return None
    return {**_entregas_json([entrega])[0], "sigue": wip.sigue_despues(entrega)}


def _notas_json(notas) -> list[dict]:
    """Cada nota con sus ID. Lo que comparten todas sus entregas va una sola vez, en la nota."""
    notas = list(notas.prefetch_related(Prefetch("entregas", queryset=_entregas().order_by("id"))))
    indice = prog.indice_cartera() if notas else {}
    salida = []
    for nota in notas:
        lineas = [entrega_json(e, indice) for e in nota.entregas.all()]
        comun = {campo: lineas[0][campo] for campo in (
            "origen", "estado", "es_apertura", "observaciones", "motivo", "entregada_por", "entregada_en", "cerrada_por", "cerrada_en",
        )}
        bultos = [l["bultos"] for l in lineas]
        salida.append({
            "id": nota.id, "numero": nota.numero, "turno": nota.get_turno_display(), "recibio": nota.recibio, **comun,
            # Un ID con su calidad final aprobada lleva a quien la aprobó.
            "calidad_por": ", ".join(dict.fromkeys(l["calidad_por"] for l in lineas if l["calidad_por"])),
            "kg": prog._q(sum((Decimal(l["kg"]) for l in lineas), Decimal(0))),
            "bultos": None if None in bultos else sum(bultos),
            "lineas": lineas,
        })
    return salida


def nota_nepa(nota_id: int) -> dict | None:
    return next(iter(_notas_json(NotaNepa.objects.filter(id=nota_id))), None)


def notas_nepa(pagina=1, **filtros) -> dict:
    """Notas con algún ID que cumple los filtros, las últimas primero."""
    qs = NotaNepa.objects.filter(id__in=_filtrar(**filtros).filter(nota__isnull=False).order_by().values("nota")).order_by("-id")
    inicio = (pagina - 1) * POR_PAGINA
    return {"total": qs.count(), "por_pagina": POR_PAGINA, "notas": _notas_json(qs[inicio:inicio + POR_PAGINA])}


def _notas_por_id() -> dict[int, dict]:
    """Por ID: cuántas NEPA tiene, los kg que Almacenes aceptó y los que van en camino."""
    orden = "operacion_origen__orden_ruta__orden_produccion"
    qs = EntregaProduccion.objects.filter(ES_NEPA)
    return {
        fila[orden]: fila for fila in qs.order_by().values(orden).annotate(
            notas=Count("id"),
            aceptado=Sum("kg_recibidos", filter=Q(estado=Estado.RECIBIDA)),
            en_camino=Sum("kg", filter=Q(estado=Estado.EN_TRANSITO)),
        )
    }


def _entre_areas_por_id() -> dict[int, Decimal]:
    """Por ID: los kg que van de un área a otra y todavía nadie recibió."""
    orden = "operacion_origen__orden_ruta__orden_produccion"
    qs = EntregaProduccion.objects.filter(~ES_NEPA, estado=Estado.EN_TRANSITO)
    return dict(qs.order_by().values_list(orden).annotate(Sum("kg")))


def _en_proceso(operaciones: list[dict]) -> Decimal:
    """Kg que ya salieron de la primera etapa y todavía no son producto terminado, sin los que van en camino."""
    kg = Decimal(0)
    for i, operacion in enumerate(operaciones):
        datos, es_ultima = operacion["wip"], i == len(operaciones) - 1
        # Recibido y sin trabajar. Negativo: se anotó más de lo recibido.
        kg += max(Decimal(datos["por_procesar"] or 0), Decimal(0))
        kg += sum((Decimal(p["kg"]) for p in datos["de_paso"] if p["sin_procesar"] or not es_ultima), Decimal(0))
        if not es_ultima:
            kg += Decimal(datos["por_entregar"] or 0)
    return kg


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
        "area_origen": None,
        "sin_procesar": False,
        "motivo": "",
    }


def _paso_json(fila: dict, operacion: dict, paso: dict) -> dict:
    """Material de una etapa que está de paso en otra área."""
    return {
        **_listo_json(fila, operacion),
        "origen": paso["area"]["nombre"],
        # Sin procesar, lo previsto es que vuelva a la etapa que lo tiene a cargo.
        "destino": operacion["etapa"] if paso["sin_procesar"] else operacion["wip"]["destino"],
        "kg": paso["kg"],
        "requiere_visto_bueno": operacion["wip"]["requiere_visto_bueno"] and not paso["sin_procesar"],
        "area_origen": paso["area"]["id"],
        "sin_procesar": paso["sin_procesar"],
        "motivo": paso["motivo"],
    }


def _con_destinos(listo: dict, areas) -> dict:
    """Agrega las demás áreas adonde se puede mover, además de lo previsto en `destino`."""
    return {
        **listo,
        "destinos": [
            {"id": a.id, "nombre": a.nombre} for a in areas
            if not prog.coincide_area(a.nombre, listo["origen"]) and not prog.coincide_area(a.nombre, listo["destino"])
        ],
    }


def _con_bobinas(filas: list[dict]) -> list[dict]:
    """Agrega las bobinas que hay para entregar en cada fila. Vacío: se entrega por kilos."""
    lugares = piezas.ubicar({f["orden_produccion"]["id"] for f in filas})
    sin_trabajar = [f["operacion"] for f in filas if f["sin_procesar"] and f["area_origen"] is None]
    operaciones = ProduccionOperacion.objects.in_bulk(sin_trabajar)
    for f in filas:
        if f["sin_procesar"] and f["area_origen"] is None:
            aqui = piezas.sin_usar(operaciones[f["operacion"]], lugares)
        else:
            aqui = lugares.get((f["operacion"], f["area_origen"], f["sin_procesar"]), [])
        kg = None if f["kg"] is None else Decimal(f["kg"])
        f["bobinas"] = [piezas.pieza_json(p) for p in piezas.identificables(aqui, kg)]
    return filas


def _con_unidades(filas: list[dict]) -> list[dict]:
    """Agrega lo que falta entregar en unidades y bultos, y si el ID terminó: entonces sale completo."""
    operaciones = ProduccionOperacion.objects.select_related("ruta_operacion__ruta_paso").in_bulk([f["operacion"] for f in filas])
    for f in filas:
        operacion = operaciones[f["operacion"]]
        # Lo que pasó por otra área solo se conoce por kilos.
        f["unidades"], f["bultos"] = (None, None) if f["area_origen"] else nepas.por_entregar(operacion)
        f["terminado"] = nepas.terminado(operacion)
    return filas


def _en_transito() -> list[dict]:
    qs = _entregas().filter(~ES_NEPA, estado=Estado.EN_TRANSITO)
    return _entregas_json(qs.order_by("entregada_en", "id"))


def entregas(usuario) -> dict:
    """Lo que cada área tiene listo para entregar, lo que está fuera de la ruta y lo que está por recibir."""
    areas = wip.areas_de_planta()
    listos, de_paso, otros = [], [], []
    for fila in ejecucion.listar(usuario)["ids"]:
        for operacion in fila["operaciones"]:
            datos = operacion["wip"]
            if datos["puede_entregar"] and not datos["a_almacenes"]:
                listos.append(_con_destinos(_listo_json(fila, operacion), areas))
            for paso in datos["de_paso"]:
                listo = _paso_json(fila, operacion, paso)
                if datos["a_almacenes"] and not paso["sin_procesar"]:
                    listo["destino"] = ""  # Lo que sigue es Almacenes, que recibe por NEPA.
                de_paso.append(_con_destinos(listo, areas))
            # Lo que también se puede mover, aunque la ruta no lo pida: producto terminado y material sin trabajar.
            if datos["puede_entregar"] and datos["a_almacenes"] and datos["por_entregar"] is not None:
                otros.append(_con_destinos({**_listo_json(fila, operacion), "destino": ""}, areas))
            if (
                fila["orden_produccion"]["estado"] == OrdenProduccion.Estado.EN_PROCESO
                and operacion["estado"] != ProduccionOperacion.Estado.COMPLETADA
                and Decimal(datos["por_procesar"] or 0) > 0
            ):
                otros.append(_con_destinos({
                    **_listo_json(fila, operacion), "destino": "", "kg": datos["por_procesar"],
                    "requiere_visto_bueno": False, "sin_procesar": True,
                }, areas))
    _con_bobinas(listos + de_paso + otros)
    return {
        "puede_ejecutar": puede_ejecutar(usuario),
        "areas": [{"id": a.id, "nombre": a.nombre} for a in areas],
        "listos": listos,
        "de_paso": de_paso,
        "otros": otros,
        "en_transito": _en_transito(),
    }


def _avance_nepa(fila: dict, ultima: dict | None, notas: dict, entre_areas: Decimal) -> dict:
    """Cuánto de un ID está en Almacenes y dónde está lo demás."""
    datos = ultima["wip"] if ultima else {}
    completo = fila["paso"] == "completada" and not Decimal(datos.get("por_aclarar") or 0)
    termino = fila["orden_produccion"]["estado"] == OrdenProduccion.Estado.COMPLETADA
    # Lo terminado que está de paso en otra área también está listo para entregar.
    por_entregar = None if ultima and datos["por_entregar"] is None else sum(
        (Decimal(p["kg"]) for p in datos.get("de_paso", []) if not p["sin_procesar"]), Decimal(datos.get("por_entregar") or 0),
    )
    return {
        "orden_produccion": fila["orden_produccion"],
        "pedido": (fila["pedido"] or {}).get("numero", ""),
        "cliente": (fila["pedido"] or {}).get("cliente", ""),
        "producto": (fila["producto"] or {}).get("nombre") or "",
        "fecha_entrega": (fila["pedido"] or {}).get("fecha_entrega"),
        "kg_objetivo": fila["kg_objetivo"],
        "kg_aceptados": prog._q(notas.get("aceptado") or Decimal(0)),
        "kg_en_camino": prog._q(notas.get("en_camino") or Decimal(0)),
        "kg_por_aclarar": prog._q(Decimal(datos.get("por_aclarar") or 0)),
        "kg_listos": prog._q(por_entregar),
        "kg_en_proceso": prog._q(Decimal(0) if termino else _en_proceso(fila["operaciones"]) + entre_areas),
        # Si la primera etapa terminó, ya no entra material: lo que no llegó al objetivo no se va a producir.
        "sin_mas_material": termino or bool(
            fila["operaciones"] and fila["operaciones"][0]["estado"] == ProduccionOperacion.Estado.COMPLETADA
        ),
        # Producción terminó, Almacenes aceptó todo y no falta aclarar nada, aunque pesara menos del objetivo.
        "completo": completo,
        "notas": notas.get("notas", 0),
    }


def _por_fecha(filas: list[dict]) -> list[dict]:
    """Primero lo que vence antes; sin fecha, al final."""
    return sorted(filas, key=lambda x: (x["fecha_entrega"] is None, x["fecha_entrega"] or "", x["orden_produccion"]["id"]))


def nepa(usuario) -> dict:
    """Producto terminado de cada ID: por entregar, por recibir en Almacenes, por aclarar y cuánto falta."""
    listos, avance = [], []
    notas, entre_areas = _notas_por_id(), _entre_areas_por_id()
    for fila in ejecucion.listar(usuario)["ids"]:
        ultima = fila["operaciones"][-1] if fila["operaciones"] else None
        orden_id = fila["orden_produccion"]["id"]
        avance.append(_avance_nepa(fila, ultima, notas.get(orden_id, {}), entre_areas.get(orden_id, Decimal(0))))
        if ultima is None:
            continue
        por_entregar = [_paso_json(fila, ultima, p) for p in ultima["wip"]["de_paso"] if not p["sin_procesar"]]
        if ultima["wip"]["puede_entregar"] and ultima["wip"]["falta_entregar"]:
            por_entregar.insert(0, _listo_json(fila, ultima))
        for listo in por_entregar:
            listos.append({
                **listo,
                "pedido": (fila["pedido"] or {}).get("numero", ""),
                "fecha_entrega": (fila["pedido"] or {}).get("fecha_entrega"),
                "kg_objetivo": fila["kg_objetivo"],
                "kg_aceptados": ultima["wip"]["aceptado"],
                "kg_en_transito": ultima["wip"]["en_transito"],
            })
    diferencias = _entregas().filter(diferencia_estado=Diferencia.PENDIENTE).order_by("cerrada_en", "id")
    return {
        "puede_ejecutar": puede_ejecutar(usuario),
        "listos": _con_unidades(_por_fecha(listos)),
        "en_transito": _notas_json(NotaNepa.objects.filter(entregas__estado=Estado.EN_TRANSITO).distinct().order_by("id")),
        "diferencias": _entregas_json(diferencias),
        "avance": _por_fecha(avance),
    }


def _inicio(dia: date) -> datetime:
    """Medianoche en Bolivia: el servidor trabaja en UTC y cortaría el día a las 20:00."""
    return datetime.combine(dia, time.min, tzinfo=prog.ZONA_OPERATIVA)


def hoy() -> date:
    """Día del calendario en Bolivia, el mismo que muestra la pantalla."""
    return timezone.localtime(timezone.now(), prog.ZONA_OPERATIVA).date()


def _coinciden(busqueda: str) -> Q:
    """Entregas por número, ID, pedido, cliente, producto o área. Producto y área, sin mirar tildes."""
    texto = prog.normalizar(busqueda)
    areas = [a.id for a in AreaProduccion.objects.all() if texto in prog.normalizar(a.nombre)]
    pasos = [p.id for p in PasoRuta.objects.all() if texto in prog.normalizar(wip.nombre_paso(p.nombre))]
    ordenes = [orden_id for orden_id, ctx in prog.indice_cartera().items() if texto in prog.normalizar(ctx.producto.get("nombre"))]
    orden = "operacion_origen__orden_ruta__orden_produccion"
    return (
        Q(numero__icontains=busqueda) | Q(**{f"{orden}__numero__icontains": busqueda})
        | Q(**{f"{orden}__pedido_detalle__pedido__numero__icontains": busqueda})
        | Q(**{f"{orden}__pedido_detalle__pedido__cuenta_comercial__razon_social__icontains": busqueda})
        | Q(**{f"{orden}__pedido_detalle__pedido__cuenta_comercial__nombre_comercial__icontains": busqueda})
        | Q(**{f"{orden}__in": ordenes})
        | Q(area_origen__in=areas) | Q(area_destino__in=areas)
        | Q(area_origen__isnull=True, operacion_origen__ruta_operacion__ruta_paso__in=pasos)
        | Q(operacion_destino__ruta_operacion__ruta_paso__in=pasos)
    )


def _filtrar(estado="", desde: date | None = None, hasta: date | None = None, busqueda="", tipo="", con_diferencia=False):
    qs = _entregas()
    if tipo:
        qs = qs.filter(ES_NEPA if tipo == "nepa" else ~ES_NEPA)
    if estado:
        qs = qs.filter(estado=estado)
    if desde:
        qs = qs.filter(entregada_en__gte=_inicio(desde))
    if hasta:
        qs = qs.filter(entregada_en__lt=_inicio(hasta + timedelta(days=1)))
    if con_diferencia:
        qs = qs.filter(kg_recibidos__lt=F("kg"))
    if busqueda:
        qs = qs.filter(_coinciden(busqueda))
    return qs


def movimientos(pagina=1, **filtros) -> dict:
    qs = _filtrar(**filtros)
    inicio = (pagina - 1) * POR_PAGINA
    return {
        "total": qs.count(),
        "por_pagina": POR_PAGINA,
        "movimientos": _entregas_json(qs[inicio:inicio + POR_PAGINA]),
    }


def _tipo_salida(e: EntregaProduccion) -> str:
    return "Desperdicio" if e.estado == Estado.BAJA else "Entrega a Almacenes" if e.es_nepa else "Entrega"


def _salida(e: EntregaProduccion) -> list[tuple]:
    """Kg que salen de un área y los que volvieron a ella porque no se recibieron."""
    nota = " · ".join(filter(None, [e.motivo_desvio, e.observaciones]))
    filas = [(e.entregada_en, "Saldo de apertura" if e.es_apertura else _tipo_salida(e), e.numero, e.kg, -1, nota, e)]
    if e.estado == Estado.DEVUELTA:
        filas.append((e.cerrada_en, "Devolución", e.numero, e.kg, 1, e.motivo, e))
    if e.diferencia_estado == Diferencia.RETORNADA:
        filas.append((e.diferencia_en, "Diferencia devuelta", e.numero, e.kg - e.kg_recibidos, 1, e.diferencia_nota, e))
    return filas


def _entrada(e: EntregaProduccion) -> tuple:
    tipo = "Saldo de apertura" if e.es_apertura else "Reingreso" if e.es_reingreso else "Recepción"
    return (e.cerrada_en, tipo, e.numero, e.kg_recibidos, 1, " · ".join(filter(None, [e.motivo_desvio, e.motivo])), e)


def _lote(resultado) -> str:
    return resultado.lote.codigo if resultado.lote else resultado.codigo


def _filas(operacion, es_primera: bool, ratio) -> list[tuple]:
    """
    Entradas y salidas de una etapa: (fecha, tipo, referencia, kg, signo, nota, entrega).

    En la primera etapa entra lo que produce, porque su mezcla se controla en Materiales. En
    las demás entra lo recibido: producir lo transforma y no cambia los kg que hay en el área.
    """
    no_conforme = MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME
    filas = []
    if es_primera:
        filas += [(r.created_at, "Producción", _lote(r), wip.kg_de(r, ratio), 1, r.observaciones, None)
                  for r in operacion.resultados_produccion.all()]
    for m in operacion.mermas.all():
        if not m.cantidad:  # Desperdicio anulado.
            continue
        # La merma de la primera etapa es mezcla que no llegó a ser producto.
        if m.clasificacion == no_conforme or not es_primera:
            filas.append((m.fecha_merma, nombre_desperdicio(m), "", wip.kg_de(m, ratio), -1, m.observaciones, None))
    filas += [_entrada(e) for e in operacion.entregas_recibidas.all() if e.estado == Estado.RECIBIDA]
    for e in operacion.entregas_emitidas.all():
        if e.area_origen_id is None:
            filas += _salida(e)
    return filas


def _filas_de_paso(entregas, area_id: int) -> list[tuple]:
    """Entradas y salidas de lo que pasó por un área fuera de la ruta."""
    filas = []
    for e in entregas:
        if e.area_destino_id == area_id and e.estado == Estado.RECIBIDA:
            filas.append(_entrada(e))
        if e.area_origen_id == area_id:
            filas += _salida(e)
    return filas


def _almacenes(operacion, saldo: wip.SaldoEtapa) -> dict:
    """Producto terminado que Almacenes aceptó del ID."""
    lineas = _con_saldo([
        (e.cerrada_en, "Saldo de apertura" if e.es_apertura else "Recepción", e.numero, e.kg_recibidos, 1, e.motivo, e)
        for e in operacion.entregas_emitidas.all() if e.estado == Estado.RECIBIDA and e.es_nepa
    ])
    return {
        "aceptado": prog._q(saldo.aceptado),
        "por_recibir": prog._q(saldo.en_transito),
        "por_aclarar": prog._q(saldo.por_aclarar),
        "lineas": lineas,
    }


def _otra_area(entrega: EntregaProduccion | None, tipo: str) -> str:
    if entrega is None or entrega.es_apertura or entrega.estado == Estado.BAJA:
        return ""
    return wip.nombre_origen(entrega) if tipo in ("Recepción", "Reingreso") else wip.nombre_destino(entrega)


def _con_saldo(filas, inicial=wip.CERO, omitir_sin_peso=False) -> list[dict]:
    """Líneas de kardex en orden de fecha con su saldo acumulado."""
    filas.sort(key=lambda f: f[0])
    acumulado, salida = inicial, []
    for fecha, tipo, referencia, kg, signo, nota, entrega in filas:
        # Desde un registro sin peso, el saldo deja de conocerse, salvo que se pida omitirlo.
        if kg is None:
            acumulado = acumulado if omitir_sin_peso else None
        elif acumulado is not None:
            acumulado += signo * kg
        salida.append({
            "fecha": fecha, "tipo": tipo, "referencia": referencia, "nota": nota,
            "entrada": prog._q(kg) if signo > 0 else None,
            "salida": prog._q(kg) if signo < 0 else None,
            "sin_peso": kg is None,
            "saldo": prog._q(acumulado),
            # Para abrir su comprobante, y el área del otro lado del traspaso.
            "entrega": entrega.id if entrega else None,
            "otra_area": _otra_area(entrega, tipo),
        })
    return salida


def _traspaso(e: EntregaProduccion, kg: Decimal) -> dict:
    return {
        "entrega": e.id, "numero": e.numero, "kg": prog._q(kg), "estado": e.estado, "es_nepa": e.es_nepa,
        "es_apertura": e.es_apertura, "origen": wip.nombre_origen(e), "destino": wip.nombre_destino(e),
        "bobinas": piezas.de_entrega(e),
        "kg_diferencia": prog._q(e.kg - e.kg_recibidos) if e.kg_recibidos is not None and e.kg_recibidos < e.kg else None,
    }


def _parada(area: str, saldo: str | None, recibio, entrego, produjo=(), perdio=(), de_paso=False, quedan=()) -> dict:
    """Un área en el recorrido de un ID: lo que recibió, lo que produjo y lo que entregó, por separado."""
    total = lambda kilos: None if None in kilos else prog._q(sum(kilos, wip.CERO))  # noqa: E731
    salio = [e for e in entrego if e.estado != Estado.DEVUELTA]
    return {
        "area": area,
        "de_paso": de_paso,
        "saldo": saldo,
        "kg_recibio": total([e.kg_recibidos for e in recibio]),
        "recibio": [_traspaso(e, e.kg_recibidos) for e in recibio],
        "kg_produjo": total([kg for _, kg in produjo]),
        "produjo": [{"lote": lote, "kg": prog._q(kg)} for lote, kg in produjo],
        "kg_perdio": total([kg for _, kg in perdio]),
        "perdio": [{"tipo": tipo, "kg": prog._q(kg)} for tipo, kg in perdio],
        # Lo que faltó al recibir una NEPA y volvió a la etapa no cuenta como entregado.
        "kg_entrego": total([wip.kg_entregados(e) for e in salio]),
        "entrego": [_traspaso(e, e.kg) for e in entrego],
        # Las que produjo, o están de paso, y siguen en el área.
        "quedan": [piezas.pieza_json(p) for p in quedan],
    }


def _parada_etapa(operacion, es_primera: bool, saldo: str | None, ratio, quedan) -> dict:
    def tipo(m) -> str:
        nombre = nombre_desperdicio(m)
        # En la primera etapa se pierde mezcla: no sale de los kg producidos.
        return f"{nombre}, de la mezcla" if es_primera and m.clasificacion != MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME else nombre

    return _parada(
        wip.nombre_etapa(operacion), saldo,
        recibio=sorted((e for e in operacion.entregas_recibidas.all() if e.estado == Estado.RECIBIDA), key=lambda e: e.cerrada_en),
        produjo=[(_lote(r), wip.kg_de(r, ratio)) for r in sorted(operacion.resultados_produccion.all(), key=lambda r: r.created_at)],
        perdio=[(tipo(m), wip.kg_de(m, ratio)) for m in sorted(operacion.mermas.all(), key=lambda m: m.fecha_merma) if m.cantidad],
        entrego=sorted((e for e in operacion.entregas_emitidas.all() if e.area_origen_id is None), key=lambda e: e.entregada_en),
        quedan=quedan,
    )


def _parada_de_paso(area, saldo: str | None, entregas) -> dict:
    salidas = sorted((e for e in entregas if e.area_origen_id == area.id), key=lambda e: e.entregada_en)
    return _parada(
        area.nombre, saldo, de_paso=True,
        recibio=sorted((e for e in entregas if e.area_destino_id == area.id and e.estado == Estado.RECIBIDA), key=lambda e: e.cerrada_en),
        perdio=[("Desperdicio", e.kg) for e in salidas if e.estado == Estado.BAJA],
        entrego=[e for e in salidas if e.estado != Estado.BAJA],
    )


def kardex(orden_id: int) -> dict | None:
    ctx = prog.indice_cartera().get(orden_id)
    orden = ejecucion._ordenes([orden_id]).first() if ctx else None
    if orden is None:
        return None
    ruta = next(iter(orden.rutas.all()), None)
    areas, paradas, almacenes, entregas = [], [], None, []
    lugares = piezas.ubicar([orden_id])
    for i, operacion in enumerate(ruta.operaciones.all() if ruta else []):
        saldo = wip.saldo_etapa(operacion, i == 0, ctx.ratio_kg)
        lineas = _con_saldo(_filas(operacion, i == 0, ctx.ratio_kg))
        entregas += operacion.entregas_emitidas.all()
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
        paradas.append(_parada_etapa(
            operacion, i == 0, areas[-1]["saldo"], ctx.ratio_kg,
            piezas.identificables(lugares.get((operacion.id, None, False), []), saldo.por_entregar),
        ))
        almacenes = _almacenes(operacion, saldo)  # Queda el de la última etapa.
    de_paso, paradas_de_paso = [], []
    for area in {e.area_destino_id: e.area_destino for e in entregas if e.area_destino_id}.values():
        lineas = _con_saldo(_filas_de_paso(entregas, area.id))
        if lineas:
            de_paso.append({"area": area.nombre, "saldo": lineas[-1]["saldo"], "lineas": lineas})
            paradas_de_paso.append(_parada_de_paso(area, lineas[-1]["saldo"], entregas))
    return {
        **ctx.json_basico(), "areas": areas, "de_paso": de_paso, "almacenes": almacenes,
        # Por dónde pasó el ID, con sus lotes y sus traspasos aparte.
        "recorrido": paradas[:1] + paradas_de_paso + paradas[1:],
    }


def _operaciones_por_area(areas) -> dict[int, list[tuple[ProduccionOperacion, bool]]]:
    """Etapas que se hacen en cada área y si son la primera de su ruta."""
    vigentes = ProduccionOperacion.objects.exclude(estado=ProduccionOperacion.Estado.CANCELADA)
    pasos = (
        vigentes.exclude(orden_ruta__estado=OrdenRuta.Estado.CANCELADA)
        .exclude(orden_ruta__orden_produccion__estado=OrdenProduccion.Estado.CANCELADA)
        .order_by("orden_ruta_id", "numero_operacion")
        .values_list("id", "orden_ruta_id", "ruta_operacion__ruta_paso__nombre")
    )
    primera, area_de = {}, {}
    for operacion_id, ruta_id, paso in pasos:
        primera.setdefault(ruta_id, operacion_id)
        area = next((a for a in areas if prog.coincide_area(a.nombre, paso)), None)
        if area:
            area_de[operacion_id] = area.id
    entregas = _entregas().prefetch_related(None)  # Sin sus bobinas: aquí solo cuentan los kg.
    operaciones = vigentes.filter(id__in=area_de).select_related("orden_ruta").prefetch_related(
        "resultados_produccion__lote", "mermas",
        Prefetch("entregas_recibidas", queryset=entregas), Prefetch("entregas_emitidas", queryset=entregas),
    )
    por_area: dict[int, list] = {}
    for o in operaciones:
        por_area.setdefault(area_de[o.id], []).append((o, primera[o.orden_ruta_id] == o.id))
    return por_area


class _IdEnArea:
    """Lo que un ID movió en un área y lo que tiene ahora: por trabajar y listo para salir."""

    def __init__(self):
        self.filas: list[tuple] = []
        self.por_trabajar = self.listo = wip.CERO

    @property
    def kg(self) -> Decimal:
        # Un registro en unidades sin peso no suma: se avisa en lugar de inventar los kg.
        return sum((f[4] * (f[3] or wip.CERO) for f in self.filas), wip.CERO)


def _inventario(areas, indice) -> dict[int, dict[int, _IdEnArea]]:
    """Por área y por ID, todo lo que entró y salió."""
    inventario: dict[int, dict[int, _IdEnArea]] = {a.id: {} for a in areas}
    for area_id, operaciones in _operaciones_por_area(areas).items():
        for operacion, es_primera in operaciones:
            orden_id = operacion.orden_ruta.orden_produccion_id
            ratio = indice[orden_id].ratio_kg if orden_id in indice else None
            en_area = inventario[area_id].setdefault(orden_id, _IdEnArea())
            en_area.filas += _filas(operacion, es_primera, ratio)
            saldo = wip.saldo_etapa(operacion, es_primera, ratio)
            en_area.por_trabajar += max(saldo.por_procesar or wip.CERO, wip.CERO)
            en_area.listo += saldo.por_entregar or wip.CERO
    de_paso = _entregas().filter(Q(area_origen__isnull=False) | Q(area_destino__isnull=False)).exclude(
        operacion_origen__orden_ruta__orden_produccion__estado=OrdenProduccion.Estado.CANCELADA,
    )
    for e in de_paso:
        for area_id in {e.area_origen_id, e.area_destino_id} & inventario.keys():
            filas = _filas_de_paso([e], area_id)
            if filas:
                en_area = inventario[area_id].setdefault(e.operacion_origen.orden_ruta.orden_produccion_id, _IdEnArea())
                en_area.filas += filas
                en_area.listo += sum((f[4] * f[3] for f in filas), wip.CERO)
    return inventario


def kardex_area(area_id: int | None, desde: date, hasta: date) -> dict | None:
    """Kg que entraron y salieron de un área entre dos fechas, con su saldo, por ID y en total."""
    areas = wip.areas_de_planta()
    area = next((a for a in areas if a.id == area_id), None) if area_id else next(iter(areas), None)
    if area_id and area is None:
        return None
    indice = prog.indice_cartera()
    inventario = _inventario(areas, indice)
    respuesta = {
        # Lo que hay ahora en cada área, sin importar las fechas pedidas.
        "areas": [
            {
                "id": a.id, "nombre": a.nombre,
                "kg": prog._q(sum((x.kg for x in inventario[a.id].values()), wip.CERO)),
                "ids": sum(1 for x in inventario[a.id].values() if x.kg > 0),
            }
            for a in areas
        ],
        "area": {"id": area.id, "nombre": area.nombre} if area else None,
        "desde": desde, "hasta": hasta,
        "inicial": "0.00", "entradas": "0.00", "salidas": "0.00", "saldo": "0.00",
        "sin_peso": False, "ids": [], "lineas": [],
    }
    if area is None:
        return respuesta

    filas = inventario[area.id]
    inicio, fin = _inicio(desde), _inicio(hasta + timedelta(days=1))
    ordenes = OrdenProduccion.objects.select_related(
        "pedido_detalle__pedido__cuenta_comercial",
    ).in_bulk(list(filas))
    total = {"inicial": wip.CERO, "entradas": wip.CERO, "salidas": wip.CERO}
    ids, movimientos_area = [], []
    for orden_id, en_area in filas.items():
        orden = ordenes[orden_id]
        ctx = indice.get(orden_id)
        pedido = orden.pedido_detalle.pedido if orden.pedido_detalle_id else None
        suma = {"inicial": wip.CERO, "entradas": wip.CERO, "salidas": wip.CERO}
        sin_peso = hubo = False
        for fila in en_area.filas:
            fecha, _, _, kg, signo, *_ = fila
            if fecha >= fin:
                continue
            sin_peso = sin_peso or kg is None
            if fecha < inicio:
                suma["inicial"] += signo * (kg or wip.CERO)
                continue
            hubo = True
            suma["entradas" if signo > 0 else "salidas"] += kg or wip.CERO
            movimientos_area.append((*fila, orden))
        saldo = suma["inicial"] + suma["entradas"] - suma["salidas"]
        if not hubo and (sin_peso or not saldo):
            continue
        for clave, kg in suma.items():
            total[clave] += kg
        respuesta["sin_peso"] = respuesta["sin_peso"] or sin_peso
        ids.append({
            "orden_produccion": {"id": orden.id, "numero": orden.numero},
            "producto": (ctx.producto.get("nombre") if ctx else "") or "",
            "cliente": nombre_cliente(pedido),
            **{clave: prog._q(kg) for clave, kg in suma.items()},
            "saldo": prog._q(saldo),
            "sin_peso": sin_peso,
            # Lo que tiene ahora, sin importar las fechas pedidas.
            "por_trabajar": prog._q(en_area.por_trabajar),
            "listo": prog._q(en_area.listo),
        })
    ids.sort(key=lambda x: (-Decimal(x["saldo"]), x["orden_produccion"]["id"]))

    movimientos_area.sort(key=lambda f: f[0])
    lineas = _con_saldo([f[:7] for f in movimientos_area], total["inicial"], omitir_sin_peso=True)
    return {
        **respuesta,
        **{clave: prog._q(kg) for clave, kg in total.items()},
        "saldo": prog._q(total["inicial"] + total["entradas"] - total["salidas"]),
        "ids": ids,
        "lineas": [
            {**linea, "orden_produccion": {"id": f[7].id, "numero": f[7].numero}}
            for linea, f in zip(lineas, movimientos_area)
        ],
    }
