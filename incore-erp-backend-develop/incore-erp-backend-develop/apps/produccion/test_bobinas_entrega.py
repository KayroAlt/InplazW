"""Pruebas de elegir qué bobinas pasan entre áreas y saber cuáles se quedaron."""
from apps.produccion.models import BobinaEntregada, RegistroPieza
from apps.produccion.services import bobinas_service as bobinas
from apps.produccion.services import wip_service as wip
from apps.produccion.test_refilado import RefiladoBase
from apps.produccion.test_registro import RegistroBase
from apps.produccion.test_wip_fuera_de_ruta import FueraDeRutaBase


class BobinasBase(FueraDeRutaBase):
    """Extrusión pesó cuatro bobinas: 60, 40, 30 y 20 kg."""

    hoja, enviar, pieza = RegistroBase.hoja, RegistroBase.enviar, RegistroBase.pieza

    def setUp(self):
        super().setUp()
        self.b1, self.b2, self.b3, self.b4 = [self.pieza(self.extrusion, kg)["id"] for kg in (60, 40, 30, 20)]

    @staticmethod
    def numeros(bobinas):
        return [b["numero"] for b in bobinas]

    def listas(self, grupo="listos", **igual):
        fila = next(f for f in self.lista()[grupo] if all(f[k] == v for k, v in igual.items()))
        return self.numeros(fila["bobinas"])

    def llevar(self, kg, *bobinas, operacion=None, codigo=201, **datos):
        return self.mover(kg, operacion, codigo, bobinas=list(bobinas), **{"calidad_por": "Ana", **datos})

    def llego(self, entrega, kg, codigo=200, **datos):
        r = self.wip(f"{entrega}/recibir", {"kg": str(kg), **datos})
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data["mensaje"]

    def disponibles(self):
        return [b["bobina"] for b in self.hoja(self.confeccion)["bobinas_disponibles"]]


class ElegirBobinasTests(BobinasBase):
    def test_pasan_dos_y_dos_se_quedan(self):
        self.assertEqual(self.listas(), ["1", "2", "3", "4"])
        entrega = self.llevar(100, self.b1, self.b2, bultos=9)
        fila = self.lista()["en_transito"][0]
        self.assertEqual((fila["bultos"], [(b["numero"], b["kg"]) for b in fila["bobinas"]]), (2, [("1", "60.00"), ("2", "40.00")]))
        self.assertEqual((self.lista()["listos"][0]["kg"], self.listas()), ("50.00", ["3", "4"]))
        self.llego(entrega, 100)
        self.assertEqual(self.disponibles(), ["1", "2"])
        recorrido = self.op.get(f"/api/v1/produccion/wip/kardex/{self.orden.id}/").data["recorrido"]
        self.assertEqual(self.numeros(recorrido[0]["quedan"]), ["3", "4"])
        self.assertEqual(self.numeros(recorrido[0]["entrego"][0]["bobinas"]), ["1", "2"])
        self.assertEqual(self.numeros(recorrido[1]["recibio"][0]["bobinas"]), ["1", "2"])
        self.assertEqual(self.numeros(self.op.get(f"/api/v1/produccion/wip/{entrega}/").data["bobinas"]), ["1", "2"])

    def test_no_acepta_bobinas_que_no_estan_ni_otro_peso(self):
        self.assertIn("suman 100,00 kg", self.llevar(90, self.b1, self.b2, codigo=400))
        self.llevar(60, self.b1)
        self.assertIn("ya no está disponible", self.llevar(60, self.b1, codigo=400))
        self.assertIn("ya no está disponible", self.llevar(60, 999999, codigo=400))
        mala = self.pieza(self.extrusion, 10, conforme=False, defecto="Arrugas")["id"]
        self.assertIn("ya no está disponible", self.llevar(10, mala, codigo=400))
        self.assertEqual(BobinaEntregada.objects.count(), 1)

    def test_si_falta_una_solo_queda_la_que_llego(self):
        entrega = self.llevar(100, self.b1, self.b2)
        self.assertIn("suman 40,00 kg", self.llego(entrega, 50, 400, motivo="Falta un rollo", bobinas=[self.b2]))
        self.assertIn("no es de esta entrega", self.llego(entrega, 30, 400, motivo="x", bobinas=[self.b3]))
        self.llego(entrega, 40, motivo="Falta un rollo", bobinas=[self.b2])
        self.assertEqual(self.disponibles(), ["2"])
        detalle = self.op.get(f"/api/v1/produccion/wip/{entrega}/").data["bobinas"]
        self.assertEqual([(b["numero"], b["llego"]) for b in detalle], [("1", False), ("2", True)])
        self.assertEqual(self.listas(), ["3", "4"])

    def test_si_falta_el_peso_de_una_entera_pide_cual(self):
        entrega = self.llevar(130, self.b1, self.b2, self.b3)
        self.assertIn("falta lo de una pieza entera", self.llego(entrega, 100, 400, motivo="Falta un rollo"))
        self.assertIn("falta lo de una pieza entera", self.llego(entrega, 40, 400, motivo="x", bobinas=[self.b1, self.b2]))
        # Menos que una bobina: se dañó parte o la balanza marca distinto.
        self.llego(entrega, 125, motivo="Rollo dañado")
        self.assertEqual(self.disponibles(), ["1", "2", "3"])

    def test_devolver_las_deja_otra_vez_listas(self):
        entrega = self.llevar(100, self.b1, self.b2)
        self.assertEqual(self.wip(f"{entrega}/devolver", {"motivo": "Sin etiqueta"}).status_code, 200)
        self.assertEqual(self.listas(), ["1", "2", "3", "4"])
        self.llevar(60, self.b1)

    def test_no_se_anula_una_bobina_entregada(self):
        entrega = self.llevar(40, self.b2)
        anular = lambda: self.enviar(self.extrusion, f"piezas/{self.b2}/anular", {"motivo": "x"})  # noqa: E731
        r = anular()
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya se entregó en WIP-", r.data["mensaje"])
        self.wip(f"{entrega}/devolver", {"motivo": "x"})
        self.assertEqual(anular().status_code, 200)
        self.assertTrue(RegistroPieza.objects.get(id=self.b2).anulada_en)

    def test_por_kilos_como_antes(self):
        # Nadie dijo cuáles salieron: ya no se puede saber cuáles quedan y se ofrecen todas al recibir.
        self.llego(self.mover(100, calidad_por="Ana"), 100)
        self.assertEqual(self.lista()["listos"][0]["bobinas"], [])
        self.assertEqual(self.disponibles(), ["1", "2", "3", "4"])

    def test_kilos_sueltos_junto_a_las_bobinas(self):
        self.extruir(self.extrusion, 25)
        self.assertEqual((self.lista()["listos"][0]["kg"], self.listas()), ("175.00", ["1", "2", "3", "4"]))
        self.mover(25, calidad_por="Ana")
        self.assertEqual(self.listas(), ["1", "2", "3", "4"])

    def test_ida_y_vuelta_por_refilado(self):
        self.llego(self.llevar(100, self.b1, self.b2, destino=self.refilado.id, motivo="Mal enrollada"), 100)
        self.assertEqual((self.listas("de_paso"), self.listas()), (["1", "2"], ["3", "4"]))
        # Al cortar se pierde peso: los kg pueden ser menos que los anotados, nunca más.
        self.assertIn("suman 60,00 kg", self.llevar(61, self.b1, area_origen=self.refilado.id, codigo=400))
        self.llego(self.llevar(58, self.b1, area_origen=self.refilado.id, kg_merma="2"), 58)
        self.assertEqual((self.listas("de_paso"), self.disponibles()), (["2"], ["1"]))

    def test_sin_trabajar_solo_se_mueven_las_que_no_se_usaron(self):
        self.llego(self.llevar(100, self.b1, self.b2), 100)
        self.accion(self.confeccion, "iniciar")
        datos = {"bobina": "1", "peso": "60", "unidades": 2900, "operadores": "Luis"}
        self.assertEqual(self.enviar(self.confeccion, "bobinas", datos).status_code, 201)
        self.pieza(self.confeccion, 58, unidades=2900)
        self.assertEqual(self.listas("otros", sin_procesar=True), ["2"])
        mover = {"operacion": self.confeccion, "sin_procesar": True, "destino": self.refilado.id, "motivo": "Hay que cortarlo"}
        self.assertIn("ya no está disponible", self.llevar(40, self.b1, codigo=400, **mover))
        self.llego(self.llevar(40, self.b2, **mover), 40)
        self.assertEqual(self.listas("de_paso"), ["2"])
        self.llego(self.llevar(40, self.b2, operacion=self.confeccion, sin_procesar=True, area_origen=self.refilado.id), 40)
        self.assertEqual(self.disponibles(), ["1", "2"])

    def test_a_almacenes_solo_va_con_una_nota(self):
        self.llego(self.llevar(100, self.b1, self.b2), 100)
        self.accion(self.confeccion, "iniciar")
        paquete = self.pieza(self.confeccion, 50, unidades=2500)["id"]
        with self.assertRaisesMessage(wip.WipError, "con una nota NEPA"):
            wip.entregar(self.operador, self.confeccion.id, 50, "Ana", bobinas=[paquete])


class NumeroDeLaBobinaTests(RefiladoBase):
    impresa = True

    def test_flexografia_conserva_el_numero_y_refilado_saca_nuevas(self):
        self.cortar_a("30")
        extrusion, flexo, refilado = self.en_proceso()
        self.bobina(extrusion, 100)
        self.bobina(extrusion, 90)
        self.pasar_todo(extrusion, ["1", "2"])
        self.assertEqual(self.accion(flexo, "iniciar").status_code, 200)
        self.bobina(flexo, 88, bobina_entrada="2", peso_entrada="90")
        self.pasar_todo(flexo, ["2"])
        self.assertEqual(self.accion(refilado, "iniciar").status_code, 200)
        self.assertEqual([b["bobina"] for b in self.hoja(refilado)["bobinas_disponibles"]], ["2"])
        self.corte(refilado, "2", 88, 43, 44)
        salidas = refilado.piezas.order_by("numero")
        self.assertEqual([bobinas.numero(p) for p in salidas], [str(p.numero) for p in salidas])

    def pasar_todo(self, operacion, numeros):
        fila = next(f for f in self.op.get("/api/v1/produccion/wip/").data["listos"] if f["operacion"] == operacion.id)
        self.assertEqual([b["numero"] for b in fila["bobinas"]], numeros)
        r = self.wip("entregar", {"operacion": operacion.id, "kg": fila["kg"], "calidad_por": "Ana", "bobinas": [b["id"] for b in fila["bobinas"]]})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.wip(f"{r.data['entrega']}/recibir", {"kg": fila["kg"]}).status_code, 200)
