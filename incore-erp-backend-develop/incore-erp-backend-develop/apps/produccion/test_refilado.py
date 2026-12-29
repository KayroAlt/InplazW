"""Pruebas de Refilado: corte a medida en el pedido, ruta, registro del corte y entrega a Almacenes."""
from decimal import Decimal

from apps.produccion.models import CorteRefilado, LoteProduccion, MermaProduccion, OrdenProduccion, RegistroPieza
from apps.produccion.services import programacion_service as prog
from apps.produccion.services.panel_service import panel
from apps.produccion.test_ejecucion import API, EjecucionBase
from apps.productos.models import EspecificacionBobina
from apps.recursos.models import AreaProduccion, CapacidadRefilado, Equipo
from apps.viabilidad.models import EvaluacionProceso, ResultadoViabilidad


class RefiladoBase(EjecucionBase):
    impresa = False

    def setUp(self):
        super().setUp()
        self.areas["Refilado"] = AreaProduccion.objects.get(nombre="Refilado")
        self.ref1 = self.maquina("REF-01", "Refilado")
        # El producto pasa a ser una bobina de 100 cm vendida por kilo: 200 kg.
        self.version.especificacion_bolsa.delete()
        EspecificacionBobina.objects.create(producto_version=self.version, ancho=100)
        self.version.impresion = self.impresa
        self.version.save()
        ResultadoViabilidad.objects.filter(evaluacion_proceso=self.procesos["confeccion"]).delete()
        if self.impresa:
            self.areas["Flexografía"] = AreaProduccion.objects.create(nombre="Flexografía")
            self.procesos["confeccion"].proceso = "flexografia"
            self.procesos["confeccion"].save()
            ResultadoViabilidad.objects.create(
                evaluacion_proceso=self.procesos["confeccion"], usuario=self.jefe, equipo=self.maquina("FLEX-01", "Flexografía"),
                resultado="viable", puntaje_viabilidad=90, es_recomendada=True, fecha_evaluacion=self.evaluacion.fecha_inicio,
            )
        else:
            self.procesos["confeccion"].delete()
        self.detalle = self.orden.pedido_detalle
        self.detalle.venta_por, self.detalle.cantidad, self.detalle.unidad_comercial = "kilo", 200, "kg"
        self.detalle.save()
        self.orden.cantidad_planificada = 200
        self.orden.save()

    def cortar_a(self, ancho, codigo=200, cliente=None):
        r = (cliente or self.api).post(
            f"/api/v1/comercial/pedidos-detalles/{self.detalle.id}/corte-a-medida/", {"ancho": ancho}, format="json")
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def enviar(self, operacion, ruta, datos=None):
        return self.op.post(f"{API}registro/{operacion.id}/{ruta}/", datos or {}, format="json")

    def bobina(self, operacion, kg, **datos):
        r = self.enviar(operacion, "piezas", {"peso_bruto": str(kg), "operadores": "Ana", **datos})
        self.assertEqual(r.status_code, 201, r.data)

    def corte(self, operacion, bobina, peso, *netos, codigo=201):
        salidas = [n if isinstance(n, dict) else {"peso_bruto": str(n)} for n in netos]
        r = self.enviar(operacion, "cortes", {"bobina": bobina, "peso": str(peso), "operadores": "Luis", "salidas": salidas})
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def hoja(self, operacion):
        return self.op.get(f"{API}registro/{operacion.id}/").data

    def abrir_refilado(self, kg=100):
        self.cortar_a("30")
        self.extrusion, self.refilado = self.en_proceso()
        self.bobina(self.extrusion, kg)
        self.pasar(self.extrusion, kg)
        self.assertEqual(self.accion(self.refilado, "iniciar").status_code, 200)


class CorteEnPedidoTests(RefiladoBase):
    def test_sin_marcar_no_pasa_por_refilado(self):
        self.assertEqual(self.fases()[1]["corte"], {"ancho": None, "ancho_bobina": "100.00", "editable": True})
        self.assertEqual([o["proceso"] for o in self.crear_ruta().data["operaciones_creadas"]], ["extrusion"])
        self.assertIn("ya tiene ruta", self.cortar_a("30", 400)["mensaje"])
        self.assertFalse(self.fases()[1]["corte"]["editable"])

    def test_marcado_agrega_refilado_a_la_ruta_prevista_y_a_la_real(self):
        self.assertIn("30 cm", self.cortar_a("30")["mensaje"])
        self.assertEqual(prog.indice_cartera()[self.orden.id].ruta, ["Extrusión", "Refilado"])
        r = self.crear_ruta()
        self.assertEqual([(o["proceso"], o["equipo"]) for o in r.data["operaciones_creadas"]],
                         [("extrusion", "EXT-02"), ("refilado", "REF-01")])
        self.assertEqual([f["nombre"] for f in self.fases()[0]["fases"]], ["Extrusión", "Refilado", "Almacenes"])
        # La evaluación es del producto: otro ID, con otro ancho o sin corte, no se ve afectado.
        otra = self.crear_orden("OT-2", 100, "kilo", None)
        self.assertEqual([o["proceso"] for o in self.crear_ruta(otra).data["operaciones_creadas"]], ["extrusion"])

    def test_valida_el_ancho_y_el_producto(self):
        self.assertIn("menor que el de la bobina (100 cm)", self.cortar_a("100", 400)["mensaje"])
        self.cortar_a("0", 400)
        self.cortar_a("30", 403, self.cliente(self.otro))
        self.cortar_a("30")
        self.assertIn("Ya no pasa", self.cortar_a(None)["mensaje"])
        self.version.especificacion_bobina.delete()
        self.assertIsNone(self.fases()[1]["corte"])
        self.assertIn("Solo se cortan", self.cortar_a("30", 400)["mensaje"])

    def test_no_se_quita_si_esta_programado_en_refilado(self):
        self.cortar_a("30")
        self.programar(self.orden, self.ref1)
        self.assertIn("cronograma", self.cortar_a(None, 400)["mensaje"])
        self.cortar_a("25")

    def test_elige_maquina_segun_su_capacidad(self):
        self.cortar_a("30")
        ref2 = self.maquina("REF-02", "Refilado")
        limites = {"ancho_entrada_min": 50, "ancho_entrada_max": 120, "ancho_salida_max": 100, "velocidad_m_min": 1}
        CapacidadRefilado.objects.create(maquinaria=self.ref1.maquinaria, ancho_salida_min=40, **limites)
        CapacidadRefilado.objects.create(maquinaria=ref2.maquinaria, ancho_salida_min=10, **limites)
        self.assertEqual(self.crear_ruta().data["operaciones_creadas"][1]["equipo"], "REF-02")
        self.assertEqual([a["codigo"] for a in self.ver()["operaciones"][1]["alternativas"]], ["REF-02"])

    def test_sin_maquina_no_crea_la_ruta_ni_deja_restos(self):
        self.cortar_a("30")
        Equipo.objects.filter(id=self.ref1.id).update(estado=Equipo.Estado.MANTENIMIENTO)
        r = self.crear_ruta()
        self.assertEqual((r.status_code, "área Refilado" in r.data["error"]), (400, True))
        self.assertEqual((self.operaciones(), EvaluacionProceso.objects.filter(proceso="refilado").count()), ([], 0))


class RegistroRefiladoTests(RefiladoBase):
    def test_un_corte_registra_las_bobinas_y_calcula_el_scrap(self):
        self.abrir_refilado()
        hoja = self.hoja(self.refilado)
        self.assertEqual(hoja["instrucciones"], [{"label": "Ancho de la bobina", "valor": "100 cm"}, {"label": "Cortar a", "valor": "30 cm"}])
        self.assertEqual(hoja["bobinas_disponibles"], [{"bobina": "1", "peso": "100.00", "usada": False}])
        r = self.corte(self.refilado, "1", 100, {"peso_bruto": "31.5", "peso_cono": "1.5"}, 30, {"peso_bruto": "29", "conforme": False, "defecto": "Borde"})
        self.assertEqual(r["mensaje"], "Bobina 1 cortada en 3. Scrap: 11,00 kg.")
        hoja = self.hoja(self.refilado)
        t = hoja["totales"]
        self.assertEqual((t["kg_entrada"], t["kg_neto"], t["kg_scrap"], t["kg_no_conforme"], t["kg_diferencia"], t["piezas"]),
                         ("100.00", "89.00", "11.00", "29.00", "0.00", 3))
        self.assertEqual([p["numero"] for p in hoja["cortes"][0]["piezas"]], [1, 2, 3])
        self.assertTrue(hoja["bobinas_disponibles"][0]["usada"])
        self.assertEqual((hoja["fase"]["avance"], hoja["operacion"]["wip"]["por_entregar"], hoja["operacion"]["wip"]["por_procesar"]),
                         (44.5, "60.00", "0.00"))

    def test_rechaza_pesos_imposibles_sin_dejar_restos(self):
        self.abrir_refilado()
        lotes = LoteProduccion.objects.count()
        self.assertIn("5,00 kg más", self.corte(self.refilado, "1", 100, 60, 45, codigo=400)["mensaje"])
        self.corte(self.refilado, "1", 100, {"peso_bruto": "1", "peso_cono": "2"}, codigo=400)
        self.corte(self.refilado, "1", 100, codigo=400)
        self.corte(self.refilado, "1", 100, {"peso_bruto": "20", "conforme": False}, codigo=400)
        self.corte(self.extrusion, "1", 100, 50, codigo=400)
        r = self.enviar(self.refilado, "piezas", {"peso_bruto": "20", "operadores": "A"})
        self.assertIn("junto con la bobina", r.data["mensaje"])
        self.assertEqual((CorteRefilado.objects.count(), MermaProduccion.objects.count(), LoteProduccion.objects.count()), (0, 0, lotes))

    def test_se_anula_el_corte_completo_si_no_se_entrego(self):
        self.abrir_refilado()
        a = self.corte(self.refilado, "1", 60, 28, 28)["id"]
        self.corte(self.refilado, "1", 40, 38)
        pieza = RegistroPieza.objects.filter(corte=a).first()
        r = self.enviar(self.refilado, f"piezas/{pieza.id}/anular", {"motivo": "x"})
        self.assertIn("corte completo", r.data["mensaje"])
        self.a_almacenes(self.refilado, 50, 1)
        r = self.enviar(self.refilado, f"cortes/{a}/anular", {"motivo": "x"})
        self.assertEqual((r.status_code, "Solo quedan 44,00 kg" in r.data["mensaje"]), (400, True))
        b = CorteRefilado.objects.get(bobina="1", peso=40)
        self.assertEqual(self.enviar(self.refilado, f"cortes/{b.id}/anular", {"motivo": "Mal pesada"}).status_code, 200)
        hoja = self.hoja(self.refilado)
        self.assertEqual((hoja["totales"]["kg_neto"], hoja["totales"]["kg_scrap"], hoja["totales"]["kg_entrada"]), ("56.00", "4.00", "60.00"))
        self.assertEqual([c["anulada"] for c in hoja["cortes"]], [True, False])
        self.refilado.refresh_from_db()
        self.assertEqual(self.refilado.cantidad_producida, 56)

    def test_programacion_cola_y_panel(self):
        from apps.produccion.models import HabilitacionJornada, PlanProduccion

        self.cortar_a("30")
        self.programar(self.orden, self.ref1)
        plan = PlanProduccion.objects.get()
        HabilitacionJornada.objects.create(
            plan_produccion=plan, version=plan.version, referencia="COLA-1", jornada=prog.jornada_operativa(),
            orden_produccion=self.orden, equipo=self.ref1, kg_habilitados=Decimal("100"),
        )
        self.extrusion, self.refilado = self.en_proceso()
        self.bobina(self.extrusion, 100)
        self.pasar(self.extrusion, 80)
        self.assertEqual(self.accion(self.refilado, "iniciar").status_code, 200)
        self.corte(self.refilado, "1", 50, 24, 24)
        trabajo = panel(self.areas["Refilado"])["maquinas"][0]["trabajo"]
        self.assertEqual((trabajo["kg_hechos"], trabajo["kg_faltan"], trabajo["destino"]), ("48.00", "52.00", "Producto terminado"))
        self.assertEqual(trabajo["material"]["kg_disponibles"], "30.00")


class RutaImpresaTests(RefiladoBase):
    impresa = True

    def test_de_extrusion_a_almacenes_pasando_por_flexografia(self):
        self.cortar_a("30")
        extrusion, flexo, refilado = self.en_proceso()
        self.bobina(extrusion, 100)
        self.bobina(extrusion, 100)
        self.pasar(extrusion, 200)
        self.assertEqual(self.accion(flexo, "iniciar").status_code, 200)
        self.bobina(flexo, 98, bobina_entrada="2", peso_entrada="100")
        self.bobina(flexo, 97, bobina_entrada="1", peso_entrada="100")
        self.pasar(flexo, 195)
        self.assertEqual(self.accion(refilado, "iniciar").status_code, 200)
        self.assertEqual([(b["bobina"], b["peso"]) for b in self.hoja(refilado)["bobinas_disponibles"]], [("2", "98.00"), ("1", "97.00")])
        self.corte(refilado, "2", 98, 48, 48)
        self.corte(refilado, "1", 97, 47, 47)
        etapa = self.ver()["operaciones"][2]
        self.assertEqual((etapa["wip"]["destino"], etapa["wip"]["a_almacenes"], etapa["unidad_sugerida"]), ("Almacenes", True, "kg"))
        self.a_almacenes(refilado, 190, 4, 4)
        self.assertEqual(self.fases()[0]["kg_terminado"], "190.00")
        self.assertEqual(OrdenProduccion.objects.get(id=self.orden.id).estado, "en_proceso")
