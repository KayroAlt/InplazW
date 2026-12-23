"""Pruebas de las entregas entre áreas (WIP), su kardex y los saldos de apertura."""
from importlib import import_module

from django.apps import apps as django_apps

from apps.produccion.models import EntregaProduccion, MermaProduccion, SecuenciaOrdenProduccion
from apps.produccion.services import programacion_service as prog
from apps.produccion.test_ejecucion import API, EjecucionBase


class WipBase(EjecucionBase):
    def setUp(self):
        super().setUp()
        self.extrusion, self.confeccion = self.en_proceso()

    def entregar(self, kg, operacion=None, cliente=None, **datos):
        return self.wip("entregar", {
            "operacion": (operacion or self.extrusion).id, "kg": str(kg), "calidad_por": "Ana", **datos,
        }, cliente)

    def lista(self):
        return self.op.get(f"{API}wip/").data

    def kardex(self, orden=None):
        return self.op.get(f"{API}wip/kardex/{(orden or self.orden).id}/").data["areas"]

    def aprobar(self, operacion):
        r = self.accion(operacion, "calidad-final", {"resultado": "aprobado"}, self.api)
        self.assertEqual(r.status_code, 201, r.data)


class EntregasTests(WipBase):
    def test_confeccion_trabaja_mientras_extrusion_sigue(self):
        self.extruir(self.extrusion, 80)
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 400)
        self.assertEqual([(x["origen"], x["destino"], x["kg"]) for x in self.lista()["listos"]],
                         [("Extrusión", "Confección", "80.00")])
        r = self.entregar(80)
        self.assertEqual((r.status_code, r.data["mensaje"]), (201, "WIP-00001: 80.00 kg en tránsito a Confección."))
        # En tránsito todavía no se puede procesar.
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 400)
        self.assertEqual([o["paso"] for o in self.ver()["operaciones"]], ["producir", "recibir"])
        datos = self.lista()
        self.assertEqual((datos["listos"], [e["numero"] for e in datos["en_transito"]]), ([], ["WIP-00001"]))

        self.assertEqual(self.wip(f"{r.data['entrega']}/recibir", {"kg": "80"}).status_code, 200)
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 200)
        self.assertEqual([o["paso"] for o in self.ver()["operaciones"]], ["producir", "producir"])
        self.extruir(self.extrusion, 120)
        r = self.accion(self.confeccion, "registrar-produccion", {"cantidad": "3000", "unidad_medida": "unidad", "peso_kg": "60"})
        self.assertEqual(r.status_code, 200, r.data)
        extrusion, confeccion = (o["wip"] for o in self.ver()["operaciones"])
        self.assertEqual((extrusion["entregado"], extrusion["por_entregar"]), ("80.00", "120.00"))
        self.assertEqual((confeccion["recibido"], confeccion["por_procesar"], confeccion["puede_entregar"]), ("80.00", "20.00", True))
        # El avance de las áreas no depende de las entregas entre ellas; Almacenes aún no aceptó nada.
        self.assertEqual([f["avance"] for f in self.ver()["fases"]], [100.0, 30.0, 0.0])

    def test_llega_menos_y_exige_motivo(self):
        self.extruir(self.extrusion, 80)
        entrega = self.entregar(50).data["entrega"]
        self.assertEqual(self.wip(f"{entrega}/recibir", {"kg": "50.01", "motivo": "x"}).status_code, 400)
        r = self.wip(f"{entrega}/recibir", {"kg": "48"})
        self.assertEqual((r.status_code, r.data["mensaje"]), (400, "Indique por qué llegaron menos kg."))
        self.assertEqual(self.wip(f"{entrega}/recibir", {"kg": "48", "motivo": "Bobina dañada"}).status_code, 200)
        self.assertEqual(self.wip(f"{entrega}/recibir", {"kg": "48", "motivo": "x"}).status_code, 400)
        movimiento = self.op.get(f"{API}wip/movimientos/").data["movimientos"][0]
        self.assertEqual((movimiento["kg"], movimiento["kg_recibidos"], movimiento["kg_diferencia"], movimiento["motivo"]),
                         ("50.00", "48.00", "2.00", "Bobina dañada"))
        # La diferencia no vuelve a estar disponible en Extrusión.
        self.assertEqual(self.lista()["listos"][0]["kg"], "30.00")

    def test_devolver_restituye_los_kg(self):
        self.extruir(self.extrusion, 80)
        entrega = self.entregar(80).data["entrega"]
        self.assertEqual(self.wip(f"{entrega}/devolver", {"motivo": " "}).status_code, 400)
        self.assertEqual(self.wip(f"{entrega}/devolver", {"motivo": "Medida equivocada"}).status_code, 200)
        self.assertEqual(self.wip(f"{entrega}/recibir", {"kg": "80"}).status_code, 400)
        self.assertEqual(self.lista()["listos"][0]["kg"], "80.00")
        self.assertEqual([(l["tipo"], l["saldo"]) for l in self.kardex()[0]["lineas"]],
                         [("Producción", "80.00"), ("Entrega", "0.00"), ("Devolución", "80.00")])

    def test_no_entrega_mas_de_lo_conforme(self):
        self.assertEqual(self.entregar(1).status_code, 400)
        self.extruir(self.extrusion, 80)
        self.accion(self.extrusion, "registrar-merma", {"cantidad": "5", "clasificacion": "producto_no_conforme"})
        # La merma normal es mezcla que no llegó a ser producto: no resta.
        self.accion(self.extrusion, "registrar-merma", {"cantidad": "3", "clasificacion": "merma_normal"})
        r = self.entregar(76)
        self.assertEqual((r.status_code, r.data["mensaje"]), (400, "Solo hay 75.00 kg listos para entregar."))
        self.assertEqual(self.entregar(75).status_code, 201)
        self.assertEqual(self.entregar("0.01").status_code, 400)

    def test_visto_bueno_de_calidad(self):
        self.extruir(self.extrusion, 200)
        r = self.entregar(50, calidad_por="  ")
        self.assertEqual((r.status_code, r.data["mensaje"]), (400, "Indique quién dio el visto bueno de Calidad."))
        self.assertEqual(self.entregar(50).status_code, 201)
        self.assertEqual(self.accion(self.extrusion, "finalizar").status_code, 200)
        self.aprobar(self.extrusion)
        # Con la calidad final aprobada vale el nombre de quien la firmó.
        self.assertFalse(self.lista()["listos"][0]["requiere_visto_bueno"])
        r = self.entregar(150, calidad_por="")
        self.assertEqual(EntregaProduccion.objects.get(id=r.data["entrega"]).calidad_por, "jefe")

    def test_rechazo_detiene_las_entregas_hasta_reabrir(self):
        self.extruir(self.extrusion, 80)
        self.pasar(self.extrusion, 30)
        self.finalizar(self.extrusion)
        self.accion(self.extrusion, "calidad-final", {"resultado": "rechazado", "observaciones": "Micraje"}, self.api)
        self.assertEqual(self.lista()["listos"], [])
        self.assertEqual(self.entregar(10).status_code, 400)
        # Lo ya recibido se puede trabajar.
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 200)
        self.assertEqual(self.accion(self.extrusion, "reabrir", {"motivo": "Corregir"}, self.api).status_code, 200)
        self.assertEqual(self.entregar(10).status_code, 201)

    def test_cierre_de_etapas(self):
        self.extruir(self.extrusion, 80)
        self.pasar(self.extrusion, 50)
        self.accion(self.confeccion, "iniciar")
        self.accion(self.confeccion, "registrar-produccion", {"cantidad": "2500", "unidad_medida": "unidad", "peso_kg": "50"})
        r = self.accion(self.confeccion, "finalizar", {"motivo": "x"})
        self.assertIn("Extrusión todavía no terminó", r.data["mensaje"])
        r = self.accion(self.extrusion, "finalizar")
        self.assertIn("indique el motivo", r.data["mensaje"])
        self.finalizar(self.extrusion, "Se acabó la mezcla")
        self.assertEqual(self.ver()["operaciones"][0]["motivo_cierre"], "Se acabó la mezcla")
        self.aprobar(self.extrusion)
        entrega = self.entregar(20).data["entrega"]
        r = self.accion(self.confeccion, "finalizar", {"motivo": "x"})
        self.assertIn("en tránsito", r.data["mensaje"])
        self.wip(f"{entrega}/devolver", {"motivo": "No hace falta"})
        self.finalizar(self.confeccion)
        self.assertEqual(self.entregar(20).status_code, 400)
        self.assertEqual(self.lista()["listos"], [])
        self.aprobar(self.confeccion)
        # Falta entregar el producto terminado a Almacenes: ver test_nepa.py.
        self.assertEqual(self.ver()["paso"], "entregar")

    def test_programacion_y_cola_saben_que_el_area_termino(self):
        def termino(area):
            return prog.indice_cartera()[self.orden.id].termino_en(area)

        # Con scrap: 194 de 200 kg.
        self.extruir(self.extrusion, 194)
        self.assertFalse(termino("Extrusión"))
        self.finalizar(self.extrusion)
        ctx = prog.indice_cartera()[self.orden.id]
        self.assertEqual((ctx.termino_en("Extrusión"), ctx.termino_en("Confección"), ctx.saldo_area("Extrusión")), (True, False, 0))
        # Rechazada por Calidad y reabierta: vuelve a tener saldo.
        self.accion(self.extrusion, "calidad-final", {"resultado": "rechazado", "observaciones": "Micraje"}, self.api)
        self.assertEqual(self.accion(self.extrusion, "reabrir", {"motivo": "Reponer"}, self.api).status_code, 200)
        self.assertFalse(termino("Extrusión"))

    def test_permisos_y_filtros(self):
        self.extruir(self.extrusion, 80)
        ajeno = self.cliente(self.otro)
        self.assertEqual(self.entregar(10, cliente=ajeno).status_code, 403)
        entrega = self.entregar(10).data["entrega"]
        self.assertEqual(self.wip(f"{entrega}/recibir", {"kg": "10"}, ajeno).status_code, 403)
        self.assertEqual(self.wip(f"{entrega}/devolver", {"motivo": "x"}, ajeno).status_code, 403)
        self.assertFalse(ajeno.get(f"{API}wip/").data["puede_ejecutar"])
        self.assertEqual(self.entregar(10, self.confeccion).status_code, 400)
        self.assertEqual(self.wip("entregar", {"operacion": 999999, "kg": "1"}).status_code, 400)
        self.assertEqual(self.wip("999999/recibir", {"kg": "1"}).status_code, 400)
        casos = (("estado=en_transito", 1), ("estado=recibida", 0), ("busqueda=andino", 1), ("busqueda=OT-9", 0),
                 ("desde=2020-01-01", 1), ("hasta=2020-01-01", 0), ("pagina=2", 0))
        for filtro, filas in casos:
            with self.subTest(filtro=filtro):
                self.assertEqual(len(ajeno.get(f"{API}wip/movimientos/?{filtro}").data["movimientos"]), filas)
        for filtro in ("estado=x", "desde=ayer", "pagina=x"):
            self.assertEqual(ajeno.get(f"{API}wip/movimientos/?{filtro}").status_code, 400, filtro)
        self.assertEqual(ajeno.get(f"{API}wip/kardex/999999/").status_code, 404)


class KardexTests(WipBase):
    def test_kardex_cuadra_por_area(self):
        self.extruir(self.extrusion, 100)
        self.accion(self.extrusion, "registrar-merma", {"cantidad": "4", "clasificacion": "producto_no_conforme"})
        self.pasar(self.extrusion, 60, recibidos=58)
        self.accion(self.confeccion, "iniciar")
        self.accion(self.confeccion, "registrar-produccion", {"cantidad": "2000", "unidad_medida": "unidad"})
        self.accion(self.confeccion, "registrar-merma", {"cantidad": "3", "clasificacion": "merma_normal"})
        extrusion, confeccion = self.kardex()
        self.assertEqual([(l["tipo"], l["entrada"], l["salida"], l["saldo"]) for l in extrusion["lineas"]], [
            ("Producción", "100.00", None, "100.00"),
            ("Producto no conforme", None, "4.00", "96.00"),
            ("Entrega", None, "60.00", "36.00"),
        ])
        self.assertEqual([(l["tipo"], l["entrada"], l["salida"], l["saldo"]) for l in confeccion["lineas"]], [
            ("Recepción", "58.00", None, "58.00"), ("Merma normal", None, "3.00", "55.00"),
        ])
        # 2.000 bolsas pesan 40 kg según el pedido: 58 − 40 − 3.
        self.assertEqual((confeccion["producido"], confeccion["por_procesar"], confeccion["saldo"]), ("40.00", "15.00", "55.00"))

    def test_sin_ruta_no_tiene_areas(self):
        self.assertEqual(self.kardex(self.crear_orden("OT-2", 100, "kilo", 100)), [])


class SaldosDeAperturaTests(WipBase):
    """ID que ya estaban en curso o terminados antes de activar el WIP."""

    def migrar(self):
        import_module("apps.produccion.migrations.0035_saldos_apertura_wip").crear_saldos_de_apertura(django_apps, None)

    def test_reconstruye_lo_ya_recibido(self):
        self.extruir(self.extrusion, 200)
        MermaProduccion.objects.create(
            produccion_operacion=self.extrusion, clasificacion="producto_no_conforme", cantidad=5, unidad_medida="kg",
            usuario=self.jefe, fecha_merma=self.orden.created_at,
        )
        self.finalizar(self.extrusion)
        self.aprobar(self.extrusion)
        # Como se iniciaba antes: sin entrega de por medio.
        type(self.confeccion).objects.filter(pk=self.confeccion.pk).update(
            estado="en_proceso", fecha_inicio_real=self.orden.created_at)
        self.migrar()
        apertura = EntregaProduccion.objects.get()
        self.assertEqual((str(apertura.kg_recibidos), apertura.estado, apertura.es_apertura), ("195.00", "recibida", True))
        self.assertEqual([a["saldo"] for a in self.kardex()], ["0.00", "195.00"])
        self.assertEqual(self.op.get(f"{API}wip/movimientos/").data["movimientos"][0]["entregada_por"], "")
        r = self.accion(self.confeccion, "registrar-produccion", {"cantidad": "10000", "unidad_medida": "unidad"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.accion(self.confeccion, "finalizar").status_code, 200)
        self.assertEqual(SecuenciaOrdenProduccion.objects.get(clave="entrega_wip").ultimo_numero, 1)

    def test_una_etapa_pendiente_queda_lista_para_entregar(self):
        self.extruir(self.extrusion, 200)
        self.finalizar(self.extrusion)
        self.aprobar(self.extrusion)
        self.migrar()
        self.assertFalse(EntregaProduccion.objects.exists())
        self.assertEqual(self.ver()["paso"], "entregar")
        self.assertEqual(self.entregar(200, calidad_por="").data["mensaje"], "WIP-00001: 200.00 kg en tránsito a Confección.")
