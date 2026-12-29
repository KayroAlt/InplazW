"""Pruebas del pedido de tintas y solventes de Flexografía a Almacenes."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from apps.inventario.models import Almacen, Disolvente, Inventario, MovimientoInventario, PedidoTintas, Pintura
from apps.produccion.models import InsumoFlexografia, ParametrosFlexografiaOT, ProduccionOperacion
from apps.produccion.test_registro import RegistroBase

URL = "/api/v1/inventario/tintas/"


class TintasTests(RegistroBase):
    def setUp(self):
        super().setUp()
        # La segunda etapa pasa a ser impresión, como en las pruebas del Registro.
        paso = self.confeccion.ruta_operacion.ruta_paso
        paso.nombre = "Flexografía"
        paso.save()
        self.flexo = ProduccionOperacion.objects.get(id=self.confeccion.id)
        almacen = get_user_model().objects.create_user(username="almacen", email="almacen@inplaz.test", password="x")
        almacen.groups.add(Group.objects.get(name="Almacenes"))
        self.almacen = self.cliente(almacen)
        self.azul = self.articulo(tipo="tinta", nombre="Azul proceso", color="Azul", clase="PA", saldo="20")
        self.alcohol = self.articulo(tipo="solvente", nombre="Alcohol isopropílico", clase="alcohol", saldo="50")
        ParametrosFlexografiaOT.objects.create(
            orden_produccion=self.orden, colores_impresion=["AZUL", "Rojo"], alcohol=Disolvente.objects.get(),
        )

    def post(self, ruta, datos=None, codigo=200, cliente=None):
        r = (cliente or self.almacen).post(f"{URL}{ruta}/", datos or {}, format="json")
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def articulo(self, esperado=201, **datos):
        return self.post("articulos", datos, esperado)

    def pedir(self, *lineas, codigo=201, cliente=None):
        lineas = lineas or ((1, self.azul, "7"), (1, self.alcohol, "8"))
        return self.post("pedidos", {
            "operacion": self.flexo.id,
            "lineas": [{"camara": c, "articulo": a["clave"], "cantidad": q} for c, a, q in lineas],
        }, codigo, cliente or self.op)

    def mover(self, pedido, accion, *cantidades, motivo="", codigo=200, cliente=None):
        lineas = [{"linea": l["id"], "cantidad": q} for l, q in zip(pedido["lineas"], cantidades)]
        return self.post(f"pedidos/{pedido['id']}/{accion}", {"lineas": lineas, "motivo": motivo}, codigo,
                         cliente or (self.almacen if accion == "entregar" else self.op))

    def recibido(self, *lineas):
        p = self.pedir(*lineas)
        cantidades = [l["pedida"] for l in p["lineas"]]
        self.mover(p, "entregar", *cantidades)
        return self.mover(p, "recibir", *cantidades)

    def saldo(self, articulo):
        return next(a["saldo"] for a in self.almacen.get(URL).data["articulos"] if a["clave"] == articulo["clave"])

    def etapa(self):
        r = self.op.get(f"{URL}etapa/{self.flexo.id}/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    # ------------------------------------------------------------ circuito

    def test_pedido_entrega_y_recepcion(self):
        p = self.pedir()
        self.assertRegex(p["numero"], r"^PT-\d{5}$")
        self.assertEqual((p["estado"], self.saldo(self.azul)), ("pendiente", "20.00"))
        self.assertEqual(self.mover(p, "entregar", "7", "8")["estado"], "entregado")
        self.assertEqual((self.saldo(self.azul), self.saldo(self.alcohol)), ("13.00", "42.00"))
        self.assertFalse(InsumoFlexografia.objects.exists())
        self.assertEqual(self.mover(p, "recibir", "7", "8")["estado"], "recibido")
        camara = InsumoFlexografia.objects.get()
        self.assertEqual((camara.camara, camara.color, camara.tinta_tipo, camara.tinta_inicial, camara.solvente_tipo, camara.solvente_inicial),
                         (1, "AZUL", "PA", 7, "Alcohol isopropílico", 8))
        # La cámara que falta sigue propuesta en la hoja.
        self.assertEqual([(i["camara"], i["guardada"]) for i in self.hoja(self.flexo)["insumos"]], [(1, True), (2, False)])
        self.recibido((1, self.azul, "2.5"))
        camara.refresh_from_db()
        self.assertEqual(camara.tinta_inicial, Decimal("9.5"))
        m = self.almacen.get(URL).data["movimientos"][0]
        self.assertEqual((m["cantidad"], m["orden"], m["articulo"]["clave"]), ("-2.50", "OT-1", self.azul["clave"]))

    def test_menos_exige_motivo_y_no_pasa_de_lo_pedido(self):
        p = self.pedir()
        self.mover(p, "entregar", "7.01", "8", codigo=400)
        self.mover(p, "entregar", "7", codigo=400)
        self.mover(p, "entregar", "5", "8", codigo=400)
        self.mover(p, "entregar", "0", "0", motivo="No hay", codigo=400)
        self.assertEqual(self.mover(p, "entregar", "5", "0", motivo="Sin alcohol")["motivo_entrega"], "Sin alcohol")
        self.mover(p, "recibir", "5.5", "0", codigo=400)
        self.mover(p, "recibir", "4", "0", codigo=400)
        self.mover(p, "recibir", "4", "0", motivo="Derrame")
        self.mover(p, "recibir", "4", "0", motivo="Derrame", codigo=400)
        camara = InsumoFlexografia.objects.get()
        self.assertEqual((camara.tinta_inicial, camara.solvente_inicial), (4, None))
        self.assertEqual(self.saldo(self.azul), "15.00")

    def test_sin_saldo_no_se_entrega_nada(self):
        p = self.pedir((1, self.alcohol, "8"), (1, self.azul, "12"), (2, self.azul, "12"))
        r = self.mover(p, "entregar", *[l["pedida"] for l in p["lineas"]], codigo=400)
        self.assertIn("Saldo insuficiente de Azul proceso: hay 8,00 kg", str(r))
        self.assertEqual((self.saldo(self.azul), self.saldo(self.alcohol)), ("20.00", "50.00"))
        self.assertEqual(PedidoTintas.objects.get().estado, "pendiente")

    def test_anular_entrega_y_pedido(self):
        p = self.pedir()
        self.mover(p, "entregar", "7", "8")
        self.post(f"pedidos/{p['id']}/anular", {"motivo": "x"}, 400)
        self.post(f"pedidos/{p['id']}/anular-entrega", {}, 400)
        self.assertEqual(self.post(f"pedidos/{p['id']}/anular-entrega", {"motivo": "Error"})["estado"], "pendiente")
        self.assertEqual((self.saldo(self.azul), self.saldo(self.alcohol)), ("20.00", "50.00"))
        self.assertEqual(self.post(f"pedidos/{p['id']}/anular", {"motivo": "Ya no hace falta"}, cliente=self.op)["estado"], "anulado")
        self.mover(p, "entregar", "7", "8", codigo=400)

    def test_devolucion_sugiere_el_peso_final_y_vuelve_al_saldo(self):
        self.recibido()
        InsumoFlexografia.objects.update(tinta_final=Decimal("4.5"))
        fila = self.etapa()["en_area"][0]
        # Ya pesó lo que quedó: los otros 2,50 kg se usaron y no se pueden devolver.
        self.assertEqual((fila["por_devolver"], fila["sugerida"]), ("4.50", "4.50"))
        datos = {"operacion": self.flexo.id, "articulo": self.azul["clave"], "cantidad": "4.5", "motivo": "Sobrante"}
        r = self.post("devoluciones", {**datos, "cantidad": "7"}, 400, self.op)
        self.assertIn("corrige primero ese peso final", str(r))
        self.post("devoluciones", {**datos, "motivo": ""}, 400, self.op)
        d = self.post("devoluciones", datos, 201, self.op)
        self.assertEqual((self.saldo(self.azul), self.etapa()["en_area"][0]["sugerida"]), ("13.00", "0.00"))
        self.post(f"devoluciones/{d['id']}/recibir", {"recibida": "4"}, 400)
        self.post(f"devoluciones/{d['id']}/recibir", {"recibida": "4", "motivo": "Pesó menos"})
        self.assertEqual(self.saldo(self.azul), "17.00")
        self.post(f"devoluciones/{d['id']}/anular", {"motivo": "x"}, 400, self.op)
        InsumoFlexografia.objects.update(tinta_final=Decimal("7"))
        d = self.post("devoluciones", {**datos, "cantidad": "2.5"}, 201, self.op)
        self.post("devoluciones", {**datos, "cantidad": "0.01"}, 400, self.op)
        self.post(f"devoluciones/{d['id']}/anular", {"motivo": "Se va a usar"}, cliente=self.op)
        self.assertEqual(self.etapa()["en_area"][0]["por_devolver"], "2.50")

    def test_lo_que_ya_estaba_en_el_inicial_no_se_suma_otra_vez(self):
        p = self.pedir()
        self.mover(p, "entregar", "7", "8")
        # El operador escribió la tinta antes de confirmar que la recibió.
        InsumoFlexografia.objects.create(produccion_operacion=self.flexo, camara=1, color="Azul", tinta_inicial=7, usuario=self.operador)
        tinta, solvente = p["lineas"]
        self.post(f"pedidos/{p['id']}/recibir", {
            "lineas": [{"linea": tinta["id"], "cantidad": "7"}, {"linea": solvente["id"], "cantidad": "8"}], "incluidas": [tinta["id"]],
        }, cliente=self.op)
        camara = InsumoFlexografia.objects.get()
        self.assertEqual((camara.tinta_inicial, camara.solvente_inicial, camara.tinta_tipo), (7, 8, "PA"))
        self.recibido((1, self.azul, "2"))
        camara.refresh_from_db()
        self.assertEqual(camara.tinta_inicial, 9)

    def test_avisa_del_saldo_en_otro_almacen(self):
        otro = Almacen.objects.create(codigo="ALM-02", nombre="Planta")
        Inventario.objects.create(almacen=otro, pintura_id=int(self.azul["clave"].split("-")[1]), cantidad=5, unidad_medida="kg")
        fila = next(a for a in self.almacen.get(URL).data["articulos"] if a["clave"] == self.azul["clave"])
        self.assertEqual((fila["saldo"], fila["en_otro_almacen"]), ("20.00", "5.00"))

    # ------------------------------------------------------------ reglas

    def test_propone_la_tinta_del_color_y_el_solvente_de_la_ot(self):
        self.assertEqual(self.etapa()["propuesta"], [
            {"camara": 1, "color": "AZUL", "tinta": self.azul["clave"], "solvente": self.alcohol["clave"]},
            {"camara": 2, "color": "Rojo", "tinta": None, "solvente": self.alcohol["clave"]},
        ])

    def test_solo_desde_flexografia_abierta(self):
        self.assertEqual(self.op.get(f"{URL}etapa/{self.extrusion.id}/").status_code, 404)
        linea = {"camara": 1, "articulo": self.azul["clave"], "cantidad": "1"}
        for operacion in (self.extrusion.id, 999999):
            self.post("pedidos", {"operacion": operacion, "lineas": [linea]}, 400, self.op)
        self.pedir((1, self.azul, "1"), (1, self.azul, "2"), codigo=400)
        self.pedir((7, self.azul, "1"), codigo=400)
        self.pedir((1, {"clave": "tinta-999999"}, "1"), codigo=400)
        self.pedir((1, {"clave": "tinta-²"}, "1"), codigo=400)
        p = self.pedir()
        self.mover(p, "entregar", "7", "8")
        ProduccionOperacion.objects.filter(id=self.flexo.id).update(estado="completada")
        self.assertFalse(self.etapa()["admite_pedidos"])
        self.pedir(codigo=400)
        self.mover(p, "recibir", "7", "8")

    def test_permisos(self):
        otro = self.cliente(self.otro)
        self.assertEqual(otro.get(URL).status_code, 200)
        self.pedir(codigo=403, cliente=otro)
        self.pedir(codigo=403, cliente=self.almacen)
        p = self.pedir()
        self.mover(p, "entregar", "7", "8", codigo=403, cliente=self.op)
        self.mover(p, "entregar", "7", "8")
        self.mover(p, "recibir", "7", "8", codigo=403, cliente=self.almacen)
        self.post("articulos", {"tipo": "tinta", "nombre": "x", "color": "x"}, 403, self.op)

    # ------------------------------------------------------------ catálogo

    def test_catalogo_ingreso_y_ajuste(self):
        self.assertEqual((self.azul["codigo"], self.azul["unidad"], self.azul["saldo"]), ("TIN-0001", "kg", "20.00"))
        self.articulo(400, tipo="tinta", nombre="Sin color")
        self.articulo(400, tipo="solvente", nombre="x", clase="agua")
        self.articulo(400, tipo="tinta", nombre="Otra", color="Rojo", codigo="tin-0001")
        clave = self.azul["clave"]
        self.assertEqual(self.post(f"articulos/{clave}/ingreso", {"cantidad": "5.25"})["saldo"], "25.25")
        self.post(f"articulos/{clave}/ajuste", {"contado": "24"}, 400)
        self.assertEqual(self.post(f"articulos/{clave}/ajuste", {"contado": "24", "motivo": "Conteo"})["saldo"], "24.00")
        self.assertEqual(MovimientoInventario.objects.order_by("-id").first().cantidad, Decimal("1.25"))
        self.assertEqual(Inventario.objects.filter(pintura__isnull=False).count(), 1)
        r = self.almacen.patch(f"{URL}articulos/{clave}/", {"activo": False}, format="json")
        self.assertEqual((r.status_code, r.data["nombre"], Pintura.objects.get().activo), (200, "Azul proceso", False))
        self.pedir(codigo=400)
        self.assertEqual(self.almacen.patch(f"{URL}articulos/tinta-999/", {}, format="json").status_code, 404)
