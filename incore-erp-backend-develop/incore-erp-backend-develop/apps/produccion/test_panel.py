"""Pruebas del Panel aeropuerto: cola de la jornada, material de cada ID y permisos."""
from datetime import timedelta

from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.inventario.models import MovimientoMezcla
from apps.inventario.test_mezclado import MARTES, URL as MEZCLADO, MezcladoBase
from apps.produccion.models import HabilitacionJornada, PlanProduccion
from apps.produccion.services import programacion_service as prog
from apps.produccion.test_cola_trabajo import ColaBase, LUNES, MIERCOLES
from apps.produccion.test_ejecucion import API, EjecucionBase
from apps.produccion.test_programacion import URL, momento, reloj

PANEL = f"{URL}panel/"


class PanelColaTests(ColaBase):
    def panel(self, dia=MARTES, hora=12, area=None):
        with reloj(momento(dia, hora)):
            r = self.api.get(PANEL, {"area": (area or self.ext).id})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_activos_siguientes_y_completados(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40), (self.o2, 20))
        self.resultado(self.o1, self.ext1, 15, MARTES, 11)
        self.resultado(self.o2, self.ext2, 20, MARTES, 11)
        datos = self.panel()
        trabajo, = datos["trabajos"]
        self.assertEqual((trabajo["equipo"]["codigo"], trabajo["orden_produccion"]["numero"]), ("EXT-01", "OT-00001"))
        self.assertEqual((trabajo["kg_habilitados"], trabajo["kg_hechos"], trabajo["kg_saldo"]), ("40.00", "15.00", "25.00"))
        self.assertEqual((trabajo["destino"], trabajo["arrastre"]), ("Flexografía", False))
        self.assertEqual(trabajo["material"]["estado"], "sin_material")
        self.assertEqual([m["codigo"] for m in datos["maquinas_libres"]], ["EXT-02"])
        self.assertEqual([(c["orden_produccion"]["numero"], c["kg_hechos"]) for c in datos["completados"]], [("OT-00002", "20.00")])
        self.assertEqual({c["orden_produccion"]["numero"] for c in datos["siguientes"]}, {"OT-00001", "OT-00002"})

    def test_arrastre_y_jornada_futura(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30))
            self.habilitar(MIERCOLES, (self.o2, 10))
        self.assertEqual([t["orden_produccion"]["numero"] for t in self.panel()["trabajos"]], ["OT-00001"])
        # Antes de las 07:00 sigue la jornada del martes; después, lo pendiente es arrastre.
        self.assertEqual(self.panel(MIERCOLES, 6)["jornada"], MARTES.isoformat())
        self.assertEqual([(t["orden_produccion"]["numero"], t["arrastre"], t["destino"]) for t in self.panel(MIERCOLES, 7)["trabajos"]],
                         [("OT-00001", True, "Flexografía"), ("OT-00002", False, "Producto terminado")])

    def test_id_cerrado_y_retirado_no_aparecen(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40), (self.o2, 20))
            h = HabilitacionJornada.objects.get(orden_produccion=self.o2)
            self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/", {"habilitacion": h.id, "motivo": "x"}, format="json")
        self.cartera["results"][0]["productos"][0]["ids"][0]["estado"] = "completada"
        self.assertEqual(self.panel()["trabajos"], [])

    def test_sin_cronograma_area_invalida_y_lectura(self):
        datos = self.panel(area=self.flex)
        self.assertEqual((datos["cronograma"], datos["trabajos"]), (None, []))
        self.assertIsNone(self.panel(LUNES + timedelta(days=7))["cronograma"])
        self.assertEqual(self.api.get(PANEL).status_code, 400)
        self.assertEqual(self.api.get(PANEL, {"area": "x"}).status_code, 400)
        self.assertEqual(APIClient().get(PANEL, {"area": self.ext.id}).status_code, 401)
        operador = APIClient()
        operador.force_authenticate(self.operador)
        self.assertEqual(operador.get(PANEL, {"area": self.ext.id}).status_code, 200)


class PanelMezclaTests(MezcladoBase):
    def test_extrusion_usa_la_mezcla_recibida(self):
        def material():
            with reloj(momento(MARTES, 12)):
                return self.api.get(PANEL, {"area": self.ext.id}).data["trabajos"][0]["material"]

        self.habilitar(self.o1, 150)
        self.assertEqual(material()["estado"], "sin_material")
        self.asignar(self.o1)
        orden = self.programar(150).data["ordenes"][0]
        self.ejecutar(orden, orden["preparadas"][0], 150)
        self.assertEqual(self.salida(self.o1, 100).status_code, 201)
        self.assertEqual((material()["estado"], material()["kg_en_transito"]), ("en_transito", "100.00"))
        entrega = MovimientoMezcla.objects.get(tipo="salida")
        self.operador.groups.add(Group.objects.get_or_create(name="Operador de Producción")[0])
        r = self.lectura.post(f"{MEZCLADO}distribucion/{entrega.id}/recibir/", {"kg_recibidos": "100"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((material()["estado"], material()["kg_disponibles"]), ("parcial", "100.00"))
        # Lo producido consume mezcla y baja lo pendiente: con 50 kg más entregados alcanza.
        self.assertEqual(self.salida(self.o1, 50).status_code, 201)
        entrega = MovimientoMezcla.objects.filter(tipo="salida").latest("id")
        self.lectura.post(f"{MEZCLADO}distribucion/{entrega.id}/recibir/", {"kg_recibidos": "50"}, format="json")
        self.assertEqual((material()["estado"], material()["kg_disponibles"]), ("listo", "150.00"))


class PanelOtraMaquinaTests(EjecucionBase):
    def test_id_trabajado_en_una_maquina_distinta_de_la_programada(self):
        """Programado en EXT-01; la ruta lo ejecuta en EXT-02."""
        self.crear_ruta()
        self.programar(self.orden, self.ext1)
        plan = PlanProduccion.objects.latest("id")
        HabilitacionJornada.objects.create(
            plan_produccion=plan, version=plan.version, referencia="COLA-1", jornada=prog.jornada_operativa(),
            orden_produccion=self.orden, equipo=self.ext1, kg_habilitados=60,
        )
        self.dar_mezcla(60)
        self.api.post(f"{API}ordenes-produccion/{self.orden.id}/aprobar_jefe/")

        def panel():
            return self.api.get(PANEL, {"area": self.areas["Extrusión"].id}).data

        self.assertIsNone(panel()["trabajos"][0]["equipo_real"])
        self.assertEqual([m["codigo"] for m in panel()["maquinas_libres"]], ["EXT-02", "EXT-03"])
        extrusion = self.operaciones()[0]
        self.assertEqual(self.accion(extrusion, "iniciar").status_code, 200)
        self.extruir(extrusion, 40)
        trabajo = panel()["trabajos"][0]
        self.assertEqual((trabajo["equipo"]["codigo"], trabajo["equipo_real"]["codigo"]), ("EXT-01", "EXT-02"))
        self.assertEqual((trabajo["kg_hechos"], trabajo["kg_saldo"], trabajo["material"]["kg_disponibles"]), ("40.00", "20.00", "20.00"))
        self.assertEqual([m["codigo"] for m in panel()["maquinas_libres"]], ["EXT-03"])
        self.extruir(extrusion, 20)
        self.assertEqual((panel()["trabajos"], panel()["completados"][0]["equipo_real"]["codigo"]), ([], "EXT-02"))


class PanelWipTests(EjecucionBase):
    """Confección recibe de Extrusión por WIP, con rutas y registros reales."""

    def setUp(self):
        super().setUp()
        self.extrusion, self.confeccion = self.en_proceso()
        self.programar(self.orden, self.conf1)
        plan = PlanProduccion.objects.latest("id")
        HabilitacionJornada.objects.create(
            plan_produccion=plan, version=plan.version, referencia="COLA-1", jornada=prog.jornada_operativa(),
            orden_produccion=self.orden, equipo=self.conf1, kg_habilitados=60,
        )

    def trabajo(self):
        r = self.api.get(PANEL, {"area": self.areas["Confección"].id})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["trabajos"][0]

    def test_confeccion_usa_las_entregas_wip(self):
        self.assertEqual((self.trabajo()["material"]["estado"], self.trabajo()["destino"]), ("sin_material", "Producto terminado"))
        self.extruir(self.extrusion, 80)
        entrega = self.wip("entregar", {"operacion": self.extrusion.id, "kg": "40", "calidad_por": "Ana"}).data["entrega"]
        self.assertEqual((self.trabajo()["material"]["estado"], self.trabajo()["material"]["kg_en_transito"]), ("en_transito", "40.00"))
        self.wip(f"{entrega}/recibir", {"kg": "40"})
        self.assertEqual((self.trabajo()["material"]["estado"], self.trabajo()["material"]["kg_disponibles"]), ("parcial", "40.00"))
        self.pasar(self.extrusion, 40)
        self.assertEqual((self.trabajo()["material"]["estado"], self.trabajo()["material"]["kg_disponibles"]), ("listo", "80.00"))
        self.accion(self.confeccion, "iniciar")
        r = self.accion(self.confeccion, "registrar-produccion", {"cantidad": "1500", "unidad_medida": "unidad", "peso_kg": "30"})
        self.assertEqual(r.status_code, 200, r.data)
        trabajo = self.trabajo()
        self.assertEqual((trabajo["kg_hechos"], trabajo["kg_saldo"], trabajo["material"]["kg_disponibles"]), ("30.00", "30.00", "50.00"))
