"""
Reporte de producción de un ID: lo que hizo cada área, sus traspasos y dónde están los kg.

Solo lee lo que ya se anota en Anotar producción, Ejecución, WIP y NEPA. Es un documento aparte de la
orden de trabajo.
"""
from __future__ import annotations

from decimal import Decimal

from django.db.models import Prefetch
from django.utils import timezone

from apps.inventario.services import mezclado_service as mezclado
from apps.produccion.models import (
    BobinaConfeccionada,
    CorteRefilado,
    EntregaProduccion,
    MermaProduccion,
    ProduccionOperacion,
    RegistroPieza,
)
from apps.produccion.services import ejecucion_consulta_service as ejecucion
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import registro_service as registro
from apps.produccion.services import wip_consulta_service as consulta
from apps.produccion.services import wip_service as wip
from apps.produccion.services.pedidos_ids_service import es_unidad_kg

CERO = Decimal("0")
TIPOS_DESPERDICIO = {
    "color_malo": "Color malo",
    "recorte": "Recorte",
    "otro": "Otro",
    "con_defecto": "Con defecto",
    "fuera_de_ruta": "Desperdicio fuera de la ruta",
}
Estado = EntregaProduccion.Estado


def _operaciones(ids):
    vigentes = {"anulada_en__isnull": True}
    return {
        o.id: o
        for o in ProduccionOperacion.objects.filter(id__in=ids).select_related("ruta_operacion__ruta_paso").prefetch_related(
            "resultados_produccion__lote__bobinas",
            "mermas",
            "paradas__usuario",
            "entregas_recibidas",
            Prefetch("entregas_emitidas", queryset=consulta._entregas()),
            Prefetch("piezas", queryset=RegistroPieza.objects.filter(**vigentes)),
            Prefetch("bobinas_confeccionadas", queryset=BobinaConfeccionada.objects.filter(**vigentes)),
            Prefetch("cortes", queryset=CorteRefilado.objects.filter(**vigentes)),
        )
    }


# ---------------------------------------------------------------------------
# Lo que produjo cada área
# ---------------------------------------------------------------------------

def _renglones(operacion, ratio) -> list[dict]:
    """
    Producción y desperdicio por jornada, turno y operador.

    Lo anotado desde Ejecución y el desperdicio aparte no dicen quién ni en qué turno: van en un
    renglón sin esos datos.
    """
    filas: dict[tuple, dict] = {}

    def fila(momento, turno="", operadores="") -> dict:
        jornada = prog.jornada_operativa(momento)
        return filas.setdefault((jornada, turno, prog.normalizar(operadores)), {
            "fecha": jornada, "turno": turno, "operadores": operadores,
            "bultos": 0, "unidades": CERO, "kg": CERO, "no_conforme": CERO, "desperdicio": CERO,
        })

    def sumar(f, campo, kg):
        # Un registro en unidades sin peso deja el total sin conocer.
        f[campo] = None if kg is None or f[campo] is None else f[campo] + kg

    piezas = sorted(operacion.piezas.all(), key=lambda p: p.hora_fin)
    resultados = {r.id: r for r in operacion.resultados_produccion.all()}
    mermas = {m.id: m for m in operacion.mermas.all()}
    turnos = dict(RegistroPieza.Turno.choices)

    for p in piezas:
        f = fila(p.hora_fin, p.get_turno_display(), p.operadores)
        r = resultados.pop(p.resultado_id)
        f["bultos"] += 1
        f["unidades"] += CERO if es_unidad_kg(r.unidad_medida) else r.cantidad
        sumar(f, "kg", wip.kg_de(r, ratio))
        if p.no_conforme_id:
            sumar(f, "no_conforme", wip.kg_de(mermas.pop(p.no_conforme_id), ratio))
    for renglon in [*piezas, *operacion.bobinas_confeccionadas.all(), *operacion.cortes.all()]:
        # Las piezas de un corte no llevan su scrap: está en el corte.
        if renglon.scrap_id:
            f = fila(renglon.hora_fin, turnos[registro.turno_de(renglon.hora_fin)], renglon.operadores)
            sumar(f, "desperdicio", wip.kg_de(mermas.pop(renglon.scrap_id), ratio))

    for r in resultados.values():
        f = fila(r.created_at)
        f["bultos"] += len(r.lote.bobinas.all()) if r.lote else 0
        f["unidades"] += CERO if es_unidad_kg(r.unidad_medida) else r.cantidad
        sumar(f, "kg", wip.kg_de(r, ratio))
    for m in mermas.values():
        if not m.cantidad:  # Desperdicio anulado.
            continue
        campo = "no_conforme" if m.clasificacion == registro.NO_CONFORME else "desperdicio"
        sumar(fila(m.fecha_merma), campo, wip.kg_de(m, ratio))

    orden_turno = {"": 2, turnos[RegistroPieza.Turno.DIURNO]: 0, turnos[RegistroPieza.Turno.NOCTURNO]: 1}
    return [
        {
            **f, "unidades": prog._q(f["unidades"]) if f["unidades"] else None,
            **{campo: prog._q(f[campo]) for campo in ("kg", "no_conforme", "desperdicio")},
        }
        for f in sorted(filas.values(), key=lambda f: (f["fecha"], orden_turno[f["turno"]], prog.normalizar(f["operadores"])))
    ]


def _tipo_desperdicio(merma) -> str:
    """Color malo, recorte o con defecto; las demás clasificaciones son «otro»."""
    tipos = MermaProduccion.Clasificacion
    if merma.clasificacion in (tipos.COLOR_MALO, tipos.RECORTE):
        return merma.clasificacion
    return "con_defecto" if merma.clasificacion == registro.NO_CONFORME else "otro"


def _desperdicio(kilos) -> list[dict]:
    """Kg de cada tipo de desperdicio, sin los que están en cero. `kilos`: (tipo, kg)."""
    totales: dict[str, Decimal | None] = {}
    for tipo, kg in kilos:
        antes = totales.get(tipo, CERO)
        # Un registro en unidades sin peso deja el total sin conocer.
        totales[tipo] = None if kg is None or antes is None else antes + kg
    return [
        {"tipo": tipo, "nombre": nombre, "kg": prog._q(totales[tipo])}
        for tipo, nombre in TIPOS_DESPERDICIO.items() if tipo in totales and totales[tipo] != CERO
    ]


def _kilos_por_tipo(operacion, ratio) -> list[tuple]:
    return [(_tipo_desperdicio(m), wip.kg_de(m, ratio)) for m in operacion.mermas.all()]


def _notas(operacion, etapa: dict) -> list[str]:
    """Lo que la gente escribió: observaciones, defectos y por qué se cerró con menos."""
    renglones = [*operacion.piezas.all(), *operacion.bobinas_confeccionadas.all(), *operacion.cortes.all()]
    de_piezas = {p.resultado_id for p in operacion.piezas.all()}
    textos = [r.observaciones for r in sorted(renglones, key=lambda r: r.hora_fin)]
    textos += [r.observaciones for r in operacion.resultados_produccion.all() if r.id not in de_piezas]
    textos += [f"{p.codigo} no conforme: {p.defecto}" for p in operacion.piezas.all() if not p.conforme]
    textos.append(etapa["motivo_cierre"])
    return list(dict.fromkeys(t.strip() for t in textos if t.strip()))


def _area(etapa: dict, operacion, saldo: wip.SaldoEtapa, ratio, recibido, indice) -> dict:
    return {
        **{k: etapa[k] for k in (
            "id", "clave", "etapa", "estado", "equipo", "maquina_programada", "iniciada_en", "finalizada_en",
            "detenida", "unidades_producidas",
        )},
        "destino": etapa["wip"]["destino"],
        "calidad": etapa["calidad_final"],
        "kg_recibido": prog._q(recibido),
        "kg_producido": prog._q(saldo.producido),
        "kg_no_conforme": prog._q(saldo.no_conforme),
        "kg_desperdicio": prog._q(saldo.merma),
        "desperdicio_tipos": _desperdicio(_kilos_por_tipo(operacion, ratio)),
        "kg_por_entregar": prog._q(saldo.por_entregar),
        "kg_por_procesar": prog._q(saldo.por_procesar),
        "produccion": _renglones(operacion, ratio),
        "traspasos": [
            consulta.entrega_json(e, indice) for e in sorted(operacion.entregas_emitidas.all(), key=lambda e: (e.entregada_en, e.id))
        ],
        "paradas": [registro._parada_json(p) for p in sorted(operacion.paradas.all(), key=lambda p: p.inicio)],
        "notas": _notas(operacion, etapa),
    }


# ---------------------------------------------------------------------------
# Dónde están los kg
# ---------------------------------------------------------------------------

def _cuadre(etapas, flujo) -> dict | None:
    """
    Reparte los kg que entraron a la primera etapa entre los lugares donde están ahora.

    `etapas`: (operación, saldo) en el orden de la ruta. None si todavía no entró nada o si hay
    registros en unidades sin peso. `sin_cuadrar` es negativo cuando se anotó más de lo recibido.
    """
    if not etapas or any(None in (s.producido, s.no_conforme, s.merma) for _, s in etapas):
        return None
    primera = etapas[0][1]
    trabajado = primera.producido + primera.merma
    mezcla = flujo.consumo_real if flujo and flujo.recibido > 0 else CERO
    # Los ID que ya estaban en marcha cuando se empezó a controlar la mezcla no la tienen completa.
    entrada = max(mezcla, trabajado)
    if entrada <= 0:
        return None

    entregas = [e for o, _ in etapas for e in o.entregas_emitidas.all()]
    en_camino = [e for e in entregas if e.estado == Estado.EN_TRANSITO]
    # Lo que faltó en una NEPA y volvió a producción ya está otra vez en su etapa.
    perdidas = [
        e for e in entregas
        if e.estado == Estado.RECIBIDA and (not e.es_nepa or e.diferencia_estado == EntregaProduccion.Diferencia.BAJA)
    ]
    partes = [
        ("almacenes", "En Almacenes", sum((s.aceptado for _, s in etapas), CERO)),
        ("camino_almacenes", "En camino a Almacenes", sum((e.kg for e in en_camino if e.es_nepa), CERO)),
        ("por_aclarar", "Por aclarar en NEPA", sum((s.por_aclarar for _, s in etapas), CERO)),
    ]
    for operacion, saldo in reversed(etapas):
        cerrada = operacion.estado == ProduccionOperacion.Estado.COMPLETADA and not saldo.por_entregar
        partes.append((
            "area", f"{'Quedó en' if cerrada else 'En'} {wip.nombre_etapa(operacion)}",
            saldo.por_entregar + max(saldo.por_procesar or CERO, CERO),
        ))
    partes.append(("camino", "En camino entre áreas", sum((e.kg for e in en_camino if not e.es_nepa), CERO)))
    # A una misma área puede haber llegado material de varias etapas.
    de_paso: dict[str, Decimal] = {}
    for operacion, _ in etapas:
        for paso in wip.pasos_de(operacion):
            de_paso[paso.area.nombre] = de_paso.get(paso.area.nombre, CERO) + paso.kg
    partes += [("de_paso", f"De paso en {area}", kg) for area, kg in de_paso.items()]
    partes += [
        ("desperdicio", "Desperdicio", sum((s.merma + s.no_conforme for _, s in etapas), CERO)
         + sum((e.kg for e in entregas if e.estado == Estado.BAJA), CERO)),
        ("diferencias", "Faltó en traspasos", sum((e.kg - e.kg_recibidos for e in perdidas), CERO)),
        ("sobrante", "Mezcla sin usar", entrada - trabajado),
    ]
    return {
        "entrada": prog._q(entrada),
        "es_mezcla": mezcla >= trabajado,
        "partes": [{"clave": clave, "nombre": nombre, "kg": prog._q(kg)} for clave, nombre, kg in partes if kg > 0],
        "sin_cuadrar": prog._q(entrada - sum((kg for *_, kg in partes), CERO)),
    }


def _avance(ctx, etapas) -> dict:
    """Producto terminado conforme frente a lo pedido."""
    objetivo, ultimo = ctx.kg_objetivo, etapas[-1][1] if etapas else None
    if ultimo is None:
        terminado = CERO
    elif None in (ultimo.producido, ultimo.no_conforme):
        terminado = None
    else:
        terminado = ultimo.producido - ultimo.no_conforme
    conocido = objetivo is not None and terminado is not None
    return {
        "kg_terminado": prog._q(terminado),
        "kg_falta": prog._q(max(objetivo - terminado, CERO)) if conocido else None,
        "porcentaje": round(float(terminado / objetivo * 100), 1) if conocido and objetivo else None,
        "kg_almacenes": prog._q(ultimo.aceptado if ultimo else CERO),
    }


def reporte(orden_id: int, usuario) -> dict | None:
    """None si el ID no existe o no está en seguimiento."""
    datos = ejecucion.detalle(orden_id, usuario)
    if datos is None:
        return None
    indice = prog.indice_cartera()
    ctx = indice[orden_id]
    flujo = mezclado.flujo_por_id([orden_id], {orden_id: ctx}).get(orden_id)
    modelos = _operaciones([o["id"] for o in datos["operaciones"]])
    etapas = [
        (modelos[o["id"]], wip.saldo_etapa(modelos[o["id"]], i == 0, ctx.ratio_kg)) for i, o in enumerate(datos["operaciones"])
    ]
    areas = []
    for i, (etapa, (operacion, saldo)) in enumerate(zip(datos["operaciones"], etapas)):
        # En la primera etapa entra la mezcla, si se controló.
        recibido = saldo.recibido if i else (flujo.consumo_real if flujo and flujo.recibido > 0 else None)
        areas.append(_area(etapa, operacion, saldo, ctx.ratio_kg, recibido, indice))
    return {
        **{k: datos[k] for k in (
            "orden_produccion", "pedido", "producto", "objetivo", "kg_objetivo", "ruta", "paso", "paso_label",
        )},
        "generado_en": timezone.now(),
        **_avance(ctx, etapas),
        "cuadre": _cuadre(etapas, flujo),
        # No entró a la primera etapa, así que no está en el cuadre.
        "mezcla_faltante": [{**f, "kg": prog._q(f["kg"])} for f in mezclado.faltantes_de_mezcla(orden_id)],
        # Los mismos kg que «Desperdicio» en el cuadre.
        "desperdicio_tipos": _desperdicio([
            *(fila for operacion, _ in etapas for fila in _kilos_por_tipo(operacion, ctx.ratio_kg)),
            *(("fuera_de_ruta", e.kg) for o, _ in etapas for e in o.entregas_emitidas.all() if e.estado == Estado.BAJA),
        ]),
        "areas": areas,
    }
