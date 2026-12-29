"""Pruebas del WIP fuera de la ruta (cualquier área, con motivo) y del kardex por área."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.utils import timezone

from apps.produccion.models import EntregaProduccion, ResultadoProduccion
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_consulta_service as consulta
from apps.produccion.services.pedidos_ids_service import obtener_cartera_pedidos_ids
from apps.produccion.test_ejecucion import API
from apps.produccion.test_wip import WipBase
from apps.recursos.models import AreaProduccion


class FueraDeRutaBase(WipBase):
    """OT-1 va de Extrusión a Confección; Refilado no está en su ruta."""

    def setUp(self):
        super().setUp()
        self.refilado = AreaProduccion.objects.get(nombre="Refilado")

    def mover(self, kg, operacion=None, codigo=201, **datos):
        r = self.wip("entregar", {"operacion": (operacion or self.extrusion).id, "kg": str(kg), **datos})
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data["entrega"] if codigo == 201 else r.data["mensaje"]

    def recibir(self, entrega, kg, motivo=""):
        r = self.wip(f"{entrega}/recibir", {"kg": str(kg), "motivo": motivo})
        self.assertEqual(r.status_code, 200, r.data)

    def a_refilado(self, kg, operacion=None, **datos):
        entrega = self.mover(kg, operacion, destino=self.refilado.id, motivo="Bobina mal enrollada", **datos)
        self.recibir(entrega, kg)
        return entrega

    def desde_refilado(self, kg, operacion=None, codigo=201, **datos):
        return self.mover(kg, operacion, codigo, area_origen=self.refilado.id, **{"calidad_por": "Ana", **datos})

    def merma(self, kg, operacion=None, codigo=201, sin_procesar=False):
        r = self.wip("merma-de-paso", {
            "operacion": (operacion or self.extrusion).id, "area_origen": self.refilado.id, "kg": str(kg),
            "motivo": "Corte de orillas", "sin_procesar": sin_procesar,
        })
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data["mensaje"]

    def confeccionar(self, kg):
        r = self.accion(self.confeccion, "registrar-produccion", {"cantidad": "10", "unidad_medida": "unidad", "peso_kg": str(kg)})
        self.assertEqual(r.status_code, 200, r.data)

    def avances(self):
        return [f["avance"] for f in self.fases()[0]["fases"]]

    def material(self, i):
        return self.ver()["operaciones"][i]["wip"]


class RefiladoNoPlanificadoTests(FueraDeRutaBase):
    def test_extrusion_refilado_confeccion(self):
        self.extruir(self.extrusion, 80)
        avances = self.avances()
        self.assertEqual([d["nombre"] for d in self.lista()["listos"][0]["destinos"]], ["Refilado"])
        self.assertIn("Indique por qué va a Refilado", self.mover(50, destino=self.refilado.id, codigo=400))
        # Mover una bobina para corregirla no pide el visto bueno de Calidad.
        entrega = self.mover(50, destino=self.refilado.id, motivo="Bobina mal enrollada")
        fila = self.lista()["en_transito"][0]
        self.assertEqual((fila["numero"], fila["origen"], fila["destino"], fila["motivo_desvio"], fila["es_nepa"]),
                         ("WIP-00001", "Extrusión", "Refilado", "Bobina mal enrollada", False))
        self.assertEqual(self.lista()["de_paso"], [])
        self.recibir(entrega, 50)
        fila = self.lista()["de_paso"][0]
        self.assertEqual((fila["origen"], fila["destino"], fila["kg"], fila["motivo"]),
                         ("Refilado", "Confección", "50.00", "Bobina mal enrollada"))
        # Confección todavía no recibió nada y Extrusión no lo puede volver a entregar.
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 400)
        self.assertEqual(self.lista()["listos"][0]["kg"], "30.00")

        # Sale a Confección con 2 kg de merma; avanzar en la ruta sí pide a Calidad.
        self.assertIn("visto bueno", self.desde_refilado(48, codigo=400, calidad_por=""))
        self.assertIn("Solo hay 50,00 kg", self.desde_refilado(49, codigo=400, kg_merma="2"))
        self.recibir(self.desde_refilado(48, kg_merma="2"), 48)
        self.assertEqual(self.lista()["de_paso"], [])
        self.assertEqual(self.material(1)["recibido"], "48.00")
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 200)
        # La producción de Extrusión y el avance del pedido no cambian por el paso extra.
        self.assertEqual(self.avances(), avances)
        merma = EntregaProduccion.objects.get(estado="baja")
        self.assertEqual((merma.kg, merma.motivo_desvio, merma.es_nepa), (Decimal("2.00"), "Desperdicio al pasar por Refilado", False))
        for tipo, total in (("areas", 3), ("nepa", 0)):
            self.assertEqual(self.op.get(f"{API}wip/movimientos/?tipo={tipo}").data["total"], total)
        self.assertEqual(self.op.get(f"{API}wip/movimientos/?estado=baja").data["total"], 1)

    def test_material_sin_procesar_va_y_vuelve(self):
        self.extruir(self.extrusion, 100)
        self.pasar(self.extrusion, 100)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(30)
        otros = [o for o in self.lista()["otros"] if o["sin_procesar"]]
        self.assertEqual([(o["origen"], o["kg"], [d["nombre"] for d in o["destinos"]]) for o in otros],
                         [("Confección", "70.00", ["Extrusión", "Refilado"])])
        self.assertIn("Elija el área", self.mover(10, self.confeccion, 400, sin_procesar=True))
        self.assertIn("Solo hay 70,00", self.mover(71, self.confeccion, 400, sin_procesar=True, destino=self.refilado.id, motivo="x"))
        self.a_refilado(40, self.confeccion, sin_procesar=True)
        self.assertEqual((self.material(1)["por_procesar"], self.material(1)["recibido"]), ("30.00", "100.00"))
        # Lo que está en Refilado no lo puede trabajar: lo anotado se compara contra 60.
        self.assertEqual((self.material(0)["material"], self.material(1)["material"]), (None, "60.00"))
        self.assertEqual(self.lista()["de_paso"][0]["destino"], "Confección")
        entrega = self.desde_refilado(38, self.confeccion, sin_procesar=True)
        self.assertEqual([e["destino"] for e in self.lista()["en_transito"]], ["Confección"])
        self.recibir(entrega, 38)
        # Volver no cuenta como material nuevo.
        self.assertEqual((self.material(1)["por_procesar"], self.material(1)["recibido"]), ("68.00", "100.00"))
        self.merma(2, self.confeccion, sin_procesar=True)
        self.assertEqual(self.lista()["de_paso"], [])

    def test_vuelve_a_la_etapa_que_lo_produjo(self):
        self.extruir(self.extrusion, 80)
        self.a_refilado(80)
        area = self.areas["Extrusión"]
        self.assertIn("Indique por qué", self.desde_refilado(80, codigo=400, destino=area.id))
        self.recibir(self.desde_refilado(80, destino=area.id, motivo="No hacía falta"), 80)
        self.assertEqual((self.lista()["listos"][0]["kg"], self.material(0)["entregado"]), ("80.00", "0.00"))
        self.pasar(self.extrusion, 80)
        self.assertEqual(self.material(1)["recibido"], "80.00")

    def test_no_se_cierra_confeccion_con_material_de_paso(self):
        self.extruir(self.extrusion, 100)
        self.pasar(self.extrusion, 60)
        self.a_refilado(40)
        self.finalizar(self.extrusion)
        self.aprobar(self.extrusion)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(60)
        r = self.accion(self.confeccion, "finalizar", {"motivo": "x"})
        self.assertIn("de paso en Refilado", r.data["mensaje"])
        self.assertIn("Solo hay 40,00 kg", self.merma(41, codigo=400))
        self.assertIn("40,00 kg de merma en Refilado", self.merma(40))
        self.finalizar(self.confeccion)

    def test_rechazos_y_datos_no_validos(self):
        self.extruir(self.extrusion, 80)
        almacenes = AreaProduccion.objects.create(nombre="Almacenes")
        self.assertIn("ya está en Extrusión", self.mover(10, destino=self.areas["Extrusión"].id, motivo="x", codigo=400))
        for destino in (almacenes.id, 999999):
            self.assertIn("no recibe material por WIP", self.mover(10, destino=destino, motivo="x", codigo=400))
        self.assertIn("se registra en Ejecución", self.mover(10, kg_merma="1", calidad_por="Ana", codigo=400))
        self.assertIn("Solo hay 0,00", self.desde_refilado(10, codigo=400))
        # Elegir a mano lo que ya indica la ruta es una entrega normal.
        entrega = self.mover(10, destino=self.areas["Confección"].id, calidad_por="Ana")
        self.assertEqual(EntregaProduccion.objects.get(id=entrega).operacion_destino, self.confeccion)
        # Devuelta en tránsito, regresa al área de donde salió.
        self.a_refilado(20)
        entrega = self.desde_refilado(20)
        r = self.wip(f"{entrega}/devolver", {"motivo": "Sigue mal"})
        self.assertIn("vuelven a Refilado", r.data["mensaje"])
        self.assertEqual(self.lista()["de_paso"][0]["kg"], "20.00")
        ajeno = self.cliente(self.otro)
        datos = {"operacion": self.extrusion.id, "area_origen": self.refilado.id, "kg": "1", "motivo": "x"}
        self.assertEqual(self.wip("merma-de-paso", datos, ajeno).status_code, 403)

    def test_evaluacion_no_cuenta_dos_veces_el_mismo_material(self):
        self.extruir(self.extrusion, 100)
        self.a_refilado(100)
        self.recibir(self.desde_refilado(40, destino=self.areas["Extrusión"].id, motivo="Quedó bien"), 40)
        self.recibir(self.desde_refilado(60), 60)
        _, fin = prog.ventana_semana(prog.semana_de(prog.jornada_operativa())[0])
        inicio = fin - timedelta(days=7)
        self.assertEqual(prog.kg_salidos([self.orden.id], "Extrusión", fin)[self.orden.id], 60)
        self.recibir(self.mover(60, self.confeccion, sin_procesar=True, destino=self.refilado.id, motivo="x"), 60)
        self.recibir(self.desde_refilado(50, self.confeccion, sin_procesar=True), 50)
        self.merma(10, self.confeccion, sin_procesar=True)

        def en_confeccion(*ventana):
            return prog.material_en_area([self.orden.id], "Confección", *ventana)[self.orden.id]

        self.assertEqual(en_confeccion(inicio, fin).ingresos, 60)
        self.assertEqual(en_confeccion(fin, fin + timedelta(days=7)).inicial, 50)
        self.assertEqual(prog.kg_salidos([self.orden.id], "Confección", fin)[self.orden.id], 0)


class NepaDesdeOtraAreaTests(FueraDeRutaBase):
    def setUp(self):
        super().setUp()
        self.extruir(self.extrusion, 200)
        self.finalizar(self.extrusion)
        self.aprobar(self.extrusion)
        self.pasar(self.extrusion, 200)
        self.accion(self.confeccion, "iniciar")
        r = self.accion(self.confeccion, "registrar-produccion", {"cantidad": "10000", "unidad_medida": "unidad"})
        self.assertEqual(r.status_code, 200, r.data)
        self.finalizar(self.confeccion)
        self.aprobar(self.confeccion)

    def finalizado(self):
        return obtener_cartera_pedidos_ids({})["results"][0]["indicadores"]["finalizado"]

    def test_el_id_no_termina_hasta_que_almacenes_recibe_lo_que_esta_de_paso(self):
        # Lo que sale para otra área se mueve antes: un ID terminado se entrega completo.
        otros = self.lista()["otros"]
        self.assertEqual([(o["origen"], o["kg"], o["destino"]) for o in otros], [("Confección", "200.00", "")])
        self.a_refilado(50, self.confeccion)
        self.recibir_nota(self.emitir((self.confeccion, 150, 7500, 6)).data["nota"])
        self.assertEqual((self.finalizado(), self.ver()["paso"]), (False, "entregar"))
        fila = self.op.get(f"{API}wip/nepa/").data["listos"]
        self.assertEqual([(f["origen"], f["destino"], f["kg"]) for f in fila], [("Refilado", "Almacenes", "50.00")])
        desde_refilado = lambda kg: self.emitir((self.confeccion, kg, kg * 50, 1, self.refilado.id))
        self.assertIn("50,00 kg sin entregar. Se entrega completo", desde_refilado(45).data["mensaje"])
        nota = desde_refilado(50).data["nota"]
        self.assertEqual((self.finalizado(), self.ver()["paso"]), (False, "recibir"))
        fila = self.op.get(f"{API}wip/nepa/").data["en_transito"][0]
        self.assertEqual((fila["numero"], fila["origen"], fila["lineas"][0]["destino"]), ("NEPA-00002", "Refilado", "Almacenes"))
        self.assertEqual(self.lista()["en_transito"], [])
        # Lo que faltó en una nota anterior vuelve al área de donde salió.
        entrega = self.diferencia_anterior(nota, 45, "Faltó un paquete")
        r = self.wip(f"{entrega}/aclarar", {"resultado": "retornada", "nota": "Quedó en la mesa"})
        self.assertIn("vuelven a Refilado", r.data["mensaje"])
        self.assertFalse(self.finalizado())
        self.recibir_nota(desde_refilado(5).data["nota"])
        self.assertEqual((self.finalizado(), self.ver()["paso"], self.avances()), (True, "completada", [100.0, 100.0, 100.0]))


class KardexPorAreaTests(FueraDeRutaBase):
    def area(self, nombre, codigo=200, **filtros):
        area = AreaProduccion.objects.get(nombre=nombre)
        r = self.op.get(f"{API}wip/kardex-area/", {"area": area.id, **filtros})
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def totales(self, datos):
        return tuple(datos[k] for k in ("inicial", "entradas", "salidas", "saldo"))

    def test_cada_area_como_un_almacen(self):
        self.extruir(self.extrusion, 100)
        self.a_refilado(50)
        self.recibir(self.desde_refilado(48, kg_merma="2"), 48)
        extrusion, refilado, confeccion = (self.area(n) for n in ("Extrusión", "Refilado", "Confección"))
        self.assertEqual([a["nombre"] for a in extrusion["areas"]], ["Extrusión", "Refilado", "Confección"])
        self.assertEqual(self.totales(extrusion), ("0.00", "100.00", "50.00", "50.00"))
        self.assertEqual(self.totales(refilado), ("0.00", "50.00", "50.00", "0.00"))
        self.assertEqual(self.totales(confeccion), ("0.00", "48.00", "0.00", "48.00"))
        self.assertEqual([(l["tipo"], l["entrada"], l["salida"], l["saldo"]) for l in refilado["lineas"]], [
            ("Recepción", "50.00", None, "50.00"), ("Desperdicio", None, "2.00", "48.00"), ("Entrega", None, "48.00", "0.00"),
        ])
        self.assertEqual(refilado["lineas"][0]["nota"], "Bobina mal enrollada")
        fila = confeccion["ids"][0]
        self.assertEqual((fila["orden_produccion"]["numero"], fila["cliente"], fila["saldo"]), ("OT-1", "Cliente Andino", "48.00"))
        # El kardex del ID muestra el paso extra aparte de su ruta y cuadra con el del área.
        kardex = self.op.get(f"{API}wip/kardex/{self.orden.id}/").data
        self.assertEqual([a["saldo"] for a in kardex["areas"]], ["50.00", "48.00"])
        self.assertEqual([(a["area"], a["saldo"], len(a["lineas"])) for a in kardex["de_paso"]], [("Refilado", "0.00", 3)])

    def test_saldo_inicial_y_periodo(self):
        self.extruir(self.extrusion, 100)
        self.pasar(self.extrusion, 30)
        hoy = prog.jornada_operativa()
        futuro = {"desde": hoy + timedelta(days=3), "hasta": hoy + timedelta(days=9)}
        datos = self.area("Extrusión", **futuro)
        self.assertEqual((self.totales(datos), datos["lineas"], len(datos["ids"])), (("70.00", "0.00", "0.00", "70.00"), [], 1))
        pasado = {"desde": hoy - timedelta(days=9), "hasta": hoy - timedelta(days=3)}
        self.assertEqual(self.area("Extrusión", **pasado)["ids"], [])
        self.area("Extrusión", 400, desde="ayer")
        self.area("Extrusión", 400, desde="2026-02-01", hasta="2026-01-01")
        self.area("Extrusión", 400, desde="2020-01-01")
        for area, codigo in (("999999", 404), ("x", 400), ("", 200)):
            self.assertEqual(self.op.get(f"{API}wip/kardex-area/?area={area}").status_code, codigo)

    def test_el_dia_va_de_medianoche_a_medianoche_en_bolivia(self):
        dia = date(2026, 1, 5)
        self.extruir(self.extrusion, 10)
        self.extruir(self.extrusion, 20)
        self.extruir(self.extrusion, 40)
        horas = [(5, time(0, 0)), (5, time(23, 59)), (6, time(0, 0))]
        for resultado, (d, hora) in zip(ResultadoProduccion.objects.order_by("id"), horas):
            momento = datetime.combine(date(2026, 1, d), hora, tzinfo=prog.ZONA_OPERATIVA)
            ResultadoProduccion.objects.filter(pk=resultado.pk).update(created_at=momento)
        self.assertEqual(self.totales(self.area("Extrusión", desde=dia, hasta=dia)), ("0.00", "30.00", "0.00", "30.00"))
        siguiente = dia + timedelta(days=1)
        self.assertEqual(self.totales(self.area("Extrusión", desde=siguiente, hasta=siguiente)), ("30.00", "40.00", "0.00", "70.00"))
        # Sin fechas termina en el día de Bolivia, también de noche y de madrugada.
        for hora, esperado in ((datetime(2026, 1, 5, 21, 30), dia), (datetime(2026, 1, 6, 3, 0), siguiente)):
            with patch.object(consulta.timezone, "now", return_value=hora.replace(tzinfo=prog.ZONA_OPERATIVA)):
                self.assertEqual(self.area("Extrusión")["hasta"], esperado)

    def test_los_comprobantes_se_filtran_por_el_dia_de_bolivia(self):
        self.extruir(self.extrusion, 100)
        entrega = self.entregar(30).data["entrega"]
        noche = datetime(2026, 1, 5, 21, 30, tzinfo=prog.ZONA_OPERATIVA)
        EntregaProduccion.objects.filter(pk=entrega).update(entregada_en=noche)
        for dia, total in (("2026-01-05", 1), ("2026-01-06", 0)):
            self.assertEqual(self.op.get(f"{API}wip/movimientos/", {"desde": dia, "hasta": dia}).data["total"], total, dia)

    def test_avisa_de_los_registros_sin_peso(self):
        type(self.extrusion).objects.filter(pk=self.extrusion.pk).update(estado="pendiente", fecha_inicio_real=None)
        orden = self.crear_orden("OT-2", 1000, "bolsa", None)
        extrusion, confeccion = self.en_proceso(orden)
        self.extruir(extrusion, 30)
        self.pasar(extrusion, 30)
        self.accion(confeccion, "iniciar")
        # Antes se podía anotar en unidades; lo que quedó así se sigue avisando.
        confeccion.mermas.create(cantidad=5, unidad_medida="unidad", clasificacion="merma_normal", fecha_merma=timezone.now(), usuario=self.operador)
        datos = self.area("Confección")
        self.assertEqual((datos["entradas"], datos["salidas"], datos["sin_peso"], [l["sin_peso"] for l in datos["lineas"]]),
                         ("30.00", "0.00", True, [False, True]))
