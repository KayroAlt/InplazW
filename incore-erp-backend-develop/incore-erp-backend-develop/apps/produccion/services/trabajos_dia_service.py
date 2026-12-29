"""
Trabajos del día: qué tiene que hacer cada máquina en una jornada (07:00 → 07:00), cuánto lleva y qué
falta ponerle del plan de la semana. Solo lectura; las reglas de la cola están en cola_trabajo_service.

- Un trabajo es un ID en su máquina del plan: junta lo habilitado para la jornada y lo que quedó de antes.
- Sus kg son los de esa jornada: de lo que había al empezar, cuánto se hizo. Un día pasado se ve como terminó.
- Lo que se retiró, se reprogramó o cuya área terminó deja de exigirse: solo cuenta lo que se hizo.
- El estado de las máquinas y del material es el del panel de planta y solo se da para la jornada en curso.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.produccion.models import HabilitacionJornada, PlanProduccion, ProduccionOperacion
from apps.produccion.services import cola_trabajo_service as cola
from apps.produccion.services import panel_service as panel
from apps.produccion.services import programacion_service as prog
from apps.recursos.models import AreaProduccion, Equipo

CERO = prog.CERO
TOLERANCIA = prog.TOLERANCIA


@dataclass
class Trabajo:
    """Un ID en una máquina durante la jornada."""

    equipo: Equipo
    orden: object
    carga: Decimal = CERO
    hecho: Decimal = CERO
    viene: Decimal = CERO
    # Habilitaciones con saldo, en el orden de la cola.
    abiertas: list[int] = field(default_factory=list)

    @property
    def falta(self) -> Decimal:
        return self.carga - self.hecho


@dataclass
class DiaArea:
    """Lo que un área tiene en la jornada, ya calculado."""

    area: AreaProduccion
    plan: PlanProduccion | None
    maquinas: list[Equipo]
    trabajos: list[Trabajo] = field(default_factory=list)
    candidatos: list[cola.Candidato] = field(default_factory=list)
    # ID → máquina en la que se trabaja o se trabajó, y si sigue en marcha.
    en_uso: dict[int, tuple[Equipo, bool]] = field(default_factory=dict)
    # Máquina → primer trabajo del plan que se le puede poner.
    propuestas: dict[int, cola.Candidato] = field(default_factory=dict)
    kg_por_dia: list[Decimal] = field(default_factory=lambda: [CERO] * 7)
    rechazado: Decimal = CERO
    sin_reponer: list[str] = field(default_factory=list)
    bloqueo: str | None = None

    def en_otra(self, t: Trabajo) -> tuple[Equipo | None, bool]:
        usada, en_marcha = self.en_uso.get(t.orden.id, (None, False))
        return (usada, en_marcha) if usada and usada.id != t.equipo.id else (None, False)


def _planes_de(lunes: date) -> dict[int, PlanProduccion]:
    """Cronograma de cada área en la semana; si hay varios, el publicado antes que el borrador."""
    planes = (
        PlanProduccion.objects.filter(fecha_inicio=lunes, area_produccion__isnull=False)
        .exclude(estado=PlanProduccion.Estado.CANCELADO)
        .select_related("area_produccion").order_by("id")
    )
    return {
        p.area_produccion_id: p
        for p in sorted(planes, key=lambda p: p.estado != PlanProduccion.Estado.BORRADOR)
    }


def _trabajos(dia: DiaArea, todas: list[HabilitacionJornada], jornada: date, hoy: date, indice,
              antes: dict[int, Decimal], al_final: dict[int, Decimal]) -> list[Trabajo]:
    inicio, fin = cola.inicio_jornada(jornada), cola.inicio_jornada(jornada + timedelta(days=1))
    ids = {h.orden_produccion_id for h in todas}
    terminados = cola.ids_terminados(dia.plan, ids, indice) if jornada >= hoy else set()
    ya_no = terminados if jornada > hoy else prog.terminados_antes(dia.area.nombre, inicio, ids)
    cerrados = terminados if jornada >= hoy else prog.terminados_antes(dia.area.nombre, fin, ids)

    trabajos: dict[tuple[int, int], Trabajo] = {}
    for h in sorted(todas, key=cola._clave_orden):
        if h.jornada > jornada or h.orden_produccion_id in ya_no or (h.liberado_en and h.liberado_en <= inicio):
            continue
        hecho = al_final[h.id] - antes[h.id]
        cerrada = (h.liberado_en and h.liberado_en < fin) or h.orden_produccion_id in cerrados
        falta = CERO if cerrada else max(h.kg_habilitados - al_final[h.id], CERO)
        carga = hecho + falta
        if carga <= TOLERANCIA:
            continue
        t = trabajos.setdefault((h.equipo_id, h.orden_produccion_id), Trabajo(h.equipo, h.orden_produccion))
        t.carga += carga
        t.hecho += hecho
        if h.jornada < jornada:
            t.viene += carga
        if falta > TOLERANCIA:
            t.abiertas.append(h.id)
    # Primero lo que falta, en el orden de la cola; lo terminado queda al final.
    return sorted(trabajos.values(), key=lambda t: not t.abiertas)


def kg_del_dia(plan: PlanProduccion, jornada: date, hoy: date, indice) -> tuple[Decimal, Decimal]:
    """(Kg por hacer, kg hechos) del área en la jornada, iguales a los de la pantalla Trabajos del día."""
    todas = list(HabilitacionJornada.objects.filter(plan_produccion=plan).select_related("orden_produccion", "equipo"))
    antes, al_final = cola.kg_hechos_en(plan, todas, indice, [
        cola.inicio_jornada(jornada), cola.inicio_jornada(jornada + timedelta(days=1)),
    ])
    trabajos = _trabajos(DiaArea(plan.area_produccion, plan, []), todas, jornada, hoy, indice, antes, al_final)
    return sum((t.carga for t in trabajos), CERO), sum((t.hecho for t in trabajos), CERO)


def _dia_area(area: AreaProduccion, plan: PlanProduccion | None, jornada: date, hoy: date, ahora: datetime,
              indice, en_marcha: dict[int, ProduccionOperacion]) -> DiaArea:
    dia = DiaArea(area, plan, list(prog.maquinas_del_area(area)))
    if not plan or plan.estado == PlanProduccion.Estado.BORRADOR:
        return dia
    todas = list(
        HabilitacionJornada.objects.filter(plan_produccion=plan).select_related("orden_produccion", "equipo")
    )
    # Lo hecho al empezar cada jornada de la semana y al cerrar la última.
    cortes = cola.kg_hechos_en(plan, todas, indice, [
        cola.inicio_jornada(plan.fecha_inicio + timedelta(days=i)) for i in range(8)
    ])
    acumulado = [sum(c.values(), CERO) for c in cortes]
    dia.kg_por_dia = [acumulado[i + 1] - acumulado[i] for i in range(7)]
    lugar = (jornada - plan.fecha_inicio).days
    antes, al_final = cortes[lugar], cortes[lugar + 1]
    dia.trabajos = _trabajos(dia, todas, jornada, hoy, indice, antes, al_final)

    conocidas = {m.id for m in dia.maquinas}
    dia.maquinas += {t.equipo.id: t.equipo for t in dia.trabajos if t.equipo.id not in conocidas}.values()
    dia.en_uso = cola.maquinas_en_uso({t.orden.id for t in dia.trabajos}, area.nombre)
    dia.rechazado = _rechazado(dia, jornada, indice)
    dia.bloqueo = cola.bloqueo_habilitar(plan, jornada, ahora)
    if not dia.bloqueo:
        dia.candidatos = [
            c for c in cola._candidatos(plan, indice, todas, cortes[-1])
            if c.saldo > TOLERANCIA and c.linea.equipo_id and not (c.ctx and c.ctx.termino_en(area.nombre))
        ]
        dia.propuestas = _propuestas(dia, jornada == hoy, en_marcha)
        dia.sin_reponer = _sin_reponer(dia, todas, cortes[-1], jornada)
    return dia


def _rechazado(dia: DiaArea, jornada: date, indice) -> Decimal:
    hechos: dict[int, Decimal] = {}
    for t in dia.trabajos:
        hechos[t.orden.id] = hechos.get(t.orden.id, CERO) + t.hecho
    ratios = {i: indice[i].ratio_kg if i in indice else None for i in hechos}
    conforme = prog.kg_conformes(hechos, dia.area.nombre, cola.inicio_jornada(jornada),
                                 cola.inicio_jornada(jornada + timedelta(days=1)), ratios)
    return sum(hechos.values(), CERO) - sum(conforme.values(), CERO)


def _propuestas(dia: DiaArea, es_hoy: bool, en_marcha: dict[int, ProduccionOperacion]) -> dict[int, cola.Candidato]:
    """Para cada máquina sin nada por hacer, el primer trabajo que el plan tiene para ella."""
    # Lo que se está haciendo en otra máquina no ocupa la suya ni se le vuelve a proponer.
    fuera = {t.orden.id for t in dia.trabajos if es_hoy and dia.en_otra(t)[1]}
    ocupadas = {t.equipo.id for t in dia.trabajos if t.abiertas and t.orden.id not in fuera}
    if es_hoy:
        ocupadas |= set(en_marcha)
    libres = [m for m in dia.maquinas if m.estado == Equipo.Estado.OPERATIVO and m.id not in ocupadas]
    propuestas = {}
    for m in libres:
        c = next((c for c in dia.candidatos
                  if c.linea.equipo_id == m.id and c.linea.orden_produccion_id not in fuera), None)
        if c:
            propuestas[m.id] = c
    return propuestas


def _sin_reponer(dia: DiaArea, todas: list[HabilitacionJornada], hechos: dict[int, Decimal], jornada: date) -> list[str]:
    """ID que estaban puestos y salieron al cambiar el plan: hay que volver a ponerlos."""
    puestos = {h.orden_produccion_id for h in todas if not h.liberado_en}
    pendientes = {c.linea.orden_produccion_id for c in dia.candidatos}
    return list(dict.fromkeys(
        h.orden_produccion.numero for h in sorted(todas, key=lambda h: h.id)
        if h.causa_liberacion == HabilitacionJornada.Causa.REPROGRAMACION and h.version == dia.plan.version - 1
        and h.jornada <= jornada and h.kg_habilitados - hechos[h.id] > TOLERANCIA
        and h.orden_produccion_id in pendientes and h.orden_produccion_id not in puestos
    ))


# ---------------------------------------------------------------------------
# Respuesta
# ---------------------------------------------------------------------------

def _resumen_json(dia: DiaArea) -> dict:
    return {
        "id": dia.area.id,
        "nombre": dia.area.nombre,
        "plan": dia.plan.estado if dia.plan else None,
        "trabajos": len(dia.trabajos),
        "kg_carga": prog._q(sum((t.carga for t in dia.trabajos), CERO)),
        "kg_hechos": prog._q(sum((t.hecho for t in dia.trabajos), CERO)),
        "maquinas_libres": len(dia.propuestas),
    }


def _candidato_json(c: cola.Candidato) -> dict:
    info = cola._info_id(c.ctx, linea=c.linea)
    return {
        **info,
        "producto": panel._producto(c.ctx, info["producto"]),
        "equipo": prog._equipo_json(c.linea.equipo),
        "kg_quedan": prog._q(c.saldo),
        "kg_rechazados": prog._q(c.kg_procesados - c.kg_conformes),
    }


def _origen(ctx, area: str) -> str | None:
    """Área anterior en la ruta del ID. None si el área es la primera o no se conoce la ruta."""
    ruta = ctx.ruta if ctx else []
    lugar = next((i for i, paso in enumerate(ruta) if prog.coincide_area(area, paso)), 0)
    return ruta[lugar - 1] if lugar else None


def _detalle_json(dia: DiaArea, es_hoy: bool, indice, en_marcha: dict[int, ProduccionOperacion]) -> dict:
    falta: dict[int, Decimal] = {}
    for t in dia.trabajos:
        falta[t.orden.id] = falta.get(t.orden.id, CERO) + t.falta
    materiales = panel._materiales(set(falta), dia.area.nombre, indice) if es_hoy and falta else {}

    def material(orden_id: int) -> str | None:
        return materiales.get(orden_id, panel.Material()).estado(falta[orden_id]) if es_hoy else None

    def trabajo_json(t: Trabajo) -> dict:
        ctx = indice.get(t.orden.id)
        info = cola._info_id(ctx, orden=t.orden)
        otra, sigue = dia.en_otra(t)
        operacion = en_marcha.get((otra or t.equipo).id) if es_hoy else None
        en_curso = bool(operacion and operacion.orden_ruta.orden_produccion_id == t.orden.id)
        return {
            **info,
            "producto": panel._producto(ctx, info["producto"]),
            "habilitaciones": t.abiertas,
            "kg_carga": prog._q(t.carga),
            "kg_hechos": prog._q(t.hecho),
            "kg_falta": prog._q(t.falta),
            "kg_viene": prog._q(t.viene),
            # Solo si se trabaja, o se trabajó ese día, en una máquina distinta de la del plan.
            "equipo_real": prog._equipo_json(otra) if otra and (t.hecho > 0 or (es_hoy and sigue)) else None,
            "en_marcha": en_curso,
            "material": material(t.orden.id) if t.abiertas and not en_curso else None,
            "origen": _origen(ctx, dia.area.nombre),
        }

    lineas = {c.orden_produccion_id: c.equipo for c in dia.plan.detalles.select_related("equipo")}

    def maquina_json(m: Equipo) -> dict:
        propios = [t for t in dia.trabajos if t.equipo.id == m.id]
        operacion = en_marcha.get(m.id) if es_hoy else None
        # Lo que se está haciendo en otra máquina no espera en esta.
        siguiente = next((t for t in propios if t.abiertas and not (es_hoy and dia.en_otra(t)[1])), None)
        haciendo = operacion.orden_ruta.orden_produccion if operacion else None
        suyo = haciendo and any(t.orden.id == haciendo.id for t in propios)
        del_plan = lineas.get(haciendo.id) if haciendo else None
        propuesta = dia.propuestas.get(m.id)
        return {
            "equipo": prog._equipo_json(m),
            "estado": panel._estado(m, operacion, siguiente, siguiente and material(siguiente.orden.id)) if es_hoy else None,
            "parada": operacion.parada_abierta[0].motivo if operacion and operacion.parada_abierta else None,
            # ID en marcha que no está entre los trabajos de esta máquina, y la máquina que le daba el plan.
            "ajeno": {
                "numero": haciendo.numero,
                "equipo": del_plan.codigo if del_plan and del_plan.id != m.id else None,
            } if haciendo and not suyo else None,
            "en_plan": any(e and e.id == m.id for e in lineas.values()),
            "propuesta": propuesta.linea.orden_produccion_id if propuesta else None,
            "trabajos": [trabajo_json(t) for t in propios],
        }

    return {
        "area": {"id": dia.area.id, "nombre": dia.area.nombre},
        "cronograma": {"id": dia.plan.id, "numero": dia.plan.numero, "version": dia.plan.version},
        "bloqueo": dia.bloqueo,
        "kg_rechazados": prog._q(dia.rechazado),
        "sin_reponer": dia.sin_reponer,
        "maquinas": [maquina_json(m) for m in dia.maquinas],
        "falta_poner": [_candidato_json(c) for c in dia.candidatos],
    }


def trabajos_dia(jornada: date | None = None, area_id: int | None = None, ahora: datetime | None = None) -> dict:
    """Resumen de todas las áreas en la jornada y, si se indica un área, el detalle de sus máquinas."""
    ahora = ahora or timezone.now()
    hoy = prog.jornada_operativa(ahora)
    jornada = jornada or hoy
    lunes, _ = prog.semana_de(jornada)
    areas = list(AreaProduccion.objects.order_by("nombre"))
    if area_id is not None and area_id not in {a.id for a in areas}:
        raise prog.ProgramacionError("Indica un área válida.", "area")

    planes = _planes_de(lunes)
    indice = prog.indice_cartera() if planes else {}
    en_marcha = panel._en_marcha(list(Equipo.objects.values_list("id", flat=True))) if jornada == hoy else {}
    dias = [_dia_area(a, planes.get(a.id), jornada, hoy, ahora, indice, en_marcha) for a in areas]
    elegida = next((d for d in dias if d.area.id == area_id), None)
    visibles = [elegida] if elegida else dias
    con_plan = elegida and elegida.plan and elegida.plan.estado != PlanProduccion.Estado.BORRADOR
    return {
        "jornada": jornada.isoformat(),
        "hoy": hoy.isoformat(),
        "dias": [
            {"fecha": (lunes + timedelta(days=i)).isoformat(),
             "kg_hechos": prog._q(sum((d.kg_por_dia[i] for d in visibles), CERO))}
            for i in range(7)
        ],
        "areas": [_resumen_json(d) for d in dias],
        "detalle": _detalle_json(elegida, jornada == hoy, indice, en_marcha) if con_plan else None,
    }
