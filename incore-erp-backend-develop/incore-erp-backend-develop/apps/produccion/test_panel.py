"""Pruebas del Panel aeropuerto: estado y trabajo de cada máquina, material y permisos."""
from datetime import timedelta
from types import SimpleNamespace

from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.inventario.models import MovimientoMezcla
from apps.inventario.test_mezclado import MARTES, URL as MEZCLADO, MezcladoBase
from apps.produccion.models import HabilitacionJornada, PlanProduccion
from apps.produccion.services import panel_service
from apps.produccion.services import programacion_service as prog
from apps.produccion.test_cola_trabajo import ColaBase, LUNES, MIERCOLES
from apps.produccion.test_ejecucion import API, EjecucionBase
from apps.produccion.test_programacion import URL, momento, reloj
from apps.productos.models import Producto, ProductoVersion
from apps.recursos.models import Equipo

PANEL = f"{URL}panel/"


def maquinas(datos):
    return {m["equipo"]["codigo"]: m for m in datos["maquinas"]}


def resumen(datos):
    """Código → (estado, ID que muestra)."""
    return {
        codigo: (m["estado"], m["trabajo"] and m["trabajo"]["orden_produccion"]["numero"])
        for codigo, m in maquinas(datos).items()
    }


class PanelColaTests(ColaBase):
    def test_la_entrega_es_el_dia_escrito_en_el_pedido(self):
        ctx = SimpleNamespace(pedido={"fecha_entrega": "2026-12-26T00:00:00+00:00"})
        self.assertEqual(panel_service._entrega(ctx, MARTES), {"fecha": "2026-12-26", "dias": 4})

    def test_el_encabezado_dice_los_mismos_kg_que_trabajos_del_dia(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40), (self.o2, 20))
        self.resultado(self.o1, self.ext1, 15, MARTES, 11)
        self.resultado(self.o2, self.ext2, 12, MARTES, 11)
        # El área termina el ID con menos kg: ya no se exigen, pero lo hecho cuenta.
        self.cartera["results"][0]["productos"][0]["ids"][0]["estado"] = "completada"
        datos = self.panel()
        with reloj(momento(MARTES, 12)):
            area = self.api.get(f"{URL}trabajos-dia/", {"area": self.ext.id}).data["areas"][0]
        self.assertEqual((datos["kg_meta"], datos["kg_hechos"]), ("35.00", "27.00"))
        self.assertEqual((area["kg_carga"], area["kg_hechos"]), ("35.00", "27.00"))

    def panel(self, dia=MARTES, hora=12, area=None):
        with reloj(momento(dia, hora)):
            r = self.api.get(PANEL, {"area": (area or self.ext).id})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_maquinas_con_trabajo_y_libres(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40), (self.o2, 20))
        self.resultado(self.o1, self.ext1, 15, MARTES, 11)
        self.resultado(self.o2, self.ext2, 20, MARTES, 11)
        datos = self.panel()
        self.assertEqual(resumen(datos), {"EXT-01": ("espera_material", "OT-00001"), "EXT-02": ("libre", None)})
        trabajo = maquinas(datos)["EXT-01"]["trabajo"]
        self.assertEqual((trabajo["kg_meta"], trabajo["kg_hechos"], trabajo["kg_faltan"]), ("40.00", "15.00", "25.00"))
        self.assertEqual((trabajo["destino"], trabajo["arrastre"]), ("Flexografía", False))
        self.assertEqual(trabajo["entrega"], {"fecha": "2026-12-26", "dias": 4})
        self.assertEqual((datos["kg_meta"], datos["kg_hechos"]), ("60.00", "35.00"))
        # El ID que ya está en una máquina no se repite en lo que sigue.
        self.assertEqual([(x["orden_produccion"]["numero"], x["habilitado"]) for x in datos["siguientes"]],
                         [("OT-00002", False)])

    def test_reprogramar_no_pierde_lo_hecho_de_un_trabajo_en_marcha(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40))
        self.resultado(self.o1, self.ext1, 15, MARTES, 11)
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 15
        with reloj(momento(MARTES, 12)):
            r = self.api.post(f"{URL}{self.plan_id}/reprogramar/", {
                "motivo": "Pedido nuevo", "lineas": [self.linea(self.o1, kg="100"), self.linea(self.o2, self.ext2, kg="60")],
            }, format="json")
            self.assertEqual(r.status_code, 200, r.data)
        trabajo = maquinas(self.panel(hora=13))["EXT-01"]["trabajo"]
        self.assertEqual((trabajo["kg_meta"], trabajo["kg_hechos"], trabajo["kg_faltan"]), ("40.00", "15.00", "25.00"))

    def test_arrastre_se_suma_y_la_jornada_futura_espera(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30))
            self.habilitar(MIERCOLES, (self.o1, 10), (self.o2, 10))
        self.assertEqual(resumen(self.panel())["EXT-02"], ("libre", None))
        # Antes de las 07:00 sigue la jornada del martes; después, lo pendiente es arrastre.
        self.assertEqual(self.panel(MIERCOLES, 6)["jornada"], MARTES.isoformat())
        datos = self.panel(MIERCOLES, 7)
        trabajo = maquinas(datos)["EXT-01"]["trabajo"]
        self.assertEqual((trabajo["kg_meta"], trabajo["arrastre"]), ("40.00", True))
        self.assertEqual(maquinas(datos)["EXT-02"]["trabajo"]["destino"], "Producto terminado")

    def test_id_cerrado_y_retirado_no_aparecen(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40), (self.o2, 20))
            h = HabilitacionJornada.objects.get(orden_produccion=self.o2)
            self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/", {"habilitacion": h.id, "motivo": "x"}, format="json")
        self.cartera["results"][0]["productos"][0]["ids"][0]["estado"] = "completada"
        self.assertEqual(set(resumen(self.panel()).values()), {("libre", None)})

    def test_maquina_en_mantenimiento(self):
        Equipo.objects.filter(id=self.ext2.id).update(estado="mantenimiento")
        self.assertEqual(resumen(self.panel())["EXT-02"], ("fuera_servicio", None))

    def test_sin_cronograma_area_invalida_y_lectura(self):
        datos = self.panel(area=self.flex)
        self.assertEqual((datos["cronograma"], resumen(datos), datos["siguientes"]), (None, {"FLEX-01": ("libre", None)}, []))
        self.assertIsNone(self.panel(LUNES + timedelta(days=7))["cronograma"])
        self.assertEqual(self.api.get(PANEL).status_code, 400)
        self.assertEqual(self.api.get(PANEL, {"area": "x"}).status_code, 400)
        self.assertEqual(APIClient().get(PANEL, {"area": self.ext.id}).status_code, 401)
        operador = APIClient()
        operador.force_authenticate(self.operador)
        self.assertEqual(operador.get(PANEL, {"area": self.ext.id}).status_code, 200)


class PanelMezclaTests(MezcladoBase):
    def maquina(self):
        with reloj(momento(MARTES, 12)):
            m = maquinas(self.api.get(PANEL, {"area": self.ext.id}).data)["EXT-01"]
        return m["estado"], m["trabajo"]["material"]["estado"], m["trabajo"]["material"]["kg_disponibles"]

    def recibir(self, kg):
        entrega = MovimientoMezcla.objects.filter(tipo="salida").latest("id")
        r = self.lectura.post(f"{MEZCLADO}distribucion/{entrega.id}/recibir/", {"kg_recibidos": str(kg)}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

    def test_extrusion_usa_la_mezcla_recibida(self):
        self.operador.groups.add(Group.objects.get_or_create(name="Operador de Producción")[0])
        self.habilitar(self.o1, 150)
        self.assertEqual(self.maquina(), ("espera_material", "sin_material", "0.00"))
        self.asignar(self.o1)
        orden = self.programar(150).data["ordenes"][0]
        self.ejecutar(orden, orden["preparadas"][0], 150)
        self.assertEqual(self.salida(self.o1, 100).status_code, 201)
        self.assertEqual(self.maquina(), ("espera_material", "en_transito", "0.00"))
        self.recibir(100)
        self.assertEqual(self.maquina(), ("por_empezar", "parcial", "100.00"))
        self.assertEqual(self.salida(self.o1, 50).status_code, 201)
        self.recibir(50)
        self.assertEqual(self.maquina(), ("por_empezar", "listo", "150.00"))


class PanelEnMarchaTests(EjecucionBase):
    """Programado en EXT-01; la ruta lo ejecuta en EXT-02."""

    def setUp(self):
        super().setUp()
        self.crear_ruta()
        self.programar(self.orden, self.ext1)
        self.plan = PlanProduccion.objects.latest("id")
        self.dar_mezcla(200)
        self.api.post(f"{API}ordenes-produccion/{self.orden.id}/aprobar_jefe/")
        self.extrusion = self.operaciones()[0]

    def habilitar(self, orden, equipo, kg):
        HabilitacionJornada.objects.create(
            plan_produccion=self.plan, version=self.plan.version, referencia="COLA-1", jornada=prog.jornada_operativa(),
            orden_produccion=orden, equipo=equipo, kg_habilitados=kg,
        )

    def panel(self):
        r = self.api.get(PANEL, {"area": self.areas["Extrusión"].id})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def iniciar(self):
        self.assertEqual(self.accion(self.extrusion, "iniciar").status_code, 200)

    def test_el_id_aparece_en_la_maquina_que_lo_trabaja(self):
        self.habilitar(self.orden, self.ext1, 60)
        self.assertEqual(resumen(self.panel()),
                         {"EXT-01": ("por_empezar", "OT-1"), "EXT-02": ("libre", None), "EXT-03": ("libre", None)})
        self.iniciar()
        self.extruir(self.extrusion, 40)
        datos = self.panel()
        self.assertEqual(resumen(datos),
                         {"EXT-01": ("libre", None), "EXT-02": ("trabajando", "OT-1"), "EXT-03": ("libre", None)})
        maquina = maquinas(datos)["EXT-02"]
        self.assertEqual((maquina["trabajo"]["kg_hechos"], maquina["trabajo"]["kg_faltan"]), ("40.00", "20.00"))
        self.assertIsNotNone(maquina["ultimo_registro_en"])
        # Cumplida la meta, sigue en marcha hasta que se finaliza.
        self.extruir(self.extrusion, 20)
        maquina = maquinas(self.panel())["EXT-02"]
        self.assertEqual((maquina["estado"], maquina["trabajo"]["kg_faltan"]), ("trabajando", "0.00"))

    def test_la_medida_sale_una_sola_vez(self):
        self.iniciar()
        ProductoVersion.objects.update(micraje="35.50")
        producto = lambda: maquinas(self.panel())["EXT-02"]["trabajo"]["producto"]
        self.assertEqual((producto()["nombre"], producto()["medida"]), ("Bolsa", "40 × 60 cm · 35,5 µ"))
        Producto.objects.update(nombre="Bolsa negra 40X35X60")
        self.assertEqual((producto()["nombre"], producto()["medida"]), ("Bolsa negra 40X35X60", ""))

    def test_detenida_muestra_la_parada_abierta(self):
        self.iniciar()
        ruta = f"{API}registro/{self.extrusion.id}/"
        self.assertEqual(self.op.post(f"{ruta}detener/", {"motivo": "Falla mecánica"}, format="json").status_code, 201)
        maquina = maquinas(self.panel())["EXT-02"]
        self.assertEqual((maquina["estado"], maquina["parada"]["motivo"]), ("detenida", "Falla mecánica"))
        self.op.post(f"{ruta}reanudar/")
        maquina = maquinas(self.panel())["EXT-02"]
        self.assertEqual((maquina["estado"], maquina["parada"]), ("trabajando", None))

    def test_en_marcha_sin_kg_habilitados_usa_los_de_la_etapa(self):
        self.iniciar()
        self.extruir(self.extrusion, 50)
        PlanProduccion.objects.filter(id=self.plan.id).update(estado="cerrado")
        datos = self.panel()
        trabajo = maquinas(datos)["EXT-02"]["trabajo"]
        self.assertIsNone(datos["cronograma"])
        self.assertEqual((trabajo["kg_meta"], trabajo["kg_hechos"], trabajo["kg_faltan"]), ("200.00", "50.00", "150.00"))

    def test_lo_habilitado_detras_va_primero_en_lo_que_sigue(self):
        otra = self.crear_orden("OT-2", 5000, "bolsa", 100)
        self.habilitar(self.orden, self.ext2, 60)
        self.habilitar(otra, self.ext2, 30)
        siguiente, = self.panel()["siguientes"]
        self.assertEqual((siguiente["orden_produccion"]["numero"], siguiente["equipo"]["codigo"], siguiente["kg"]),
                         ("OT-2", "EXT-02", "30.00"))
        self.assertEqual((siguiente["habilitado"], siguiente["material"]["estado"]), (True, "sin_material"))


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
        return maquinas(r.data)["CONF-01"]["trabajo"]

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
        self.assertEqual((trabajo["kg_hechos"], trabajo["kg_faltan"], trabajo["material"]["kg_disponibles"]), ("30.00", "30.00", "50.00"))
