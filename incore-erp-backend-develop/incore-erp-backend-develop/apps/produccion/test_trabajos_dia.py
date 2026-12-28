"""Pruebas de «Trabajos del día»: lo que cada máquina tiene en la jornada y lo que falta ponerle del plan."""
from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.produccion.models import HabilitacionJornada, PlanProduccion
from apps.produccion.services import programacion_service as prog
from apps.produccion.test_cola_trabajo import MARTES, MIERCOLES, ColaBase
from apps.produccion.test_ejecucion import API, EjecucionBase
from apps.produccion.test_programacion import LUNES, URL, momento, reloj


def maquinas(datos):
    return {m["equipo"]["codigo"]: m for m in datos["detalle"]["maquinas"]}


class TrabajosDiaTests(ColaBase):
    def dia(self, jornada=None, ahora=(MARTES, 12), **params):
        if jornada:
            params["jornada"] = jornada.isoformat()
        with reloj(momento(*ahora)):
            r = self.api.get(f"{URL}trabajos-dia/", {"area": self.plan_area(), **params})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def plan_area(self):
        return PlanProduccion.objects.get(id=self.plan_id).area_produccion_id

    def resumen(self, datos):
        return next(a for a in datos["areas"] if a["id"] == self.plan_area())

    def test_sin_nada_puesto_propone_el_plan(self):
        d = self.dia()
        self.assertEqual((d["jornada"], d["hoy"]), (MARTES.isoformat(), MARTES.isoformat()))
        self.assertEqual({c["orden_produccion"]["numero"]: c["kg_quedan"] for c in d["detalle"]["falta_poner"]},
                         {"OT-00001": "100.00", "OT-00002": "60.00"})
        self.assertEqual({k: m["propuesta"] for k, m in maquinas(d).items() if m["propuesta"]},
                         {"EXT-01": self.o1.id, "EXT-02": self.o2.id})
        self.assertEqual(self.resumen(d)["maquinas_libres"], 2)

    def test_junta_el_mismo_id_de_varios_dias(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30), (self.o2, 60))
            self.habilitar(MIERCOLES, (self.o1, 20))
        self.resultado(self.o1, self.ext1, 10, MARTES, 15)
        self.resultado(self.o1, self.ext1, 5, MIERCOLES, 11)
        d = self.dia(ahora=(MIERCOLES, 12))
        uno = maquinas(d)["EXT-01"]["trabajos"]
        self.assertEqual(len(uno), 1)
        self.assertEqual({k: uno[0][k] for k in ("kg_carga", "kg_hechos", "kg_falta", "kg_viene")},
                         {"kg_carga": "40.00", "kg_hechos": "5.00", "kg_falta": "35.00", "kg_viene": "20.00"})
        self.assertEqual(len(uno[0]["habilitaciones"]), 2)
        self.assertEqual([x["kg_hechos"] for x in d["dias"][:3]], ["0.00", "10.00", "5.00"])
        self.assertEqual((self.resumen(d)["kg_carga"], self.resumen(d)["kg_hechos"]), ("100.00", "5.00"))

        # El martes se ve como terminó: con 30 puestos y 10 hechos.
        martes = self.dia(MARTES, ahora=(MIERCOLES, 12))
        fila = maquinas(martes)["EXT-01"]["trabajos"][0]
        self.assertEqual((fila["kg_carga"], fila["kg_hechos"]), ("30.00", "10.00"))
        self.assertIsNone(maquinas(martes)["EXT-01"]["estado"])
        self.assertTrue(martes["detalle"]["bloqueo"])
        self.assertEqual(martes["detalle"]["falta_poner"], [])

    def test_terminado_va_al_final_y_la_maquina_queda_libre(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30))
        self.resultado(self.o1, self.ext1, 30, MARTES, 11)
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 30
        m = maquinas(self.dia())["EXT-01"]
        self.assertEqual((m["trabajos"][0]["kg_falta"], m["trabajos"][0]["habilitaciones"]), ("0.00", []))
        self.assertEqual((m["estado"], m["propuesta"]), ("libre", self.o1.id))

    def test_quitar_junto_lo_de_varios_dias(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30))
            self.habilitar(MIERCOLES, (self.o1, 20))
        ids = maquinas(self.dia(ahora=(MIERCOLES, 12)))["EXT-01"]["trabajos"][0]["habilitaciones"]
        with reloj(momento(MIERCOLES, 12)):
            url = f"{URL}{self.plan_id}/retirar-habilitacion/"
            self.assertEqual(self.api.post(url, {"motivo": "x"}, format="json").status_code, 400)
            # Si una no existe no se retira ninguna.
            mal = self.api.post(url, {"habilitaciones": [ids[0], 99999], "motivo": "x"}, format="json")
            self.assertEqual(mal.status_code, 400)
        self.assertEqual(len(maquinas(self.dia(ahora=(MIERCOLES, 12)))["EXT-01"]["trabajos"][0]["habilitaciones"]), 2)
        with reloj(momento(MIERCOLES, 12)):
            r = self.api.post(url, {"habilitaciones": ids, "motivo": "Falta material"}, format="json")
            self.assertEqual(r.status_code, 200, r.data)
        d = self.dia(ahora=(MIERCOLES, 13))
        self.assertEqual(maquinas(d)["EXT-01"]["trabajos"], [])
        self.assertEqual(d["detalle"]["falta_poner"][0]["kg_quedan"], "100.00")

    def test_el_plan_cambio_y_falta_volver_a_poner(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30))
            r = self.api.post(f"{URL}{self.plan_id}/reprogramar/", {
                "motivo": "Cambio", "lineas": [self.linea(self.o1, self.ext2, kg="90"), self.linea(self.o2, self.ext2, kg="60")],
            }, format="json")
            self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.dia()["detalle"]["sin_reponer"], ["OT-00001"])
        with reloj(momento(MARTES, 12)):
            self.assertEqual(self.habilitar(MARTES, (self.o1, 30)).status_code, 201)
        self.assertEqual(self.dia()["detalle"]["sin_reponer"], [])

    def test_sin_plan_sin_area_y_area_invalida(self):
        otra = self.dia(LUNES + timedelta(days=7))
        self.assertIsNone(otra["detalle"])
        self.assertIsNone(self.resumen(otra)["plan"])
        with reloj(momento(MARTES, 12)):
            todas = self.api.get(f"{URL}trabajos-dia/").data
            self.assertIsNone(todas["detalle"])
            self.assertEqual(self.resumen(todas)["maquinas_libres"], 2)
            for mal in ({"area": 9999}, {"area": "x"}, {"jornada": "2026-02-31"}):
                self.assertEqual(self.api.get(f"{URL}trabajos-dia/", mal).status_code, 400)

    def test_consultas_no_crecen_con_los_trabajos(self):
        with CaptureQueriesContext(connection) as vacio:
            self.dia()
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30), (self.o2, 20))
            self.habilitar(MIERCOLES, (self.o1, 20), (self.o2, 20))
        with CaptureQueriesContext(connection) as lleno:
            self.dia()
        self.assertLess(len(lleno) - len(vacio), 12)


class TrabajosDiaEnMarchaTests(EjecucionBase):
    """Programado en EXT-01; la ruta lo ejecuta en EXT-02."""

    def setUp(self):
        super().setUp()
        self.crear_ruta()
        self.programar(self.orden, self.ext1)
        plan = PlanProduccion.objects.latest("id")
        self.api.post(f"{API}ordenes-produccion/{self.orden.id}/aprobar_jefe/")
        self.extrusion = self.operaciones()[0]
        HabilitacionJornada.objects.create(
            plan_produccion=plan, version=plan.version, referencia="COLA-1", jornada=prog.jornada_operativa(),
            orden_produccion=self.orden, equipo=self.ext1, kg_habilitados=60,
        )

    def maquinas(self):
        r = self.api.get(f"{URL}trabajos-dia/", {"area": self.areas["Extrusión"].id})
        self.assertEqual(r.status_code, 200, r.data)
        return maquinas(r.data)

    def test_estado_de_las_maquinas(self):
        uno = self.maquinas()["EXT-01"]
        self.assertEqual((uno["estado"], uno["trabajos"][0]["material"]), ("espera_material", "sin_material"))
        self.assertIsNone(uno["trabajos"][0]["origen"])

        self.dar_mezcla(200)
        self.assertEqual(self.maquinas()["EXT-01"]["estado"], "por_empezar")

        self.assertEqual(self.accion(self.extrusion, "iniciar").status_code, 200)
        self.extruir(self.extrusion, 40)
        m = self.maquinas()
        fila = m["EXT-01"]["trabajos"][0]
        self.assertEqual((m["EXT-01"]["estado"], fila["equipo_real"]["codigo"], fila["en_marcha"]), ("libre", "EXT-02", True))
        self.assertEqual((fila["kg_hechos"], fila["kg_falta"]), ("40.00", "20.00"))
        self.assertEqual((m["EXT-02"]["estado"], m["EXT-02"]["ajeno"]), ("trabajando", {"numero": "OT-1", "equipo": "EXT-01"}))

        self.op.post(f"{API}registro/{self.extrusion.id}/detener/", {"motivo": "Falla mecánica"}, format="json")
        dos = self.maquinas()["EXT-02"]
        self.assertEqual((dos["estado"], dos["parada"]), ("detenida", "Falla mecánica"))
