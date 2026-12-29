"""Pasos de un trabajo, siempre por los servicios del sistema para que los módulos cuadren entre sí."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from apps.comercial.services.peso_service import calcular_pesos_detalle
from apps.inventario.models import Mezcla
from apps.inventario.services import mezclado_service as mezclado
from apps.inventario.services import tintas_service as tintas
from apps.produccion.models import OrdenProduccion, PlanProduccion, ProduccionOperacion
from apps.produccion.services import (
    bobinas_service as bobinas,
    cola_trabajo_service as cola,
    control_produccion_service as calidad,
    ejecucion_produccion_service as ejecucion,
    nota_nepa_service as nepas,
    programacion_service as prog,
    registro_service as registro,
    wip_service as wip,
)
from apps.produccion.services.jefe_produccion_service import aprobar_planificacion_jefe
from apps.produccion.demo.datos import MOTIVO_FIN
from apps.viabilidad.services.produccion_service import crear_ruta_produccion

EXT, FLEX, CONF, REF = "extrusion", "flexografia", "confeccion", "refilado"
AREA = {EXT: "Extrusión", FLEX: "Flexografía", CONF: "Confección", REF: "Refilado"}
LA_PAZ = ZoneInfo("America/La_Paz")
OPERADORES = ("Operador A", "Operador B", "Operador C", "Operador D")
# Lo demás se anota como «otro».
DESPERDICIO = {EXT: "color_malo", CONF: "recorte", REF: "recorte"}
CENTESIMA = Decimal("0.01")
KG_POR_BULTO = 40


class DemoError(Exception):
    """La carga no puede continuar; el mensaje se muestra a quien la ejecuta."""


def dec(valor) -> Decimal:
    return Decimal(str(valor)).quantize(CENTESIMA)


def exigir(resultado: dict, paso: str) -> dict:
    """Los servicios devuelven {"exito": False, "mensaje": …} en lugar de lanzar un error."""
    if not resultado.get("exito"):
        raise DemoError(f"{paso}: {resultado.get('mensaje')}")
    return resultado


def peso_unitario(version) -> Decimal | None:
    pesos = calcular_pesos_detalle(SimpleNamespace(producto_version=version), cantidad=1000)
    return Decimal(str(pesos["peso_unitario_kg"])) if pesos and pesos["peso_unitario_kg"] else None


@dataclass
class Trabajo:
    """Un ID de producción y lo que hace falta recordar de él entre un suceso y otro."""

    clave: str
    orden: OrdenProduccion
    version: object
    kg: Decimal
    peso: Decimal
    maquinas: dict[str, str]
    etapas: dict[str, int] = field(default_factory=dict)
    listo: dict[str, Decimal] = field(default_factory=dict)
    piezas: int = 0
    confeccionado: Decimal = Decimal(0)


class Planta:
    def __init__(self, usuario, reloj, areas: dict, equipos: dict):
        self.usuario, self.reloj, self.areas, self.equipos = usuario, reloj, areas, equipos
        self.planes: dict[str, PlanProduccion] = {}

    # ── Programación y mezcla ────────────────────────────────────────────────

    def linea(self, t: Trabajo, proceso: str, kg, fecha, posicion: int) -> dict:
        return {
            "orden_produccion": t.orden.id, "equipo": self.equipos[t.maquinas[proceso]].id,
            "cantidad_programada": dec(kg), "fecha_programada": fecha, "posicion": posicion,
        }

    def abrir_ruta(self, t: Trabajo) -> None:
        """La ruta toma la máquina del cronograma publicado."""
        ruta = exigir(crear_ruta_produccion(t.orden.id, self.usuario), f"{t.clave}, ruta")
        for operacion in ruta["operaciones_creadas"]:
            t.etapas[prog.normalizar(operacion["proceso"])] = operacion["operacion_id"]
        exigir(aprobar_planificacion_jefe(t.orden.id, self.usuario), f"{t.clave}, aprobación de la ruta")

    def habilitar(self, t: Trabajo, proceso: str, kg) -> None:
        cola.habilitar(self.planes[proceso], self.usuario, prog.jornada_operativa(),
                       [{"orden_produccion": t.orden.id, "kg": str(dec(kg))}])

    def elegir_mezcla(self, t: Trabajo, kg: Decimal) -> Mezcla:
        """La del color y la familia del producto con stock suficiente; si no hay, la más parecida."""
        familia = "ad" if t.version.material == "PEAD" else "bd"
        color = prog.normalizar(t.version.color_bolsa)
        saldos = mezclado.saldos_materias()

        def parecido(mezcla: Mezcla) -> tuple:
            palabras = prog.normalizar(mezcla.nombre).split()
            alcanza = all(
                saldos.get(c.materia_prima_id, Decimal(0)) >= kg * c.porcentaje / 100 for c in mezcla.componentes.all()
            )
            return (familia not in palabras, " ".join(palabras[1:-1]) != color, not set(color.split()) & set(palabras),
                    "cristal" not in palabras, not alcanza, mezcla.codigo)

        mezclas = Mezcla.objects.filter(activo=True).prefetch_related("componentes__materia_prima")
        if not mezclas:
            raise DemoError("El Excel de materias primas no trajo mezclas: hacen falta sus hojas de composiciones y componentes.")
        return min(mezclas, key=parecido)

    def programar_mezcla(self, t: Trabajo, kg, finalizar: bool = True) -> None:
        """Asigna la mezcla, programa sus preparadas y las finaliza."""
        kg = dec(kg)
        if not hasattr(t.orden, "mezcla_demo"):
            t.orden.mezcla_demo = self.elegir_mezcla(t, kg)
            mezclado.asignar_mezcla(self.usuario, t.orden, t.orden.mezcla_demo)
        mezcla, hoy = t.orden.mezcla_demo, prog.jornada_operativa()
        falta = next((g["kg_por_preparar"] for g in mezclado.necesidades(hoy)["mezclas"] if g["mezcla"].id == mezcla.id), Decimal(0))
        if not (falta := min(falta, kg)):
            return
        for orden in mezclado.crear_ordenes(self.usuario, hoy, [{"mezcla": mezcla, "kg": falta}]):
            for preparada in orden.preparadas.order_by("id"):
                if not finalizar:
                    continue
                for material in orden.materiales.all():
                    mezclado.alistar(preparada.id, material.id, True)
                self.reloj.pasar(8)
                mezclado.finalizar(self.usuario, preparada.id, min(preparada.kg_previstos + Decimal("0.400"), preparada.CAPACIDAD_KG), "")

    def entregar_mezcla(self, t: Trabajo, kg, recibir: bool = True) -> None:
        # Al ID puede quedarle mezcla recibida sin usar: el sistema solo deja entregar lo que falta.
        falta = next(i["kg_por_suministrar"] for i in mezclado.necesidades(prog.jornada_operativa())["ids"]
                     if i["orden_produccion"]["id"] == t.orden.id)
        salida = mezclado.registrar_salida(self.usuario, t.orden, min(dec(kg), falta))
        if recibir:
            self.reloj.pasar(5)
            mezclado.recibir_salida(self.usuario, salida.id, salida.kg, "")

    def abastecer(self, t: Trabajo, kg) -> None:
        self.habilitar(t, EXT, kg)
        self.programar_mezcla(t, kg)
        self.entregar_mezcla(t, kg)

    def devolver_mezcla(self, t: Trabajo, kg, motivo: str, recibir: bool = True) -> None:
        devolucion = mezclado.emitir_devolucion(self.usuario, t.orden, dec(kg), motivo)
        if recibir:
            self.reloj.pasar(10)
            mezclado.recibir_devolucion(self.usuario, devolucion.id, devolucion.kg, "")

    # ── Ejecución ────────────────────────────────────────────────────────────

    def iniciar(self, t: Trabajo, proceso: str) -> None:
        """Sin efecto si la etapa ya estaba en marcha desde la semana anterior."""
        if proceso in t.listo:
            return
        t.listo[proceso] = Decimal(0)
        exigir(ejecucion.iniciar_operacion(t.etapas[proceso], self.usuario), f"{t.clave}, inicio de {proceso}")

    def pieza(self, t: Trabajo, proceso: str, kg, scrap=0, conforme: bool = True, defecto: str = "", minutos: int = 90) -> None:
        """Registra una bobina, un paquete o un corte, con su pesaje."""
        kg, scrap = dec(kg), dec(scrap)
        t.piezas += 1
        ahora = self.reloj.ahora()
        comun = {
            "operadores": OPERADORES[t.piezas % len(OPERADORES)], "observaciones": "", "hora_fin": None,
            "hora_inicio": (ahora - timedelta(minutes=minutos)).astimezone(LA_PAZ).time().replace(second=0, microsecond=0),
            "scrap_kg": scrap, "scrap_tipo": DESPERDICIO.get(proceso, "merma_normal"),
            "scrap_motivo": "Arranque y ajuste" if scrap and proceso == FLEX else "",
        }
        entra = "" if proceso == EXT else self._bobina_que_entra(t, proceso)
        cono, forro = (Decimal(0), Decimal("0.30")) if proceso == CONF else (Decimal("1.20"), Decimal("0.15"))
        pesaje = {
            "peso_bruto": kg + cono + forro, "peso_cono": cono, "peso_forro": forro,
            "etiquetado": True, "conforme": conforme, "defecto": defecto,
        }
        if proceso == REF:
            mitad = dec(kg / 2)
            salidas = [
                {**pesaje, "peso_bruto": neto + cono + forro} for neto in (mitad, kg - mitad)
            ]
            registro.registrar_corte(t.etapas[REF], self.usuario, {**comun, "bobina": entra, "peso": kg + scrap, "salidas": salidas})
        else:
            unidades = self._unidades(t, kg) if proceso == CONF else None
            registro.registrar_pieza(t.etapas[proceso], self.usuario, {
                **comun, **pesaje, "unidades": unidades,
                "bobina_entrada": entra if proceso == FLEX else "",
                "peso_entrada": kg + scrap if proceso == FLEX else None, "metros": None,
            })
            if proceso == CONF:
                registro.registrar_bobina(t.etapas[CONF], self.usuario, {
                    **comun, "scrap_kg": None, "scrap_motivo": "", "bobina": entra, "peso": kg + scrap, "unidades": unidades,
                })
        t.listo[proceso] += kg if conforme else 0

    @staticmethod
    def _etapa(t: Trabajo, proceso: str) -> ProduccionOperacion:
        return ProduccionOperacion.objects.select_related("orden_ruta").get(id=t.etapas[proceso])

    def _bobina_que_entra(self, t: Trabajo, proceso: str) -> str:
        """La siguiente de las que llegaron. Si ya se usaron todas, se marca como un resto."""
        operacion = self._etapa(t, proceso)
        quedan = bobinas.sin_usar(operacion, bobinas.ubicar([t.orden.id]))
        return bobinas.numero(quedan[0]) if quedan else f"B-{t.piezas:02d}"

    @staticmethod
    def _bobinas_para(t: Trabajo, proceso: str, kg: Decimal) -> tuple[Decimal, list[int]]:
        """La primera y las que quepan con ella en `kg`, y lo que pesan juntas; sin bobinas, se entrega por kilos."""
        elegidas, total = [], Decimal(0)
        for pieza in bobinas.ubicar([t.orden.id]).get((t.etapas[proceso], None, False), []):
            if not elegidas or total + pieza.peso_neto <= kg:
                elegidas.append(pieza.id)
                total += pieza.peso_neto
        return (total, elegidas) if elegidas else (kg, [])

    @staticmethod
    def _unidades(t: Trabajo, kg: Decimal) -> int:
        """Bolsas del paquete. El redondeo se arrastra para que la suma de paquetes coincida con los kg."""
        antes = round(t.confeccionado / t.peso)
        t.confeccionado += kg
        return round(t.confeccionado / t.peso) - antes

    def finalizar(self, t: Trabajo, proceso: str, motivo: str = MOTIVO_FIN) -> None:
        exigir(ejecucion.finalizar_operacion(t.etapas[proceso], self.usuario, motivo), f"{t.clave}, fin de {proceso}")

    def calidad(self, t: Trabajo, proceso: str, aprobado: bool = True, observaciones: str = "") -> None:
        exigir(calidad.registrar_calidad_final(
            t.etapas[proceso], self.usuario, "aprobado" if aprobado else "rechazado", observaciones,
        ), f"{t.clave}, Calidad de {proceso}")

    def reabrir(self, t: Trabajo, proceso: str, motivo: str) -> None:
        exigir(ejecucion.reabrir_operacion(t.etapas[proceso], self.usuario, motivo), f"{t.clave}, reapertura de {proceso}")

    # ── Entregas: WIP y NEPA ─────────────────────────────────────────────────

    def entregar(self, t: Trabajo, proceso: str, kg=None, recibidos=None, diferencia: str = "", recibir: bool = True, **opciones):
        """Entrega a la etapa siguiente o a otra área. Sin `kg`, todo lo listo. Desde la última, con una NEPA.

        `diferencia` es el motivo de haber recibido menos; `opciones` pasan a wip_service.entregar.
        """
        kg = t.listo[proceso] if kg is None else dec(kg)
        if not opciones.get("destino") and wip.destino_de(self._etapa(t, proceso)) is None:
            return self.entregar_nepa([(t, kg)], proceso, recibir, **opciones)
        kg, opciones["bobinas"] = self._bobinas_para(t, proceso, kg)
        opciones.setdefault("bultos", max(round(kg / KG_POR_BULTO), 1))
        entrega = wip.entregar(self.usuario, t.etapas[proceso], kg, **opciones)
        t.listo[proceso] -= kg
        if recibir:
            self.reloj.pasar(15)
            wip.recibir(self.usuario, entrega.id, kg if recibidos is None else dec(recibidos), diferencia)
        return entrega

    def entregar_nepa(self, trabajos: list, proceso: str, recibir: bool = True, calidad_por: str = "", observaciones: str = ""):
        """Una nota con uno o más ID. `trabajos`: cada uno con sus kg; None es todo lo listo."""
        lineas = []
        for t, kg in trabajos:
            kg = t.listo[proceso] if kg is None else kg
            unidades, bultos = nepas.por_entregar(self._etapa(t, proceso))
            if unidades is None or kg != t.listo[proceso]:
                unidades = min(filter(None, (unidades, max(round(kg / t.peso), 1) if proceso == CONF else max(round(kg / KG_POR_BULTO), 1))))
                bultos = None
            lineas.append(nepas.Linea(t.etapas[proceso], kg, unidades, bultos or max(round(kg / KG_POR_BULTO), 1)))
            t.listo[proceso] -= kg
        nota = nepas.emitir(self.usuario, lineas, calidad_por, observaciones)
        if recibir:
            self.reloj.pasar(15)
            nepas.recibir(self.usuario, nota.id, "Operador de Almacenes")
        return nota

    def rechazar_nepa(self, t: Trabajo, proceso: str, nota, motivo: str) -> None:
        nepas.no_recibir(self.usuario, nota.id, motivo)
        t.listo[proceso] += sum(e.kg for e in nota.entregas.all())

    # ── Tintas ───────────────────────────────────────────────────────────────

    def pedir_tintas(self, t: Trabajo, colores: list, solvente, kg, hasta: str = "recibido") -> None:
        """Una cámara por color, con su solvente. `hasta`: pedido, entregado o recibido."""
        lineas = []
        for camara, tinta in enumerate(colores, start=1):
            lineas.append({"camara": camara, "articulo": tinta, "cantidad": dec(kg)})
            if solvente:
                lineas.append({"camara": camara, "articulo": solvente, "cantidad": dec(Decimal(str(kg)) / 4)})
        pedido = tintas.pedir(self.usuario, t.etapas[FLEX], lineas)
        cantidades = {linea.id: linea.pedida for linea in pedido.lineas.all()}
        if hasta != "pedido":
            self.reloj.pasar(20)
            tintas.entregar(self.usuario, pedido.id, cantidades)
        if hasta == "recibido":
            self.reloj.pasar(10)
            tintas.recibir(self.usuario, pedido.id, cantidades)

    def devolver_tinta(self, t: Trabajo, tinta, kg, motivo: str, recibir: bool = True) -> None:
        devolucion = tintas.devolver(self.usuario, t.etapas[FLEX], tinta, dec(kg), motivo)
        if recibir:
            self.reloj.pasar(15)
            tintas.recibir_devolucion(self.usuario, devolucion.id, devolucion.cantidad)
