"""Pruebas del comprobante de cada traspaso, del recorrido de un ID y de lo que hay en cada área."""
from apps.produccion.services import programacion_service as prog
from apps.produccion.services.wip_service import areas_de_planta
from apps.produccion.test_ejecucion import API
from apps.produccion.test_wip_fuera_de_ruta import FueraDeRutaBase


class ComprobanteTests(FueraDeRutaBase):
    def comprobante(self, entrega):
        r = self.op.get(f"{API}wip/{entrega}/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_guarda_quien_que_y_cuanto(self):
        self.extruir(self.extrusion, 80)
        r = self.entregar(50, bultos=2)
        self.assertEqual((r.status_code, r.data["numero"]), (201, "WIP-00001"))
        datos = self.comprobante(r.data["entrega"])
        self.assertEqual(
            [datos[k] for k in ("numero", "estado", "origen", "destino", "sigue", "kg", "bultos", "calidad_por", "cerrada_por")],
            ["WIP-00001", "en_transito", "Extrusión", "Confección", "Almacenes", "50.00", 2, "Ana", ""],
        )
        self.assertTrue(datos["producto"])
        self.recibir(r.data["entrega"], 48, "Rollo dañado")
        datos = self.comprobante(r.data["entrega"])
        self.assertEqual((datos["kg_recibidos"], datos["kg_diferencia"], datos["motivo"]), ("48.00", "2.00", "Rollo dañado"))
        self.assertTrue(datos["cerrada_por"])
        self.assertEqual(self.op.get(f"{API}wip/999999/").status_code, 404)

    def test_los_bultos_son_opcionales_y_positivos(self):
        self.extruir(self.extrusion, 80)
        self.assertIsNone(self.comprobante(self.entregar(10).data["entrega"])["bultos"])
        for mal in (0, -1, "dos", 1.5):
            self.assertEqual(self.entregar(10, bultos=mal).status_code, 400, mal)

    def test_a_donde_sigue_lo_que_esta_de_paso(self):
        self.extruir(self.extrusion, 100)
        self.assertEqual(self.comprobante(self.a_refilado(50))["sigue"], "Confección")
        self.pasar(self.extrusion, 30)
        self.assertEqual(self.comprobante(self.a_refilado(10, self.confeccion, sin_procesar=True))["sigue"], "Confección")
        # De vuelta en la etapa que lo produjo, sigue por la ruta.
        extrusion = next(a for a in areas_de_planta() if a.nombre == "Extrusión")
        vuelve = self.desde_refilado(5, destino=extrusion.id, motivo="Corregir")
        self.assertEqual((self.comprobante(vuelve)["destino"], self.comprobante(vuelve)["sigue"]), ("Extrusión", "Confección"))

    def test_busca_por_producto_y_area_y_filtra_las_diferencias(self):
        self.extruir(self.extrusion, 100)
        self.a_refilado(20)
        self.recibir(self.entregar(30).data["entrega"], 28, "Rollo dañado")
        self.entregar(10)

        def total(**filtros):
            return self.op.get(f"{API}wip/movimientos/", filtros).data["total"]

        producto = prog.indice_cartera()[self.orden.id].producto["nombre"]
        self.assertEqual([total(busqueda=b) for b in ("extrusion", "CONFECCIÓN", "refil", "WIP-00002", "ot-1", producto.upper(), "nada")],
                         [3, 2, 1, 1, 3, 3, 0])
        self.assertEqual((total(con_diferencia=1), total(con_diferencia=1, busqueda="refilado")), (1, 0))


class RecorridoTests(FueraDeRutaBase):
    def recorrido(self):
        return self.op.get(f"{API}wip/kardex/{self.orden.id}/").data["recorrido"]

    def test_lotes_y_traspasos_por_separado(self):
        self.extruir(self.extrusion, 100)
        self.extruir(self.extrusion, 20)
        self.a_refilado(50)
        self.desde_refilado(48, kg_merma="2")
        self.recibir(self.entregar(30).data["entrega"], 28, "Rollo dañado")
        self.wip(f"{self.entregar(10).data['entrega']}/devolver", {"motivo": "Sin etiqueta"})
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(20)
        extrusion, refilado, confeccion = self.recorrido()

        self.assertEqual([p["area"] for p in (extrusion, refilado, confeccion)], ["Extrusión", "Refilado", "Confección"])
        self.assertEqual((extrusion["kg_recibio"], extrusion["kg_produjo"], [p["kg"] for p in extrusion["produjo"]]), ("0.00", "120.00", ["100.00", "20.00"]))
        # Lo devuelto se ve, pero no suma: esos kg siguen en Extrusión.
        self.assertEqual([(t["destino"], t["kg"], t["estado"]) for t in extrusion["entrego"]],
                         [("Refilado", "50.00", "recibida"), ("Confección", "30.00", "recibida"), ("Confección", "10.00", "devuelta")])
        self.assertEqual((extrusion["kg_entrego"], extrusion["saldo"]), ("80.00", "40.00"))
        self.assertEqual((refilado["de_paso"], refilado["kg_recibio"], refilado["kg_perdio"], refilado["kg_entrego"], refilado["saldo"]),
                         (True, "50.00", "2.00", "48.00", "0.00"))
        self.assertEqual((confeccion["kg_recibio"], confeccion["recibio"][0]["kg_diferencia"], confeccion["kg_produjo"], confeccion["saldo"]),
                         ("28.00", "2.00", "20.00", "28.00"))

    def test_lo_que_hay_en_cada_area(self):
        self.extruir(self.extrusion, 100)
        self.a_refilado(20)
        self.recibir(self.entregar(30).data["entrega"], 30)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(12)
        datos = {a.nombre: self.op.get(f"{API}wip/kardex-area/", {"area": a.id}).data for a in areas_de_planta()}
        self.assertEqual([(a["nombre"], a["kg"], a["ids"]) for a in datos["Extrusión"]["areas"]],
                         [("Extrusión", "50.00", 1), ("Refilado", "20.00", 1), ("Confección", "30.00", 1)])
        self.assertEqual({n: (d["ids"][0]["por_trabajar"], d["ids"][0]["listo"]) for n, d in datos.items()},
                         {"Extrusión": ("0.00", "50.00"), "Refilado": ("0.00", "20.00"), "Confección": ("18.00", "12.00")})
        # Cada movimiento lleva a su comprobante; lo producido, no.
        produccion, salida, _ = datos["Extrusión"]["lineas"]
        self.assertEqual((produccion["entrega"], produccion["otra_area"]), (None, ""))
        self.assertEqual((salida["otra_area"], self.op.get(f"{API}wip/{salida['entrega']}/").data["numero"]), ("Refilado", salida["referencia"]))
        self.assertEqual(datos["Refilado"]["lineas"][0]["otra_area"], "Extrusión")
