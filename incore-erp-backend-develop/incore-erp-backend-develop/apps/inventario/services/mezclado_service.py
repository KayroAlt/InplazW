"""
Materiales y mezclas: fórmulas, órdenes de preparada, ejecución y kardex.

Reglas (prototipo INCORE V0.52, confirmadas por el negocio):
- Una mezcla es una fórmula de materias primas en porcentajes que suman 100.
- Cada preparada (carga de la mezcladora) lleva como máximo 250 kg: 600 kg son 250 + 250 + 100.
- Solo se programa lo que falta: kg habilitados en la cola de Extrusión hasta la fecha,
  menos lo ya entregado, el saldo de la mezcla y las preparadas pendientes.
- Para finalizar una preparada, todos sus materiales deben estar alistados. Se pesa solo el
  total; la diferencia con lo previsto se guarda y no se clasifica como merma.
- El kardex es de mezclas. No se descuentan materias primas ni se registra lote de proveedor.
- El costo por kg puede faltar: los importes que dependen de él quedan vacíos (None).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.inventario.models import (
    MateriaPrima,
    Mezcla,
    MezclaComponente,
    MezclaDeOrden,
    MovimientoMezcla,
    OrdenMezclado,
    OrdenMezcladoMaterial,
    Preparada,
)
from apps.produccion.models import (
    HabilitacionJornada,
    MermaProduccion,
    PlanProduccion,
    SecuenciaOrdenProduccion,
)
from apps.produccion.permisos import puede_gestionar
from apps.produccion.services import cola_trabajo_service as cola_svc
from apps.produccion.services import programacion_service as prog_svc

AREA_MEZCLA = "Extrusión"
CERO = Decimal("0")
CIEN = Decimal("100")
GRAMO = Decimal("0.001")
Tipo = MovimientoMezcla.Tipo


class MezcladoError(ValueError):
    """Error de negocio con mensaje para mostrar al usuario."""


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------

def puede_cambiar_costos(usuario) -> bool:
    return bool(usuario and usuario.is_authenticated and usuario.has_perm("inventario.cambiar_costo_materiaprima"))


def puede_ver_costos(usuario) -> bool:
    return puede_gestionar(usuario) or puede_cambiar_costos(usuario)


def permisos(usuario) -> dict:
    return {
        "puede_gestionar": puede_gestionar(usuario),
        "puede_ver_costos": puede_ver_costos(usuario),
        "puede_cambiar_costos": puede_cambiar_costos(usuario),
    }


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------

def _q3(valor: Decimal) -> Decimal:
    return valor.quantize(GRAMO, rounding=ROUND_HALF_UP)


def texto_kg(valor: Decimal | None) -> str | None:
    return None if valor is None else str(_q3(valor))


def _texto(valor: Decimal | None, decimales: str) -> str | None:
    return None if valor is None else str(valor.quantize(Decimal(decimales), rounding=ROUND_HALF_UP))


def dividir_en_cargas(kg: Decimal) -> list[Decimal]:
    """600 kg → [250, 250, 100]."""
    cargas, resto = [], _q3(kg)
    while resto > 0:
        carga = min(resto, Preparada.CAPACIDAD_KG)
        cargas.append(carga)
        resto -= carga
    return cargas


def repartir(kg: Decimal, porcentajes: list[Decimal]) -> list[Decimal]:
    """Kg por material. El último absorbe el redondeo para que la suma sea exacta."""
    partes = [_q3(kg * p / CIEN) for p in porcentajes]
    if partes:
        partes[-1] += kg - sum(partes, CERO)
    return partes


def tipo_categoria(categoria: str) -> str | None:
    """R = reciclado, MB = masterbatch, otro = no suma al sufijo; None si no está declarada."""
    texto = prog_svc.normalizar(categoria)
    if not texto:
        return None
    if texto == "mb" or "masterbatch" in texto.replace(" ", ""):
        return "MB"
    if texto == "rec" or any(raiz in texto for raiz in ("reciclad", "recuperad", "reprocesad")):
        return "R"
    return "otro"


def _pct(valor: Decimal) -> str:
    return format(valor.normalize(), "f")


def nombre_completo(nombre: str, componentes: Iterable) -> str:
    """«BD NEGRO C/REP» → «BD NEGRO C/REP R40MB0» según la categoría de cada materia prima."""
    suma = {"R": CERO, "MB": CERO}
    for c in componentes:
        tipo = tipo_categoria(c.materia_prima.categoria)
        if tipo in suma:
            suma[tipo] += c.porcentaje
    return f"{nombre} R{_pct(suma['R'])}MB{_pct(suma['MB'])}"


def _siguiente(clave: str) -> int:
    secuencia, _ = SecuenciaOrdenProduccion.objects.select_for_update().get_or_create(
        clave=clave, defaults={"ultimo_numero": 0},
    )
    secuencia.ultimo_numero += 1
    secuencia.save(update_fields=["ultimo_numero"])
    return secuencia.ultimo_numero


# ---------------------------------------------------------------------------
# Materias primas
# ---------------------------------------------------------------------------

@transaction.atomic
def cambiar_costo(materia: MateriaPrima, costo: Decimal | None) -> int:
    """Cambia el costo vigente. Completa las órdenes que esperaban un costo; devuelve cuántas."""
    materia = MateriaPrima.objects.select_for_update().get(pk=materia.pk)
    materia.costo_kg = costo
    materia.save(update_fields=["costo_kg"])
    if costo is None:
        return 0
    return OrdenMezcladoMaterial.objects.filter(materia_prima=materia, costo_kg__isnull=True).update(costo_kg=costo)


# ---------------------------------------------------------------------------
# Mezclas
# ---------------------------------------------------------------------------

def _validar_componentes(componentes: list[dict]) -> list[tuple[MateriaPrima, Decimal]]:
    if not componentes:
        raise MezcladoError("Añade al menos una materia prima.")
    filas = [(c["materia_prima"], c["porcentaje"]) for c in componentes]
    if len({m.id for m, _ in filas}) != len(filas):
        raise MezcladoError("Una materia prima está repetida en la fórmula.")
    total = sum((p for _, p in filas), CERO)
    if total != CIEN:
        raise MezcladoError(f"Los porcentajes deben sumar 100 % (suman {_pct(total)} %).")
    return filas


@transaction.atomic
def guardar_mezcla(usuario, datos: dict, mezcla: Mezcla | None = None) -> Mezcla:
    if mezcla:
        mezcla = Mezcla.objects.select_for_update().get(pk=mezcla.pk)
    nombre = datos.get("nombre", mezcla.nombre if mezcla else "").strip()
    repetida = Mezcla.objects.filter(nombre__iexact=nombre).exclude(pk=mezcla.pk if mezcla else None)
    filas = None
    if "componentes" in datos or mezcla is None:
        filas = _validar_componentes(datos.get("componentes") or [])
        actual = {c.materia_prima_id: c.porcentaje for c in mezcla.componentes.all()} if mezcla else {}
        inactivas = [m.nombre for m, _ in filas if not m.activo and m.id not in actual]
        if inactivas:
            raise MezcladoError(f"Materia prima inactiva: {', '.join(inactivas)}.")
        # Dos variantes pueden llamarse igual; se distinguen por su composición.
        nueva = {m.id: p for m, p in filas}
        for otra in repetida.prefetch_related("componentes"):
            if {c.materia_prima_id: c.porcentaje for c in otra.componentes.all()} == nueva:
                raise MezcladoError(f"Ya existe esa mezcla con la misma fórmula: {otra.codigo}.")
        if mezcla and nueva == actual:
            filas = None
    if mezcla is None:
        mezcla = Mezcla.objects.create(codigo=f"MZ-{_siguiente('mezcla'):04d}", nombre=nombre, creado_por=usuario)
    else:
        mezcla.nombre = nombre
        mezcla.activo = datos.get("activo", mezcla.activo)
        if filas is not None:
            mezcla.version += 1
        mezcla.save()
    if filas is not None:
        mezcla.componentes.all().delete()
        MezclaComponente.objects.bulk_create(
            MezclaComponente(mezcla=mezcla, materia_prima=m, porcentaje=p, posicion=i)
            for i, (m, p) in enumerate(filas)
        )
    return mezcla


# ---------------------------------------------------------------------------
# Saldos y kardex
# ---------------------------------------------------------------------------

def _saldos() -> dict[int, Decimal]:
    saldos: dict[int, Decimal] = {}
    for fila in MovimientoMezcla.objects.order_by().values("mezcla_id", "tipo").annotate(kg=Sum("kg")):
        signo = -1 if fila["tipo"] == Tipo.SALIDA else 1
        saldos[fila["mezcla_id"]] = saldos.get(fila["mezcla_id"], CERO) + signo * fila["kg"]
    return saldos


def _pendientes() -> dict[int, Decimal]:
    """Kg de preparadas sin finalizar, por mezcla."""
    filas = (
        Preparada.objects.filter(estado=Preparada.Estado.PENDIENTE)
        .order_by().values("orden__mezcla_id").annotate(kg=Sum("kg_previstos"))
    )
    return {f["orden__mezcla_id"]: f["kg"] for f in filas}


def importe_preparada(preparada: Preparada) -> Decimal | None:
    """Costo de los insumos previstos. None si falta el costo de alguno."""
    materiales = list(preparada.orden.materiales.all())
    if any(m.costo_kg is None for m in materiales):
        return None
    kilos = repartir(preparada.kg_previstos, [m.porcentaje for m in materiales])
    return sum((kg * m.costo_kg for kg, m in zip(kilos, materiales)), CERO)


def movimientos_valorizados(mezcla_id: int | None = None) -> list[dict]:
    """Recorre el kardex en orden y calcula saldo e importe con costo promedio ponderado.

    Un ingreso sin costo deja el saldo sin importe hasta que se registre el costo
    o el saldo llegue a cero.
    """
    movimientos = MovimientoMezcla.objects.select_related(
        "mezcla", "preparada__orden", "orden_produccion", "usuario",
    ).prefetch_related("preparada__orden__materiales").order_by("id")
    if mezcla_id:
        movimientos = movimientos.filter(mezcla_id=mezcla_id)
    saldos: dict[int, tuple[Decimal, Decimal | None]] = {}
    importes: dict[int, Decimal | None] = {}
    filas = []
    for m in movimientos:
        kg, bs = saldos.get(m.mezcla_id, (CERO, CERO))
        if m.tipo == Tipo.ENTRADA:
            importe = importe_preparada(m.preparada)
        elif m.tipo == Tipo.ANULACION:
            importe = importes.get(m.anula_id)
        else:
            importe = None if bs is None or not kg else bs * m.kg / kg
        importes[m.id] = importe
        signo = -1 if m.tipo == Tipo.SALIDA else 1
        kg += signo * m.kg
        if kg <= 0:
            bs = CERO
        else:
            bs = None if bs is None or importe is None else bs + signo * importe
        saldos[m.mezcla_id] = (kg, bs)
        filas.append({"movimiento": m, "signo": signo, "importe": importe, "saldo_kg": kg, "saldo_bs": bs})
    return filas


# ---------------------------------------------------------------------------
# Necesidades de la cola de Extrusión
# ---------------------------------------------------------------------------

def _entradas_disponibles(orden_ids: set[int], indice) -> dict[int, Decimal]:
    """Mezcla entregada a cada ID que Extrusión todavía no consumió (producción + merma)."""
    entregado: dict[int, Decimal] = {}
    desde: dict[int, datetime] = {}
    for m in MovimientoMezcla.objects.filter(orden_produccion_id__in=orden_ids).order_by("id"):
        signo = 1 if m.tipo == Tipo.SALIDA else -1
        entregado[m.orden_produccion_id] = entregado.get(m.orden_produccion_id, CERO) + signo * m.kg
        desde.setdefault(m.orden_produccion_id, m.fecha)
    if not entregado:
        return {}
    ahora = timezone.now()
    consumido = {i: CERO for i in entregado}
    for r in cola_svc.resultados_por_maquina(set(entregado), AREA_MEZCLA, min(desde.values()), ahora, indice):
        if r["momento"] >= desde[r["orden_id"]]:
            consumido[r["orden_id"]] += r["kg"]
    mermas = (
        MermaProduccion.objects.filter(
            produccion_operacion__orden_ruta__orden_produccion_id__in=entregado, created_at__gte=min(desde.values()),
        )
        .exclude(produccion_operacion__estado="cancelada")
        # El producto no conforme ya está dentro de lo producido.
        .exclude(clasificacion=MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME)
        .values("cantidad", "unidad_medida", "created_at", "produccion_operacion__orden_ruta__orden_produccion_id",
                "produccion_operacion__ruta_operacion__ruta_paso__nombre")
    )
    for f in mermas:
        orden_id = f["produccion_operacion__orden_ruta__orden_produccion_id"]
        if (
            f["created_at"] >= desde[orden_id]
            and prog_svc.normalizar(f["unidad_medida"]) in prog_svc.UNIDADES_KG
            and prog_svc.coincide_area(AREA_MEZCLA, f["produccion_operacion__ruta_operacion__ruta_paso__nombre"])
        ):
            consumido[orden_id] += f["cantidad"]
    return {i: max(entregado[i] - consumido[i], CERO) for i in entregado}


def necesidades(fecha: date) -> dict:
    """Mezcla que falta para los trabajos habilitados en Extrusión hasta la fecha."""
    indice = prog_svc.indice_cartera()
    por_procesar: dict[int, Decimal] = {}
    ordenes = {}
    planes = PlanProduccion.objects.filter(
        estado=PlanProduccion.Estado.PUBLICADO, area_produccion__isnull=False, fecha_inicio__isnull=False,
    ).select_related("area_produccion")
    for plan in planes:
        if not prog_svc.coincide_area(AREA_MEZCLA, plan.area_produccion.nombre):
            continue
        # Vencida la semana, sus saldos pasan al siguiente ciclo.
        if prog_svc.estado_visual(plan) == "pendiente_cierre":
            continue
        todas = list(HabilitacionJornada.objects.filter(plan_produccion=plan).select_related("orden_produccion"))
        hechos = cola_svc.kg_hechos(plan, todas, indice)
        for h in todas:
            ctx = indice.get(h.orden_produccion_id)
            if h.liberado_en or h.version != plan.version or h.jornada > fecha or (ctx and ctx.cerrado):
                continue
            saldo = max(h.kg_habilitados - hechos[h.id], CERO)
            if saldo > prog_svc.TOLERANCIA:
                ordenes[h.orden_produccion_id] = h.orden_produccion
                por_procesar[h.orden_produccion_id] = por_procesar.get(h.orden_produccion_id, CERO) + saldo

    entradas = _entradas_disponibles(set(ordenes), indice)
    asignadas = {
        a.orden_produccion_id: a.mezcla
        for a in MezclaDeOrden.objects.filter(orden_produccion_id__in=ordenes)
        .select_related("mezcla").prefetch_related("mezcla__componentes__materia_prima")
    }
    saldos, pendientes = _saldos(), _pendientes()
    ids, grupos = [], {}
    for orden_id, orden in sorted(ordenes.items(), key=lambda par: par[1].numero):
        entrada = entradas.get(orden_id, CERO)
        falta = max(por_procesar[orden_id] - entrada, CERO)
        mezcla = asignadas.get(orden_id)
        ids.append({
            **cola_svc._info_id(indice.get(orden_id), orden=orden),
            "mezcla": mezcla and mezcla.id,
            "kg_por_procesar": por_procesar[orden_id],
            "kg_entregados": entrada,
            "kg_por_suministrar": falta,
        })
        if mezcla:
            grupo = grupos.setdefault(mezcla.id, {
                "mezcla": mezcla, "kg_por_suministrar": CERO,
                "kg_disponibles": saldos.get(mezcla.id, CERO), "kg_pendientes": pendientes.get(mezcla.id, CERO),
            })
            grupo["kg_por_suministrar"] += falta
    for g in grupos.values():
        g["kg_por_preparar"] = max(g["kg_por_suministrar"] - g["kg_disponibles"] - g["kg_pendientes"], CERO)
    return {"ids": ids, "mezclas": list(grupos.values())}


@transaction.atomic
def asignar_mezcla(usuario, orden_produccion, mezcla: Mezcla) -> MezclaDeOrden:
    if not mezcla.activo:
        raise MezcladoError("La mezcla está inactiva.")
    actual = MezclaDeOrden.objects.select_for_update().filter(orden_produccion=orden_produccion).first()
    if actual and actual.mezcla_id != mezcla.id:
        entregas = MovimientoMezcla.objects.filter(orden_produccion=orden_produccion, tipo=Tipo.SALIDA, anulacion__isnull=True)
        if entregas.exists():
            raise MezcladoError(f"El ID {orden_produccion.numero} ya recibió otra mezcla; no se puede cambiar.")
    asignada, _ = MezclaDeOrden.objects.update_or_create(
        orden_produccion=orden_produccion, defaults={"mezcla": mezcla, "asignado_por": usuario},
    )
    return asignada


# ---------------------------------------------------------------------------
# Órdenes de preparada y ejecución
# ---------------------------------------------------------------------------

@transaction.atomic
def crear_ordenes(usuario, fecha: date, lineas: list[dict]) -> list[OrdenMezclado]:
    """Una orden por mezcla, sin superar lo que falta preparar para la cola."""
    if fecha < prog_svc.jornada_operativa():
        raise MezcladoError("No se programan preparadas en fechas pasadas.")
    ids = [l["mezcla"].id for l in lineas]
    if not ids:
        raise MezcladoError("Añade al menos una mezcla.")
    if len(set(ids)) != len(ids):
        raise MezcladoError("Una mezcla está repetida en el programa.")
    # El bloqueo serializa dos programas simultáneos de la misma mezcla.
    mezclas = {m.id: m for m in Mezcla.objects.select_for_update().filter(pk__in=ids).order_by("id")}
    faltantes = {g["mezcla"].id: g["kg_por_preparar"] for g in necesidades(fecha)["mezclas"]}
    creadas = []
    for linea in lineas:
        mezcla, kg = mezclas[linea["mezcla"].id], linea["kg"]
        if not mezcla.activo:
            raise MezcladoError(f"{mezcla.nombre} está inactiva.")
        faltante = faltantes.get(mezcla.id, CERO)
        if kg > faltante:
            raise MezcladoError(
                f"{mezcla.codigo} · {mezcla.nombre}: {_pct(kg)} kg supera lo que falta preparar "
                f"para la cola de Extrusión ({_pct(faltante)} kg)."
            )
        componentes = list(mezcla.componentes.select_related("materia_prima"))
        orden = OrdenMezclado.objects.create(
            numero=f"A{_siguiente('orden_mezclado'):03d}", mezcla=mezcla,
            mezcla_nombre=nombre_completo(mezcla.nombre, componentes), mezcla_version=mezcla.version,
            kg_previstos=kg, fecha_programada=fecha, observaciones=linea.get("observaciones", ""), creado_por=usuario,
        )
        OrdenMezcladoMaterial.objects.bulk_create(
            OrdenMezcladoMaterial(orden=orden, materia_prima=c.materia_prima, porcentaje=c.porcentaje,
                                  posicion=c.posicion, costo_kg=c.materia_prima.costo_kg)
            for c in componentes
        )
        Preparada.objects.bulk_create(
            Preparada(orden=orden, numero=i, kg_previstos=carga)
            for i, carga in enumerate(dividir_en_cargas(kg), start=1)
        )
        creadas.append(orden)
    return creadas


@transaction.atomic
def anular_pendientes(usuario, orden: OrdenMezclado, motivo: str) -> OrdenMezclado:
    """Anula las cargas sin finalizar; las finalizadas y su kardex se conservan."""
    orden = OrdenMezclado.objects.select_for_update().get(pk=orden.pk)
    cargas = Preparada.objects.select_for_update().filter(orden=orden, estado=Preparada.Estado.PENDIENTE)
    if not cargas:
        raise MezcladoError("La orden no tiene preparadas pendientes.")
    Preparada.objects.filter(pk__in=[c.pk for c in cargas]).update(estado=Preparada.Estado.ANULADA)
    orden.motivo_anulacion, orden.anulado_por = motivo, usuario
    orden.save(update_fields=["motivo_anulacion", "anulado_por"])
    return orden


def _preparada_pendiente(preparada_id: int) -> Preparada:
    preparada = Preparada.objects.select_for_update().get(pk=preparada_id)
    if preparada.estado != Preparada.Estado.PENDIENTE:
        raise MezcladoError(f"La preparada {preparada.codigo} ya está {preparada.get_estado_display().lower()}.")
    return preparada


@transaction.atomic
def alistar(preparada_id: int, material_id: int, listo: bool) -> Preparada:
    preparada = _preparada_pendiente(preparada_id)
    material = preparada.orden.materiales.filter(pk=material_id).first()
    if material is None:
        raise MezcladoError("Ese material no es de esta preparada.")
    (preparada.alistados.add if listo else preparada.alistados.remove)(material)
    return preparada


@transaction.atomic
def finalizar(usuario, preparada_id: int, kg_reales: Decimal, observaciones: str = "") -> Preparada:
    preparada = _preparada_pendiente(preparada_id)
    if preparada.alistados.count() != preparada.orden.materiales.count():
        raise MezcladoError("Marca todos los materiales como alistados antes de finalizar.")
    if kg_reales > Preparada.CAPACIDAD_KG:
        raise MezcladoError("El peso real no puede superar 250 kg por preparada.")
    preparada.kg_reales = kg_reales
    preparada.observaciones = observaciones
    preparada.estado = Preparada.Estado.FINALIZADA
    preparada.finalizada_por = usuario
    preparada.finalizada_en = timezone.now()
    preparada.save()
    MovimientoMezcla.objects.create(
        mezcla_id=preparada.orden.mezcla_id, tipo=Tipo.ENTRADA, referencia=preparada.codigo,
        kg=kg_reales, preparada=preparada, usuario=usuario, observaciones=observaciones,
    )
    return preparada


# ---------------------------------------------------------------------------
# Salidas
# ---------------------------------------------------------------------------

@transaction.atomic
def registrar_salida(usuario, orden_produccion, kg: Decimal, observaciones: str = "") -> MovimientoMezcla:
    """Entrega mezcla del saldo a un ID, hasta lo que le falta para sus trabajos habilitados."""
    asignada = MezclaDeOrden.objects.filter(orden_produccion=orden_produccion).first()
    if asignada is None:
        raise MezcladoError(f"Elige primero la mezcla del ID {orden_produccion.numero}.")
    mezcla = Mezcla.objects.select_for_update().get(pk=asignada.mezcla_id)
    saldo = _saldos().get(mezcla.id, CERO)
    if kg > saldo:
        raise MezcladoError(f"Saldo insuficiente de {mezcla.nombre}: hay {_pct(saldo)} kg.")
    falta = next(
        (i["kg_por_suministrar"] for i in necesidades(prog_svc.jornada_operativa())["ids"]
         if i["orden_produccion"]["id"] == orden_produccion.id), CERO,
    )
    if kg > falta:
        raise MezcladoError(
            f"El ID {orden_produccion.numero} necesita {_pct(falta)} kg según la cola de Extrusión de hoy."
        )
    return MovimientoMezcla.objects.create(
        mezcla=mezcla, tipo=Tipo.SALIDA, referencia=f"SAL-{_siguiente('salida_mezcla'):05d}", kg=kg,
        orden_produccion=orden_produccion, usuario=usuario, observaciones=observaciones,
    )


@transaction.atomic
def anular_salida(usuario, movimiento_id: int, motivo: str) -> MovimientoMezcla:
    """Devuelve al saldo una salida mal registrada, si Extrusión aún no consumió esa mezcla."""
    salida = MovimientoMezcla.objects.select_for_update(of=("self",)).select_related("orden_produccion").get(pk=movimiento_id)
    if salida.tipo != Tipo.SALIDA:
        raise MezcladoError("Solo se anulan salidas.")
    if MovimientoMezcla.objects.filter(anula=salida).exists():
        raise MezcladoError("Esa salida ya está anulada.")
    disponible = _entradas_disponibles({salida.orden_produccion_id}, prog_svc.indice_cartera())
    if disponible.get(salida.orden_produccion_id, CERO) < salida.kg:
        raise MezcladoError(f"El ID {salida.orden_produccion.numero} ya consumió parte de esa mezcla.")
    return MovimientoMezcla.objects.create(
        mezcla_id=salida.mezcla_id, tipo=Tipo.ANULACION, referencia=salida.referencia, kg=salida.kg,
        orden_produccion=salida.orden_produccion, anula=salida, usuario=usuario, observaciones=motivo,
    )
