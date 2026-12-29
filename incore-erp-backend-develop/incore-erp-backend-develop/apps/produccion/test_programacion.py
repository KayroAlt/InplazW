"""Pruebas del módulo Programación (cronogramas semanales por área)."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

from apps.produccion.models import OrdenProduccion, PlanProduccion, PlanVersion
from apps.produccion.services import programacion_service as svc
from apps.recursos.models import AreaProduccion, CapacidadExtrusion, Equipo, Maquinaria

URL = "/api/v1/produccion/cronogramas/"
LUNES = date(2026, 12, 21)


def momento(dia: date, hora: int = 12) -> datetime:
    return datetime(dia.year, dia.month, dia.day, hora, 0, tzinfo=svc.ZONA_OPERATIVA)


@contextmanager
def reloj(dt: datetime):
    """Congela la hora usada por el servicio."""
    with patch.object(svc.timezone, "now", return_value=dt):
        yield


def id_cartera(orden, objetivo, ruta, fases=None, estado="aprobada_jefe", avance=0.0):
    return {
        "id": orden.id,
        "numero": orden.numero,
        "estado": estado,
        "objetivo": str(objetivo),
        "kg_objetivo": str(objetivo),
        "avance": avance,
        "ruta": [{"clave": svc.normalizar(r), "nombre": r} for r in ruta],
        "fases": fases or [],
    }


def fase(nombre, producido):
    return {"clave": svc.normalizar(nombre), "nombre": nombre, "producido": str(producido)}


class ProgramacionBase(TestCase):
    def setUp(self):
        # Las semanas vencidas se cierran solas: las pruebas no deben depender de la fecha real.
        congelado = reloj(momento(LUNES))
        congelado.__enter__()
        self.addCleanup(congelado.__exit__, None, None, None)
        User = get_user_model()
        self.jefe = User.objects.create_user(username="jefe", email="jefe@inplaz.test", password="x")
        self.jefe.groups.add(Group.objects.get_or_create(name="Jefe de Producción")[0])
        self.operador = User.objects.create_user(username="operador", email="operador@inplaz.test", password="x")

        self.ext = AreaProduccion.objects.create(nombre="Extrusión")
        self.flex = AreaProduccion.objects.create(nombre="Flexografía")
        self.ext1 = self._maquina("EXT-01", self.ext)
        self.ext2 = self._maquina("EXT-02", self.ext)
        self.flex1 = self._maquina("FLEX-01", self.flex)

        self.o1 = self._orden("OT-00001", 200)
        self.o2 = self._orden("OT-00002", 100)
        self.o3 = self._orden("OT-00003", 80)
        self.cartera = {
            "resumen": {},
            "results": [{
                "id": 1, "numero": "PED-001", "cliente": "Cliente Andino",
                "fecha_entrega": "2026-12-26T12:00:00+00:00",
                "productos": [
                    {"id": 11, "nombre": "Bolsa impresa", "objetivo": "200", "importe_bs": "7200",
                     "unidad": "kg", "especificaciones": {"material": "BD negro", "ancho": "40", "largo": "60"},
                     "ruta": [], "ids": [id_cartera(self.o1, 200, ["Extrusión", "Flexografía"],
                                                     [fase("Extrusión", 50), fase("Flexografía", 0)])]},
                    {"id": 12, "nombre": "Bobina natural", "objetivo": "100", "importe_bs": "3000",
                     "unidad": "kg", "especificaciones": {}, "ruta": [],
                     "ids": [id_cartera(self.o2, 100, ["Paso 1 - extrusion"])]},
                    {"id": 13, "nombre": "Bolsa terminada", "objetivo": "80", "importe_bs": None,
                     "unidad": "kg", "especificaciones": {}, "ruta": [],
                     "ids": [id_cartera(self.o3, 80, ["Extrusión"], estado="completada", avance=100)]},
                ],
            }],
        }
        patcher = patch.object(svc, "obtener_cartera_pedidos_ids", side_effect=lambda params: self.cartera)
        patcher.start()
        self.addCleanup(patcher.stop)
        procesados = patch.object(svc, "kg_procesados", side_effect=self._procesados)
        procesados.start()
        self.addCleanup(procesados.stop)
        self.procesado = {}
        # Etapas ya finalizadas por ID: {orden_id: {"Extrusión"}}.
        self.terminadas = {}
        terminadas = patch.object(svc, "etapas_terminadas", side_effect=lambda ids: self.terminadas)
        terminadas.start()
        self.addCleanup(terminadas.stop)

        self.api = APIClient()
        self.api.force_authenticate(self.jefe)

    def _procesados(self, orden_ids, area, inicio, fin, ratios=None):
        return {i: Decimal(str(self.procesado.get((i, area, inicio.date()), 0))) for i in orden_ids}

    def _maquina(self, codigo, area):
        equipo = Equipo.objects.create(codigo=codigo, nombre=codigo, tipo_equipo="maquinaria")
        Maquinaria.objects.create(equipo=equipo, area_produccion=area)
        return equipo

    def _orden(self, numero, cantidad):
        ahora = momento(LUNES)
        return OrdenProduccion.objects.create(
            numero=numero, cantidad_planificada=cantidad,
            fecha_inicio_planificada=ahora, fecha_fin_planificada=ahora,
        )

    def crear(self, lineas, area=None, fecha=LUNES, cliente=None):
        cliente = cliente or self.api
        return cliente.post(URL, {
            "area_produccion": (area or self.ext).id,
            "fecha_inicio": fecha.isoformat(),
            "lineas": lineas,
        }, format="json")

    def linea(self, orden, equipo=None, kg="100.00", **extra):
        return {"orden_produccion": orden.id, "equipo": (equipo or self.ext1).id,
                "cantidad_programada": kg, **extra}


class CalendarioTests(TestCase):
    def test_jornada_operativa_corta_a_las_7(self):
        self.assertEqual(svc.jornada_operativa(momento(LUNES, 6)), LUNES - timedelta(days=1))
        self.assertEqual(svc.jornada_operativa(momento(LUNES, 7)), LUNES)

    def test_semana_y_ventana(self):
        self.assertEqual(svc.semana_de(date(2026, 12, 24)), (LUNES, date(2026, 12, 27)))
        inicio, fin = svc.ventana_semana(LUNES)
        self.assertEqual(inicio, momento(LUNES, 7))
        self.assertEqual(fin, momento(LUNES + timedelta(days=7), 7))

    def test_coincidencia_de_areas_sin_tildes(self):
        self.assertTrue(svc.coincide_area("Extrusión", "Paso 1 - extrusion"))
        self.assertTrue(svc.coincide_area("Flexografía", "flexografia"))
        self.assertFalse(svc.coincide_area("Extrusión", "Confección"))
        self.assertFalse(svc.coincide_area("", "Extrusión"))

    def test_kg_de_un_resultado(self):
        self.assertEqual(svc._kg_resultado("10", "bolsas", "2.5", None), Decimal("2.5"))
        self.assertEqual(svc._kg_resultado("12", "Kg", None, None), Decimal("12"))
        self.assertEqual(svc._kg_resultado("100", "bolsas", None, Decimal("0.02")), Decimal("2.00"))
        self.assertEqual(svc._kg_resultado("100", "bolsas", None, None), Decimal("0"))

    def test_kg_procesados_filtra_por_area(self):
        filas = [
            {"cantidad": "40", "unidad_medida": "kg", "peso_obtenido": None,
             "produccion_operacion__orden_ruta__orden_produccion_id": 7,
             "produccion_operacion__ruta_operacion__ruta_paso__nombre": "Extrusión"},
            {"cantidad": "99", "unidad_medida": "kg", "peso_obtenido": None,
             "produccion_operacion__orden_ruta__orden_produccion_id": 7,
             "produccion_operacion__ruta_operacion__ruta_paso__nombre": "Flexografía"},
        ]
        qs = MagicMock()
        qs.exclude.return_value.exclude.return_value.values.return_value = filas
        with patch.object(svc.ResultadoProduccion.objects, "filter", return_value=qs):
            inicio, fin = svc.ventana_semana(LUNES)
            self.assertEqual(svc.kg_procesados([7], "Extrusión", inicio, fin), {7: Decimal("40")})


class CrearYValidarTests(ProgramacionBase):
    def test_crea_borrador_numerado_desde_100_en_lunes(self):
        with reloj(momento(LUNES + timedelta(days=1))):
            r = self.crear([self.linea(self.o1, kg="150"), self.linea(self.o2, self.ext2, kg="60",
                                                                       fecha_programada="2026-12-23")],
                           fecha=date(2026, 12, 24))
        self.assertEqual(r.status_code, 201, r.data)
        c = r.data["cronograma"]
        self.assertEqual((c["numero"], c["fecha_inicio"], c["fecha_fin"]), (100, "2026-12-21", "2026-12-27"))
        self.assertEqual(c["estado_visual"], "borrador")
        self.assertEqual(r.data["totales"]["kg_plan"], "210.00")
        self.assertEqual([m["equipo"]["codigo"] for m in r.data["maquinas"]], ["EXT-01", "EXT-02"])

    def test_solo_jefatura_modifica_pero_todos_consultan(self):
        operador = APIClient()
        operador.force_authenticate(self.operador)
        self.assertEqual(self.crear([self.linea(self.o1)], cliente=operador).status_code, 403)
        self.assertEqual(operador.get(URL).status_code, 200)

    def test_rechaza_lineas_invalidas(self):
        casos = [
            ([self.linea(self.o1, self.flex1)], "no pertenece al área"),
            ([self.linea(self.o1, kg="151")], "excede el saldo libre"),
            ([self.linea(self.o3)], "finalizado"),
            ([self.linea(self.o1), self.linea(self.o1, self.ext2)], "una sola línea por ID"),
            ([self.linea(self.o1, fecha_programada="2026-12-28")], "debe estar entre"),
        ]
        for lineas, mensaje in casos:
            with self.subTest(mensaje=mensaje):
                r = self.crear(lineas)
                self.assertEqual(r.status_code, 400)
                self.assertIn(mensaje, r.data["detail"])
        self.assertFalse(PlanProduccion.objects.exists())

    def test_rechaza_id_cuya_ruta_no_incluye_el_area(self):
        r = self.crear([self.linea(self.o2, self.flex1, kg="10")], area=self.flex)
        self.assertEqual(r.status_code, 400)
        self.assertIn("no incluye Flexografía", r.data["detail"])

    def test_un_cronograma_por_area_y_semana(self):
        self.assertEqual(self.crear([self.linea(self.o1)]).status_code, 201)
        r = self.crear([self.linea(self.o2)], fecha=LUNES + timedelta(days=3))
        self.assertEqual(r.status_code, 400)
        self.assertIn("Ya existe el cronograma N° 100", r.data["detail"])

    def test_lo_reservado_en_otra_semana_reduce_el_saldo_libre(self):
        self.assertEqual(self.crear([self.linea(self.o1, kg="100")]).status_code, 201)
        r = self.crear([self.linea(self.o1, kg="60")], fecha=LUNES + timedelta(days=7))
        self.assertEqual(r.status_code, 400)
        self.assertIn("(50,00 kg)", r.data["detail"])
        self.assertEqual(self.crear([self.linea(self.o1, kg="50")], fecha=LUNES + timedelta(days=7)).status_code, 201)

    def test_edita_y_elimina_solo_borradores(self):
        plan_id = self.crear([self.linea(self.o1)]).data["cronograma"]["id"]
        r = self.api.patch(f"{URL}{plan_id}/", {"lineas": [self.linea(self.o2, kg="40")]}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["totales"]["kg_plan"], "40.00")
        with reloj(momento(LUNES)):
            self.api.post(f"{URL}{plan_id}/publicar/")
        self.assertEqual(self.api.delete(f"{URL}{plan_id}/").status_code, 400)
        self.assertEqual(self.api.patch(f"{URL}{plan_id}/", {"lineas": []}, format="json").status_code, 400)


    def test_un_borrador_no_borra_el_cambio_de_otra_persona(self):
        r = self.crear([self.linea(self.o1)])
        plan_id, visto = r.data["cronograma"]["id"], r.data["cronograma"]["actualizado_en"]

        def guardar(visto, *lineas):
            return self.api.patch(f"{URL}{plan_id}/", {"lineas": lineas, "visto": visto}, format="json")

        # Dos personas lo abren; la segunda guarda después que la primera.
        with reloj(momento(LUNES, 8)):
            r = guardar(visto, self.linea(self.o1), self.linea(self.o2, kg="40"))
            self.assertEqual(r.status_code, 200, r.data)
            otra = guardar(visto, self.linea(self.o1, kg="90"))
            self.assertEqual(otra.status_code, 400)
            self.assertIn("Otra persona cambió este borrador", otra.data["detail"])
            self.assertEqual(PlanProduccion.objects.get(pk=plan_id).detalles.count(), 2)
            nuevo = r.data["cronograma"]["actualizado_en"]
            self.assertEqual(guardar(nuevo, self.linea(self.o1, kg="90")).status_code, 200)


class CicloDeVidaTests(ProgramacionBase):
    def test_publicar_reprogramar_cerrar_y_siguiente_ciclo(self):
        plan_id = self.crear([self.linea(self.o1, kg="150"), self.linea(self.o2, self.ext2, kg="100")]).data["cronograma"]["id"]

        with reloj(momento(LUNES + timedelta(days=1))):
            r = self.api.post(f"{URL}{plan_id}/publicar/")
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(r.data["cronograma"]["estado_visual"], "vigente")

            sin_motivo = self.api.post(f"{URL}{plan_id}/reprogramar/", {
                "motivo": "", "lineas": [self.linea(self.o1, kg="120")]}, format="json")
            self.assertEqual(sin_motivo.status_code, 400)

            r = self.api.post(f"{URL}{plan_id}/reprogramar/", {
                "motivo": "Falla en EXT-02", "lineas": [self.linea(self.o1, kg="120"), self.linea(self.o2, kg="100")],
            }, format="json")
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(r.data["cronograma"]["version"], 1)
            historial = self.api.get(f"{URL}{plan_id}/historial/").data
            self.assertEqual(historial[0]["version"], 0)
            self.assertEqual(historial[0]["motivo"], "Falla en EXT-02")
            self.assertEqual({l["equipo_codigo"] for l in historial[0]["lineas"]}, {"EXT-01", "EXT-02"})

            antes = self.api.post(f"{URL}{plan_id}/cerrar/")
            self.assertEqual(antes.status_code, 400)
            self.assertIn("2026-12-28 a las 07:00", antes.data["detail"])

        # Se produjeron 80 kg del ID 1 durante la semana.
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 80
        with reloj(momento(LUNES + timedelta(days=7), 8)):
            tablero = self.api.get(f"{URL}{plan_id}/tablero/").data
            self.assertEqual(tablero["cronograma"]["estado_visual"], "cerrado")
            ext1 = tablero["maquinas"][0]
            self.assertEqual(ext1["lineas"][0]["kg_procesados"], "80.00")
            self.assertEqual(ext1["lineas"][0]["kg_saldo"], "40.00")
            self.assertEqual(ext1["totales"]["cumplimiento"], 36.36)

            # Cerrarlo a mano después del corte no cambia nada.
            r = self.api.post(f"{URL}{plan_id}/cerrar/")
            self.assertEqual(r.status_code, 200, r.data)
            self.assertTrue(r.data["cronograma"]["cierre_automatico"])
            plan = PlanProduccion.objects.get(pk=plan_id)
            self.assertIsNone(plan.cerrado_por)
            self.assertEqual(plan.cerrado_en, momento(LUNES + timedelta(days=7), 7))
            self.assertEqual(len(plan.evaluacion_cierre["lineas"]), 2)

            # En la cartera, Extrusión del ID 1 ahora suma 130 kg (50 previos + 80).
            self.cartera["results"][0]["productos"][0]["ids"][0]["fases"][0]["producido"] = "130"
            r = self.api.post(f"{URL}{plan_id}/siguiente-ciclo/")
            self.assertEqual(r.status_code, 201, r.data)
            nuevo = r.data["cronograma"]
            self.assertEqual((nuevo["fecha_inicio"], nuevo["estado"], nuevo["origen"]["id"]),
                             ("2026-12-28", "borrador", plan_id))
            kg = {l["orden_produccion"]["numero"]: l["kg_plan"] for m in r.data["maquinas"] for l in m["lineas"]}
            self.assertEqual(kg, {"OT-00001": "40.00", "OT-00002": "100.00"})

            otra_vez = self.api.post(f"{URL}{plan_id}/siguiente-ciclo/")
            self.assertEqual(otra_vez.status_code, 400)
        self.assertEqual(PlanVersion.objects.count(), 1)

    def test_reprogramar_no_borra_el_cambio_de_otra_persona(self):
        plan_id = self.crear([self.linea(self.o1, kg="150")]).data["cronograma"]["id"]

        def reprogramar(version, *lineas):
            datos = {"motivo": "Cambio", "version": version, "lineas": lineas}
            return self.api.post(f"{URL}{plan_id}/reprogramar/", datos, format="json")

        with reloj(momento(LUNES + timedelta(days=1))):
            self.assertEqual(self.api.post(f"{URL}{plan_id}/publicar/").status_code, 200)
            # Dos personas abren la V0; la segunda guarda después que la primera.
            self.assertEqual(reprogramar(0, self.linea(self.o1, kg="150"), self.linea(self.o2, kg="100")).status_code, 200)
            r = reprogramar(0, self.linea(self.o1, kg="90"))
            self.assertEqual(r.status_code, 400)
            self.assertIn("guardó la V1 mientras cambiabas la V0", r.data["detail"])
            detalles = PlanProduccion.objects.get(pk=plan_id).detalles
            self.assertEqual(detalles.count(), 2)
            self.assertEqual(reprogramar(1, self.linea(self.o1, kg="90"), self.linea(self.o2, kg="100")).status_code, 200)

    def test_reprogramar_conserva_los_id_terminados(self):
        plan_id = self.crear([self.linea(self.o1, kg="150"), self.linea(self.o2, self.ext2, kg="100")]).data["cronograma"]["id"]
        self.api.post(f"{URL}{plan_id}/publicar/")
        # El ID 2 terminó Extrusión con 95 de 100 kg.
        self.procesado[(self.o2.id, "Extrusión", LUNES)] = 95
        self.cartera["results"][0]["productos"][1]["ids"][0]["fases"] = [fase("Extrusión", 95)]
        self.terminadas[self.o2.id] = {"Extrusión"}

        def reprogramar(*lineas):
            return self.api.post(f"{URL}{plan_id}/reprogramar/", {"motivo": "Cambio", "lineas": lineas}, format="json")

        lineas = {l["orden_produccion"]["numero"]: l["terminado"]
                  for m in self.api.get(f"{URL}{plan_id}/tablero/").data["maquinas"] for l in m["lineas"]}
        self.assertEqual(lineas, {"OT-00001": False, "OT-00002": True})
        for cambio in (self.linea(self.o2, self.ext2, kg="90"), self.linea(self.o2, self.ext1, kg="100")):
            r = reprogramar(self.linea(self.o1, kg="120"), cambio)
            self.assertEqual(r.status_code, 400)
            self.assertIn("ya terminó en Extrusión. Déjalo", r.data["detail"])
        r = reprogramar(self.linea(self.o1, kg="120"), self.linea(self.o2, self.ext2, kg="100"))
        self.assertEqual((r.status_code, r.data["cronograma"]["version"]), (200, 1), r.data)

        # Igual si el ID entero ya está completado; también se puede quitar, pero no volver a añadir.
        self.cartera["results"][0]["productos"][1]["ids"][0]["estado"] = "completada"
        r = reprogramar(self.linea(self.o1, kg="110"), self.linea(self.o2, self.ext2, kg="100"))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(reprogramar(self.linea(self.o1, kg="110")).status_code, 200)
        r = reprogramar(self.linea(self.o1, kg="110"), self.linea(self.o2, self.ext2, kg="100"))
        self.assertIn("ya está finalizado", r.data["detail"])

    def test_reprogramar_no_descuenta_dos_veces_lo_producido_en_la_semana(self):
        plan_id = self.crear([self.linea(self.o1, kg="150")]).data["cronograma"]["id"]
        self.api.post(f"{URL}{plan_id}/publicar/")
        # 80 de los 150 kg del plan ya están hechos: el ID suma 130 de 200 y le quedan 70.
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 80
        self.cartera["results"][0]["productos"][0]["ids"][0]["fases"][0]["producido"] = "130"
        for kg, estado in (("150", 200), ("151", 400)):
            r = self.api.post(f"{URL}{plan_id}/reprogramar/", {
                "motivo": "Cambio", "lineas": [self.linea(self.o1, kg=kg)]}, format="json")
            self.assertEqual(r.status_code, estado, r.data)

    def test_un_area_terminada_no_deja_saldo(self):
        self.terminadas[self.o1.id] = {"Extrusión"}
        r = self.crear([self.linea(self.o1, kg="10")])
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya terminó en Extrusión", r.data["detail"])
        pendientes = self.api.get(f"{URL}pendientes/", {"area": self.ext.id}).data
        filas = pendientes if isinstance(pendientes, list) else pendientes["results"]
        self.assertEqual([p["orden_produccion"]["numero"] for p in filas], ["OT-00002"])

    def test_no_publica_vacio_ni_semanas_pasadas(self):
        vacio = self.crear([]).data["cronograma"]["id"]
        with reloj(momento(LUNES)):
            self.assertIn("al menos un ID", self.api.post(f"{URL}{vacio}/publicar/").data["detail"])
        pasado = self.crear([self.linea(self.o1)], fecha=LUNES - timedelta(days=7)).data["cronograma"]["id"]
        with reloj(momento(LUNES)):
            self.assertIn("ya terminó", self.api.post(f"{URL}{pasado}/publicar/").data["detail"])

    def test_estado_futuro(self):
        plan_id = self.crear([self.linea(self.o1)], fecha=LUNES + timedelta(days=7)).data["cronograma"]["id"]
        with reloj(momento(LUNES)):
            r = self.api.post(f"{URL}{plan_id}/publicar/")
        self.assertEqual(r.data["cronograma"]["estado_visual"], "publicado_futuro")


class CierreAutomaticoTests(ProgramacionBase):
    SIGUIENTE = LUNES + timedelta(days=7)

    def publicado(self, *lineas):
        plan_id = self.crear(list(lineas)).data["cronograma"]["id"]
        self.assertEqual(self.api.post(f"{URL}{plan_id}/publicar/").status_code, 200)
        return plan_id

    def producir(self, kg):
        """Registra kg del ID 1 en la semana cerrada (partía de 50 kg hechos)."""
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = kg
        self.cartera["results"][0]["productos"][0]["ids"][0]["fases"][0]["producido"] = str(50 + kg)

    def pendientes(self, **params):
        r = self.api.get(URL + "pendientes/", {"area": self.ext.id, **params})
        self.assertEqual(r.status_code, 200, r.data)
        return {f["orden_produccion"]["numero"]: f for f in r.data}

    def test_cierra_a_las_7_del_lunes_y_no_antes(self):
        plan_id = self.publicado(self.linea(self.o1))
        with reloj(momento(self.SIGUIENTE, 6)):
            self.api.get(URL)
            self.assertEqual(PlanProduccion.objects.get(pk=plan_id).estado, "publicado")
        operador = APIClient()
        operador.force_authenticate(self.operador)
        with reloj(momento(self.SIGUIENTE, 7)):
            # Basta con que cualquiera abra Programación, aunque solo consulte.
            self.assertEqual(operador.get(URL).data[0]["estado_visual"], "cerrado")
        plan = PlanProduccion.objects.get(pk=plan_id)
        self.assertEqual((plan.estado, plan.cerrado_en), ("cerrado", momento(self.SIGUIENTE, 7)))

    def test_lo_no_terminado_vuelve_como_saldo_sugerido(self):
        self.publicado(self.linea(self.o1, kg="120"), self.linea(self.o2, self.ext2, kg="60"))
        self.assertIsNone(self.pendientes()["OT-00001"]["arrastre"])
        self.producir(80)
        with reloj(momento(self.SIGUIENTE, 8)):
            filas = self.pendientes()
        a_medias, sin_empezar = filas["OT-00001"], filas["OT-00002"]
        self.assertEqual((a_medias["arrastre"]["kg_saldo"], a_medias["kg_libre"]), ("40.00", "70.00"))
        self.assertEqual((a_medias["arrastre"]["cronograma"]["numero"], a_medias["arrastre"]["equipo"]), (100, self.ext1.id))
        self.assertEqual((sin_empezar["arrastre"]["kg_saldo"], sin_empezar["kg_libre"]), ("60.00", "100.00"))
        self.assertEqual(sin_empezar["arrastre"]["equipo"], self.ext2.id)

    def test_no_sugiere_lo_ya_reprogramado_ni_lo_producido_despues(self):
        self.publicado(self.linea(self.o1, kg="120"), self.linea(self.o2, kg="60"))
        self.producir(80)
        with reloj(momento(self.SIGUIENTE, 8)):
            self.procesado[(self.o2.id, "Extrusión", self.SIGUIENTE)] = 45
            nuevo = self.crear([self.linea(self.o1, kg="40")], fecha=self.SIGUIENTE).data["cronograma"]["id"]
            filas = self.pendientes()
            self.assertIsNone(filas["OT-00001"]["arrastre"])
            self.assertEqual(filas["OT-00002"]["arrastre"]["kg_saldo"], "15.00")
            # Desde el propio cronograma nuevo se sigue viendo de dónde viene.
            self.assertEqual(self.pendientes(cronograma=nuevo)["OT-00001"]["arrastre"]["kg_saldo"], "40.00")

    def test_anular_despues_del_cierre_vuelve_a_sugerir_los_kg(self):
        plan_id = self.publicado(self.linea(self.o1, kg="100"))
        self.producir(100)
        with reloj(momento(self.SIGUIENTE, 8)):
            self.assertIsNone(self.pendientes()["OT-00001"]["arrastre"])
            # El lunes se anula una pieza de 30 kg del domingo: la semana cerrada no cambia, pero falta hacerla.
            self.producir(70)
            arrastre = self.pendientes()["OT-00001"]["arrastre"]
            self.assertEqual((arrastre["kg_procesados"], arrastre["kg_saldo"]), ("70.00", "30.00"))
            r = self.api.post(f"{URL}{plan_id}/siguiente-ciclo/")
            self.assertEqual((r.status_code, r.data["totales"]["kg_plan"]), (201, "30.00"), r.data)

    def test_id_terminado_no_vuelve(self):
        self.publicado(self.linea(self.o1, kg="120"))
        self.producir(120)
        with reloj(momento(self.SIGUIENTE, 8)):
            self.assertIsNone(self.pendientes()["OT-00001"]["arrastre"])

    def test_borrador_vencido_no_retiene_kg_ni_se_cierra(self):
        plan_id = self.crear([self.linea(self.o1, kg="150")]).data["cronograma"]["id"]
        self.assertEqual(self.pendientes()["OT-00001"]["kg_libre"], "0.00")
        with reloj(momento(self.SIGUIENTE, 8)):
            fila = self.pendientes()["OT-00001"]
        self.assertEqual((fila["kg_libre"], fila["arrastre"]), ("150.00", None))
        self.assertEqual(PlanProduccion.objects.get(pk=plan_id).estado, "borrador")

    def test_siguiente_ciclo_con_semana_ya_creada_orienta(self):
        plan_id = self.publicado(self.linea(self.o1, kg="100"))
        with reloj(momento(self.SIGUIENTE, 8)):
            self.crear([self.linea(self.o2, kg="10")], fecha=self.SIGUIENTE)
            r = self.api.post(f"{URL}{plan_id}/siguiente-ciclo/")
            cierre = self.api.get(f"{URL}{plan_id}/evaluacion/").data["cierre"]
        self.assertEqual(cierre["siguiente"]["numero"], 101)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Añadir saldos", r.data["detail"])

    def test_un_cronograma_danado_no_bloquea_a_los_demas(self):
        malo = self.publicado(self.linea(self.o1, kg="100"))
        bueno = self.crear([self.linea(self.o1, self.flex1, kg="100")], area=self.flex).data["cronograma"]["id"]
        self.api.post(f"{URL}{bueno}/publicar/")
        original = svc.tablero

        def tablero(plan, **kwargs):
            if plan.pk == malo:
                raise RuntimeError("datos dañados")
            return original(plan, **kwargs)

        with reloj(momento(self.SIGUIENTE, 8)), patch.object(svc, "tablero", side_effect=tablero), \
                self.assertLogs(svc.logger, "ERROR"):
            self.assertEqual(self.api.get(URL).status_code, 200)
        self.assertEqual(PlanProduccion.objects.get(pk=malo).estado, "publicado")
        self.assertEqual(PlanProduccion.objects.get(pk=bueno).estado, "cerrado")


class LecturasTests(ProgramacionBase):
    def test_pendientes_del_area_con_saldo_libre(self):
        self.crear([self.linea(self.o1, kg="100")])
        r = self.api.get(URL + "pendientes/", {"area": self.ext.id})
        self.assertEqual(r.status_code, 200)
        filas = {f["orden_produccion"]["numero"]: f for f in r.data}
        self.assertEqual(set(filas), {"OT-00001", "OT-00002"})
        self.assertEqual(filas["OT-00001"]["kg_saldo_area"], "150.00")
        self.assertEqual(filas["OT-00001"]["kg_libre"], "50.00")
        self.assertEqual(filas["OT-00001"]["importe_bs"], "7200.00")
        self.assertEqual(self.api.get(URL + "pendientes/", {"area": self.ext.id, "search": "bobina"}).data[0]
                         ["orden_produccion"]["numero"], "OT-00002")

    def test_tablero_incluye_maquinas_sin_carga_y_resumen_del_area(self):
        plan_id = self.crear([self.linea(self.o1, kg="100")]).data["cronograma"]["id"]
        t = self.api.get(f"{URL}{plan_id}/tablero/").data
        self.assertEqual([(m["equipo"]["codigo"], len(m["lineas"])) for m in t["maquinas"]], [("EXT-01", 1), ("EXT-02", 0)])
        self.assertEqual(t["resumen"]["ids_pendientes_area"], 2)
        self.assertEqual(t["resumen"]["kg_pendientes_area"], "250.00")
        self.assertEqual(t["resumen"]["kg_libres"], "150.00")
        self.assertEqual(t["maquinas"][0]["lineas"][0]["importe_bs"], "7200.00")
        fases = t["maquinas"][0]["lineas"][0]["fases"]
        self.assertEqual([(f["etapa"], f["hecho_kg"], f["pendiente_kg"]) for f in fases],
                         [("Extrusión", "50.00", "150.00"), ("Flexografía", "0.00", "200.00")])

    def test_tablero_integral_suma_areas_publicadas(self):
        with reloj(momento(LUNES)):
            a = self.crear([self.linea(self.o1, kg="100")]).data["cronograma"]["id"]
            b = self.crear([self.linea(self.o1, self.flex1, kg="200")], area=self.flex).data["cronograma"]["id"]
            self.api.post(f"{URL}{a}/publicar/")
            self.api.post(f"{URL}{b}/publicar/")
            r = self.api.get(URL + "tablero-integral/", {"semana": "2026-12-23"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([t["cronograma"]["area"]["nombre"] for t in r.data["areas"]], ["Extrusión", "Flexografía"])
        self.assertEqual(r.data["resumen"]["kg_plan"], "300.00")
        self.assertEqual(r.data["resumen"]["ids"], 1)

    def test_tablero_integral_dice_que_falta_programar_en_cada_area(self):
        self.crear([self.linea(self.o1, kg="100")])
        self.crear([self.linea(self.o2, kg="100")], fecha=LUNES + timedelta(days=7))
        r = self.api.get(URL + "tablero-integral/", {"semana": "2026-12-21", "incluir_borradores": 1})
        self.assertEqual([t["cronograma"]["estado"] for t in r.data["areas"]], ["borrador"])
        cartera = {c["area"]: (c["kg_libres"], c["entregas_sin_programar"]) for c in r.data["cartera"]}
        # OT-1 tiene 150 kg de saldo y 100 programados; OT-2 está entero en la semana siguiente.
        self.assertEqual(cartera[self.ext.id], ("50.00", ["2026-12-26"]))
        self.assertEqual(cartera[self.flex.id], ("200.00", ["2026-12-26"]))
        self.assertEqual(len(cartera), AreaProduccion.objects.count())

    def test_sin_kg_libres_no_quedan_entregas_por_programar(self):
        self.crear([self.linea(self.o1, kg="150"), self.linea(self.o2, kg="100")])
        r = self.api.get(URL + "tablero-integral/", {"semana": "2026-12-21"})
        fila = next(c for c in r.data["cartera"] if c["area"] == self.ext.id)
        self.assertEqual((fila["kg_libres"], fila["entregas_sin_programar"]), ("0.00", []))

    def test_areas_da_los_kg_por_hora_de_cada_extrusora(self):
        def capacidad(material, kg_h, ancho_max):
            CapacidadExtrusion.objects.create(
                maquinaria=self.ext1.maquinaria, material=material, ancho_min=5, ancho_max=ancho_max, micronaje_min=8,
                micronaje_max=300, kg_h=kg_h, capas=3,
            )
        capacidad("PEAD", "45", 60)
        capacidad("PEAD", "40", 120)
        capacidad("PEBD", "55.5", 120)
        maquinas = {m["codigo"]: m["kg_h"] for a in self.api.get(URL + "areas/").data["areas"] for m in a["maquinas"]}
        self.assertEqual(maquinas, {"EXT-01": {"PEAD": "40.00", "PEBD": "55.50"}, "EXT-02": {}, "FLEX-01": {}})

    def test_calendario_y_areas(self):
        self.crear([self.linea(self.o1)])
        lista = self.api.get(URL, {"desde": "2026-12-01", "hasta": "2026-12-31"}).data
        self.assertEqual([(c["numero"], c["ids"], c["kg_plan"]) for c in lista], [(100, 1, "100.00")])
        areas = self.api.get(URL + "areas/").data
        self.assertTrue(areas["puede_programar"])
        self.assertEqual({a["nombre"]: len(a["maquinas"]) for a in areas["areas"]}, {"Extrusión": 2, "Flexografía": 1, "Refilado": 0})


class RutaComercialTests(ProgramacionBase):
    """IDs recién generados (sin OrdenRuta) usan la ruta prevista del producto."""

    def setUp(self):
        super().setUp()
        self.o4 = self._orden("OT-00016", 6500)
        self.cartera["results"][0]["productos"].append({
            "id": 14, "nombre": "BLS PEBD BLANCO", "objetivo": "6500", "importe_bs": "234000", "unidad": "kg",
            "especificaciones": {"material": "PEBD"}, "ruta": [],
            "ids": [{**id_cartera(self.o4, 6500, []), "ruta": [], "fases": []}],
        })

    def test_id_sin_ruta_aparece_con_la_ruta_comercial_y_se_puede_programar(self):
        with patch.object(svc, "_rutas_comerciales", return_value={14: ["Extrusión", "Confección"]}) as rutas:
            r = self.api.get(URL + "pendientes/", {"area": self.ext.id})
            fila = next(f for f in r.data if f["orden_produccion"]["numero"] == "OT-00016")
            self.assertEqual(fila["ruta_origen"], "comercial")
            self.assertEqual([f["etapa"] for f in fila["fases"]], ["Extrusión", "Confección", "Almacenes"])
            self.assertEqual(fila["fases"][0]["pendiente_kg"], "6500.00")
            self.assertEqual(fila["kg_libre"], "6500.00")
            self.assertEqual(self.crear([self.linea(self.o4, kg="3000")]).status_code, 201)
            flex = self.api.get(URL + "pendientes/", {"area": self.flex.id}).data
            self.assertNotIn("OT-00016", [f["orden_produccion"]["numero"] for f in flex])
        rutas.assert_called()

    def test_sin_especificacion_no_rompe(self):
        self.assertEqual(svc._rutas_comerciales([999999]), {})
        self.assertEqual(svc._rutas_comerciales([]), {})
