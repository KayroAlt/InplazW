"""
Materiales y mezclas: fórmulas, órdenes de preparada, ejecución y kardex.

Reglas (prototipo INCORE V0.52, confirmadas por el negocio):
- Tres niveles: material general («BD NEGRO C/REP»), composición (`Mezcla`, porcentajes que suman 100)
  y componentes (materias primas). El costo oficial del general sale de sus composiciones activas
  según su política: promedio, el más alto, el más bajo o el de la última preparada.
- Cada preparada (carga de la mezcladora) lleva como máximo 250 kg: 600 kg son 250 + 250 + 100.
- Solo se programa lo que falta: kg habilitados en la cola de Extrusión hasta la fecha,
  menos lo ya entregado, el saldo de la mezcla y las preparadas pendientes.
- Para finalizar una preparada, todos sus materiales deben estar alistados. Se pesa solo el
  total; la diferencia con lo previsto se guarda y no se clasifica como merma.
- Finalizar una preparada descuenta los kg previstos de cada materia prima: son los alistados, y los
  mismos con que se valoriza. Si no alcanza el stock no se detiene la preparada: el saldo queda negativo
  hasta registrar el ingreso o el conteo. No se registra lote de proveedor.
- Un ingreso con precio actualiza el costo de la materia prima por promedio ponderado.
- Una entrega sale del saldo al emitirse y queda en tránsito hasta que el Operador confirma los kg
  recibidos. Lo que falte se guarda como diferencia con su motivo y vuelve a contar como necesidad.
- El sobrante se devuelve con motivo; cuando Almacenes lo recibe vuelve al saldo de la mezcla,
  al costo con que se entregó a ese ID.
- Consumo real de un ID = recibido − devuelto.
- Extrusión no empieza un ID sin mezcla recibida y no registra más kg (producto más merma) que los
  recibidos. Recibir menos de lo enviado no la detiene: trabaja con lo que llegó.
- El costo por kg puede faltar: los importes que dependen de él quedan vacíos (None).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from apps.inventario.models import (
    DevolucionMezcla,
    MateriaPrima,
    MaterialGeneral,
    Mezcla,
    MezclaComponente,
    MezclaDeOrden,
    MovimientoMateria,
    MovimientoMezcla,
    OrdenMezclado,
    OrdenMezcladoMaterial,
    Preparada,
    RecepcionMezcla,
)
from apps.produccion.models import (
    HabilitacionJornada,
    MermaProduccion,
    OrdenProduccion,
    PlanProduccion,
    SecuenciaOrdenProduccion,
)
from apps.produccion.permisos import GRUPO_OPERADOR, puede_ejecutar, puede_gestionar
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


def puede_recibir(usuario) -> bool:
    """Confirma entregas en Extrusión. El Jefe, que las emite, no las confirma por su rol."""
    return bool(usuario and usuario.is_authenticated and (
        usuario.has_perm("produccion.change_produccionoperacion") or usuario.groups.filter(name=GRUPO_OPERADOR).exists()
    ))


def puede_recibir_devolucion(usuario) -> bool:
    return bool(usuario and usuario.is_authenticated and usuario.has_perm("inventario.recibir_devolucion_mezcla"))


def permisos(usuario) -> dict:
    return {
        "puede_gestionar": puede_gestionar(usuario),
        "puede_ver_costos": puede_ver_costos(usuario),
        "puede_cambiar_costos": puede_cambiar_costos(usuario),
        "puede_recibir": puede_recibir(usuario),
        "puede_devolver": puede_ejecutar(usuario),
        "puede_recibir_devolucion": puede_recibir_devolucion(usuario),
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


def texto_mensaje(valor: Decimal) -> str:
    """Cantidad para un mensaje: con coma y sin ceros de más."""
    return _pct(valor).replace(".", ",")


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


def saldos_materias(ids: Iterable[int] | None = None) -> dict[int, Decimal]:
    """Kg por materia prima. Las que nunca tuvieron movimientos no aparecen."""
    movimientos = MovimientoMateria.objects.order_by()
    if ids is not None:
        movimientos = movimientos.filter(materia_prima_id__in=ids)
    return {f["materia_prima_id"]: f["total"] for f in movimientos.values("materia_prima_id").annotate(total=Sum("kg"))}


def materias_comprometidas() -> dict[int, Decimal]:
    """Kg por materia prima que descontarán las preparadas pendientes."""
    kilos: dict[int, Decimal] = {}
    pendientes = Preparada.objects.filter(estado=Preparada.Estado.PENDIENTE).select_related("orden").prefetch_related("orden__materiales")
    for preparada in pendientes:
        for material, kg in _materiales_de(preparada):
            kilos[material.materia_prima_id] = kilos.get(material.materia_prima_id, CERO) + kg
    return kilos


def _materiales_de(preparada: Preparada) -> list[tuple[OrdenMezcladoMaterial, Decimal]]:
    materiales = list(preparada.orden.materiales.all())
    return list(zip(materiales, repartir(preparada.kg_previstos, [m.porcentaje for m in materiales])))


@transaction.atomic
def ingresar_materia(usuario, materia: MateriaPrima, kg: Decimal, costo: Decimal | None = None, observaciones: str = "") -> MovimientoMateria:
    if costo is not None and not puede_cambiar_costos(usuario):
        raise MezcladoError("Tu usuario no puede registrar precios. Guarda el ingreso sin precio.")
    materia = MateriaPrima.objects.select_for_update().get(pk=materia.pk)
    if costo is not None:
        previo = max(saldos_materias([materia.id]).get(materia.id, CERO), CERO)
        vigente = materia.costo_kg if previo and materia.costo_kg is not None else None
        ponderado = costo if vigente is None else (previo * vigente + kg * costo) / (previo + kg)
        cambiar_costo(materia, ponderado.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    return MovimientoMateria.objects.create(
        materia_prima=materia, tipo=MovimientoMateria.Tipo.INGRESO, kg=kg, costo_kg=costo,
        observaciones=observaciones, usuario=usuario,
    )


@transaction.atomic
def contar_materia(usuario, materia: MateriaPrima, contado: Decimal, motivo: str) -> MovimientoMateria:
    """Deja el saldo en lo contado físicamente. Sirve también para el saldo inicial."""
    materia = MateriaPrima.objects.select_for_update().get(pk=materia.pk)
    diferencia = contado - saldos_materias([materia.id]).get(materia.id, CERO)
    if not diferencia:
        raise MezcladoError("El saldo ya es ese.")
    return MovimientoMateria.objects.create(
        materia_prima=materia, tipo=MovimientoMateria.Tipo.AJUSTE, kg=diferencia, observaciones=motivo, usuario=usuario,
    )


def _descontar_materias(usuario, preparada: Preparada) -> None:
    materiales = _materiales_de(preparada)
    # Bloquea las materias para que un conteo simultáneo no calcule sobre un saldo viejo.
    list(MateriaPrima.objects.select_for_update().filter(pk__in=[m.materia_prima_id for m, _ in materiales]).order_by("id"))
    MovimientoMateria.objects.bulk_create(
        MovimientoMateria(materia_prima_id=m.materia_prima_id, tipo=MovimientoMateria.Tipo.CONSUMO, kg=-kg,
                          preparada=preparada, usuario=usuario)
        for m, kg in materiales if kg > 0
    )


# ---------------------------------------------------------------------------
# Materiales generales
# ---------------------------------------------------------------------------

def costo_composicion(componentes: Iterable[MezclaComponente]) -> Decimal | None:
    """Bs por kg con los costos vigentes. None si falta el costo de alguna materia prima."""
    componentes = list(componentes)
    if not componentes or any(c.materia_prima.costo_kg is None for c in componentes):
        return None
    return sum((c.porcentaje * c.materia_prima.costo_kg for c in componentes), CERO) / CIEN


def costos_generales(generales: Iterable[MaterialGeneral]) -> dict[int, dict[str, Decimal | None]]:
    """Costo de cada material general según cada política.

    Promedio, más alto y más bajo quedan vacíos mientras a una composición activa le falte costo:
    calcularlos con una parte daría un valor engañoso.
    """
    Politica = MaterialGeneral.Politica
    ultimas = (
        Preparada.objects.filter(estado=Preparada.Estado.FINALIZADA)
        .select_related("orden__mezcla").prefetch_related("orden__materiales")
        .order_by("orden__mezcla__general_id", "-finalizada_en", "-id").distinct("orden__mezcla__general_id")
    )
    ultimo = {}
    for p in ultimas:
        importe = importe_preparada(p)
        ultimo[p.orden.mezcla.general_id] = None if importe is None else importe / p.kg_previstos
    resultado = {}
    for general in generales:
        costos = [costo_composicion(m.componentes.all()) for m in general.mezclas.all() if m.activo]
        completos = bool(costos) and None not in costos
        resultado[general.id] = {
            Politica.PROMEDIO: sum(costos, CERO) / len(costos) if completos else None,
            Politica.MAXIMO: max(costos) if completos else None,
            Politica.MINIMO: min(costos) if completos else None,
            Politica.ULTIMO: ultimo.get(general.id),
        }
    return resultado


@transaction.atomic
def renombrar_general(general: MaterialGeneral, nombre: str) -> MaterialGeneral:
    """Cambia el nombre en todas sus composiciones. Las órdenes ya creadas conservan el suyo."""
    general = MaterialGeneral.objects.select_for_update().get(pk=general.pk)
    nombre = " ".join(nombre.split())
    if MaterialGeneral.objects.filter(nombre__iexact=nombre).exclude(pk=general.pk).exists():
        raise MezcladoError(f"Ya existe el material general {nombre}.")
    general.nombre = nombre
    general.save()
    general.mezclas.update(nombre=nombre)
    return general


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


def _codigo_mezcla() -> str:
    """El siguiente MZ-0001 libre: el Excel puede haber traído algunos."""
    while True:
        codigo = f"MZ-{_siguiente('mezcla'):04d}"
        if not Mezcla.objects.filter(codigo=codigo).exists():
            return codigo


@transaction.atomic
def guardar_mezcla(usuario, datos: dict, mezcla: Mezcla | None = None) -> Mezcla:
    if mezcla:
        mezcla = Mezcla.objects.select_for_update().get(pk=mezcla.pk)
    nombre = " ".join(datos.get("nombre", mezcla.nombre if mezcla else "").split())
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
    general, _ = MaterialGeneral.objects.get_or_create(nombre__iexact=nombre, defaults={"nombre": nombre})
    anterior = mezcla.general if mezcla else None
    if mezcla is None:
        mezcla = Mezcla.objects.create(
            codigo=datos.get("codigo") or _codigo_mezcla(), activo=datos.get("activo", True),
            general=general, nombre=general.nombre, creado_por=usuario,
        )
    else:
        mezcla.general, mezcla.nombre = general, general.nombre
        mezcla.activo = datos.get("activo", mezcla.activo)
        if filas is not None:
            mezcla.version += 1
        mezcla.save()
        if anterior != general and not anterior.mezclas.exists():
            anterior.delete()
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
    materiales = _materiales_de(preparada)
    if any(m.costo_kg is None for m, _ in materiales):
        return None
    return sum((kg * m.costo_kg for m, kg in materiales), CERO)


def movimientos_valorizados(mezcla_id: int | None = None) -> list[dict]:
    """Recorre el kardex en orden y calcula saldo e importe con costo promedio ponderado.

    Un ingreso sin costo deja el saldo sin importe hasta que se registre el costo
    o el saldo llegue a cero.
    """
    movimientos = MovimientoMezcla.objects.select_related(
        "mezcla", "preparada__orden", "orden_produccion", "usuario", "recepcion",
    ).prefetch_related("preparada__orden__materiales").order_by("id")
    if mezcla_id:
        movimientos = movimientos.filter(mezcla_id=mezcla_id)
    saldos: dict[int, tuple[Decimal, Decimal | None]] = {}
    importes: dict[int, Decimal | None] = {}
    entregas: dict[tuple[int, int], tuple[Decimal, Decimal | None]] = {}
    filas = []
    for m in movimientos:
        kg, bs = saldos.get(m.mezcla_id, (CERO, CERO))
        if m.tipo == Tipo.ENTRADA:
            importe = importe_preparada(m.preparada)
        elif m.tipo == Tipo.ANULACION:
            importe = importes.get(m.anula_id)
        elif m.tipo == Tipo.DEVOLUCION:
            kg_id, bs_id = entregas.get((m.orden_produccion_id, m.mezcla_id), (CERO, None))
            importe = None if bs_id is None or not kg_id else bs_id * m.kg / kg_id
        else:
            importe = None if bs is None or not kg else bs * m.kg / kg
        importes[m.id] = importe
        if m.tipo in (Tipo.SALIDA, Tipo.ANULACION):
            clave, sentido = (m.orden_produccion_id, m.mezcla_id), 1 if m.tipo == Tipo.SALIDA else -1
            kg_id, bs_id = entregas.get(clave, (CERO, CERO))
            kg_id += sentido * m.kg
            bs_id = CERO if kg_id <= 0 else None if bs_id is None or importe is None else bs_id + sentido * importe
            entregas[clave] = (kg_id, bs_id)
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

@dataclass
class FlujoId:
    """Mezcla que pasó por un ID. Lo devuelto cuenta desde que sale de Extrusión."""

    orden_produccion: object
    mezcla: Mezcla
    desde: datetime
    entregado: Decimal = CERO
    en_transito: Decimal = CERO
    recibido: Decimal = CERO
    devuelto: Decimal = CERO
    # Producción más merma registradas en Extrusión desde la primera entrega.
    registrado: Decimal = CERO

    @property
    def consumo_real(self) -> Decimal:
        return self.recibido - self.devuelto

    @property
    def en_area(self) -> Decimal:
        """Recibido que todavía se puede devolver."""
        return max(self.consumo_real - self.registrado, CERO)

    @property
    def abastecido(self) -> Decimal:
        """Lo que cubre necesidades: lo que está en el área más lo que va en camino."""
        return max(self.en_transito + self.consumo_real - self.registrado, CERO)


def flujo_por_id(orden_ids: Iterable[int], indice) -> dict[int, FlujoId]:
    orden_ids = set(orden_ids)
    flujos: dict[int, FlujoId] = {}
    salidas = MovimientoMezcla.objects.filter(
        tipo=Tipo.SALIDA, anulacion__isnull=True, orden_produccion_id__in=orden_ids,
    ).select_related("recepcion", "orden_produccion", "mezcla").order_by("id")
    for m in salidas:
        f = flujos.setdefault(m.orden_produccion_id, FlujoId(m.orden_produccion, m.mezcla, m.fecha))
        f.entregado += m.kg
        recepcion = getattr(m, "recepcion", None)
        if recepcion:
            f.recibido += recepcion.kg_recibidos
        else:
            f.en_transito += m.kg
    devueltos = (
        DevolucionMezcla.objects.filter(orden_produccion_id__in=flujos)
        .exclude(estado=DevolucionMezcla.Estado.ANULADA)
        .order_by().values("orden_produccion_id").annotate(total=Sum("kg"))
    )
    for d in devueltos:
        flujos[d["orden_produccion_id"]].devuelto = d["total"]
    for orden_id, kg in _registrado({i: f.desde for i, f in flujos.items()}, indice).items():
        flujos[orden_id].registrado = kg
    return flujos


def mezcla_para_iniciar(flujo: FlujoId | None) -> str | None:
    """Motivo por el que Extrusión no puede empezar el ID; None si tiene mezcla recibida."""
    if flujo and flujo.en_area > 0:
        return None
    if flujo and flujo.en_transito > 0:
        return f"Hay {texto_mensaje(flujo.en_transito)} kg de mezcla en camino: confirma la recepción antes de iniciar Extrusión."
    return "El ID no tiene mezcla recibida: Extrusión no puede iniciar."


def _bloquear_orden(orden_id: int) -> None:
    """La OT primero, como en Ejecución, Anotar producción y WIP: en otro orden dos personas se traban."""
    OrdenProduccion.objects.select_for_update().get(pk=orden_id)


def mezcla_disponible(orden_id: int, reaperturas: int = 0) -> Decimal | None:
    """Kg recibidos sin usar de un ID; negativo si ya se registró de más.

    `reaperturas`: veces que Calidad la devolvió a producción. Cada una permite rehacer hasta lo recibido.

    None si el ID nunca recibió mezcla: solo ocurre con los que ya estaban en marcha cuando
    empezó a exigirse la recepción, y esos siguen sin límite. Bloquea la mezcla del ID para
    que no se devuelva mientras se registra.
    """
    MezclaDeOrden.objects.select_for_update().filter(orden_produccion_id=orden_id).first()
    # Extrusión registra en kg: no hace falta el peso por unidad de la cartera.
    flujo = flujo_por_id({orden_id}, {}).get(orden_id)
    return flujo.consumo_real * (1 + reaperturas) - flujo.registrado if flujo and flujo.recibido > 0 else None


def faltantes_de_mezcla(orden_id: int) -> list[dict]:
    """Mezcla de un ID que se perdió por el camino: salió de un lado y no llegó entera al otro."""
    entregas = RecepcionMezcla.objects.filter(salida__orden_produccion=orden_id, kg_recibidos__lt=F("salida__kg"))
    devoluciones = DevolucionMezcla.objects.filter(
        orden_produccion=orden_id, estado=DevolucionMezcla.Estado.RECIBIDA, kg_recibidos__lt=F("kg"),
    )
    return [
        *({"kg": r.salida.kg - r.kg_recibidos, "referencia": r.salida.referencia, "destino": AREA_MEZCLA,
           "motivo": r.motivo_diferencia} for r in entregas.select_related("salida").order_by("id")),
        *({"kg": d.kg - d.kg_recibidos, "referencia": d.numero, "destino": "Almacenes", "motivo": d.nota_cierre}
          for d in devoluciones.order_by("id")),
    ]


def _registrado(desde: dict[int, datetime], indice) -> dict[int, Decimal]:
    """Producción más merma en kg de Extrusión por ID, desde la fecha de cada uno."""
    if not desde:
        return {}
    kilos = {i: CERO for i in desde}
    for r in cola_svc.resultados_por_maquina(set(desde), AREA_MEZCLA, min(desde.values()), timezone.now(), indice):
        if r["momento"] >= desde[r["orden_id"]]:
            kilos[r["orden_id"]] += r["kg"]
    mermas = (
        MermaProduccion.objects.filter(
            produccion_operacion__orden_ruta__orden_produccion_id__in=desde, created_at__gte=min(desde.values()),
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
            kilos[orden_id] += f["cantidad"]
    return kilos


def necesidades(fecha: date) -> dict:
    """Mezcla que falta para los trabajos habilitados en Extrusión hasta la fecha."""
    indice = prog_svc.indice_cartera()
    por_procesar: dict[int, Decimal] = {}
    maquinas: dict[int, set[str]] = {}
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
        todas = list(HabilitacionJornada.objects.filter(plan_produccion=plan).select_related("orden_produccion", "equipo"))
        hechos = cola_svc.kg_hechos(plan, todas, indice)
        for h in todas:
            ctx = indice.get(h.orden_produccion_id)
            if h.liberado_en or h.version != plan.version or h.jornada > fecha or (
                ctx and ctx.termino_en(plan.area_produccion.nombre)
            ):
                continue
            saldo = max(h.kg_habilitados - hechos[h.id], CERO)
            if saldo > prog_svc.TOLERANCIA:
                ordenes[h.orden_produccion_id] = h.orden_produccion
                por_procesar[h.orden_produccion_id] = por_procesar.get(h.orden_produccion_id, CERO) + saldo
                maquinas.setdefault(h.orden_produccion_id, set()).add(h.equipo.codigo)

    flujos = flujo_por_id(ordenes, indice)
    asignadas = {
        a.orden_produccion_id: a.mezcla
        for a in MezclaDeOrden.objects.filter(orden_produccion_id__in=ordenes)
        .select_related("mezcla").prefetch_related("mezcla__componentes__materia_prima")
    }
    saldos, pendientes = _saldos(), _pendientes()
    ids, grupos = [], {}
    for orden_id, orden in sorted(ordenes.items(), key=lambda par: par[1].numero):
        entrada = flujos[orden_id].abastecido if orden_id in flujos else CERO
        falta = max(por_procesar[orden_id] - entrada, CERO)
        mezcla = asignadas.get(orden_id)
        ids.append({
            **cola_svc._info_id(indice.get(orden_id), orden=orden),
            "maquinas": sorted(maquinas[orden_id]),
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
    _bloquear_orden(orden_produccion.id)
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
                f"{mezcla.codigo} · {mezcla.nombre}: {texto_mensaje(kg)} kg supera lo que falta preparar "
                f"para la cola de Extrusión ({texto_mensaje(faltante)} kg)."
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
    _descontar_materias(usuario, preparada)
    return preparada


@transaction.atomic
def corregir_peso(usuario, preparada_id: int, kg: Decimal, motivo: str) -> Preparada:
    """
    Corrige el peso de una carga terminada: cambia su ingreso en el kardex y, con él, la mezcla lista.

    El peso anterior, quién lo cambió y por qué quedan en las observaciones. Las materias primas no
    cambian: salieron según lo previsto. No se baja de lo que ya se entregó de esa mezcla.
    """
    preparada = Preparada.objects.select_for_update(of=("self",)).select_related("orden__mezcla").get(pk=preparada_id)
    if preparada.estado != Preparada.Estado.FINALIZADA:
        raise MezcladoError(f"La preparada {preparada.codigo} no está terminada.")
    if kg > Preparada.CAPACIDAD_KG:
        raise MezcladoError("El peso real no puede superar 250 kg por preparada.")
    if kg == preparada.kg_reales:
        raise MezcladoError("El peso ya es ese.")
    # Mismo candado que las entregas: el saldo no cambia mientras se comprueba.
    mezcla = Mezcla.objects.select_for_update().get(pk=preparada.orden.mezcla_id)
    entrada = preparada.movimiento
    saldo = libre = CERO
    for m in MovimientoMezcla.objects.filter(mezcla=mezcla).order_by("id"):
        saldo += -m.kg if m.tipo == Tipo.SALIDA else m.kg
        if m.id == entrada.id:
            libre = saldo
        elif m.id > entrada.id:
            libre = min(libre, saldo)
    if preparada.kg_reales - kg > libre:
        raise MezcladoError(
            f"De esa carga ya se entregó mezcla: no puede pesar menos de {texto_mensaje(preparada.kg_reales - libre)} kg."
        )
    nombre = (usuario.get_full_name() or usuario.username) if usuario else ""
    nota = f"Pesaba {texto_mensaje(preparada.kg_reales)} kg. Lo corrigió {nombre}: {motivo}"
    preparada.kg_reales = entrada.kg = kg
    preparada.observaciones = f"{nota} · {preparada.observaciones}"[:255] if preparada.observaciones else nota[:255]
    entrada.observaciones = preparada.observaciones
    preparada.save(update_fields=["kg_reales", "observaciones"])
    entrada.save(update_fields=["kg", "observaciones"])
    return preparada


# ---------------------------------------------------------------------------
# Entregas a Extrusión, devoluciones y consumo
# ---------------------------------------------------------------------------

@transaction.atomic
def registrar_salida(usuario, orden_produccion, kg: Decimal, observaciones: str = "") -> MovimientoMezcla:
    """Entrega mezcla del saldo a un ID, hasta lo que le falta para sus trabajos habilitados."""
    _bloquear_orden(orden_produccion.id)
    asignada = MezclaDeOrden.objects.filter(orden_produccion=orden_produccion).first()
    if asignada is None:
        raise MezcladoError(f"Elige primero la mezcla del ID {orden_produccion.numero}.")
    mezcla = Mezcla.objects.select_for_update().get(pk=asignada.mezcla_id)
    saldo = _saldos().get(mezcla.id, CERO)
    if kg > saldo:
        raise MezcladoError(f"Saldo insuficiente de {mezcla.nombre}: hay {texto_mensaje(saldo)} kg.")
    falta = next(
        (i["kg_por_suministrar"] for i in necesidades(prog_svc.jornada_operativa())["ids"]
         if i["orden_produccion"]["id"] == orden_produccion.id), CERO,
    )
    if kg > falta:
        raise MezcladoError(
            f"El ID {orden_produccion.numero} necesita {texto_mensaje(falta)} kg según la cola de Extrusión de hoy."
        )
    return MovimientoMezcla.objects.create(
        mezcla=mezcla, tipo=Tipo.SALIDA, referencia=f"SAL-{_siguiente('salida_mezcla'):05d}", kg=kg,
        orden_produccion=orden_produccion, usuario=usuario, observaciones=observaciones,
    )


@transaction.atomic
def anular_salida(usuario, movimiento_id: int, motivo: str) -> MovimientoMezcla:
    """Devuelve al saldo una salida mal registrada, si Extrusión aún no consumió esa mezcla."""
    _bloquear_orden(MovimientoMezcla.objects.values_list("orden_produccion_id", flat=True).get(pk=movimiento_id))
    salida = MovimientoMezcla.objects.select_for_update(of=("self",)).select_related("orden_produccion").get(pk=movimiento_id)
    if salida.tipo != Tipo.SALIDA:
        raise MezcladoError("Solo se anulan salidas.")
    if MovimientoMezcla.objects.filter(anula=salida).exists():
        raise MezcladoError("Esa salida ya está anulada.")
    if RecepcionMezcla.objects.filter(salida=salida).exists():
        raise MezcladoError("Extrusión ya recibió esa salida. Lo que sobre se registra como devolución.")
    flujo = flujo_por_id({salida.orden_produccion_id}, prog_svc.indice_cartera())[salida.orden_produccion_id]
    if flujo.abastecido < salida.kg:
        raise MezcladoError(f"El ID {salida.orden_produccion.numero} ya consumió parte de esa mezcla.")
    return MovimientoMezcla.objects.create(
        mezcla_id=salida.mezcla_id, tipo=Tipo.ANULACION, referencia=salida.referencia, kg=salida.kg,
        orden_produccion=salida.orden_produccion, anula=salida, usuario=usuario, observaciones=motivo,
    )


def _validar_recepcion(enviado: Decimal, recibido: Decimal, motivo: str) -> None:
    if recibido > enviado:
        raise MezcladoError(f"No se puede recibir más de lo enviado ({texto_mensaje(enviado)} kg).")
    if recibido < enviado and not motivo:
        raise MezcladoError("Indica el motivo de la diferencia.")


@transaction.atomic
def recibir_salida(usuario, movimiento_id: int, kg: Decimal, motivo: str = "") -> RecepcionMezcla:
    """Extrusión confirma los kg que llegaron. No depende de que el ID siga en la cola."""
    salida = MovimientoMezcla.objects.select_for_update().get(pk=movimiento_id)
    if salida.tipo != Tipo.SALIDA:
        raise MezcladoError("Solo se reciben salidas a un ID.")
    if MovimientoMezcla.objects.filter(anula=salida).exists():
        raise MezcladoError("Esa salida está anulada.")
    if RecepcionMezcla.objects.filter(salida=salida).exists():
        raise MezcladoError("Esa salida ya fue recibida.")
    _validar_recepcion(salida.kg, kg, motivo)
    return RecepcionMezcla.objects.create(
        salida=salida, kg_recibidos=kg, motivo_diferencia=motivo if kg < salida.kg else "", recibido_por=usuario,
    )


@transaction.atomic
def emitir_devolucion(usuario, orden_produccion, kg: Decimal, motivo: str) -> DevolucionMezcla:
    """Extrusión devuelve mezcla recibida y no consumida."""
    _bloquear_orden(orden_produccion.id)
    MezclaDeOrden.objects.select_for_update().filter(orden_produccion=orden_produccion).first()
    flujo = flujo_por_id({orden_produccion.id}, prog_svc.indice_cartera()).get(orden_produccion.id)
    disponible = flujo.en_area if flujo else CERO
    if kg > disponible:
        raise MezcladoError(f"El ID {orden_produccion.numero} tiene {texto_mensaje(disponible)} kg recibidos sin consumir.")
    return DevolucionMezcla.objects.create(
        numero=f"DEV-{_siguiente('devolucion_mezcla'):05d}", orden_produccion=orden_produccion, mezcla=flujo.mezcla,
        kg=kg, motivo=motivo, emitida_por=usuario,
    )


def _cerrar_devolucion(usuario, devolucion_id: int, estado: str, nota: str, kg: Decimal | None = None) -> DevolucionMezcla:
    devolucion = DevolucionMezcla.objects.select_for_update().get(pk=devolucion_id)
    if devolucion.estado != DevolucionMezcla.Estado.PENDIENTE:
        raise MezcladoError(f"La devolución {devolucion.numero} ya está {devolucion.get_estado_display().lower()}.")
    if kg is not None:
        _validar_recepcion(devolucion.kg, kg, nota)
    devolucion.estado, devolucion.kg_recibidos, devolucion.nota_cierre = estado, kg, nota
    devolucion.cerrada_por, devolucion.cerrada_en = usuario, timezone.now()
    devolucion.save()
    return devolucion


@transaction.atomic
def recibir_devolucion(usuario, devolucion_id: int, kg: Decimal, nota: str = "") -> DevolucionMezcla:
    """Almacenes confirma lo que llegó; esos kg vuelven al saldo de la mezcla."""
    devolucion = _cerrar_devolucion(usuario, devolucion_id, DevolucionMezcla.Estado.RECIBIDA, nota, kg)
    if kg > 0:
        MovimientoMezcla.objects.create(
            mezcla_id=devolucion.mezcla_id, tipo=Tipo.DEVOLUCION, referencia=devolucion.numero, kg=kg,
            orden_produccion_id=devolucion.orden_produccion_id, devolucion=devolucion, usuario=usuario,
            observaciones=devolucion.motivo,
        )
    return devolucion


@transaction.atomic
def anular_devolucion(usuario, devolucion_id: int, motivo: str) -> DevolucionMezcla:
    """La mezcla se queda en Extrusión."""
    return _cerrar_devolucion(usuario, devolucion_id, DevolucionMezcla.Estado.ANULADA, motivo)
