"""
Registro por área: la hoja que llena el operador en Extrusión, Flexografía, Refilado y Confección.

Sigue las hojas en papel de la planta. Cada bobina o paquete se pesa por separado y crea un
resultado de producción, así que avances, cola, WIP y NEPA siguen saliendo de un solo sitio. El
scrap del renglón es una merma de la etapa. Una pieza no conforme cuenta como producida y además
como merma «producto no conforme», igual que en Ejecución.

En Confección las bobinas que entran y los paquetes que salen son dos listas independientes. En
Refilado cada corte une la bobina que entra con las que salen, y el scrap es la diferencia.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.produccion.models import (
    BobinaConfeccionada,
    CorteRefilado,
    InsumoFlexografia,
    LoteProduccion,
    MermaProduccion,
    ParadaMaquina,
    ProduccionOperacion,
    RegistroPieza,
)
from apps.produccion.serializers import InsumoFlexografiaSerializer
from apps.produccion.services import bobinas_service as ubicacion
from apps.produccion.services import ejecucion_consulta_service as ejecucion
from apps.produccion.services import ejecucion_produccion_service as acciones
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_service as wip
from apps.produccion.services.formato import cantidad_texto
from apps.produccion.services.pedidos_ids_service import _fase_key, _fuente_tecnica, es_unidad_kg
from apps.viabilidad.services.refilado_service import ancho_bobina

CERO = Decimal("0")
CENTESIMA = Decimal("0.01")
NO_CONFORME = MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME
MAX_CAMARAS = 6
# El reloj de la computadora de planta puede ir algo adelantado.
TOLERANCIA_RELOJ = timedelta(minutes=5)
# Dos pesajes de la misma bobina no dan exactamente lo mismo.
MARGEN_BALANZA = Decimal("0.01")
AREAS = ("extrusion", "flexografia", "refilado", "confeccion")
# La jornada va de 07:00 a 07:00; se parte en dos turnos de 12 horas.
FIN_TURNO_DIURNO = time(19, 0)

Turno = RegistroPieza.Turno


class RegistroError(ValueError):
    """Regla de negocio incumplida; el mensaje se muestra al usuario."""


def turno_de(momento: datetime) -> str:
    hora = timezone.localtime(momento, prog.ZONA_OPERATIVA).time()
    return Turno.DIURNO if prog.HORA_CORTE <= hora < FIN_TURNO_DIURNO else Turno.NOCTURNO


def _clave(operacion) -> str:
    return _fase_key(operacion.ruta_operacion.ruta_paso.nombre)


def _exige_unidades(clave: str, detalle) -> bool:
    """Confección cuenta unidades, salvo que el ID se venda por kilo."""
    return clave == "confeccion" and (detalle is None or (detalle.venta_por or "").lower() != "kilo")


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def _texto(valor) -> str:
    if valor is None or valor == "":
        return ""
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, Decimal):
        return f"{valor.normalize():f}".replace(".", ",")
    if isinstance(valor, (list, tuple)):
        return ", ".join(str(v) for v in valor if v)
    return str(valor)


def _instrucciones(orden, clave: str) -> list[dict]:
    """Parámetros de la OT que el operador necesita en su área; solo los que tienen dato."""
    if clave == "refilado":
        detalle = orden.pedido_detalle
        anchos = [("Ancho de la bobina", ancho_bobina(_fuente_tecnica(detalle))), ("Cortar a", detalle.ancho_corte)]
        return [{"label": label, "valor": f"{_texto(ancho)} cm"} for label, ancho in anchos if ancho is not None]
    p = getattr(orden, f"parametros_{clave}", None)
    if p is None:
        return []
    if clave == "extrusion":
        filas = [
            ("Material", p.material), ("Ancho", p.ancho_extrusion), ("Ancho desdoblado", p.ancho_desdoblado),
            ("Micraje", p.micraje), ("Metros", p.metros), ("Fuelle", p.fuelle), ("Tratado", p.tratado),
            ("Película", p.configuracion_pelicula), ("Núcleo", p.tipo_nucleo), ("Diámetro de núcleo", p.diametro_nucleo),
        ]
    elif clave == "flexografia":
        filas = [
            ("Colores", p.colores_impresion), ("Trabajo", p.get_tipo_trabajo_display()),
            ("Modalidad", p.get_modalidad_impresion_display()), ("Tratado", p.get_tipo_tratado_display()),
            ("Rodillo cara A", p.rodillo_cara_a), ("Rodillo cara B", p.rodillo_cara_b),
            ("LPI", p.lpi), ("BCM", p.bcm), ("Viscosidad", p.viscosidad), ("Observaciones", p.observaciones),
        ]
    else:
        filas = [
            ("Ancho", p.ancho_confeccion), ("Largo", p.largo_confeccion), ("Sello", p.tipo_sello),
            ("Troquel", p.tipo_troquel), ("N.º de troquel", p.numero_troquel), ("Asa", p.asa),
        ]
    return [{"label": label, "valor": _texto(valor)} for label, valor in filas if _texto(valor)]


def _kg(merma) -> str | None:
    return str(merma.cantidad) if merma else None


def _renglon_json(r) -> dict:
    return {
        "id": r.id,
        "operadores": r.operadores,
        "hora_inicio": r.hora_inicio,
        "hora_fin": r.hora_fin,
        "scrap_kg": _kg(r.scrap),
        "scrap_tipo": r.scrap.clasificacion if r.scrap else None,
        "scrap_motivo": r.scrap.observaciones if r.scrap else "",
        "observaciones": r.observaciones,
        "usuario": wip.nombre_usuario(r.usuario),
        "anulada": r.anulada_en is not None,
        "motivo_anulacion": r.motivo_anulacion,
    }


def _pieza_json(p: RegistroPieza) -> dict:
    return {
        **_renglon_json(p),
        "codigo": p.codigo,
        "numero": p.numero,
        "turno": p.get_turno_display(),
        "peso_bruto": str(p.peso_bruto),
        "peso_cono": str(p.peso_cono),
        "peso_forro": str(p.peso_forro),
        "peso_neto": str(p.peso_neto),
        "unidades": p.unidades,
        "etiquetado": p.etiquetado,
        "conforme": p.conforme,
        "defecto": p.defecto,
        "bobina_entrada": p.bobina_entrada,
        "peso_entrada": None if p.peso_entrada is None else str(p.peso_entrada),
        "metros": None if p.metros is None else str(p.metros),
    }


def _bobina_json(b: BobinaConfeccionada) -> dict:
    return {**_renglon_json(b), "bobina": b.bobina, "peso": None if b.peso is None else str(b.peso), "unidades": b.unidades}


def _corte_json(c: CorteRefilado) -> dict:
    piezas = sorted(c.piezas.all(), key=lambda p: p.id)
    return {**_renglon_json(c), "bobina": c.bobina, "peso": str(c.peso), "piezas": [_pieza_json(p) for p in piezas]}


def _aparte(operacion):
    """Desperdicio que no salió de un renglón de la hoja ni de Calidad."""
    renglones = [
        *operacion.piezas.values_list("scrap", "no_conforme"),
        *operacion.bobinas_confeccionadas.values_list("scrap"),
        *operacion.cortes.values_list("scrap"),
    ]
    de_renglon = {merma for fila in renglones for merma in fila if merma}
    return operacion.mermas.filter(control_calidad__isnull=True).exclude(id__in=de_renglon)


def _se_anula_desperdicio(operacion, merma: MermaProduccion) -> bool:
    """En una etapa terminada, solo lo que sobró y se anotó después: lo demás ya lo revisó Calidad."""
    if operacion.estado == ProduccionOperacion.Estado.COMPLETADA:
        return operacion.fecha_fin_real is not None and merma.created_at >= operacion.fecha_fin_real
    return operacion.estado == ProduccionOperacion.Estado.EN_PROCESO


def _desperdicio_json(operacion, m: MermaProduccion) -> dict:
    return {
        "id": m.id,
        "clasificacion": m.get_clasificacion_display() or "Desperdicio",
        "cantidad": prog._q(m.cantidad),
        "unidad": "kg" if es_unidad_kg(m.unidad_medida) else "unidades",
        "fecha": m.fecha_merma,
        "usuario": wip.nombre_usuario(m.usuario),
        "observaciones": m.observaciones,
        # Uno anulado queda en cero, con lo que decía en sus observaciones.
        "anulado": not m.cantidad,
        "se_anula": bool(m.cantidad) and _se_anula_desperdicio(operacion, m),
    }


def _insumos(operacion, orden) -> list[dict]:
    """Cámaras ya anotadas y, mientras la etapa siga abierta, las que prevé la OT y faltan."""
    filas = {i.camara: (i, True) for i in operacion.insumos_flexografia.all()}
    if operacion.estado != ProduccionOperacion.Estado.COMPLETADA or not filas:
        for i in camaras_de_la_ot(orden):
            filas.setdefault(i.camara, (i, False))
    return [{**InsumoFlexografiaSerializer(i).data, "guardada": guardada} for _, (i, guardada) in sorted(filas.items())]


def camaras_de_la_ot(orden) -> list[InsumoFlexografia]:
    """Cámaras que prevé la OT, sin guardar."""
    p = getattr(orden, "parametros_flexografia", None)
    if p is None:
        return []
    colores = [
        (c.color, "/".join(_texto(v) for v in (c.lpi, c.bcm) if v is not None), _texto(c.viscosidad))
        for c in p.detalles_color.all() if c.color
    ] or [(color, "", "") for color in p.colores_impresion if color]
    return [
        InsumoFlexografia(camara=n, color=color, lpi_bcm=lpi_bcm[:30], viscosidad=viscosidad)
        for n, (color, lpi_bcm, viscosidad) in enumerate(colores[:MAX_CAMARAS], start=1)
    ]


def _bobinas_disponibles(operacion) -> list[dict]:
    """
    Bobinas que llegaron a la etapa, para no volver a escribir su número y su peso.

    De un lugar que entregó por kilos no se sabe cuáles salieron: se ofrecen todas las suyas.
    """
    anterior = wip._anterior(operacion)
    if anterior is None:
        return []
    lugares = ubicacion.ubicar([operacion.orden_ruta.orden_produccion_id])
    ctx = prog.indice_cartera().get(operacion.orden_ruta.orden_produccion_id)
    saldo = wip.saldo_etapa(anterior, wip._anterior(anterior) is None, ctx.ratio_kg if ctx else None)
    kg_en = {(anterior.id, None, False): saldo.por_entregar}
    for etapa, sin_procesar in ((anterior, False), (operacion, True)):
        for paso in wip.pasos_de(etapa):
            if paso.sin_procesar == sin_procesar:
                kg_en[(etapa.id, paso.area.id, sin_procesar)] = paso.kg
    bobinas = list(lugares.get((operacion.id, None, True), []))
    for lugar, piezas in lugares.items():
        # Lo que está de paso y va hacia esta etapa: de la anterior, o suyo sin trabajar.
        hacia_aqui = lugar == (anterior.id, None, False) or (
            lugar[1] is not None and (lugar[0], lugar[2]) in ((anterior.id, False), (operacion.id, True))
        )
        if hacia_aqui and not ubicacion.identificables(piezas, kg_en.get(lugar, CERO)):
            bobinas += piezas
    usadas = ubicacion.usadas(operacion)
    return [
        {"bobina": numero, "peso": str(p.peso_neto), "usada": numero in usadas}
        for p in sorted(bobinas, key=lambda p: (p.numero, p.id)) for numero in [ubicacion.numero(p)]
    ]


def _parada_json(p: ParadaMaquina) -> dict:
    return {
        "id": p.id,
        "motivo": p.motivo,
        "inicio": p.inicio,
        "fin": p.fin,
        "minutos": int((p.fin - p.inicio).total_seconds() // 60) if p.fin else None,
        "usuario": wip.nombre_usuario(p.usuario),
    }


def _totales(clave: str, operacion, piezas, bobinas, cortes) -> dict:
    """Pie de la hoja. La diferencia es lo que entró y no aparece como producto ni como scrap."""
    neto = sum((p.peso_neto for p in piezas), CERO)
    scrap = sum(
        (m.cantidad for m in operacion.mermas.exclude(clasificacion=NO_CONFORME) if es_unidad_kg(m.unidad_medida)), CERO,
    )
    if clave == "confeccion":
        entrada = sum((b.peso or CERO for b in bobinas), CERO)
    elif clave == "flexografia":
        entrada = sum((p.peso_entrada or CERO for p in piezas), CERO)
    elif clave == "refilado":
        entrada = sum((c.peso for c in cortes), CERO)
    else:
        entrada = None
    return {
        "piezas": len(piezas),
        "kg_neto": prog._q(neto),
        "kg_no_conforme": prog._q(sum((p.peso_neto for p in piezas if not p.conforme), CERO)),
        "kg_scrap": prog._q(scrap),
        "kg_entrada": prog._q(entrada),
        "kg_diferencia": prog._q(entrada - neto - scrap) if entrada else None,
        "metros": prog._q(sum((p.metros or CERO for p in piezas), CERO)),
        "unidades": sum(p.unidades or 0 for p in piezas),
        "unidades_confeccionadas": sum(b.unidades for b in bobinas),
    }


def hoja(operacion_id: int, usuario) -> dict | None:
    """Hoja de trabajo de una etapa. None si no existe o no es de un área con registro."""
    operacion = (
        ProduccionOperacion.objects.filter(id=operacion_id)
        .select_related("orden_ruta", "ruta_operacion__ruta_paso").first()
    )
    if operacion is None or _clave(operacion) not in AREAS:
        return None
    datos = ejecucion.detalle(operacion.orden_ruta.orden_produccion_id, usuario)
    i = next((i for i, o in enumerate(datos["operaciones"]) if o["id"] == operacion_id), None) if datos else None
    if i is None:
        return None
    etapa = datos["operaciones"][i]
    orden = operacion.orden_ruta.orden_produccion
    piezas = list(operacion.piezas.select_related("usuario", "scrap"))
    vigentes = [p for p in piezas if p.anulada_en is None]
    ultima = vigentes[0] if vigentes else None
    clave = etapa["clave"]
    bobinas = list(operacion.bobinas_confeccionadas.select_related("usuario", "scrap"))
    bobinas_vigentes = [b for b in bobinas if b.anulada_en is None]
    cortes = list(operacion.cortes.select_related("usuario", "scrap").prefetch_related("piezas__usuario", "piezas__scrap"))
    ultimas = [r for r in (ultima, bobinas_vigentes[0] if bobinas_vigentes else None) if r]
    operadores = max(ultimas, key=lambda r: r.created_at).operadores if ultimas else ""
    fases = datos["fases"]
    return {
        "puede_gestionar": datos["puede_gestionar"],
        "puede_ejecutar": datos["puede_ejecutar"],
        "bloqueo": datos["bloqueo"],
        "ruta_aprobada": datos["paso"] not in ("crear_ruta", "aprobar"),
        "orden_produccion": datos["orden_produccion"],
        "pedido": datos["pedido"],
        "producto": datos["producto"],
        "objetivo": datos["objetivo"],
        "kg_objetivo": datos["kg_objetivo"],
        "fase": fases[i] if fases and i < len(fases) else None,
        "operacion": etapa,
        "exige_unidades": _exige_unidades(clave, orden.pedido_detalle),
        "instrucciones": _instrucciones(orden, clave),
        "bobinas_disponibles": _bobinas_disponibles(operacion),
        "insumos": _insumos(operacion, orden) if clave == "flexografia" else [],
        # Lo que se repite de un renglón a otro se propone con el último valor escrito.
        "sugerido": {
            "operadores": operadores,
            "hora_inicio": ultima.hora_fin if ultima else etapa["iniciada_en"],
            "hora_inicio_bobina": bobinas_vigentes[0].hora_fin if bobinas_vigentes else etapa["iniciada_en"],
            "peso_cono": str(ultima.peso_cono) if ultima else "",
            "peso_forro": str(ultima.peso_forro) if ultima else "",
            "unidades": ultima.unidades if ultima else None,
        },
        "totales": _totales(clave, operacion, vigentes, bobinas_vigentes, [c for c in cortes if c.anulada_en is None]),
        "piezas": [_pieza_json(p) for p in piezas],
        "bobinas": [_bobina_json(b) for b in bobinas],
        "cortes": [_corte_json(c) for c in cortes],
        "desperdicios": [_desperdicio_json(operacion, m) for m in _aparte(operacion).select_related("usuario").order_by("-id")],
        "paradas": [_parada_json(p) for p in operacion.paradas.select_related("usuario")],
    }


# ---------------------------------------------------------------------------
# Transacciones
# ---------------------------------------------------------------------------

def _bloquear_etapa(operacion_id: int, terminada: bool = False) -> ProduccionOperacion:
    """Mismo orden de bloqueo que Ejecución y WIP: primero la OT, después la etapa. `terminada`: también sirve si ya terminó."""
    if not ProduccionOperacion.objects.filter(id=operacion_id).exists():
        raise RegistroError("La etapa no existe.")
    wip._bloquear_orden(rutas__operaciones=operacion_id)
    operacion = (
        ProduccionOperacion.objects.select_for_update(of=("self",))
        .select_related("orden_ruta__orden_produccion", "ruta_operacion__ruta_paso").get(id=operacion_id)
    )
    if _clave(operacion) not in AREAS:
        raise RegistroError("Esta etapa no usa el registro por área.")
    Estado = ProduccionOperacion.Estado
    if operacion.estado != Estado.EN_PROCESO and not (terminada and operacion.estado == Estado.COMPLETADA):
        raise RegistroError("La etapa no está en proceso.")
    return operacion


def _exigir_no_repetido(filas, visto: int | None, que: str, **iguales) -> None:
    """Dos personas (o dos toques) que anotan lo mismo a la vez: el segundo se entera antes de duplicarlo."""
    if visto is None:
        return
    otro = filas.filter(id__gt=visto, anulada_en__isnull=True, **iguales).select_related("usuario").first()
    if otro:
        raise RegistroError(
            f"{wip.nombre_usuario(otro.usuario)} acaba de anotar {que} igual. Míralo en la lista: si este es otro, guárdalo de nuevo."
        )


def _siguiente_numero(operacion) -> tuple[int, str]:
    """Número y código (OT-00012-1-001) de la pieza. No reutiliza los de una pieza anulada."""
    base = f"{operacion.orden_ruta.orden_produccion.numero}-{operacion.numero_operacion}"
    n = operacion.lotes_produccion.count() + operacion.piezas.filter(anulada_en__isnull=False).count() + 1
    while (
        LoteProduccion.objects.filter(codigo=f"{base}-{n:03d}").exists()
        or RegistroPieza.objects.filter(codigo=f"{base}-{n:03d}").exists()
    ):
        n += 1
    return n, f"{base}-{n:03d}"


def _momento(hora: time, limite: datetime) -> datetime:
    """La última vez que fue esa hora antes de `limite`: así 23:50 a las 00:10 es de ayer."""
    local = timezone.localtime(limite, prog.ZONA_OPERATIVA)
    momento = datetime.combine(local.date(), hora, tzinfo=prog.ZONA_OPERATIVA)
    return momento if momento <= limite else momento - timedelta(days=1)


def _comun(operacion, usuario, datos: dict) -> dict:
    """Campos del renglón; anota su scrap como merma de la etapa."""
    if operacion.paradas.filter(fin__isnull=True).exists():
        raise RegistroError("La máquina figura detenida: reanúdela para registrar.")
    ahora = timezone.now()
    fin = _momento(datos["hora_fin"], ahora + TOLERANCIA_RELOJ) if datos["hora_fin"] else ahora
    scrap = None
    if datos["scrap_kg"]:
        scrap = MermaProduccion.objects.create(
            produccion_operacion=operacion, clasificacion=datos.get("scrap_tipo") or MermaProduccion.Clasificacion.MERMA_NORMAL,
            cantidad=datos["scrap_kg"], unidad_medida="kg", usuario=usuario, fecha_merma=fin,
            observaciones=datos["scrap_motivo"],
        )
    return {
        "produccion_operacion": operacion, "usuario": usuario, "scrap": scrap,
        "operadores": datos["operadores"], "observaciones": datos["observaciones"],
        "hora_inicio": _momento(datos["hora_inicio"], fin) if datos["hora_inicio"] else None, "hora_fin": fin,
    }


def _neto(datos: dict) -> Decimal:
    neto = (datos["peso_bruto"] - datos["peso_cono"] - datos["peso_forro"]).quantize(CENTESIMA, ROUND_HALF_UP)
    if neto <= 0:
        raise RegistroError("El peso bruto debe ser mayor que conos y forros juntos.")
    return neto


def _exigir_bobina_libre(operacion, bobina: str, peso: Decimal | None) -> None:
    """Una bobina se trabaja por partes si hace falta, pero sus partes no pesan más que ella."""
    def misma(otra: str) -> bool:
        return otra.strip().lstrip("0").casefold() == bobina.strip().lstrip("0").casefold()

    anotados = [
        *operacion.piezas.filter(anulada_en__isnull=True, corte__isnull=True).values_list("bobina_entrada", "peso_entrada"),
        *operacion.bobinas_confeccionadas.filter(anulada_en__isnull=True).values_list("bobina", "peso"),
        *operacion.cortes.filter(anulada_en__isnull=True).values_list("bobina", "peso"),
    ]
    pesos = [p for b, p in anotados if misma(b)]
    if not bobina.strip() or not pesos:
        return
    # En Confección los renglones sin peso son el saldo de la bobina; en las demás áreas, la bobina entera.
    es_saldo = _clave(operacion) == "confeccion"
    if es_saldo and peso is None:
        return
    total = sum((Decimal(b["peso"]) for b in _bobinas_disponibles(operacion) if misma(b["bobina"])), CERO)
    usado = sum((p or CERO for p in pesos), CERO)
    entera = not total or (None in pesos and not es_saldo)
    if not entera and peso is not None and usado + peso <= total * (1 + MARGEN_BALANZA):
        return
    detalle = f" con {cantidad_texto(usado)} kg" if usado else ""
    if not entera and usado < total:
        raise RegistroError(
            f"La bobina {bobina} ya se anotó{detalle} de los {cantidad_texto(total)} kg que pesaba: "
            f"escriba el peso de lo que falta, hasta {cantidad_texto(total - usado)} kg."
        )
    raise RegistroError(f"La bobina {bobina} ya se anotó{detalle}. Elija otra o, si fue un error, anule la anterior.")


@transaction.atomic
def registrar_pieza(operacion_id: int, usuario, datos: dict) -> RegistroPieza:
    operacion = _bloquear_etapa(operacion_id)
    clave = _clave(operacion)
    if clave == "refilado":
        raise RegistroError("En Refilado las bobinas se registran junto con la bobina que se cortó.")
    neto = _neto(datos)
    unidades = datos["unidades"] if clave == "confeccion" else None
    por_unidades = _exige_unidades(clave, operacion.orden_ruta.orden_produccion.pedido_detalle)
    if por_unidades and not unidades:
        raise RegistroError("Indique las bolsas del paquete.")
    _exigir_no_repetido(
        operacion.piezas, datos.get("visto"), "un paquete" if clave == "confeccion" else "una bobina", peso_neto=neto, unidades=unidades,
        **({"bobina_entrada": datos["bobina_entrada"]} if clave == "flexografia" else {}),
    )

    if clave == "flexografia":
        _exigir_bobina_libre(operacion, datos["bobina_entrada"], datos["peso_entrada"])
    entrada = {k: datos[k] for k in ("bobina_entrada", "peso_entrada", "metros")} if clave == "flexografia" else {}
    return _crear_pieza(
        operacion, usuario, datos, neto, {**_comun(operacion, usuario, datos), **entrada, "unidades": unidades}, por_unidades,
    )


def _crear_pieza(operacion, usuario, datos: dict, neto: Decimal, campos: dict, por_unidades: bool = False) -> RegistroPieza:
    """Suma la pieza a la producción de la etapa y guarda su pesaje. `campos`: los demás datos del renglón."""
    unidades = campos.get("unidades")
    numero, codigo = _siguiente_numero(operacion)
    r = acciones.registrar_produccion(
        produccion_operacion_id=operacion.id,
        usuario=usuario,
        cantidad=unidades if por_unidades else neto,
        unidad_medida="unidad" if por_unidades else "kg",
        codigo_lote=codigo,
        bobinas=[{"peso": neto}] if _clave(operacion) == "extrusion" else None,
        observaciones=campos["observaciones"],
        datos_resultado={"peso_obtenido": neto} if por_unidades else None,
    )
    if not r["exito"]:
        raise RegistroError(r["mensaje"])
    no_conforme = None
    if not datos["conforme"]:
        no_conforme = MermaProduccion.objects.create(
            produccion_operacion=operacion, clasificacion=NO_CONFORME, cantidad=neto, unidad_medida="kg",
            usuario=usuario, fecha_merma=campos["hora_fin"], observaciones=f"{codigo}: {datos['defecto']}",
        )
    return RegistroPieza.objects.create(
        **campos, **{k: datos[k] for k in ("peso_bruto", "peso_cono", "peso_forro", "etiquetado", "conforme", "defecto")},
        resultado_id=r["resultado_produccion"]["id"], no_conforme=no_conforme, numero=numero, codigo=codigo,
        turno=turno_de(campos["hora_fin"]), peso_neto=neto,
    )


@transaction.atomic
def registrar_corte(operacion_id: int, usuario, datos: dict) -> CorteRefilado:
    """Bobina que entra a Refilado y las que salen. Lo que falta para el peso de entrada es scrap."""
    operacion = _bloquear_etapa(operacion_id)
    if _clave(operacion) != "refilado":
        raise RegistroError("Los cortes solo se registran en Refilado.")
    netos = [_neto(salida) for salida in datos["salidas"]]
    scrap = datos["peso"].quantize(CENTESIMA, ROUND_HALF_UP) - sum(netos, CERO)
    if scrap < 0:
        raise RegistroError(f"Las bobinas que salen pesan {cantidad_texto(-scrap)} kg más que la que entró: revise los pesos.")
    _exigir_bobina_libre(operacion, datos["bobina"], datos["peso"])
    comun = _comun(operacion, usuario, {**datos, "scrap_kg": scrap})
    corte = CorteRefilado.objects.create(**comun, bobina=datos["bobina"], peso=datos["peso"])
    for salida, neto in zip(datos["salidas"], netos):
        _crear_pieza(operacion, usuario, salida, neto, {**comun, "scrap": None, "corte": corte, "bobina_entrada": corte.bobina})
    return corte


@transaction.atomic
def registrar_bobina(operacion_id: int, usuario, datos: dict) -> BobinaConfeccionada:
    operacion = _bloquear_etapa(operacion_id)
    if _clave(operacion) != "confeccion":
        raise RegistroError("Las bobinas confeccionadas solo se anotan en Confección.")
    _exigir_no_repetido(
        operacion.bobinas_confeccionadas, datos.get("visto"), "una bobina usada", bobina=datos["bobina"], peso=datos["peso"], unidades=datos["unidades"],
    )
    _exigir_bobina_libre(operacion, datos["bobina"], datos["peso"])
    return BobinaConfeccionada.objects.create(
        **_comun(operacion, usuario, datos), bobina=datos["bobina"], peso=datos["peso"], unidades=datos["unidades"],
    )


@transaction.atomic
def guardar_insumo(operacion_id: int, usuario, datos: dict) -> InsumoFlexografia:
    operacion = _bloquear_etapa(operacion_id)
    if _clave(operacion) != "flexografia":
        raise RegistroError("Las cámaras de impresión solo existen en Flexografía.")
    datos = dict(datos)
    actual = operacion.insumos_flexografia.filter(camara=datos["camara"]).first()
    for insumo in ("tinta", "solvente"):
        clave = f"{insumo}_vista"
        if clave not in datos:
            continue
        visto, ahora = datos.pop(clave), getattr(actual, f"{insumo}_inicial", None)
        if actual and visto != ahora:
            raise RegistroError(
                f"El peso inicial de {insumo} de la cámara {actual.camara} cambió mientras la llenabas: ahora es "
                f"{cantidad_texto(ahora or CERO)} kg. Revísala y guarda otra vez."
            )
    return InsumoFlexografia.objects.update_or_create(
        produccion_operacion=operacion, camara=datos.pop("camara"), defaults={**datos, "usuario": usuario},
    )[0]


def _anular(renglon, usuario, motivo: str, *campos: str) -> None:
    """Marca el renglón y borra lo que había sumado; lo escrito queda en el renglón."""
    borrar = [getattr(renglon, c) for c in ("scrap", *campos)]
    for campo in ("scrap", *campos):
        setattr(renglon, campo, None)
    renglon.anulada_en = timezone.now()
    renglon.anulada_por = usuario
    renglon.motivo_anulacion = motivo
    renglon.save(update_fields=["scrap", *campos, "anulada_en", "anulada_por", "motivo_anulacion"])
    for fila in borrar:
        if fila is not None:
            fila.delete()


def _vigente(filas, renglon_id: int):
    renglon = filas.select_for_update(of=("self",)).filter(id=renglon_id).first()
    if renglon is None:
        raise RegistroError("El registro no existe en esta etapa.")
    if renglon.anulada_en:
        raise RegistroError("El registro ya está anulado.")
    return renglon


@transaction.atomic
def anular_bobina(operacion_id: int, bobina_id: int, usuario, motivo: str) -> BobinaConfeccionada:
    bobina = _vigente(_bloquear_etapa(operacion_id).bobinas_confeccionadas, bobina_id)
    _anular(bobina, usuario, motivo)
    return bobina


@transaction.atomic
def anular_desperdicio(operacion_id: int, merma_id: int, usuario, motivo: str) -> MermaProduccion:
    """Deja en cero un desperdicio anotado aparte, para que no cuente y se siga viendo qué pasó."""
    operacion = _bloquear_etapa(operacion_id, terminada=True)
    merma = _aparte(operacion).select_for_update(of=("self",)).filter(id=merma_id).first()
    if merma is None:
        raise RegistroError("El desperdicio no existe en esta etapa o es de una bobina: anule la bobina.")
    if not _se_anula_desperdicio(operacion, merma):
        raise RegistroError("La etapa ya terminó: solo se anula lo que se anotó después de terminar.")
    if not merma.cantidad:
        raise RegistroError("El desperdicio ya está anulado.")
    unidad = "kg" if es_unidad_kg(merma.unidad_medida) else "unidades"
    nota = f"Eran {cantidad_texto(merma.cantidad)} {unidad}. Lo anuló {wip.nombre_usuario(usuario)}: {motivo}"
    merma.observaciones = f"{nota} · {merma.observaciones}" if merma.observaciones else nota
    merma.cantidad = CERO
    merma.save(update_fields=["cantidad", "observaciones", "updated_at"])
    return merma


def _exigir_sin_entregar(operacion, kg: Decimal) -> None:
    """No se quitan de la etapa kg que ya se entregaron."""
    ctx = prog.indice_cartera().get(operacion.orden_ruta.orden_produccion_id)
    disponible = wip.saldo_etapa(operacion, wip._anterior(operacion) is None, ctx.ratio_kg if ctx else None).por_entregar
    if disponible is None:
        raise RegistroError("Hay registros en unidades sin peso: no se puede comprobar si la pieza ya se entregó.")
    if kg > disponible:
        raise RegistroError(
            f"Solo quedan {cantidad_texto(disponible)} kg sin entregar en la etapa. Devuelva la entrega en WIP antes de anular."
        )


def _quitar_pieza(operacion, pieza: RegistroPieza, usuario, motivo: str) -> None:
    entrega = ubicacion.entrega_que_la_tiene(pieza)
    if entrega:
        raise RegistroError(f"{pieza.codigo} ya se entregó en {entrega.numero}. Devuelva la entrega en WIP antes de anular.")
    cantidad, lote = pieza.resultado.cantidad, pieza.resultado.lote
    _anular(pieza, usuario, motivo, "no_conforme", "resultado")
    lote.bobinas.all().delete()
    lote.delete()
    operacion.cantidad_producida -= cantidad
    operacion.save(update_fields=["cantidad_producida", "updated_at"])


@transaction.atomic
def anular_corte(operacion_id: int, corte_id: int, usuario, motivo: str) -> CorteRefilado:
    """Anula la bobina que entró con todas las que salieron de ella."""
    operacion = _bloquear_etapa(operacion_id)
    corte = _vigente(operacion.cortes, corte_id)
    piezas = list(corte.piezas.select_related("resultado__lote", "no_conforme"))
    conformes = sum((p.peso_neto for p in piezas if p.conforme), CERO)
    if conformes:
        _exigir_sin_entregar(operacion, conformes)
    for pieza in piezas:
        _quitar_pieza(operacion, pieza, usuario, motivo)
    _anular(corte, usuario, motivo)
    return corte


@transaction.atomic
def anular_pieza(operacion_id: int, pieza_id: int, usuario, motivo: str) -> RegistroPieza:
    """Quita la pieza de la producción. No se puede si sus kg ya salieron de la etapa."""
    operacion = _bloquear_etapa(operacion_id)
    pieza = _vigente(operacion.piezas, pieza_id)
    if pieza.corte_id:
        raise RegistroError("Esta bobina salió de un corte: anule el corte completo.")
    if pieza.conforme:
        _exigir_sin_entregar(operacion, pieza.peso_neto)
    _quitar_pieza(operacion, pieza, usuario, motivo)
    return pieza


@transaction.atomic
def detener(operacion_id: int, usuario, motivo: str) -> ParadaMaquina:
    operacion = _bloquear_etapa(operacion_id)
    if operacion.paradas.filter(fin__isnull=True).exists():
        raise RegistroError("La máquina ya figura detenida.")
    return ParadaMaquina.objects.create(produccion_operacion=operacion, motivo=motivo, usuario=usuario)


@transaction.atomic
def reanudar(operacion_id: int, usuario) -> ParadaMaquina:
    parada = _bloquear_etapa(operacion_id).paradas.filter(fin__isnull=True).first()
    if parada is None:
        raise RegistroError("La máquina no figura detenida.")
    parada.fin = timezone.now()
    parada.cerrada_por = usuario
    parada.save(update_fields=["fin", "cerrada_por"])
    return parada
