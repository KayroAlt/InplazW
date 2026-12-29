"""Pruebas de la entrega de producto terminado a Almacenes (NEPA) y su efecto en el avance."""
from datetime import timedelta
from importlib import import_module

from django.apps import apps as django_apps
from django.utils import timezone

from apps.produccion.models import EntregaProduccion, NotaNepa, SecuenciaOrdenProduccion
from apps.produccion.services.pedidos_ids_service import obtener_cartera_pedidos_ids
from apps.produccion.test_ejecucion import API
from apps.produccion.test_wip import WipBase
from apps.recursos.models import AreaProduccion


class NepaBase(WipBase):
    def setUp(self):
        super().setUp()
        self.extruir(self.extrusion, 200)
        self.finalizar(self.extrusion)
        self.aprobar(self.extrusion)
        self.pasar(self.extrusion, 200)
        self.assertEqual(self.accion(self.confeccion, "iniciar").status_code, 200)

    def confeccionar(self, bolsas, kg=None):
        datos = {"cantidad": str(bolsas), "unidad_medida": "unidad", **({"peso_kg": str(kg)} if kg else {})}
        r = self.accion(self.confeccion, "registrar-produccion", datos)
        self.assertEqual(r.status_code, 200, r.data)

    def terminar(self):
        self.finalizar(self.confeccion)
        self.aprobar(self.confeccion)

    def nota(self, kg, unidades=None, bultos=1, **datos):
        """Cada bolsa pesa 0,02 kg."""
        return self.emitir((self.confeccion, kg, unidades or int(float(kg) * 50), bultos), **datos)

    def nepa(self, kg, unidades=None, bultos=1, **datos):
        r = self.nota(kg, unidades, bultos, **datos)
        self.assertEqual(r.status_code, 201, r.data)
        return r.data["nota"]

    def no_recibir(self, nota, motivo):
        return self.wip(f"notas/{nota}/no-recibir", {"motivo": motivo})

    def pantalla(self):
        return self.op.get(f"{API}wip/nepa/").data

    def pedido_data(self):
        return obtener_cartera_pedidos_ids({})["results"][0]


class EntregaAAlmacenesTests(NepaBase):
    def test_por_partes_hasta_completar_el_id(self):
        self.assertEqual(self.pantalla()["listos"], [])
        self.confeccionar(5000)
        fila = self.pantalla()["listos"][0]
        self.assertEqual((fila["origen"], fila["destino"], fila["kg"], fila["kg_objetivo"], fila["kg_aceptados"], fila["pedido"]),
                         ("Confección", "Almacenes", "100.00", "200.00", "0.00", "PED-1"))
        # La pantalla de entregas entre áreas no la repite.
        self.assertEqual(self.lista()["listos"], [])
        r = self.nota(100)
        self.assertEqual((r.status_code, r.data["mensaje"]), (201, "NEPA-00001 va en camino a Almacenes."))
        self.assertEqual(self.lista()["en_transito"], [])
        self.assertEqual([e["numero"] for e in self.pantalla()["en_transito"]], ["NEPA-00001"])
        # Lo emitido no cuenta hasta que Almacenes lo acepta: (100 + 50 + 0) / 3.
        self.assertEqual(self.fases()[0]["avance"], 50.0)
        r = self.recibir_nota(r.data["nota"])
        self.assertEqual(r.data["mensaje"], "NEPA-00001 quedó recibida en Almacenes.")
        id_data, producto = self.fases()
        self.assertEqual([f["avance"] for f in id_data["fases"]], [100.0, 50.0, 50.0])
        self.assertEqual((id_data["kg_terminado"], id_data["kg_pendiente"], producto["kg_terminado"]), ("100.00", "100.000", "100.00"))

        self.confeccionar(5000)
        self.terminar()
        self.orden.refresh_from_db()
        self.assertEqual(self.orden.estado, "completada")
        # Producción terminó, pero el ID espera a Almacenes.
        self.assertEqual((self.ver()["paso"], self.ver()["operacion_actual"]), ("entregar", self.confeccion.id))
        self.assertFalse(self.pedido_data()["indicadores"]["finalizado"])
        self.assertFalse(self.pantalla()["listos"][0]["requiere_visto_bueno"])
        entrega = self.nepa(100, calidad_por="")
        self.assertEqual(self.ver()["paso"], "recibir")
        self.assertEqual(self.recibir_nota(entrega).status_code, 200)
        self.assertEqual(self.ver()["paso"], "completada")
        pedido = self.pedido_data()
        self.assertEqual((pedido["avance"], pedido["kg_terminado"], pedido["indicadores"]["finalizado"]), (100.0, "200.00", True))
        self.assertEqual(self.pantalla()["listos"], [])
        self.assertEqual(self.nota(1).status_code, 400)

    def test_vale_el_peso_real_y_no_el_teorico(self):
        # Las 10.000 bolsas pesaron 196 kg, no los 200 del pedido.
        self.confeccionar(10000, 196)
        self.terminar()
        self.assertEqual(self.nota("196.01", 10000).status_code, 400)
        self.recibir_nota(self.nepa(196, 10000))
        id_data, producto = self.fases()
        self.assertEqual((id_data["avance"], id_data["kg_terminado"], id_data["unidades_terminadas"], producto["estado"]),
                         (100.0, "196.00", "10000", "finalizado"))
        fase = self.ver()["fases"][-1]
        self.assertEqual((fase["etapa"], fase["hecho_kg"], fase["pendiente_kg"]), ("Almacenes", "196.00", "0.00"))
        self.assertEqual(self.ver()["kg_pt"], "196.00")

    def test_lo_no_conforme_no_se_entrega(self):
        self.confeccionar(10000)
        self.accion(self.confeccion, "registrar-merma", {"cantidad": "5", "clasificacion": "producto_no_conforme"})
        self.terminar()
        self.assertEqual(self.pantalla()["listos"][0]["kg"], "195.00")
        # Lo no conforme se anotó por kg: no se sabe cuántas bolsas son.
        self.assertIsNone(self.pantalla()["listos"][0]["unidades"])
        self.recibir_nota(self.nepa(195))
        id_data, producto = self.fases()
        self.assertEqual((id_data["fases"][-1]["avance"], id_data["fases"][-1]["estado"], producto["estado"]),
                         (97.5, "completada", "finalizado"))

    def test_rechazar_devuelve_los_kg_a_produccion(self):
        self.confeccionar(10000)
        self.terminar()
        entrega = self.nepa(200)
        self.assertEqual(self.no_recibir(entrega, "").status_code, 400)
        r = self.no_recibir(entrega, "Bolsas mal selladas")
        self.assertEqual(r.data["mensaje"], "NEPA-00001 no se recibió: el producto sigue en su área.")
        self.assertEqual(self.recibir_nota(entrega).data["mensaje"], "NEPA-00001 ya está devuelta.")
        self.assertEqual((self.pantalla()["listos"][0]["kg"], self.ver()["paso"]), ("200.00", "entregar"))
        self.assertEqual(self.fases()[0]["fases"][-1]["avance"], 0.0)

    def test_un_rechazo_reabre_el_id_terminado(self):
        self.confeccionar(10000)
        self.recibir_nota(self.nepa(150))
        self.terminar()
        self.assertIsNone(self.ver()["operaciones"][-1]["rechazo_almacenes"])
        reabrir = lambda cliente=self.api: self.accion(self.confeccion, "reabrir", {"motivo": "Volver a sellar"}, cliente)
        self.no_recibir(self.nepa(50), "Bolsas mal selladas")
        aviso = self.ver()["operaciones"][-1]["rechazo_almacenes"]
        self.assertEqual((aviso["numero"], aviso["kg"], aviso["motivo"]), ("NEPA-00002", "50.00", "Bolsas mal selladas"))

        self.assertEqual(reabrir(self.op).status_code, 403)
        r = reabrir()
        self.assertEqual(r.status_code, 200, r.data)
        self.orden.refresh_from_db()
        self.assertEqual((self.orden.estado, self.ver()["paso"]), ("en_proceso", "producir"))
        etapa = self.ver()["operaciones"][-1]
        self.assertEqual((etapa["rechazo_almacenes"], etapa["reaperturas"][0]["rechazo"]),
                         (None, "Almacenes rechazó NEPA-00002: Bolsas mal selladas"))
        r = self.accion(self.confeccion, "registrar-merma", {"cantidad": "10", "unidad_medida": "kg", "clasificacion": "producto_no_conforme"})
        self.assertEqual(r.status_code, 200, r.data)
        self.finalizar(self.confeccion)
        self.assertEqual(self.ver()["paso"], "calidad")
        self.aprobar(self.confeccion)
        self.orden.refresh_from_db()
        self.assertEqual(self.orden.estado, "completada")
        self.assertIsNone(self.ver()["operaciones"][-1]["rechazo_almacenes"])
        self.recibir_nota(self.nepa(40, calidad_por=""))
        self.assertEqual((self.ver()["paso"], reabrir().status_code), ("completada", 400))
        self.assertTrue(self.pedido_data()["indicadores"]["finalizado"])

    def test_una_diferencia_anterior_se_sigue_aclarando(self):
        self.confeccionar(10000)
        self.terminar()
        entrega = self.diferencia_anterior(self.nepa(200), 190, "Faltó un paquete")
        pantalla = self.pantalla()
        self.assertEqual(pantalla["listos"], [])
        self.assertEqual([(d["numero"], d["kg_diferencia"], d["motivo"]) for d in pantalla["diferencias"]],
                         [("NEPA-00001", "10.00", "Faltó un paquete")])
        self.assertFalse(self.pedido_data()["indicadores"]["finalizado"])

        aclarar = f"{entrega}/aclarar"
        self.assertEqual(self.wip(aclarar, {"resultado": "otra", "nota": "x"}).status_code, 400)
        self.assertEqual(self.wip(aclarar, {"resultado": "retornada", "nota": " "}).status_code, 400)
        self.assertEqual(self.wip(aclarar, {"resultado": "baja", "nota": "x"}, self.cliente(self.otro)).status_code, 403)
        r = self.wip(aclarar, {"resultado": "retornada", "nota": "Estaba en Confección"})
        self.assertEqual(r.data["mensaje"], "NEPA-00001: 10,00 kg vuelven a Confección.")
        self.assertEqual(self.wip(aclarar, {"resultado": "baja", "nota": "x"}).status_code, 400)
        self.assertEqual((self.pantalla()["diferencias"], self.pantalla()["listos"][0]["kg"]), ([], "10.00"))
        self.assertEqual(self.kardex()[1]["lineas"][-1]["tipo"], "Diferencia devuelta")
        self.assertEqual(self.recibir_nota(self.nepa(10)).status_code, 200)
        self.assertTrue(self.pedido_data()["indicadores"]["finalizado"])

    def test_dar_de_baja_la_diferencia_cierra_el_id(self):
        self.confeccionar(10000)
        self.terminar()
        entrega = self.diferencia_anterior(self.nepa(200), 199, "Balanza")
        self.assertEqual(self.wip(f"{entrega}/aclarar", {"resultado": "baja", "nota": "Error de balanza"}).data["mensaje"],
                         "NEPA-00001: 1,00 kg dados de baja.")
        pedido = self.pedido_data()
        self.assertEqual((pedido["kg_terminado"], pedido["indicadores"]["finalizado"], self.pantalla()["listos"]), ("199.00", True, []))

    def test_no_se_acepta_lo_que_calidad_rechazo_despues(self):
        self.confeccionar(10000)
        entrega = self.nepa(50)
        self.finalizar(self.confeccion)
        self.accion(self.confeccion, "calidad-final", {"resultado": "rechazado", "observaciones": "Sello"}, self.api)
        self.assertIn("Calidad no aprobó", self.recibir_nota(entrega).data["mensaje"])
        self.assertIn("calidad final de la etapa no está aprobada", self.nota(150).data["mensaje"])
        self.assertEqual(self.no_recibir(entrega, "Sello").status_code, 200)

    def test_visto_bueno_antes_de_la_calidad_final(self):
        self.confeccionar(1000)
        self.assertEqual(self.nota(10, calidad_por="").status_code, 400)

    def test_producido_sin_entregar_puede_atrasarse(self):
        self.confeccionar(10000)
        self.terminar()
        type(self.pedido).objects.filter(pk=self.pedido.pk).update(fecha_entrega_comprometida=timezone.now() - timedelta(days=2))
        self.assertEqual(self.pedido_data()["estado_seguimiento"], "atrasado")
        self.recibir_nota(self.nepa(200))
        self.assertEqual(self.pedido_data()["estado_seguimiento"], "finalizado")

    def test_kardex_y_movimientos(self):
        self.confeccionar(10000)
        self.recibir_nota(self.nepa(80))
        self.nepa(20)
        almacenes = self.op.get(f"{API}wip/kardex/{self.orden.id}/").data["almacenes"]
        self.assertEqual((almacenes["aceptado"], almacenes["por_recibir"], almacenes["por_aclarar"]), ("80.00", "20.00", "0.00"))
        self.assertEqual([(l["tipo"], l["entrada"], l["saldo"]) for l in almacenes["lineas"]], [("Recepción", "80.00", "80.00")])
        for tipo, filas in (("nepa", 2), ("areas", 1), ("", 3)):
            self.assertEqual(self.op.get(f"{API}wip/movimientos/?tipo={tipo}").data["total"], filas, tipo)
        self.assertEqual(self.op.get(f"{API}wip/movimientos/?tipo=x").status_code, 400)


class ReglasDeLaNotaTests(NepaBase):
    """Almacenes es un cliente de Producción: lo que no coincide se corrige antes de que salga."""

    def otro_id(self, bolsas=2500, termina=False):
        """Otro ID con producto en Confección; ocupa la máquina que deja el primero."""
        type(self.confeccion).objects.filter(pk=self.confeccion.pk).update(estado="completada")
        orden = self.crear_orden("OT-2", 5000, "bolsa", 100)
        extrusion, confeccion = self.en_proceso(orden)
        self.extruir(extrusion, 100)
        self.finalizar(extrusion)
        self.aprobar(extrusion)
        self.pasar(extrusion, 100)
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 200)
        r = self.accion(confeccion, "registrar-produccion", {"cantidad": str(bolsas), "unidad_medida": "unidad"})
        self.assertEqual(r.status_code, 200, r.data)
        return extrusion, confeccion

    def test_un_id_abierto_admite_partes_y_uno_terminado_sale_completo(self):
        self.confeccionar(10000)
        self.recibir_nota(self.nepa(50))
        self.assertIn("solo hay 7.500 unidades y 150,00 kg", self.nota(151, 7500).data["mensaje"])
        self.assertIn("solo hay 7.500 unidades", self.nota(150, 7501).data["mensaje"])
        self.terminar()
        self.assertTrue(self.pantalla()["listos"][0]["terminado"])
        for kg, unidades in ((149, 7500), (150, 7499)):
            self.assertIn("Se entrega completo", self.nota(kg, unidades).data["mensaje"])
        self.assertEqual(self.nota(150).status_code, 201)

    def test_si_no_coincide_se_vuelve_a_producir_y_se_corrige(self):
        self.confeccionar(10000)
        self.assertFalse(self.ver()["operaciones"][-1]["wip"]["puede_corregir"])
        self.terminar()
        self.assertTrue(self.ver()["operaciones"][-1]["wip"]["puede_corregir"])
        self.assertEqual(self.nota(198, 9900).status_code, 400)
        r = self.accion(self.confeccion, "reabrir", {"motivo": "Hay 100 bolsas menos"}, self.api)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.ver()["operaciones"][-1]["reaperturas"][0]["rechazo"], "Lo que hay para entregar no coincide con lo anotado")
        r = self.accion(self.confeccion, "registrar-merma", {"cantidad": "2", "unidad_medida": "kg", "clasificacion": "producto_no_conforme"})
        self.assertEqual(r.status_code, 200, r.data)
        self.terminar()
        self.recibir_nota(self.nepa(198, 9900))
        self.assertTrue(self.pedido_data()["indicadores"]["finalizado"])

    def test_varios_id_en_una_nota(self):
        self.confeccionar(5000)
        _, otra = self.otro_id()
        r = self.emitir((self.confeccion, 100, 5000, 5), (otra, 20, 1000, 1))
        self.assertEqual(r.status_code, 201, r.data)
        nota = self.pantalla()["en_transito"][0]
        self.assertEqual((nota["numero"], nota["kg"], nota["bultos"], [l["orden_produccion"]["numero"] for l in nota["lineas"]]),
                         ("NEPA-00001", "120.00", 6, [self.orden.numero, "OT-2"]))
        entrega = nota["lineas"][0]["id"]
        # Un ID no se recibe por separado ni con otra cantidad.
        for ruta, datos in (("recibir", {"kg": "100"}), ("recibir", {"kg": "90", "motivo": "x"}), ("devolver", {"motivo": "x"})):
            self.assertIn("nota completa", self.wip(f"{entrega}/{ruta}", datos).data["mensaje"])
        self.assertEqual(self.recibir_nota(nota["id"], " ").status_code, 400)
        self.assertEqual(self.recibir_nota(nota["id"], cliente=self.cliente(self.otro)).status_code, 403)
        self.assertEqual(self.recibir_nota(nota["id"]).status_code, 200)
        self.assertEqual(self.recibir_nota(nota["id"]).data["mensaje"], "NEPA-00001 ya está recibida.")
        self.assertEqual([a["kg_aceptados"] for a in self.pantalla()["avance"] if a["notas"]], ["100.00", "20.00"])

    def test_si_un_id_falla_no_sale_ninguno(self):
        self.confeccionar(5000)
        extrusion, otra = self.otro_id()
        r = self.emitir((self.confeccion, 100, 5000, 5), (otra, 51, 2500, 1))
        self.assertIn("OT-2: solo hay", r.data["mensaje"])
        self.assertIn("OT-2: Extrusión no es su última etapa", self.emitir((self.confeccion, 100, 5000, 5), (extrusion, 1, 1, 1)).data["mensaje"])
        self.assertIn("repetido", self.emitir((otra, 10, 500, 1), (otra, 10, 500, 1)).data["mensaje"])
        self.assertEqual(self.emitir().status_code, 400)
        self.assertFalse(NotaNepa.objects.exists())
        self.assertFalse(EntregaProduccion.objects.filter(nota__isnull=False).exists())
        # El número no se gasta.
        self.assertEqual(self.emitir((otra, 50, 2500, 1)).data["numero"], "NEPA-00001")

    def test_una_nota_es_de_una_sola_area(self):
        self.confeccionar(5000)
        refilado, _ = AreaProduccion.objects.get_or_create(nombre="Refilado")
        r = self.entregar(40, self.confeccion, destino=refilado.id, motivo="Hay que cortarlo")
        self.assertEqual(self.wip(f"{r.data['entrega']}/recibir", {"kg": "40"}).status_code, 200)
        r = self.emitir((self.confeccion, 60, 3000, 3), (self.confeccion, 40, 2000, 2, refilado.id))
        self.assertIn("una sola área y estos salen de Confección y Refilado", r.data["mensaje"])


class AvanceTests(NepaBase):
    def avance(self):
        return next(a for a in self.pantalla()["avance"] if a["orden_produccion"]["id"] == self.orden.id)

    def kg(self):
        a = self.avance()
        return tuple(a[c] for c in ("kg_aceptados", "kg_en_camino", "kg_por_aclarar", "kg_listos")) + (a["completo"], a["notas"])

    def test_dice_donde_esta_cada_kg_del_pedido(self):
        self.assertEqual(self.kg(), ("0.00", "0.00", "0.00", "0.00", False, 0))
        self.confeccionar(5000)
        a = self.avance()
        self.assertEqual((a["pedido"], a["kg_objetivo"], a["orden_produccion"]["numero"]), ("PED-1", "200.00", self.orden.numero))
        self.recibir_nota(self.nepa(60, bultos=3))
        self.nepa(10)
        self.assertEqual(self.kg(), ("60.00", "10.00", "0.00", "30.00", False, 2))

    def test_lo_que_hizo_otra_area_esta_en_proceso(self):
        en_proceso = lambda: (self.avance()["kg_en_proceso"], self.avance()["sin_mas_material"])
        self.assertEqual(en_proceso(), ("200.00", True))
        self.confeccionar(5000)
        self.assertEqual(en_proceso(), ("100.00", True))
        self.confeccionar(5000, 96)
        self.terminar()
        self.assertEqual((en_proceso(), self.avance()["kg_listos"]), (("0.00", True), "196.00"))

    def test_lo_rechazado_vuelve_a_estar_listo_y_la_nota_se_conserva(self):
        self.confeccionar(5000)
        self.no_recibir(self.nepa(40), "Sin etiqueta")
        self.assertEqual(self.kg(), ("0.00", "0.00", "0.00", "100.00", False, 1))

    def test_queda_completo_aunque_pese_menos_del_objetivo(self):
        self.confeccionar(10000, 196)
        self.terminar()
        self.recibir_nota(self.nepa(196, 10000))
        self.assertEqual(self.kg(), ("196.00", "0.00", "0.00", "0.00", True, 1))

    def test_con_una_diferencia_por_aclarar_no_esta_completo(self):
        self.confeccionar(10000)
        self.terminar()
        entrega = self.diferencia_anterior(self.nepa(200), 194, "Falta un bulto")
        self.assertEqual(self.kg(), ("194.00", "0.00", "6.00", "0.00", False, 1))
        self.wip(f"{entrega}/aclarar", {"resultado": "baja", "nota": "Error de balanza"})
        self.assertEqual(self.kg(), ("194.00", "0.00", "0.00", "0.00", True, 1))

    def test_la_nota_dice_pedido_cantidades_y_firmas(self):
        self.confeccionar(5000)
        self.recibir_nota(self.nepa(30), "Nora Vidal")
        nota = self.nepa(20, bultos=4, observaciones="Con cuidado")
        datos = self.op.get(f"{API}wip/notas/{nota}/").data
        linea = datos["lineas"][0]
        self.assertEqual((datos["origen"], datos["kg"], datos["bultos"], datos["estado"], datos["observaciones"], datos["calidad_por"], datos["recibio"]),
                         ("Confección", "20.00", 4, "en_transito", "Con cuidado", "Ana", ""))
        self.assertEqual((linea["pedido"], linea["unidades"], linea["kg"], linea["bultos"], linea["nota"]), ("PED-1", 1000, "20.00", 4, nota))
        self.assertIn(datos["turno"], ("Diurno", "Nocturno"))
        lista = lambda filtro: self.op.get(f"{API}wip/notas/?{filtro}").data
        self.assertEqual([(n["numero"], n["recibio"]) for n in lista("busqueda=ped-1")["notas"]], [("NEPA-00002", ""), ("NEPA-00001", "Nora Vidal")])
        self.assertEqual([lista(f)["total"] for f in ("busqueda=ped-x", "estado=recibida", "con_diferencia=1")], [0, 1, 0])
        self.assertEqual((self.op.get(f"{API}wip/notas/?estado=x").status_code, self.op.get(f"{API}wip/notas/999/").status_code), (400, 404))


class SinPesoTests(WipBase):
    def test_los_kg_se_conocen_al_pesar_la_entrega(self):
        # Los otros ID ocupan las máquinas de esta base.
        type(self.extrusion).objects.filter(pk=self.extrusion.pk).update(estado="pendiente", fecha_inicio_real=None)
        orden = self.crear_orden("OT-2", 1000, "bolsa", None)
        extrusion, confeccion = self.en_proceso(orden)
        self.extruir(extrusion, 30)
        self.finalizar(extrusion)
        self.aprobar(extrusion)
        self.pasar(extrusion, 30)
        self.accion(confeccion, "iniciar")
        self.accion(confeccion, "registrar-produccion", {"cantidad": "1000", "unidad_medida": "unidad"})
        self.finalizar(confeccion)
        self.aprobar(confeccion)
        fila = self.op.get(f"{API}wip/nepa/").data["listos"][0]
        self.assertEqual((fila["orden_produccion"]["numero"], fila["kg"], fila["kg_objetivo"]), ("OT-2", None, None))
        self.assertEqual(self.fases(orden)[1]["estado"], "en_curso")
        self.assertEqual(fila["unidades"], 1000)
        self.assertEqual(self.emitir((confeccion, "28.5", 900, 2)).status_code, 400)
        self.recibir_nota(self.emitir((confeccion, "28.5", 1000, 2)).data["nota"])
        self.assertEqual(self.op.get(f"{API}wip/nepa/").data["listos"], [])
        self.assertEqual((self.ver(orden)["paso"], self.fases(orden)[1]["estado"]), ("completada", "finalizado"))


class SaldosDeAperturaNepaTests(NepaBase):
    def migrar(self):
        import_module("apps.produccion.migrations.0037_saldos_apertura_nepa").crear_saldos_de_apertura(django_apps, None)

    def test_un_id_ya_completado_sigue_finalizado(self):
        self.confeccionar(10000)
        self.terminar()
        self.migrar()
        apertura = EntregaProduccion.objects.get(operacion_destino=None)
        self.assertEqual((apertura.numero, str(apertura.kg_recibidos), apertura.es_apertura), ("NEPA-00001", "200.00", True))
        self.assertEqual(SecuenciaOrdenProduccion.objects.get(clave="entrega_nepa").ultimo_numero, 1)
        self.assertTrue(self.pedido_data()["indicadores"]["finalizado"])
        self.assertEqual((self.ver()["paso"], self.pantalla()["listos"]), ("completada", []))

    def test_las_nepa_de_antes_pasan_a_ser_notas_de_un_id(self):
        self.confeccionar(10000)
        self.terminar()
        self.migrar()
        import_module("apps.produccion.migrations.0050_nota_nepa").crear_notas(django_apps, None)
        nota = self.op.get(f"{API}wip/notas/").data["notas"][0]
        self.assertEqual((nota["numero"], nota["kg"], nota["lineas"][0]["unidades"]), ("NEPA-00001", "200.00", None))

    def test_un_id_en_proceso_queda_por_entregar(self):
        self.confeccionar(10000)
        self.migrar()
        self.assertFalse(EntregaProduccion.objects.filter(operacion_destino=None).exists())
        self.assertEqual(self.pantalla()["listos"][0]["kg"], "200.00")
