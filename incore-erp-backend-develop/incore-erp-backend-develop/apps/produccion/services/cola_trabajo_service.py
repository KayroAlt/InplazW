"""
Cola de trabajo de un cronograma: habilitación diaria de kg por máquina.

Reglas (tomadas del prototipo INCORE V0.52, «Cola de trabajo»):
- El cronograma semanal no autoriza producir por sí solo. Cada jornada
  (07:00 → 07:00 del día siguiente, hora de Bolivia) el Jefe de Producción
  habilita kg de los IDs del cronograma en su máquina.
- Solo se habilita en un cronograma publicado y abierto, en jornadas de su
  semana y desde la jornada actual (no se habilita hacia atrás).
- Lo habilitable de un ID = kg del plan − kg conformes en la semana − saldo
  abierto ya habilitado en la versión vigente. Lo que Calidad rechaza se puede
  volver a habilitar.
- Lo hecho de cada habilitación se calcula con los resultados de producción del
  ID en el área, desde el inicio de su jornada (y no antes de que se creara),
  asignándolos a la habilitación más antigua con saldo (así funciona el arrastre).
  La máquina del plan es obligatoria, pero al ejecutar puede usarse otra: lo hecho
  en ella también cuenta.
- Una habilitación con saldo de una jornada anterior se muestra como
  «Arrastre» en las jornadas siguientes, sin pedir material de nuevo.
- Retirar libera solo el saldo pendiente; lo hecho se conserva. Reprogramar
  sustituye las habilitaciones de la versión anterior: el saldo de los IDs que
  siguen en la misma máquina pasa a la nueva, sin superar su plan; el de los demás
  se vuelve a habilitar a mano. Cerrar la semana libera todos los saldos.
- Cuando el área termina un ID con menos kg de los habilitados (scrap, merma), su saldo deja
  de contar. Si Calidad la rechaza y se reabre, el saldo vuelve.
- Cumplimiento de la cola del día = lo conforme de la jornada ÷ lo que había en la cola: lo
  habilitado para el día más el arrastre con que empezó.
- El Jefe puede ordenar los trabajos abiertos de cada máquina sin versionar el
  cronograma. Los que no tienen orden manual van al final, por jornada de origen.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.produccion.models import (
    HabilitacionJornada,
    PlanProduccion,
    ProduccionOperacion,
    ResultadoProduccion,
    SecuenciaOrdenProduccion,
)
from apps.produccion.services.formato import cantidad_texto
from apps.produccion.services.programacion_service import (
    CERO,
    HORA_CORTE,
    TOLERANCIA,
    ZONA_OPERATIVA,
    ContextoId,
    ProgramacionError,
    _avance_por_linea,
    _dec,
    _equipo_json,
    _kg_resultado,
    _q,
    coincide_area,
    _pct,
    cronograma_json,
    estado_visual,
    indice_cartera,
    jornada_operativa,
    kg_conformes,
    maquinas_del_area,
    terminados_antes,
    ventana_semana,
)
from apps.recursos.models import Equipo

CLAVE_SECUENCIA_COLA = "cola_trabajo"

ESTADO_LABEL = {
    "habilitado": "Habilitado",
    "futuro": "Habilitado futuro",
    "parcial": "Parcial",
    "completado": "Completado",
    "terminado": "Área terminada",
    "retirado": "Retirado",
    "sustituido": "Versión sustituida",
    "liberado_cierre": "Liberado al cierre",
}


def inicio_jornada(dia: date) -> datetime:
    return datetime.combine(dia, HORA_CORTE, tzinfo=ZONA_OPERATIVA)


def etiqueta_jornada(dia: date) -> str:
    return f"{dia.isoformat()} 07:00 → {(dia + timedelta(days=1)).isoformat()} 07:00"


def _siguiente_referencia() -> str:
    secuencia, _ = SecuenciaOrdenProduccion.objects.select_for_update().get_or_create(
        clave=CLAVE_SECUENCIA_COLA, defaults={"ultimo_numero": 0},
    )
    secuencia.ultimo_numero += 1
    secuencia.save(update_fields=["ultimo_numero"])
    return f"COLA-{secuencia.ultimo_numero:05d}"


# ---------------------------------------------------------------------------
# Hecho por habilitación
# ---------------------------------------------------------------------------

def resultados_por_maquina(orden_ids: set[int], area: str, desde: datetime, hasta: datetime,
                           indice: dict[int, ContextoId]) -> list[dict]:
    """Resultados de producción del área en [desde, hasta): ID, máquina, kg y momento."""
    filas = (
        ResultadoProduccion.objects.filter(
            produccion_operacion__orden_ruta__orden_produccion_id__in=orden_ids,
            created_at__gte=desde,
            created_at__lt=hasta,
        )
        .exclude(produccion_operacion__estado="cancelada")
        .exclude(produccion_operacion__orden_ruta__estado="cancelada")
        .values(
            "cantidad", "unidad_medida", "peso_obtenido", "created_at",
            "produccion_operacion__equipo_id",
            "produccion_operacion__orden_ruta__orden_produccion_id",
            "produccion_operacion__ruta_operacion__ruta_paso__nombre",
        )
        .order_by("created_at", "id")
    )
    salida = []
    for fila in filas:
        if not coincide_area(area, fila["produccion_operacion__ruta_operacion__ruta_paso__nombre"]):
            continue
        orden_id = fila["produccion_operacion__orden_ruta__orden_produccion_id"]
        ctx = indice.get(orden_id)
        salida.append({
            "orden_id": orden_id,
            "equipo_id": fila["produccion_operacion__equipo_id"],
            "kg": _kg_resultado(fila["cantidad"], fila["unidad_medida"], fila["peso_obtenido"],
                                ctx.ratio_kg if ctx else None),
            "momento": fila["created_at"],
        })
    return salida


def kg_hechos(plan: PlanProduccion, habilitaciones: list[HabilitacionJornada],
              indice: dict[int, ContextoId], hasta: datetime | None = None) -> dict[int, Decimal]:
    """Kg producidos que corresponden a cada habilitación (id → kg), en la semana o hasta un momento."""
    return kg_hechos_en(plan, habilitaciones, indice, [hasta])[0]


def kg_hechos_en(plan: PlanProduccion, habilitaciones: list[HabilitacionJornada], indice: dict[int, ContextoId],
                 momentos: list[datetime | None]) -> list[dict[int, Decimal]]:
    """Kg producidos de cada habilitación hasta cada momento, en orden (None: toda la semana), con una sola consulta.

    Cada resultado se asigna a la habilitación más antigua del mismo ID que ya existía y
    había empezado, seguía abierta y tenía saldo; lo que sobra no se imputa. Si el ID está
    habilitado en varias máquinas, primero cuenta en la que lo produjo.
    """
    hechos = {h.id: CERO for h in habilitaciones}
    if not habilitaciones or not plan.fecha_inicio or not plan.area_produccion_id:
        return [dict(hechos) for _ in momentos]
    _, cierre = ventana_semana(plan.fecha_inicio)
    limites = [min(m or cierre, cierre) for m in momentos]
    desde = min(inicio_jornada(h.jornada) for h in habilitaciones)
    ids = {h.orden_produccion_id for h in habilitaciones}
    grupos: dict[int, list[HabilitacionJornada]] = {}
    for h in sorted(habilitaciones, key=lambda x: (x.jornada, x.id)):
        grupos.setdefault(h.orden_produccion_id, []).append(h)
    cortes: list[dict[int, Decimal]] = []
    for r in sorted(resultados_por_maquina(ids, plan.area_produccion.nombre, desde, limites[-1], indice),
                    key=lambda x: x["momento"]):
        kg, momento = r["kg"], r["momento"]
        while limites[len(cortes)] <= momento:
            cortes.append(dict(hechos))
        # El orden es estable: dentro de cada máquina se conserva el de las jornadas.
        grupo = sorted(grupos.get(r["orden_id"], []), key=lambda h: h.equipo_id != r["equipo_id"])
        for h in grupo:
            if kg <= 0:
                break
            # Solo cuenta lo producido desde que la jornada empezó y la habilitación existía.
            if max(inicio_jornada(h.jornada), h.created_at) > momento:
                continue
            if h.liberado_en and h.liberado_en <= momento:
                continue
            libre = h.kg_habilitados - hechos[h.id]
            if libre <= 0:
                continue
            toma = min(libre, kg)
            hechos[h.id] += toma
            kg -= toma
    return cortes + [dict(hechos) for _ in limites[len(cortes):]]


def cumplimiento_jornada(plan: PlanProduccion, habilitaciones: list[HabilitacionJornada], jornada: date,
                         indice: dict[int, ContextoId], equipo_id: int | None = None) -> dict:
    """De lo que había en la cola de la jornada, cuánto se hizo conforme."""
    inicio, fin = inicio_jornada(jornada), inicio_jornada(jornada + timedelta(days=1))
    antes = kg_hechos(plan, habilitaciones, indice, hasta=inicio)
    al_final = kg_hechos(plan, habilitaciones, indice, hasta=fin)
    area = plan.area_produccion.nombre
    terminados = terminados_antes(area, inicio, {h.orden_produccion_id for h in habilitaciones})
    carga, hechos = CERO, {}
    for h in habilitaciones:
        if h.jornada > jornada or (equipo_id and h.equipo_id != equipo_id):
            continue
        if (h.liberado_en and h.liberado_en <= inicio) or h.orden_produccion_id in terminados:
            continue
        hecho = al_final[h.id] - antes[h.id]
        # Lo que se retiró o reprogramó durante el día deja de exigirse: solo cuenta lo que se hizo.
        retirada = h.liberado_en and h.liberado_en < fin
        carga += hecho if retirada else h.kg_habilitados - antes[h.id]
        hechos[h.orden_produccion_id] = hechos.get(h.orden_produccion_id, CERO) + hecho
    ratios = {i: indice[i].ratio_kg if i in indice else None for i in hechos}
    conforme = sum(kg_conformes(hechos, area, inicio, fin, ratios).values(), CERO)
    return {"kg_cola_dia": _q(carga), "kg_hechos_dia": _q(conforme), "cumplimiento_dia": _pct(conforme, carga)}


def maquinas_en_uso(orden_ids: set[int], area: str) -> dict[int, tuple[Equipo, bool]]:
    """Máquina en la que se trabaja o se trabajó cada ID en el área, y si sigue en marcha."""
    operaciones = (
        ProduccionOperacion.objects.filter(
            orden_ruta__orden_produccion_id__in=orden_ids,
            estado__in=[ProduccionOperacion.Estado.EN_PROCESO, ProduccionOperacion.Estado.COMPLETADA],
        )
        .exclude(orden_ruta__estado="cancelada")
        .select_related("equipo", "orden_ruta", "ruta_operacion__ruta_paso").order_by("id")
    )
    return {
        o.orden_ruta.orden_produccion_id: (o.equipo, o.estado == ProduccionOperacion.Estado.EN_PROCESO)
        for o in operaciones if coincide_area(area, o.ruta_operacion.ruta_paso.nombre)
    }


def ids_terminados(plan: PlanProduccion, orden_ids, indice: dict[int, ContextoId]) -> set[int]:
    """IDs cuya etapa en el área del cronograma ya cerró: no les queda nada por producir."""
    area = plan.area_produccion.nombre
    return {i for i in orden_ids if i in indice and indice[i].termino_en(area)}


def estado_habilitacion(h: HabilitacionJornada, hecho: Decimal, hoy: date, terminados: set[int]) -> str:
    if h.kg_habilitados - hecho <= TOLERANCIA:
        return "completado"
    if h.causa_liberacion == HabilitacionJornada.Causa.RETIRO:
        return "retirado"
    # Antes que «sustituido»: un ID terminado no se tiene que volver a habilitar.
    if h.orden_produccion_id in terminados and h.causa_liberacion != HabilitacionJornada.Causa.CIERRE:
        return "terminado"
    if h.causa_liberacion == HabilitacionJornada.Causa.REPROGRAMACION:
        return "sustituido"
    if h.causa_liberacion == HabilitacionJornada.Causa.CIERRE:
        return "liberado_cierre"
    if h.jornada > hoy:
        return "futuro"
    if hecho > TOLERANCIA:
        return "parcial"
    return "habilitado"


def _saldo(h: HabilitacionJornada, hecho: Decimal, terminados: set[int]) -> Decimal:
    if h.liberado_en or h.orden_produccion_id in terminados:
        return CERO
    return max(h.kg_habilitados - hecho, CERO)


def _visible_en(h: HabilitacionJornada, hecho: Decimal, jornada: date, terminados: set[int]) -> bool:
    """Trabajos de la jornada: los suyos y el arrastre con saldo de jornadas anteriores."""
    return h.jornada == jornada or (h.jornada < jornada and _saldo(h, hecho, terminados) > TOLERANCIA)


def _clave_orden(h: HabilitacionJornada) -> tuple:
    return (h.secuencia is None, h.secuencia or 0, h.jornada, h.id)


# ---------------------------------------------------------------------------
# Candidatos (saldo habilitable)
# ---------------------------------------------------------------------------

@dataclass
class Candidato:
    linea: object
    ctx: ContextoId | None
    kg_plan: Decimal
    kg_procesados: Decimal
    kg_conformes: Decimal
    kg_en_cola: Decimal

    @property
    def saldo(self) -> Decimal:
        return max(self.kg_plan - self.kg_conformes - self.kg_en_cola, CERO)


def _candidatos(plan: PlanProduccion, indice, habilitaciones, hechos) -> list[Candidato]:
    lineas = list(plan.detalles.select_related("orden_produccion", "equipo").order_by("posicion", "id"))
    procesado, conforme = _avance_por_linea(plan, lineas, indice)
    terminados = ids_terminados(plan, {l.orden_produccion_id for l in lineas}, indice)
    en_cola: dict[int, Decimal] = {}
    for h in habilitaciones:
        if h.version == plan.version and not h.liberado_en:
            en_cola[h.orden_produccion_id] = (
                en_cola.get(h.orden_produccion_id, CERO) + _saldo(h, hechos[h.id], terminados)
            )
    return [
        Candidato(
            linea=l,
            ctx=indice.get(l.orden_produccion_id),
            kg_plan=l.cantidad_programada,
            kg_procesados=procesado.get(l.orden_produccion_id, CERO),
            kg_conformes=conforme.get(l.orden_produccion_id, CERO),
            kg_en_cola=en_cola.get(l.orden_produccion_id, CERO),
        )
        for l in lineas
    ]


def bloqueo_habilitar(plan: PlanProduccion, jornada: date, ahora: datetime | None = None) -> str | None:
    """Motivo por el que no se puede habilitar esa jornada (None si se puede)."""
    if plan.estado != PlanProduccion.Estado.PUBLICADO:
        return "Solo se habilitan jornadas de un cronograma publicado y abierto."
    visual = estado_visual(plan, ahora)
    if visual == "pendiente_cierre":
        return "La semana terminó: cierra el cronograma y usa Siguiente ciclo."
    if not (plan.fecha_inicio <= jornada <= plan.fecha_fin):
        return f"La jornada debe estar entre {plan.fecha_inicio} y {plan.fecha_fin}."
    if jornada < jornada_operativa(ahora):
        return "No se habilitan jornadas pasadas."
    return None


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def _info_id(ctx: ContextoId | None, linea=None, orden=None) -> dict:
    if ctx:
        base = ctx.json_basico()
        return {
            "orden_produccion": base["orden_produccion"],
            "pedido": base["pedido"],
            "producto": base["producto"],
        }
    o = orden or linea.orden_produccion
    return {"orden_produccion": {"id": o.id, "numero": o.numero, "estado": o.estado},
            "pedido": None, "producto": None}


def cola(plan: PlanProduccion, jornada: date | None = None, equipo_id: int | None = None,
         version: int | None = None, ahora: datetime | None = None, con_historial: bool = False,
         indice: dict[int, ContextoId] | None = None) -> dict:
    if not plan.fecha_inicio or not plan.area_produccion_id:
        raise ProgramacionError("El cronograma no tiene área o semana definida.")
    if plan.estado == PlanProduccion.Estado.BORRADOR:
        raise ProgramacionError("La cola de trabajo existe desde que el cronograma se publica.")
    hoy = jornada_operativa(ahora)
    dias = [plan.fecha_inicio + timedelta(days=i) for i in range(7)]
    if jornada is None:
        jornada = min(max(hoy, plan.fecha_inicio), plan.fecha_fin)
    if jornada not in dias:
        raise ProgramacionError(f"La jornada debe estar entre {plan.fecha_inicio} y {plan.fecha_fin}.", "jornada")
    historico = version is not None and version != plan.version

    if indice is None:
        indice = indice_cartera()
    todas = list(
        HabilitacionJornada.objects.filter(plan_produccion=plan)
        .select_related("orden_produccion", "equipo", "creado_por", "liberado_por")
    )
    hechos = kg_hechos(plan, todas, indice)
    terminados = ids_terminados(plan, {h.orden_produccion_id for h in todas}, indice)
    visibles = [h for h in todas if version is None or h.version == version]
    en_uso = maquinas_en_uso({h.orden_produccion_id for h in visibles}, plan.area_produccion.nombre)

    maquinas = list(maquinas_del_area(plan.area_produccion))
    ids_maquinas = {m.id for m in maquinas}
    extra = {h.equipo_id: h.equipo for h in visibles if h.equipo_id not in ids_maquinas}
    filas_maquina = []
    for m in [*maquinas, *extra.values()]:
        propias = [h for h in visibles if h.equipo_id == m.id]
        por_dia = {}
        for d in dias:
            del_dia = [h for h in propias if h.jornada == d]
            por_dia[d.isoformat()] = _q(sum(
                (
                    hechos[h.id] if h.liberado_en or h.orden_produccion_id in terminados else h.kg_habilitados
                    for h in del_dia
                ),
                CERO,
            ))
        filas_maquina.append({
            "equipo": _equipo_json(m),
            "dias": por_dia,
            "total": _q(sum((_dec(v) or CERO for v in por_dia.values()), CERO)),
        })

    def trabajo_json(h: HabilitacionJornada, posicion: int | None = None, arrastre: bool = False) -> dict:
        hecho = hechos[h.id]
        estado = estado_habilitacion(h, hecho, hoy, terminados)
        usada, en_marcha = en_uso.get(h.orden_produccion_id, (None, False))
        en_otra = usada and usada.id != h.equipo_id and (hecho > 0 or (en_marcha and not h.liberado_en))
        usuario = lambda u: (u.get_full_name() or u.username) if u else None  # noqa: E731
        return {
            "id": h.id,
            "referencia": h.referencia,
            "jornada": h.jornada.isoformat(),
            "version": h.version,
            "equipo": _equipo_json(h.equipo),
            # Solo si el ID se trabaja en una máquina distinta de la programada.
            "equipo_real": _equipo_json(usada) if en_otra else None,
            **_info_id(indice.get(h.orden_produccion_id), orden=h.orden_produccion),
            "kg_habilitados": _q(h.kg_habilitados),
            "kg_hechos": _q(hecho),
            "kg_saldo": _q(_saldo(h, hecho, terminados)),
            "estado": estado,
            "estado_label": ("Arrastre · " if arrastre else "") + ESTADO_LABEL[estado],
            "arrastre": arrastre,
            "posicion": posicion,
            "puede_retirar": (not historico and not h.liberado_en and estado not in {"completado", "terminado"}
                              and plan.estado == PlanProduccion.Estado.PUBLICADO),
            "creado_por": usuario(h.creado_por),
            "creado_en": h.created_at.isoformat(),
            "liberado_en": h.liberado_en.isoformat() if h.liberado_en else None,
            "motivo_liberacion": h.motivo_liberacion,
        }

    del_dia = [h for h in visibles if _visible_en(h, hechos[h.id], jornada, terminados)]
    if equipo_id:
        del_dia = [h for h in del_dia if h.equipo_id == equipo_id]
    del_dia.sort(key=lambda h: (h.equipo.codigo, *_clave_orden(h)))
    # Posición en la máquina (1, 2, …): solo cuentan los trabajos con saldo abierto.
    trabajos, abiertos = [], {}
    for h in del_dia:
        posicion = None
        if _saldo(h, hechos[h.id], terminados) > TOLERANCIA:
            posicion = abiertos[h.equipo_id] = abiertos.get(h.equipo_id, 0) + 1
        trabajos.append(trabajo_json(h, posicion, arrastre=h.jornada < jornada))

    bloqueo = "Consulta de una versión anterior." if historico else bloqueo_habilitar(plan, jornada, ahora)
    candidatos = []
    if not bloqueo:
        for c in _candidatos(plan, indice, todas, hechos):
            if equipo_id and c.linea.equipo_id != equipo_id:
                continue
            if c.ctx and c.ctx.termino_en(plan.area_produccion.nombre):
                continue
            candidatos.append({
                "linea_id": c.linea.id,
                "equipo": _equipo_json(c.linea.equipo),
                **_info_id(c.ctx, linea=c.linea),
                "kg_plan": _q(c.kg_plan),
                "kg_procesados": _q(c.kg_procesados),
                "kg_no_conformes": _q(c.kg_procesados - c.kg_conformes),
                "kg_en_cola": _q(c.kg_en_cola),
                "kg_habilitable": _q(c.saldo),
            })

    extra_historial = {}
    if con_historial:
        extra_historial["historial"] = [
            trabajo_json(h) for h in sorted(visibles, key=lambda h: (h.jornada, h.id), reverse=True)
            if not equipo_id or h.equipo_id == equipo_id
        ]

    return {
        **extra_historial,
        "cronograma": cronograma_json(plan, ahora),
        "version_consultada": plan.version if version is None else version,
        "historico": historico,
        "jornada": jornada.isoformat(),
        "jornada_etiqueta": etiqueta_jornada(jornada),
        "jornadas": [
            {"fecha": d.isoformat(), "etiqueta": etiqueta_jornada(d), "hoy": d == hoy, "pasada": d < hoy}
            for d in dias
        ],
        "maquinas": filas_maquina,
        "equipo_filtrado": equipo_id,
        "puede_habilitar": bloqueo is None,
        "motivo_bloqueo": bloqueo,
        "candidatos": candidatos,
        "trabajos": trabajos,
        "resumen": {
            **cumplimiento_jornada(plan, todas, jornada, indice, equipo_id),
            "kg_habilitados": _q(sum((_dec(t["kg_habilitados"]) for t in trabajos if not t["arrastre"]), CERO)),
            "kg_hechos": _q(sum((_dec(t["kg_hechos"]) for t in trabajos), CERO)),
            "kg_saldo": _q(sum((_dec(t["kg_saldo"]) for t in trabajos), CERO)),
            "kg_arrastre": _q(sum((_dec(t["kg_saldo"]) for t in trabajos if t["arrastre"]), CERO)),
            "kg_habilitable": _q(sum((_dec(c["kg_habilitable"]) for c in candidatos), CERO)),
        },
    }


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------

@transaction.atomic
def habilitar(plan: PlanProduccion, usuario, jornada, lineas: list[dict],
              ahora: datetime | None = None) -> list[HabilitacionJornada]:
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if isinstance(jornada, str):
        try:
            jornada = date.fromisoformat(jornada)
        except ValueError:
            raise ProgramacionError("Indica una jornada válida (AAAA-MM-DD).", "jornada")
    if not isinstance(jornada, date):
        raise ProgramacionError("Indica la jornada a habilitar.", "jornada")
    bloqueo = bloqueo_habilitar(plan, jornada, ahora)
    if bloqueo:
        raise ProgramacionError(bloqueo, "jornada")

    pedidas: dict[int, Decimal] = {}
    for i, linea in enumerate(lineas or []):
        try:
            orden_id = int(linea.get("orden_produccion"))
        except (TypeError, ValueError):
            raise ProgramacionError(f"Fila {i + 1}: indica el ID.", "lineas")
        kg = _dec(linea.get("kg"))
        if kg is None or kg < 0:
            raise ProgramacionError(f"Fila {i + 1}: indica kg válidos.", "lineas")
        kg = kg.quantize(Decimal("0.01"))
        if kg > 0:
            pedidas[orden_id] = pedidas.get(orden_id, CERO) + kg
    if not pedidas:
        raise ProgramacionError("Escribe los kg a habilitar en al menos un ID.", "lineas")

    indice = indice_cartera()
    todas = list(HabilitacionJornada.objects.filter(plan_produccion=plan))
    hechos = kg_hechos(plan, todas, indice)
    candidatos = {c.linea.orden_produccion_id: c for c in _candidatos(plan, indice, todas, hechos)}

    referencia = _siguiente_referencia()
    creadas = []
    for orden_id, kg in pedidas.items():
        c = candidatos.get(orden_id)
        if c is None:
            raise ProgramacionError("Uno de los IDs no está en este cronograma.", "lineas")
        numero = c.linea.orden_produccion.numero
        if c.ctx and c.ctx.cerrado:
            raise ProgramacionError(f"El ID {numero} ya está finalizado o cancelado.", "lineas")
        if c.ctx and c.ctx.termino_en(plan.area_produccion.nombre):
            raise ProgramacionError(f"El ID {numero} ya terminó en {plan.area_produccion.nombre}.", "lineas")
        if c.linea.equipo_id is None:
            raise ProgramacionError(f"El ID {numero} no tiene máquina en el cronograma.", "lineas")
        if kg > c.saldo + TOLERANCIA:
            raise ProgramacionError(
                f"{cantidad_texto(kg)} kg supera el saldo habilitable del ID {numero} ({cantidad_texto(c.saldo)} kg).", "lineas",
            )
        creadas.append(HabilitacionJornada.objects.create(
            plan_produccion=plan,
            version=plan.version,
            referencia=referencia,
            jornada=jornada,
            orden_produccion_id=orden_id,
            equipo_id=c.linea.equipo_id,
            kg_habilitados=kg,
            creado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
        ))
    return creadas


def saldos_abiertos(plan: PlanProduccion) -> list[tuple[HabilitacionJornada, Decimal]]:
    """Habilitaciones con kg por hacer, de la más antigua a la más reciente."""
    todas = list(HabilitacionJornada.objects.filter(plan_produccion=plan).order_by("jornada", "id"))
    if not any(h.liberado_en is None for h in todas):
        return []
    indice = indice_cartera()
    hechos = kg_hechos(plan, todas, indice)
    terminados = ids_terminados(plan, {h.orden_produccion_id for h in todas}, indice)
    saldos = [(h, _saldo(h, hechos[h.id], terminados)) for h in todas]
    return [(h, saldo) for h, saldo in saldos if saldo > TOLERANCIA]


def conservar(plan: PlanProduccion, usuario, saldos: list[tuple[HabilitacionJornada, Decimal]],
              ahora: datetime | None = None) -> None:
    """Tras reprogramar, vuelve a habilitar los saldos de los IDs que siguen en la misma máquina."""
    if not saldos:
        return
    indice = indice_cartera()
    todas = list(HabilitacionJornada.objects.filter(plan_produccion=plan))
    libres = {
        (c.linea.orden_produccion_id, c.linea.equipo_id): c.saldo
        for c in _candidatos(plan, indice, todas, kg_hechos(plan, todas, indice))
    }
    hoy = jornada_operativa(ahora)
    for h, saldo in saldos:
        clave = (h.orden_produccion_id, h.equipo_id)
        kg = min(saldo, libres.get(clave, CERO)).quantize(Decimal("0.01"))
        if kg <= TOLERANCIA:
            continue
        libres[clave] -= kg
        HabilitacionJornada.objects.create(
            plan_produccion=plan,
            version=plan.version,
            referencia=h.referencia,
            # Las jornadas pasadas conservan su cumplimiento: lo que quedó por hacer cuenta desde hoy.
            jornada=max(h.jornada, hoy),
            orden_produccion_id=h.orden_produccion_id,
            equipo_id=h.equipo_id,
            kg_habilitados=kg,
            creado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
            secuencia=h.secuencia,
            secuencia_por_id=h.secuencia_por_id,
            secuencia_en=h.secuencia_en,
        )


@transaction.atomic
def reordenar(plan: PlanProduccion, usuario, jornada: date, equipo_id: int, habilitacion_ids: list[int],
              ahora: datetime | None = None) -> None:
    """Guarda el orden de los trabajos abiertos de una máquina en la jornada."""
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    bloqueo = bloqueo_habilitar(plan, jornada, ahora)
    if bloqueo:
        raise ProgramacionError(bloqueo, "jornada")
    # Los hechos se reparten entre todas las habilitaciones del plan, no solo las de la máquina.
    todas = list(HabilitacionJornada.objects.filter(plan_produccion=plan))
    indice = indice_cartera()
    hechos = kg_hechos(plan, todas, indice)
    terminados = ids_terminados(plan, {h.orden_produccion_id for h in todas}, indice)
    abiertas = {
        h.id: h for h in todas
        if h.equipo_id == equipo_id
        and _visible_en(h, hechos[h.id], jornada, terminados)
        and _saldo(h, hechos[h.id], terminados) > TOLERANCIA
    }
    if len(habilitacion_ids) != len(abiertas) or set(habilitacion_ids) != set(abiertas):
        raise ProgramacionError("La cola de la máquina cambió. Actualiza y vuelve a ordenar.", "habilitaciones")
    momento = ahora or timezone.now()
    autor = usuario if getattr(usuario, "is_authenticated", False) else None
    for posicion, habilitacion_id in enumerate(habilitacion_ids, start=1):
        h = abiertas[habilitacion_id]
        h.secuencia, h.secuencia_por, h.secuencia_en = posicion, autor, momento
    HabilitacionJornada.objects.bulk_update(
        abiertas.values(), ["secuencia", "secuencia_por", "secuencia_en"],
    )


@transaction.atomic
def retirar(plan: PlanProduccion, usuario, habilitacion_id, motivo: str,
            ahora: datetime | None = None) -> HabilitacionJornada:
    plan = PlanProduccion.objects.select_for_update().get(pk=plan.pk)
    if plan.estado != PlanProduccion.Estado.PUBLICADO:
        raise ProgramacionError("Solo se retira saldo de un cronograma publicado y abierto.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise ProgramacionError("Indica el motivo para retirar el saldo.", "motivo")
    try:
        h = HabilitacionJornada.objects.select_for_update().get(pk=int(habilitacion_id), plan_produccion=plan)
    except (HabilitacionJornada.DoesNotExist, TypeError, ValueError):
        raise ProgramacionError("La habilitación no existe en este cronograma.", "habilitacion")
    if h.liberado_en:
        raise ProgramacionError("Esa habilitación ya no tiene saldo abierto.", "habilitacion")
    # Lo hecho se reparte entre todas las habilitaciones del ID, no solo la que se retira.
    del_id = list(HabilitacionJornada.objects.filter(plan_produccion=plan, orden_produccion_id=h.orden_produccion_id))
    indice = indice_cartera()
    hecho = kg_hechos(plan, del_id, indice)[h.id]
    if h.kg_habilitados - hecho <= TOLERANCIA:
        raise ProgramacionError("Esa habilitación ya está completa.", "habilitacion")
    if ids_terminados(plan, {h.orden_produccion_id}, indice):
        raise ProgramacionError("El área ya terminó ese ID: no queda saldo por retirar.", "habilitacion")
    h.liberado_en = ahora or timezone.now()
    h.liberado_por = usuario if getattr(usuario, "is_authenticated", False) else None
    h.causa_liberacion = HabilitacionJornada.Causa.RETIRO
    h.motivo_liberacion = motivo[:255]
    h.save(update_fields=["liberado_en", "liberado_por", "causa_liberacion", "motivo_liberacion"])
    return h


@transaction.atomic
def retirar_varias(plan: PlanProduccion, usuario, habilitacion_ids: list[int], motivo: str) -> list[HabilitacionJornada]:
    """Retira juntas las habilitaciones de un trabajo: todas o ninguna."""
    ahora = timezone.now()
    return [retirar(plan, usuario, i, motivo, ahora) for i in dict.fromkeys(habilitacion_ids)]
