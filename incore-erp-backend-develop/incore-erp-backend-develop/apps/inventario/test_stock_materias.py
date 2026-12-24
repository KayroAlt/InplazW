"""Pruebas del stock de materias primas y de los materiales generales."""
from django.contrib.auth import get_user_model

from apps.inventario.models import MateriaPrima, MaterialGeneral, MovimientoMateria
from apps.inventario.test_mezclado import URL, MezcladoBase


class StockBase(MezcladoBase):
    def setUp(self):
        super().setUp()
        self.admin = self._cliente(get_user_model().objects.create_superuser(username="su", email="su@inplaz.test", password="x"))

    def post(self, ruta, datos, codigo=200, cliente=None):
        r = (cliente or self.api).post(f"{URL}{ruta}/", datos, format="json")
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def ingreso(self, materia, kg, codigo=201, cliente=None, **datos):
        return self.post(f"materias-primas/{materia.id}/ingreso", {"kg": str(kg), **datos}, codigo, cliente)

    def conteo(self, materia, kg, codigo=201, motivo="Conteo"):
        return self.post(f"materias-primas/{materia.id}/conteo", {"kg_contados": str(kg), "motivo": motivo}, codigo)

    def ficha(self, materia, cliente=None):
        fichas = (cliente or self.api).get(f"{URL}materias-primas/").data["materias_primas"]
        return next(f for f in fichas if f["id"] == materia.id)

    def movimientos(self, materia, cliente=None):
        r = (cliente or self.api).get(f"{URL}materias-primas/{materia.id}/movimientos/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["movimientos"]


class StockTests(StockBase):
    def test_sin_movimientos_no_hay_saldo(self):
        self.assertIsNone(self.ficha(self.virgen)["saldo_kg"])
        self.conteo(self.virgen, 0, 400)

    def test_ingreso_y_conteo(self):
        self.assertEqual(self.ingreso(self.virgen, "500.5")["saldo_kg"], "500.500")
        self.assertEqual(self.conteo(self.virgen, 480)["saldo_kg"], "480.000")
        self.conteo(self.virgen, 480, 400)
        self.ingreso(self.virgen, 0, 400)
        self.ingreso(self.virgen, -5, 400)
        self.post(f"materias-primas/{self.virgen.id}/conteo", {"kg_contados": "1", "motivo": ""}, 400)
        filas = self.movimientos(self.virgen)
        self.assertEqual([(m["tipo"], m["kg"], m["saldo_kg"]) for m in filas],
                         [("ajuste", "-20.500", "480.000"), ("ingreso", "500.500", "500.500")])

    def test_solo_jefatura_mueve_el_stock(self):
        self.ingreso(self.virgen, 10, 403, self.lectura)
        self.post(f"materias-primas/{self.virgen.id}/conteo", {"kg_contados": "1", "motivo": "x"}, 403, self.lectura)

    def test_precio_exige_permiso_y_se_pondera(self):
        self.ingreso(self.virgen, 100, 400, costo_kg="40")
        self.assertFalse(MovimientoMateria.objects.exists())
        # Sin saldo previo vale el precio del ingreso; después se pondera: (100 × 40 + 300 × 20) / 400.
        self.assertEqual(self.ingreso(self.virgen, 100, cliente=self.admin, costo_kg="40")["costo_kg"], "40.0000")
        self.assertEqual(self.ingreso(self.virgen, 300, cliente=self.admin, costo_kg="20")["costo_kg"], "25.0000")
        self.assertEqual(self.ingreso(self.virgen, 50, cliente=self.admin)["costo_kg"], "25.0000")
        self.assertEqual(self.movimientos(self.virgen)[1]["costo_kg"], "20.0000")
        self.assertIsNone(self.movimientos(self.virgen, self.lectura)[1]["costo_kg"])

    def test_primer_precio_completa_ordenes_sin_costo(self):
        MateriaPrima.objects.filter(pk=self.reciclado.pk).update(costo_kg=None)
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        self.programar(200)
        self.ingreso(self.reciclado, 100, cliente=self.admin, costo_kg="18")
        orden = self.api.get(f"{URL}ordenes/").data["ordenes"][0]
        self.assertEqual(orden["materiales"][1]["costo_kg"], "18.0000")

    def test_finalizar_descuenta_lo_alistado(self):
        self.ingreso(self.virgen, 500)
        self.ingreso(self.reciclado, 50)
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        orden = self.programar(200).data["ordenes"][0]
        self.assertEqual((self.ficha(self.virgen)["saldo_kg"], self.ficha(self.virgen)["comprometido_kg"]), ("500.000", "120.000"))

        self.assertEqual(self.ejecutar(orden, orden["preparadas"][0], "198.5").status_code, 200)
        ficha = self.ficha(self.virgen)
        self.assertEqual((ficha["saldo_kg"], ficha["comprometido_kg"]), ("380.000", "0.000"))
        # Lo que no alcanzaba queda en negativo hasta registrar el ingreso.
        self.assertEqual(self.ficha(self.reciclado)["saldo_kg"], "-30.000")
        self.assertEqual(self.movimientos(self.virgen)[0]["preparada"], orden["preparadas"][0]["codigo"])
        # Un saldo negativo no pesa en el promedio.
        self.assertEqual(self.ingreso(self.reciclado, 100, cliente=self.admin, costo_kg="22")["costo_kg"], "22.0000")

        repetida = self.api.post(f"{URL}preparadas/{orden['preparadas'][0]['id']}/finalizar/", {"kg_reales": "198.5"})
        self.assertEqual(repetida.status_code, 400)
        self.assertEqual(MovimientoMateria.objects.filter(tipo="consumo").count(), 2)

    def test_anular_libera_lo_comprometido(self):
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        orden = self.programar(200).data["ordenes"][0]
        self.api.post(f"{URL}ordenes/{orden['id']}/anular/", {"motivo": "Cambio"})
        ficha = self.ficha(self.virgen)
        self.assertEqual((ficha["saldo_kg"], ficha["comprometido_kg"]), (None, "0.000"))


class MaterialGeneralTests(StockBase):
    def generales(self, cliente=None):
        return (cliente or self.api).get(f"{URL}mezclas/").data["generales"]

    def politica(self, general, politica, codigo=200, cliente=None):
        return self.post(f"generales/{general['id']}/politica", {"politica_costo": politica}, codigo, cliente or self.costos)

    def test_agrupa_composiciones_y_da_el_costo_oficial(self):
        # 60/40 cuesta 25,20 y 70/30 cuesta 26,40.
        self.assertEqual(self.crear_mezcla(" bd natural  c/rep", "70", "30").data["nombre"], "BD NATURAL C/REP")
        general, = self.generales()
        self.assertEqual((general["politica_costo"], general["costo_oficial"]), ("promedio", "25.8000"))
        self.assertEqual(self.politica(general, "maximo")["costo_oficial"], "26.4000")
        self.assertEqual(self.politica(general, "minimo")["costo_oficial"], "25.2000")
        self.assertIsNone(self.politica(general, "ultimo")["costo_oficial"])
        self.politica(general, "otra", 400)
        self.politica(general, "maximo", 403, self.api)
        self.assertIsNone(self.generales(self.lectura)[0]["costo_oficial"])

    def test_ultima_preparada(self):
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        orden = self.programar(200).data["ordenes"][0]
        self.ejecutar(orden, orden["preparadas"][0], 200)
        self.post(f"materias-primas/{self.virgen.id}/costo", {"costo_kg": "60"}, cliente=self.costos)
        costos = self.generales()[0]["costos"]
        self.assertEqual((costos["ultimo"], costos["promedio"]), ("25.2000", "43.2000"))

    def test_sin_un_costo_no_inventa_el_oficial(self):
        otra = MateriaPrima.objects.create(codigo="MB-N", nombre="Masterbatch", unidad_medida="kg", categoria="MASTERBATCH")
        nueva = self.api.post(f"{URL}mezclas/", {"nombre": "BD NATURAL C/REP", "componentes": [
            {"materia_prima": self.virgen.id, "porcentaje": "95"}, {"materia_prima": otra.id, "porcentaje": "5"}]}, format="json").data
        self.assertIsNone(self.generales()[0]["costo_oficial"])
        # Una composición inactiva deja de contar.
        self.api.patch(f"{URL}mezclas/{nueva['id']}/", {"activo": False}, format="json")
        self.assertEqual(self.generales()[0]["costo_oficial"], "25.2000")

    def test_renombrar_y_mover(self):
        otra = self.crear_mezcla("PP CRISTAL", "70", "30").data
        general = next(g for g in self.generales() if g["nombre"] == "BD NATURAL C/REP")
        ruta = f"{URL}generales/{general['id']}/"
        self.assertEqual(self.api.patch(ruta, {"nombre": "pp cristal"}, format="json").status_code, 400)
        self.assertEqual(self.lectura.patch(ruta, {"nombre": "X"}, format="json").status_code, 403)
        self.assertEqual(self.api.patch(ruta, {"nombre": "BD NATURAL"}, format="json").status_code, 200)
        nombres = {m["codigo"]: m["nombre"] for m in self.api.get(f"{URL}mezclas/").data["mezclas"]}
        self.assertEqual(nombres[self.mezcla["codigo"]], "BD NATURAL")
        # Al mover la única composición, el general vacío desaparece.
        r = self.api.patch(f"{URL}mezclas/{otra['id']}/", {"nombre": "BD NATURAL"}, format="json")
        self.assertEqual((r.status_code, r.data["general"], r.data["version"]), (200, general["id"], 1))
        self.assertEqual([g.nombre for g in MaterialGeneral.objects.all()], ["BD NATURAL"])
