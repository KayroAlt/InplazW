"""Pruebas de entrega con recepción, devoluciones y consumo por ID."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from apps.inventario.models import DevolucionMezcla, MovimientoMezcla, RecepcionMezcla
from apps.inventario.test_mezclado import MARTES, URL, MezcladoBase
from apps.produccion.test_programacion import momento, reloj


class DistribucionTests(MezcladoBase):
    def setUp(self):
        super().setUp()
        self.operador.groups.add(Group.objects.get_or_create(name="Operador de Producción")[0])
        self.extrusion = self.lectura
        almacen = get_user_model().objects.create_user(username="almacen", email="almacen@inplaz.test", password="x")
        almacen.groups.add(Group.objects.get(name="Almacenes"))
        self.almacen = self._cliente(almacen)
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        orden = self.programar(200).data["ordenes"][0]
        self.ejecutar(orden, orden["preparadas"][0], 200)
        self.salida(self.o1, 200)
        self.entrega = MovimientoMezcla.objects.get(tipo="salida")

    def recibir(self, kg, motivo="", cliente=None):
        return (cliente or self.extrusion).post(
            f"{URL}distribucion/{self.entrega.id}/recibir/", {"kg_recibidos": str(kg), "motivo": motivo}, format="json")

    def devolver(self, kg, cliente=None, motivo="Sobrante"):
        return (cliente or self.extrusion).post(
            f"{URL}devoluciones/", {"orden_produccion": self.o1.id, "kg": str(kg), "motivo": motivo}, format="json")

    def cerrar(self, devolucion, accion="recibir", cliente=None, **datos):
        return (cliente or self.almacen).post(f"{URL}devoluciones/{devolucion['id']}/{accion}/", datos, format="json")

    def consumo(self):
        r = self.api.get(f"{URL}distribucion/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["consumos"][0]

    def producir(self, kg, hora=11):
        self.resultados.append({"orden_id": self.o1.id, "equipo_id": self.ext1.id, "kg": Decimal(str(kg)),
                                "momento": momento(MARTES, hora)})

    def test_recibe_el_operador_y_no_el_jefe(self):
        self.assertEqual(self.recibir(200, cliente=self.api).status_code, 403)
        self.assertEqual(self.recibir(200, cliente=self.almacen).status_code, 403)
        datos = self.extrusion.get(f"{URL}distribucion/").data
        self.assertEqual((datos["puede_recibir"], datos["puede_devolver"], datos["puede_recibir_devolucion"]), (True, True, False))
        self.assertIsNone(datos["entregas"][0]["recepcion"])
        self.assertEqual(self.recibir(200).status_code, 200)
        self.assertEqual(self.recibir(200).status_code, 400)
        self.assertEqual((self.consumo()["kg_recibido"], self.consumo()["kg_en_transito"]), ("200.000", "0.000"))

    def test_en_transito_cubre_la_necesidad_pero_no_se_devuelve(self):
        self.assertEqual(self.necesidad()["ids"][0]["kg_por_suministrar"], "0.000")
        self.assertEqual(self.consumo()["kg_consumo_real"], "0.000")
        self.assertEqual(self.devolver(10).status_code, 400)

    def test_dice_si_extrusion_ya_termino(self):
        self.assertFalse(self.consumo()["terminado"])
        self.terminadas[self.o1.id] = {"Extrusión"}
        self.assertTrue(self.consumo()["terminado"])

    def test_faltante_exige_motivo_y_vuelve_a_faltar(self):
        self.assertEqual(self.recibir("200.001").status_code, 400)
        self.assertIn("motivo", self.recibir(190).data["detail"])
        r = self.recibir(190, "Bolsa rota")
        self.assertEqual((r.status_code, r.data["recepcion"]["diferencia"]), (200, "-10.000"))
        self.assertEqual(self.necesidad()["ids"][0]["kg_por_suministrar"], "10.000")

    def test_recibida_no_se_anula(self):
        self.recibir(200)
        self.assertTrue(self.kardex()["movimientos"][0]["recibida"])
        r = self.api.post(f"{URL}kardex/{self.entrega.id}/anular/", {"motivo": "Error"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("devolución", r.data["detail"])

    def test_anulada_no_se_recibe(self):
        self.assertEqual(self.api.post(f"{URL}kardex/{self.entrega.id}/anular/", {"motivo": "Error"}).status_code, 200)
        self.assertEqual(self.recibir(200).status_code, 404)
        self.assertFalse(RecepcionMezcla.objects.exists())

    def test_entrega_anterior_se_recibe_aunque_el_id_ya_no_este_en_cola(self):
        """Una salida de la parte 1 se puede recibir después de producir y cerrar el ID."""
        self.producir(200)
        self.cartera["results"][0]["productos"][0]["ids"][0]["estado"] = "completada"
        with reloj(momento(MARTES, 12)):
            self.assertEqual(self.necesidad()["ids"], [])
            self.assertEqual(self.recibir(200).status_code, 200)
            consumo = self.consumo()
        self.assertEqual((consumo["kg_registrado"], consumo["kg_en_area"]), ("200.000", "0.000"))

    def test_devolucion_vuelve_al_saldo_con_su_costo(self):
        self.recibir(200)
        self.producir(150)
        with reloj(momento(MARTES, 12)):
            self.assertIn("50 kg", self.devolver("50.001").data["detail"])
            self.assertEqual(self.devolver(50, cliente=self.almacen).status_code, 403)
            self.assertEqual(self.devolver(50, motivo="").status_code, 400)
            r = self.devolver(50)
            self.assertEqual((r.status_code, r.data["estado"]), (201, "pendiente"))
            self.assertRegex(r.data["numero"], r"^DEV-\d{5}$")
            # En tránsito: ya no está en Extrusión y todavía no suma al saldo.
            self.assertEqual(self.devolver(1).status_code, 400)
            self.assertEqual(self.kardex()["existencias"][0]["saldo_kg"], "0.000")
            self.assertEqual(self.cerrar(r.data, cliente=self.extrusion, kg_recibidos="50").status_code, 403)
            self.assertEqual(self.cerrar(r.data, kg_recibidos="49").status_code, 400)
            cierre = self.cerrar(r.data, kg_recibidos="49", motivo="Derrame")
            self.assertEqual((cierre.status_code, cierre.data["diferencia"]), (200, "-1.000"))
            self.assertEqual(self.cerrar(r.data, kg_recibidos="50").status_code, 400)
            kardex, consumo = self.kardex(), self.consumo()
        self.assertEqual((kardex["movimientos"][0]["tipo"], kardex["movimientos"][0]["costo_kg"]), ("devolucion", "25.2000"))
        self.assertEqual((kardex["existencias"][0]["saldo_kg"], kardex["existencias"][0]["saldo_bs"]), ("49.000", "1234.80"))
        self.assertEqual((consumo["kg_consumo_real"], consumo["kg_en_area"]), ("150.000", "0.000"))

    def test_anular_devolucion_la_deja_en_extrusion(self):
        self.recibir(200)
        d = self.devolver(50).data
        self.assertEqual(self.cerrar(d, "anular", self.extrusion).status_code, 400)
        r = self.cerrar(d, "anular", self.extrusion, motivo="Se va a usar")
        self.assertEqual((r.status_code, r.data["estado"]), (200, "anulada"))
        self.assertEqual(self.cerrar(d, kg_recibidos="50").status_code, 400)
        self.assertEqual(self.consumo()["kg_en_area"], "200.000")

    def test_recepcion_en_cero_no_mueve_el_kardex(self):
        self.recibir(200)
        d = self.devolver(50).data
        self.assertEqual(self.cerrar(d, kg_recibidos="0", motivo="No llegó").status_code, 200)
        self.assertEqual(DevolucionMezcla.objects.get().estado, "recibida")
        self.assertFalse(MovimientoMezcla.objects.filter(tipo="devolucion").exists())
