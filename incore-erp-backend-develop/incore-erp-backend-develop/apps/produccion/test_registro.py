"""Pruebas del Registro por área: bobinas, paquetes, insumos de impresión, paradas y anulación."""
from datetime import datetime
from decimal import Decimal
from unittest.mock import patch

from apps.inventario.models import RecepcionMezcla
from apps.produccion.models import (
    BobinaProduccion, LoteProduccion, MermaProduccion, ParametrosFlexografiaOT, ProduccionOperacion, RegistroPieza,
    ResultadoProduccion,
)
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import registro_service as svc
from apps.produccion.test_ejecucion import API, EjecucionBase


class RegistroBase(EjecucionBase):
    def setUp(self):
        super().setUp()
        self.extrusion, self.confeccion = self.en_proceso()

    def hoja(self, operacion):
        r = self.op.get(f"{API}registro/{operacion.id}/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def enviar(self, operacion, ruta, datos=None, cliente=None):
        return (cliente or self.op).post(f"{API}registro/{operacion.id}/{ruta}/", datos or {}, format="json")

    def pieza(self, operacion, bruto, codigo=201, **datos):
        r = self.enviar(operacion, "piezas", {"peso_bruto": str(bruto), "operadores": "Ana", **datos})
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def abrir_confeccion(self, kg):
        self.pasar(self.extrusion, kg)
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 200)


class ExtrusionTests(RegistroBase):
    def test_calcula_el_neto_y_mueve_el_avance(self):
        r = self.pieza(self.extrusion, "51.7", peso_cono="1.1", peso_forro="0.6", scrap_kg="2.5", scrap_motivo="Arranque",
                       etiquetado=True)
        self.assertEqual(r["mensaje"], "OT-1-1-001: 50,00 kg netos registrados.")
        self.assertEqual((ResultadoProduccion.objects.get().cantidad, BobinaProduccion.objects.get().peso), (50, 50))
        hoja = self.hoja(self.extrusion)
        self.assertEqual((hoja["totales"]["kg_neto"], hoja["totales"]["kg_scrap"], hoja["totales"]["kg_diferencia"]),
                         ("50.00", "2.50", None))
        self.assertEqual(hoja["fase"]["avance"], 25.0)
        self.assertEqual((hoja["piezas"][0]["numero"], hoja["piezas"][0]["scrap_motivo"], hoja["piezas"][0]["etiquetado"]),
                         (1, "Arranque", True))
        self.assertEqual((hoja["sugerido"]["operadores"], hoja["sugerido"]["peso_cono"]), ("Ana", "1.100"))

    def test_rechaza_datos_invalidos_sin_dejar_restos(self):
        self.pieza(self.extrusion, "1.7", 400, peso_cono="1.1", peso_forro="0.6")
        self.pieza(self.extrusion, "50", 400, conforme=False)
        self.pieza(self.extrusion, "50", 400, operadores=" ")
        self.pieza(self.extrusion, "-1", 400)
        self.assertEqual(self.enviar(self.extrusion, "bobinas", {"bobina": "1", "unidades": 5, "operadores": "A", "scrap_kg": "1"}).status_code, 400)
        self.assertEqual(self.enviar(self.extrusion, "insumos", {"camara": 1, "color": "Azul"}).status_code, 400)
        self.assertEqual((MermaProduccion.objects.count(), LoteProduccion.objects.count()), (0, 0))

    def test_el_scrap_del_renglon_tambien_gasta_mezcla(self):
        RecepcionMezcla.objects.update(kg_recibidos=52)
        r = self.pieza(self.extrusion, 50, 400, scrap_kg="2.5", scrap_motivo="Arranque")
        self.assertIn("mezcla recibida", r["mensaje"])
        self.assertFalse(MermaProduccion.objects.exists())
        self.pieza(self.extrusion, 50, scrap_kg="2", scrap_motivo="Arranque")

    def test_el_scrap_guarda_su_tipo(self):
        self.pieza(self.extrusion, 50, scrap_kg="2", scrap_tipo="color_malo")
        self.pieza(self.extrusion, 50, scrap_kg="1")  # Sin tipo: «otro», como lo anotado antes.
        self.pieza(self.extrusion, 50)
        self.assertEqual([p["scrap_tipo"] for p in self.hoja(self.extrusion)["piezas"]], [None, "merma_normal", "color_malo"])
        # Solo los tres tipos que se ofrecen: lo no conforme se anota en la pieza.
        for mal in ("producto_no_conforme", "x"):
            self.pieza(self.extrusion, 50, 400, scrap_kg="2", scrap_tipo=mal)
        self.assertEqual(self.hoja(self.extrusion)["totales"]["kg_scrap"], "3.00")

    def test_no_conforme_no_se_puede_entregar(self):
        self.pieza(self.extrusion, 30)
        self.pieza(self.extrusion, 20, conforme=False, defecto="Líneas")
        hoja = self.hoja(self.extrusion)
        self.assertEqual((hoja["totales"]["kg_neto"], hoja["totales"]["kg_no_conforme"], hoja["totales"]["kg_scrap"]),
                         ("50.00", "20.00", "0.00"))
        self.assertEqual(hoja["operacion"]["wip"]["por_entregar"], "30.00")

    def test_anular_quita_la_pieza_y_no_repite_el_numero(self):
        self.pieza(self.extrusion, 30)
        b = self.pieza(self.extrusion, 300, scrap_kg="3", conforme=False, defecto="x")["id"]
        self.assertEqual(self.enviar(self.extrusion, f"piezas/{b}/anular").status_code, 400)
        self.assertEqual(self.enviar(self.extrusion, f"piezas/{b}/anular", {"motivo": "Error al pesar"}).status_code, 200)
        self.assertEqual(self.enviar(self.extrusion, f"piezas/{b}/anular", {"motivo": "x"}).status_code, 400)
        self.assertEqual((ResultadoProduccion.objects.count(), LoteProduccion.objects.count(), BobinaProduccion.objects.count(),
                          MermaProduccion.objects.count()), (1, 1, 1, 0))
        self.extrusion.refresh_from_db()
        self.assertEqual(self.extrusion.cantidad_producida, 30)
        self.pieza(self.extrusion, 25)
        self.assertEqual([(p["numero"], p["anulada"], p["peso_neto"]) for p in self.hoja(self.extrusion)["piezas"]],
                         [(3, False, "25.00"), (2, True, "300.00"), (1, False, "30.00")])

    def test_no_se_anula_lo_ya_entregado(self):
        a = self.pieza(self.extrusion, 30)["id"]
        self.pieza(self.extrusion, 20)
        self.pasar(self.extrusion, 40)
        r = self.enviar(self.extrusion, f"piezas/{a}/anular", {"motivo": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Solo quedan 10,00 kg", r.data["mensaje"])
        self.assertEqual(RegistroPieza.objects.filter(anulada_en__isnull=True).count(), 2)

    def test_la_parada_bloquea_registrar_y_finalizar(self):
        self.pieza(self.extrusion, 30)
        self.assertEqual(self.enviar(self.extrusion, "reanudar").status_code, 400)
        self.assertEqual(self.enviar(self.extrusion, "detener").status_code, 400)
        self.assertEqual(self.enviar(self.extrusion, "detener", {"motivo": "Cambio de malla"}).status_code, 201)
        self.assertEqual(self.enviar(self.extrusion, "detener", {"motivo": "x"}).status_code, 400)
        self.assertTrue(self.hoja(self.extrusion)["operacion"]["detenida"])
        self.pieza(self.extrusion, 30, 400)
        r = self.accion(self.extrusion, "finalizar", {"motivo": "x"})
        self.assertEqual((r.status_code, "detenida" in r.data["mensaje"]), (400, True))
        self.assertEqual(self.enviar(self.extrusion, "reanudar").status_code, 200)
        self.assertIsNotNone(self.hoja(self.extrusion)["paradas"][0]["minutos"])
        self.finalizar(self.extrusion)

    def test_permisos_y_etapas(self):
        otro = self.cliente(self.otro)
        self.assertEqual(otro.get(f"{API}registro/{self.extrusion.id}/").status_code, 200)
        self.assertEqual(self.enviar(self.extrusion, "piezas", {"peso_bruto": "1", "operadores": "A"}, otro).status_code, 403)
        self.assertEqual(self.op.get(f"{API}registro/999999/").status_code, 404)
        self.assertEqual(self.enviar(self.confeccion, "piezas", {"peso_bruto": "1", "operadores": "A", "unidades": 5}).status_code, 400)

    def test_las_horas_cruzan_la_medianoche(self):
        ahora = datetime(2026, 12, 22, 0, 10, tzinfo=prog.ZONA_OPERATIVA)
        with patch.object(svc.timezone, "now", return_value=ahora):
            self.pieza(self.extrusion, 30, hora_inicio="22:40", hora_fin="23:50")
            self.pieza(self.extrusion, 30, hora_inicio="23:50", hora_fin="00:12")
        a, b = RegistroPieza.objects.order_by("id")
        local = [h.astimezone(prog.ZONA_OPERATIVA).strftime("%d %H:%M") for h in (a.hora_inicio, a.hora_fin, b.hora_inicio, b.hora_fin)]
        self.assertEqual(local, ["21 22:40", "21 23:50", "21 23:50", "22 00:12"])
        self.assertEqual((a.turno, svc.turno_de(ahora.replace(hour=7))), ("nocturno", "diurno"))


class ConfeccionTests(RegistroBase):
    def test_bobinas_y_paquetes_son_listas_aparte(self):
        self.pieza(self.extrusion, 60)
        self.pieza(self.extrusion, 40)
        self.abrir_confeccion(100)
        self.assertEqual(self.hoja(self.confeccion)["bobinas_disponibles"],
                         [{"bobina": "1", "peso": "60.00", "usada": False}, {"bobina": "2", "peso": "40.00", "usada": False}])
        datos = {"bobina": "1", "peso": "60", "unidades": 2900, "operadores": "Luis", "scrap_kg": "1.5", "scrap_motivo": "Troquel"}
        bobina = self.enviar(self.confeccion, "bobinas", datos)
        self.assertEqual(bobina.status_code, 201, bobina.data)
        self.assertEqual(self.enviar(self.confeccion, "bobinas", {"bobina": "1", "unidades": 50, "operadores": "Luis"}).status_code, 201)
        self.pieza(self.confeccion, 20, 400)
        for _ in range(2):
            self.pieza(self.confeccion, 20, unidades=1000)
        hoja = self.hoja(self.confeccion)
        t = hoja["totales"]
        self.assertEqual((t["kg_entrada"], t["kg_neto"], t["kg_scrap"], t["kg_diferencia"]), ("60.00", "40.00", "1.50", "18.50"))
        self.assertEqual((t["unidades"], t["unidades_confeccionadas"], hoja["fase"]["avance"]), (2000, 2950, 20.0))
        self.assertEqual([b["usada"] for b in hoja["bobinas_disponibles"]], [True, False])
        self.assertEqual(self.enviar(self.confeccion, f"bobinas/{bobina.data['id']}/anular", {"motivo": "x"}).status_code, 200)
        t = self.hoja(self.confeccion)["totales"]
        self.assertEqual((t["kg_scrap"], t["unidades_confeccionadas"], t["kg_diferencia"]), ("0.00", 50, None))

    def test_vendido_por_kilo_cuenta_kg(self):
        detalle = self.orden.pedido_detalle
        detalle.venta_por = "kilo"
        detalle.cantidad = 200
        detalle.save()
        self.pieza(self.extrusion, 60)
        self.abrir_confeccion(60)
        self.pieza(self.confeccion, 20)
        self.pieza(self.confeccion, 20, unidades=1000)
        self.assertEqual(set(self.confeccion.resultados_produccion.values_list("cantidad", "unidad_medida")), {(Decimal("20"), "kg")})
        self.assertEqual(self.hoja(self.confeccion)["totales"]["unidades"], 1000)


class DesperdicioAparteTests(RegistroBase):
    def anotar(self, operacion, cantidad, codigo=200, clasificacion="merma_normal", **datos):
        r = self.accion(operacion, "registrar-merma", {"cantidad": str(cantidad), "clasificacion": clasificacion, **datos})
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def anular(self, operacion, merma, codigo=200, cliente=None):
        r = self.enviar(operacion, f"desperdicios/{merma}/anular", {"motivo": "Peso mal anotado"}, cliente)
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def test_se_lista_y_al_anular_devuelve_la_mezcla(self):
        RecepcionMezcla.objects.update(kg_recibidos=200)
        self.pieza(self.extrusion, 50, scrap_kg="2")
        merma = self.anotar(self.extrusion, 140, observaciones="Arranque")["merma"]
        self.pieza(self.extrusion, 30, 400)
        hoja = self.hoja(self.extrusion)
        # El desperdicio de la bobina no se lista aparte: se anula con ella.
        self.assertEqual([(d["id"], d["cantidad"], d["anulado"]) for d in hoja["desperdicios"]], [(merma, "140.00", False)])
        self.anular(self.extrusion, merma)
        self.anular(self.extrusion, merma, 400)
        self.pieza(self.extrusion, 30)
        hoja = self.hoja(self.extrusion)
        self.assertEqual(hoja["totales"]["kg_scrap"], "2.00")
        fila = hoja["desperdicios"][0]
        self.assertTrue(fila["anulado"])
        self.assertRegex(fila["observaciones"], r"^Eran 140,00 kg\. Lo anuló .+: Peso mal anotado · Arranque$")

    def test_no_anula_lo_de_una_bobina_ni_sin_permiso(self):
        self.pieza(self.extrusion, 50, scrap_kg="2")
        self.pieza(self.extrusion, 20, conforme=False, defecto="Líneas")
        for merma in MermaProduccion.objects.all():
            self.anular(self.extrusion, merma.id, 400)
        merma = self.anotar(self.extrusion, 3)["merma"]
        self.anular(self.extrusion, merma, 403, self.cliente(self.otro))
        self.anular(self.confeccion, merma, 400)
        self.finalizar(self.extrusion)
        self.anular(self.extrusion, merma, 400)

    def test_lo_no_conforme_no_pasa_de_lo_que_hay_bueno(self):
        self.pieza(self.extrusion, 50)
        self.pieza(self.extrusion, 50, conforme=False, defecto="Líneas")
        r = self.anotar(self.extrusion, "50.01", 400, "producto_no_conforme")
        self.assertIn("Solo hay 50,00 kg producidos y sin defecto", r["mensaje"])
        self.anotar(self.extrusion, 10, clasificacion="producto_no_conforme")
        self.assertEqual(self.hoja(self.extrusion)["operacion"]["wip"]["por_entregar"], "40.00")
        self.anular(self.extrusion, self.hoja(self.extrusion)["desperdicios"][0]["id"])
        self.assertEqual(self.hoja(self.extrusion)["operacion"]["wip"]["por_entregar"], "50.00")

    def test_el_desperdicio_no_pasa_de_lo_recibido(self):
        self.pieza(self.extrusion, 50)
        self.abrir_confeccion(50)
        r = self.anotar(self.confeccion, 500, 400)
        self.assertIn("Confección recibió 50,00 kg: no puede haber 500,00 kg más", r["mensaje"])
        self.pieza(self.confeccion, 48, unidades=2400)
        # Pasarse un poco solo avisa: la regla sigue siendo avisar.
        self.anotar(self.confeccion, 5)
        self.assertIn("ya hay 5,00 kg de desperdicio", self.anotar(self.confeccion, 46, 400)["mensaje"])

    def test_se_anota_solo_en_kg_y_sin_cantidades_imposibles(self):
        self.assertIn("se anota en kg", str(self.anotar(self.extrusion, 25, 400, unidad_medida="unidad")))
        self.assertIn("demasiado grande", str(self.anotar(self.extrusion, "99999999999999", 400)))
        self.assertIn("demasiado grande", str(self.pieza(self.extrusion, "99999999999999", 400)))

    def test_lo_que_sobra_al_terminar_se_da_de_baja(self):
        self.pieza(self.extrusion, 60)
        self.abrir_confeccion(60)
        self.pieza(self.confeccion, 50, unidades=2500)
        antes = self.anotar(self.confeccion, 1)["merma"]
        for etapa in (self.extrusion, self.confeccion):
            self.finalizar(etapa)
            self.assertEqual(self.accion(etapa, "calidad-final", {"resultado": "aprobado"}, self.api).status_code, 201)
        self.assertIn("sobran 9,00 kg", self.anotar(self.confeccion, 10, 400)["mensaje"])
        self.anotar(self.confeccion, 5, 400, "producto_no_conforme")
        merma = self.anotar(self.confeccion, 9, observaciones="Puntas de bobina")["merma"]
        hoja = self.hoja(self.confeccion)
        self.assertEqual(hoja["operacion"]["wip"]["por_procesar"], "0.00")
        # Lo anotado antes de terminar ya lo revisó Calidad.
        self.assertEqual({d["id"]: d["se_anula"] for d in hoja["desperdicios"]}, {antes: False, merma: True})
        self.anular(self.confeccion, antes, 400)
        self.anular(self.confeccion, merma)
        self.assertEqual(self.hoja(self.confeccion)["operacion"]["wip"]["por_procesar"], "9.00")
        self.assertIn("se devuelve desde Materiales", self.anotar(self.extrusion, 1, 400)["mensaje"])


class DosALaVezTests(RegistroBase):
    def test_el_mismo_paquete_no_se_guarda_dos_veces(self):
        primera = self.pieza(self.extrusion, 50, visto=0)["id"]
        r = self.pieza(self.extrusion, 50, 400, visto=0)
        self.assertRegex(r["mensaje"], "acaba de anotar una bobina igual")
        # Otra persona anota una distinta: no estorba.
        self.pieza(self.extrusion, 49, visto=0)
        # Ya la vio en la lista: es otra bobina que pesa lo mismo.
        self.pieza(self.extrusion, 50, visto=self.hoja(self.extrusion)["piezas"][0]["id"])
        self.enviar(self.extrusion, f"piezas/{primera}/anular", {"motivo": "Error"})
        self.pieza(self.extrusion, 50)
        self.assertEqual(self.hoja(self.extrusion)["totales"]["piezas"], 3)


class BobinaRepetidaTests(RegistroBase):
    """Una bobina se puede usar por partes, pero no más de lo que pesa."""

    def usar(self, peso, codigo, bobina="1"):
        r = self.enviar(self.confeccion, "bobinas", {"bobina": bobina, "peso": peso, "unidades": 100, "operadores": "Ana"})
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def test_por_partes_hasta_su_peso_y_libre_al_anular(self):
        self.pieza(self.extrusion, 60)
        self.abrir_confeccion(60)
        primera = self.usar("40", 201)["id"]
        self.assertIn("hasta 20,00 kg", self.usar("40", 400)["mensaje"])
        self.usar("20", 201)
        self.assertIn("ya se anotó con 60,00 kg", self.usar("20", 400)["mensaje"])
        self.usar(None, 201)  # Saldo sin peso: no suma kg.
        r = self.enviar(self.confeccion, f"bobinas/{primera}/anular", {"motivo": "Error"})
        self.assertEqual(r.status_code, 200, r.data)
        self.usar("40", 201)

    def test_una_bobina_que_no_vino_de_otra_area_se_anota_una_vez(self):
        self.pieza(self.extrusion, 60)
        self.abrir_confeccion(60)
        self.usar("30", 201, "X9")
        self.assertIn("ya se anotó", self.usar("30", 400, "x9")["mensaje"])


class FlexografiaTests(RegistroBase):
    def setUp(self):
        super().setUp()
        # La segunda etapa pasa a ser impresión: basta para probar la hoja de Flexografía.
        paso = self.confeccion.ruta_operacion.ruta_paso
        paso.nombre = "Flexografía"
        paso.save()
        self.flexo = ProduccionOperacion.objects.get(id=self.confeccion.id)
        self.pieza(self.extrusion, 40)
        self.pasar(self.extrusion, 40)

    def test_bobina_impresa_y_camaras(self):
        ParametrosFlexografiaOT.objects.create(orden_produccion=self.orden, colores_impresion=["Azul", "Rojo"], metros_min=70)
        self.assertEqual(self.accion(self.flexo, "iniciar").status_code, 200)
        hoja = self.hoja(self.flexo)
        self.assertEqual([(i["camara"], i["color"], i["guardada"]) for i in hoja["insumos"]], [(1, "Azul", False), (2, "Rojo", False)])
        self.assertEqual(hoja["instrucciones"], [{"label": "Colores", "valor": "Azul, Rojo"}])
        camara = {"camara": 1, "color": "Azul", "tinta_inicial": "7", "solvente_inicial": "8", "obturadores": 2}
        self.assertEqual(self.enviar(self.flexo, "insumos", camara).status_code, 200)
        self.assertEqual(self.enviar(self.flexo, "insumos", {**camara, "tinta_final": "7.1"}).status_code, 400)
        self.assertEqual(self.enviar(self.flexo, "insumos", {**camara, "camara": 7}).status_code, 400)
        self.assertEqual(self.enviar(self.flexo, "insumos", {**camara, "tinta_final": "4.5"}).status_code, 200)
        self.assertEqual([(i["camara"], i["tinta_final"], i["guardada"]) for i in self.hoja(self.flexo)["insumos"]], [(1, "4.500", True), (2, None, False)])
        # Mientras la llenaba, una recepción le sumó tinta: guardarla la borraría.
        r = self.enviar(self.flexo, "insumos", {**camara, "tinta_vista": "5", "solvente_vista": "8"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("tinta de la cámara 1 cambió mientras la llenabas: ahora es 7,00 kg", r.data["mensaje"])
        self.assertEqual(self.enviar(self.flexo, "insumos", {**camara, "tinta_final": "4.5", "tinta_vista": "7", "solvente_vista": "8"}).status_code, 200)

        self.pieza(self.flexo, "39.2", peso_cono="1.7", bobina_entrada="1", peso_entrada="40", metros="1650", scrap_kg="1")
        hoja = self.hoja(self.flexo)
        t = hoja["totales"]
        self.assertEqual((t["kg_entrada"], t["kg_neto"], t["kg_diferencia"], t["metros"]), ("40.00", "37.50", "1.50", "1650.00"))
        self.assertTrue(hoja["bobinas_disponibles"][0]["usada"])
        # Repetirla duplicaría los kg: ni con su número, ni sin peso, ni con ceros delante.
        for datos in ({"peso_entrada": "40"}, {}, {"bobina_entrada": "01", "peso_entrada": "40"}):
            r = self.pieza(self.flexo, "39.2", 400, **{"bobina_entrada": "1", **datos})
            self.assertIn("ya se anotó con 40,00 kg", r["mensaje"])
        self.assertEqual(self.hoja(self.flexo)["totales"]["kg_neto"], "37.50")
        self.assertEqual(self.enviar(self.flexo, "bobinas", {"bobina": "1", "unidades": 5, "operadores": "A"}).status_code, 400)


class PaquetesParaNepaTests(RegistroBase):
    def test_nepa_dice_cuantas_unidades_y_paquetes_se_anotaron(self):
        self.pieza(self.extrusion, 60)
        self.abrir_confeccion(60)
        paquetes = lambda: [(f["kg"], f["unidades"], f["bultos"], f["terminado"]) for f in self.op.get(f"{API}wip/nepa/").data["listos"]]
        self.pieza(self.confeccion, 20, unidades=1000)
        self.pieza(self.confeccion, 15, unidades=750)
        self.pieza(self.confeccion, 5, unidades=250, conforme=False, defecto="Sello abierto")
        self.assertEqual(paquetes(), [("35.00", 1750, 2, False)])
        self.assertIn("solo hay 1.750 unidades y 35,00 kg", self.emitir((self.confeccion, 15, 1751, 1)).data["mensaje"])
        self.assertEqual(self.emitir((self.confeccion, 15, 750, 1)).status_code, 201)
        self.assertEqual(paquetes(), [("20.00", 1000, 1, False)])
