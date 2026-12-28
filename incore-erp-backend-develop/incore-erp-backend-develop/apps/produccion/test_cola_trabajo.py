"""Pruebas de la cola de trabajo, el documento y la evaluación de cronogramas."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from rest_framework.test import APIClient

from apps.produccion.models import HabilitacionJornada, PlanProduccion
from apps.produccion.services import cola_trabajo_service as cola_svc
from apps.produccion.services import programacion_service as svc
from apps.produccion.test_programacion import LUNES, URL, ProgramacionBase, momento, reloj

RESULTADOS_REALES = cola_svc.resultados_por_maquina
MARTES = LUNES + timedelta(days=1)
MIERCOLES = LUNES + timedelta(days=2)


class ColaBase(ProgramacionBase):
    def setUp(self):
        super().setUp()
        self.resultados = []
        patcher = patch.object(cola_svc, "resultados_por_maquina",
                               side_effect=lambda ids, area, desde, hasta, indice: [
                                   r for r in self.resultados
                                   if r["orden_id"] in ids and desde <= r["momento"] < hasta])
        patcher.start()
        self.addCleanup(patcher.stop)
        r = self.crear([self.linea(self.o1, kg="100"), self.linea(self.o2, self.ext2, kg="60")])
        self.plan_id = r.data["cronograma"]["id"]
        with reloj(momento(MARTES, 10)):
            publicado = self.api.post(f"{URL}{self.plan_id}/publicar/")
            self.assertEqual(publicado.status_code, 200, publicado.data)

    def resultado(self, orden, equipo, kg, dia, hora):
        self.resultados.append({"orden_id": orden.id, "equipo_id": equipo.id, "kg": Decimal(str(kg)),
                                "momento": momento(dia, hora)})

    def habilitar(self, jornada, *pares, cliente=None):
        return (cliente or self.api).post(f"{URL}{self.plan_id}/habilitar/", {
            "jornada": jornada.isoformat(),
            "lineas": [{"orden_produccion": o.id, "kg": str(kg)} for o, kg in pares],
        }, format="json")

    def cola(self, **params):
        return self.api.get(f"{URL}{self.plan_id}/cola/", params)


class ColaTrabajoTests(ColaBase):
    def test_lectura_inicial(self):
        with reloj(momento(MARTES, 10)):
            r = self.cola()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["jornada"], MARTES.isoformat())
        self.assertEqual(r.data["jornada_etiqueta"], "2026-12-22 07:00 → 2026-12-23 07:00")
        self.assertEqual(len(r.data["jornadas"]), 7)
        self.assertTrue(r.data["jornadas"][0]["pasada"])
        self.assertTrue(r.data["jornadas"][1]["hoy"])
        self.assertTrue(r.data["puede_habilitar"])
        self.assertEqual({c["orden_produccion"]["numero"]: c["kg_habilitable"] for c in r.data["candidatos"]},
                         {"OT-00001": "100.00", "OT-00002": "60.00"})
        self.assertEqual([m["equipo"]["codigo"] for m in r.data["maquinas"]], ["EXT-01", "EXT-02"])

    def test_habilitar_descuenta_saldo_y_marca_calendario(self):
        with reloj(momento(MARTES, 10)):
            r = self.habilitar(MARTES, (self.o1, 40))
            self.assertEqual(r.status_code, 201, r.data)
            self.assertIn("COLA-00001", r.data["mensaje"])
            self.assertEqual(r.data["trabajos"][0]["estado"], "habilitado")
            self.assertEqual(r.data["trabajos"][0]["kg_saldo"], "40.00")
            saldo = {c["orden_produccion"]["numero"]: c["kg_habilitable"] for c in r.data["candidatos"]}
            self.assertEqual(saldo["OT-00001"], "60.00")
            self.assertEqual(r.data["maquinas"][0]["dias"][MARTES.isoformat()], "40.00")

            excede = self.habilitar(MARTES, (self.o1, 70))
            self.assertEqual(excede.status_code, 400)
            self.assertIn("supera el saldo habilitable del ID OT-00001 (60,00 kg)", excede.data["detail"])

            pasado = self.habilitar(LUNES, (self.o1, 10))
            self.assertEqual(pasado.status_code, 400)
            self.assertEqual(pasado.data["detail"], "No se habilitan jornadas pasadas.")

            fuera = self.habilitar(LUNES + timedelta(days=7), (self.o1, 10))
            self.assertEqual(fuera.status_code, 400)

            vacio = self.habilitar(MARTES, (self.o1, 0))
            self.assertEqual(vacio.status_code, 400)

    def test_lo_producido_reduce_lo_habilitable(self):
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 30
        with reloj(momento(MARTES, 10)):
            r = self.cola()
        saldo = {c["orden_produccion"]["numero"]: c["kg_habilitable"] for c in r.data["candidatos"]}
        self.assertEqual(saldo["OT-00001"], "70.00")

    def test_solo_jefe_habilita(self):
        operador = APIClient()
        operador.force_authenticate(self.operador)
        with reloj(momento(MARTES, 10)):
            self.assertEqual(self.habilitar(MARTES, (self.o1, 10), cliente=operador).status_code, 403)
            self.assertEqual(operador.get(f"{URL}{self.plan_id}/cola/").status_code, 200)

    def test_borrador_no_tiene_cola(self):
        r = self.crear([self.linea(self.o1, kg="10")], fecha=LUNES + timedelta(days=7))
        cola = self.api.get(f"{URL}{r.data['cronograma']['id']}/cola/")
        self.assertEqual(cola.status_code, 400)

    def test_hecho_por_maquina_y_arrastre(self):
        with reloj(momento(MARTES, 10)):
            self.assertEqual(self.habilitar(MARTES, (self.o1, 30)).status_code, 201)
            self.assertEqual(self.habilitar(MIERCOLES, (self.o1, 20)).status_code, 201)
        self.resultado(self.o1, self.ext1, 10, MARTES, 15)
        with reloj(momento(MIERCOLES, 10)):
            r = self.cola()
        filas = {t["jornada"]: t for t in r.data["trabajos"]}
        martes = filas[MARTES.isoformat()]
        self.assertTrue(martes["arrastre"])
        self.assertEqual(martes["estado_label"], "Arrastre · Parcial")
        self.assertEqual((martes["kg_hechos"], martes["kg_saldo"]), ("10.00", "20.00"))
        self.assertEqual(filas[MIERCOLES.isoformat()]["estado"], "habilitado")
        self.assertEqual(r.data["resumen"]["kg_arrastre"], "20.00")

        # El miércoles se producen 25 kg: completan primero el martes y el resto va al miércoles.
        self.resultado(self.o1, self.ext1, 25, MIERCOLES, 11)
        with reloj(momento(MIERCOLES, 12)):
            r = self.cola()
        filas = {t["jornada"]: t for t in r.data["trabajos"]}
        self.assertNotIn(MARTES.isoformat(), filas)
        self.assertEqual((filas[MIERCOLES.isoformat()]["kg_hechos"], filas[MIERCOLES.isoformat()]["estado"]),
                         ("5.00", "parcial"))
        martes = self.api.get(f"{URL}{self.plan_id}/cola/", {"jornada": MARTES.isoformat()}).data
        self.assertEqual(martes["trabajos"][0]["estado"], "completado")

    def test_cuenta_lo_producido_en_otra_maquina(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30), (self.o2, 20))
            self.habilitar(MIERCOLES, (self.o1, 20))
        # OT-00001 está programado en EXT-01 y se trabajó en las dos.
        self.resultado(self.o1, self.ext1, 10, MARTES, 15)
        self.resultado(self.o1, self.ext2, 25, MARTES, 16)
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 35
        martes = MARTES.isoformat()
        with reloj(momento(MIERCOLES, 10)):
            hoy = self.cola().data
            ayer = self.cola(jornada=martes).data
        filas = {t["orden_produccion"]["numero"]: t for t in ayer["trabajos"]}
        self.assertEqual((filas["OT-00001"]["estado"], filas["OT-00001"]["equipo"]["codigo"]), ("completado", "EXT-01"))
        # Lo que hizo EXT-02 es de OT-00001: el otro ID de esa máquina no avanza.
        self.assertEqual(filas["OT-00002"]["kg_hechos"], "0.00")
        self.assertEqual([(t["orden_produccion"]["numero"], t["kg_hechos"], t["kg_saldo"]) for t in hoy["trabajos"]],
                         [("OT-00001", "0.00", "20.00"), ("OT-00002", "0.00", "20.00")])
        # 100 del plan − 35 hechos − 20 en cola: los kg no se descuentan dos veces.
        saldo = {c["orden_produccion"]["numero"]: c["kg_habilitable"] for c in hoy["candidatos"]}
        self.assertEqual(saldo["OT-00001"], "45.00")

    def test_retirar_no_toma_lo_hecho_de_otra_habilitacion(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 10))
            self.habilitar(MARTES, (self.o1, 20))
        segunda = HabilitacionJornada.objects.latest("id")
        self.resultado(self.o1, self.ext2, 10, MARTES, 11)
        self.resultado(self.o1, self.ext2, 15, MARTES, 11)
        with reloj(momento(MARTES, 12)):
            r = self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/",
                              {"habilitacion": segunda.id, "motivo": "Falta de material"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

    def test_no_cuenta_lo_producido_antes_de_habilitar(self):
        self.resultado(self.o1, self.ext1, 25, MARTES, 9)
        with reloj(momento(MARTES, 10)):
            r = self.habilitar(MARTES, (self.o1, 30))
        self.assertEqual(r.data["trabajos"][0]["kg_hechos"], "0.00")
        self.resultado(self.o1, self.ext1, 12, MARTES, 11)
        with reloj(momento(MARTES, 12)):
            self.assertEqual(self.cola().data["trabajos"][0]["kg_hechos"], "12.00")

    def test_filtrar_por_maquina(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 10), (self.o2, 10))
            r = self.cola(equipo=self.ext2.id)
        self.assertEqual([t["equipo"]["codigo"] for t in r.data["trabajos"]], ["EXT-02"])
        self.assertEqual([c["equipo"]["codigo"] for c in r.data["candidatos"]], ["EXT-02"])

    def test_retirar_libera_solo_el_saldo(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40))
        self.resultado(self.o1, self.ext1, 15, MARTES, 11)
        h = HabilitacionJornada.objects.get()
        with reloj(momento(MARTES, 12)):
            sin_motivo = self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/",
                                       {"habilitacion": h.id, "motivo": ""}, format="json")
            self.assertEqual(sin_motivo.status_code, 400)
            r = self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/?jornada={MARTES}",
                              {"habilitacion": h.id, "motivo": "Falta de material"}, format="json")
            self.assertEqual(r.status_code, 200, r.data)
            trabajo = r.data["trabajos"][0]
            self.assertEqual((trabajo["estado"], trabajo["kg_hechos"], trabajo["kg_saldo"]),
                             ("retirado", "15.00", "0.00"))
            self.assertFalse(trabajo["puede_retirar"])
            otra_vez = self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/",
                                     {"habilitacion": h.id, "motivo": "x"}, format="json")
            self.assertEqual(otra_vez.status_code, 400)

    def reordenar(self, jornada, equipo, ids, cliente=None):
        return (cliente or self.api).post(f"{URL}{self.plan_id}/reordenar-cola/", {
            "jornada": jornada.isoformat(), "equipo": equipo.id, "habilitaciones": ids,
        }, format="json")

    def test_reordenar_trabajos_de_una_maquina(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 10))
            self.habilitar(MARTES, (self.o1, 20))
            self.habilitar(MARTES, (self.o2, 5))
            a, b, otra = HabilitacionJornada.objects.order_by("id")
            self.assertEqual([(t["id"], t["posicion"]) for t in self.cola().data["trabajos"]],
                             [(a.id, 1), (b.id, 2), (otra.id, 1)])
            r = self.reordenar(MARTES, self.ext1, [b.id, a.id])
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual([(t["id"], t["posicion"]) for t in r.data["trabajos"]],
                             [(b.id, 1), (a.id, 2), (otra.id, 1)])
            b.refresh_from_db()
            self.assertEqual((b.secuencia, b.secuencia_por), (1, self.jefe))
            # Un trabajo nuevo entra al final.
            self.habilitar(MARTES, (self.o1, 15))
            nuevo = HabilitacionJornada.objects.latest("id")
            self.assertEqual([t["id"] for t in self.cola(equipo=self.ext1.id).data["trabajos"]],
                             [b.id, a.id, nuevo.id])
        # El orden se conserva en el arrastre de la jornada siguiente.
        with reloj(momento(MIERCOLES, 10)):
            self.assertEqual([t["id"] for t in self.cola(equipo=self.ext1.id).data["trabajos"]],
                             [b.id, a.id, nuevo.id])

    def test_reordenar_rechaza_listas_desactualizadas(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 10))
            self.habilitar(MARTES, (self.o1, 20))
            self.habilitar(MARTES, (self.o2, 5))
            a, b, otra = HabilitacionJornada.objects.order_by("id")
            for ids in ([a.id], [a.id, a.id], [a.id, b.id, b.id], [a.id, b.id, otra.id]):
                self.assertEqual(self.reordenar(MARTES, self.ext1, ids).status_code, 400, ids)
            self.assertEqual(self.reordenar(LUNES, self.ext1, [a.id, b.id]).status_code, 400)
            operador = APIClient()
            operador.force_authenticate(self.operador)
            self.assertEqual(self.reordenar(MARTES, self.ext1, [b.id, a.id], cliente=operador).status_code, 403)
        # Completar un trabajo lo saca de la lista que se puede ordenar.
        self.resultado(self.o1, self.ext1, 10, MARTES, 11)
        with reloj(momento(MARTES, 12)):
            trabajos = self.cola(equipo=self.ext1.id).data["trabajos"]
            self.assertEqual([(t["id"], t["posicion"]) for t in trabajos], [(a.id, None), (b.id, 1)])
            self.assertEqual(self.reordenar(MARTES, self.ext1, [b.id, a.id]).status_code, 400)
            self.assertEqual(self.reordenar(MARTES, self.ext1, [b.id]).status_code, 200)

    def dia(self, jornada):
        r = self.cola(jornada=jornada.isoformat()).data["resumen"]
        return r["kg_cola_dia"], r["kg_hechos_dia"], r["cumplimiento_dia"]

    def test_cumplimiento_de_la_cola_del_dia(self):
        """Ejemplo de David: la cola del día tiene 1.000 y se hacen 680, 68 % (aquí, entre diez)."""
        with reloj(momento(MARTES, 10)):
            self.assertEqual(self.dia(MARTES), ("0.00", "0.00", None))
            self.habilitar(MARTES, (self.o1, 100))
        self.resultado(self.o1, self.ext1, 68, MARTES, 15)
        with reloj(momento(MIERCOLES, 10)):
            self.assertEqual(self.dia(MARTES), ("100.00", "68.00", 68.0))
            # El arrastre es parte de la cola del día siguiente, junto con lo nuevo.
            self.habilitar(MIERCOLES, (self.o2, 18))
        self.resultado(self.o1, self.ext1, 32, MIERCOLES, 11)
        with reloj(momento(MIERCOLES, 12)):
            self.assertEqual(self.dia(MIERCOLES), ("50.00", "32.00", 64.0))
            self.assertEqual(self.dia(MARTES), ("100.00", "68.00", 68.0))

    def test_lo_retirado_en_el_dia_deja_de_exigirse(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40), (self.o2, 20))
        self.resultado(self.o1, self.ext1, 10, MARTES, 11)
        h = HabilitacionJornada.objects.get(orden_produccion=self.o1)
        with reloj(momento(MARTES, 12)):
            r = self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/", {"habilitacion": h.id, "motivo": "x"}, format="json")
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(self.dia(MARTES), ("30.00", "10.00", 33.33))

    def test_historial_de_la_semana(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 10))
            self.habilitar(MIERCOLES, (self.o2, 5))
            self.assertNotIn("historial", self.cola().data)
            historial = self.cola(historial=1).data["historial"]
        self.assertEqual([(t["jornada"], t["estado"], t["estado_label"]) for t in historial], [
            (MIERCOLES.isoformat(), "futuro", "Habilitado futuro"),
            (MARTES.isoformat(), "habilitado", "Habilitado"),
        ])

    def test_reprogramar_sustituye_y_cerrar_libera(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40))
            r = self.api.post(f"{URL}{self.plan_id}/reprogramar/", {
                "motivo": "Cambio de prioridad",
                "lineas": [self.linea(self.o1, self.ext2, kg="90"), self.linea(self.o2, self.ext2, kg="60")],
            }, format="json")
            self.assertEqual(r.status_code, 200, r.data)
            cola = self.cola().data
            # Cambió de máquina: hay que volver a habilitarlo.
            self.assertEqual([t["estado"] for t in cola["trabajos"]], ["sustituido"])
            saldo = {c["orden_produccion"]["numero"]: c["kg_habilitable"] for c in cola["candidatos"]}
            self.assertEqual(saldo["OT-00001"], "90.00")
            historico = self.cola(version=0).data
            self.assertTrue(historico["historico"])
            self.assertFalse(historico["puede_habilitar"])
            self.assertEqual(historico["candidatos"], [])
            self.habilitar(MIERCOLES, (self.o2, 20))

        with reloj(momento(LUNES + timedelta(days=7), 8)):
            self.assertEqual(self.api.post(f"{URL}{self.plan_id}/cerrar/").status_code, 200)
            nueva = self.habilitar(LUNES + timedelta(days=6), (self.o2, 5))
            self.assertEqual(nueva.status_code, 400)
        causas = set(HabilitacionJornada.objects.values_list("version", "causa_liberacion"))
        self.assertEqual(causas, {(0, "reprogramacion"), (1, "cierre")})

    def reprogramar(self, *lineas):
        r = self.api.post(f"{URL}{self.plan_id}/reprogramar/", {"motivo": "Pedido nuevo", "lineas": list(lineas)}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

    def test_reprogramar_conserva_lo_que_sigue_en_su_maquina(self):
        with reloj(momento(LUNES, 10)):
            self.habilitar(LUNES, (self.o1, 40))
        with reloj(momento(MARTES, 8)):
            self.habilitar(MIERCOLES, (self.o1, 20), (self.o2, 60))
        self.resultado(self.o1, self.ext1, 10, MARTES, 9)
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 10
        with reloj(momento(MARTES, 10)):
            antes = self.cola().data["resumen"]
            # o1 baja a 50 kg: con 10 hechos solo quedan 40 de los 50 que tenía puestos.
            self.reprogramar(self.linea(self.o1, kg="50"), self.linea(self.o2, self.ext2, kg="60"))
        abiertas = HabilitacionJornada.objects.filter(liberado_en__isnull=True).order_by("id")
        self.assertEqual([(h.version, h.jornada, h.orden_produccion_id, str(h.kg_habilitados)) for h in abiertas], [
            (1, MARTES, self.o1.id, "30.00"),
            (1, MIERCOLES, self.o1.id, "10.00"),
            (1, MIERCOLES, self.o2.id, "60.00"),
        ])
        self.resultado(self.o1, self.ext1, 5, MARTES, 12)
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 15
        with reloj(momento(MARTES, 13)):
            cola = self.cola().data
            self.assertEqual((antes["kg_saldo"], cola["resumen"]["kg_saldo"]), ("30.00", "25.00"))
            self.assertEqual(cola["resumen"]["kg_hechos_dia"], "15.00")
            self.assertEqual({c["orden_produccion"]["numero"]: c["kg_habilitable"] for c in cola["candidatos"]},
                             {"OT-00001": "0.00", "OT-00002": "0.00"})

    def test_area_terminada_con_menos_kg_no_deja_saldo(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 40), (self.o2, 20))
        self.resultado(self.o1, self.ext1, 35, MARTES, 11)
        self.terminadas[self.o1.id] = {"Extrusión"}
        with reloj(momento(MARTES, 12)):
            cola = self.cola(jornada=MARTES.isoformat()).data
            terminado, abierto = cola["trabajos"]
            self.assertEqual((terminado["estado_label"], terminado["kg_hechos"], terminado["kg_saldo"], terminado["posicion"]),
                             ("Área terminada", "35.00", "0.00", None))
            self.assertFalse(terminado["puede_retirar"])
            self.assertEqual((abierto["estado"], cola["resumen"]["kg_saldo"]), ("habilitado", "20.00"))
            self.assertEqual([c["orden_produccion"]["numero"] for c in cola["candidatos"]], ["OT-00002"])
            self.assertEqual([m["dias"][MARTES.isoformat()] for m in cola["maquinas"]], ["35.00", "20.00"])
            self.assertIn("ya terminó", self.habilitar(MARTES, (self.o1, 5)).data["detail"])
            r = self.api.post(f"{URL}{self.plan_id}/retirar-habilitacion/",
                              {"habilitacion": terminado["id"], "motivo": "x"}, format="json")
            self.assertEqual(r.status_code, 400)
            # Al día siguiente no aparece como arrastre.
            self.assertEqual([t["orden_produccion"]["numero"] for t in self.cola(jornada=MIERCOLES.isoformat()).data["trabajos"]],
                             ["OT-00002"])
            # Si Calidad rechaza y la etapa se reabre, el saldo vuelve.
            self.terminadas.clear()
            self.assertEqual(self.cola(jornada=MARTES.isoformat()).data["trabajos"][0]["kg_saldo"], "5.00")

    def test_consulta_de_resultados_reales(self):
        # Sin datos devuelve lista vacía, pero valida que la consulta (campos y filtros) es correcta.
        datos = RESULTADOS_REALES({self.o1.id}, "Extrusión", momento(LUNES, 7),
                                                momento(LUNES + timedelta(days=7), 7), {})
        self.assertEqual(datos, [])


class DocumentoYEvaluacionTests(ColaBase):
    def test_documento_actual_e_historico(self):
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 25
        with reloj(momento(MARTES, 10)):
            actual = self.api.get(f"{URL}{self.plan_id}/documento/").data
            self.assertFalse(actual["historico"])
            self.assertEqual(actual["estado_label"], "Vigente")
            self.assertEqual([m["equipo"]["codigo"] for m in actual["maquinas"]], ["EXT-01", "EXT-02"])
            linea = actual["maquinas"][0]["lineas"][0]
            self.assertEqual((linea["kg_plan"], linea["kg_procesados"], linea["kg_saldo"]),
                             ("100.00", "25.00", "75.00"))
            self.assertEqual(linea["producto"]["nombre"], "Bolsa impresa")
            self.assertEqual(actual["totales"]["kg_plan"], "160.00")

            self.api.post(f"{URL}{self.plan_id}/reprogramar/", {
                "motivo": "Mantenimiento EXT-02",
                "lineas": [self.linea(self.o1, kg="100"), self.linea(self.o2, kg="60")],
            }, format="json")
            v0 = self.api.get(f"{URL}{self.plan_id}/documento/", {"version": 0}).data
            self.assertTrue(v0["historico"])
            self.assertEqual(v0["estado_label"], "Sustituido")
            self.assertEqual(v0["motivo"], "Mantenimiento EXT-02")
            self.assertEqual([m["equipo"]["codigo"] for m in v0["maquinas"]], ["EXT-01", "EXT-02"])
            self.assertEqual(v0["maquinas"][0]["lineas"][0]["producto"]["nombre"], "Bolsa impresa")
            self.assertIsNone(v0["maquinas"][0]["lineas"][0]["kg_procesados"])
            ahora = self.api.get(f"{URL}{self.plan_id}/documento/").data
            self.assertEqual([m["equipo"]["codigo"] for m in ahora["maquinas"]], ["EXT-01"])
            self.assertEqual(self.api.get(f"{URL}{self.plan_id}/documento/", {"version": 7}).status_code, 400)

    def test_evaluacion_plan_inicial_final_y_cumplimiento(self):
        with reloj(momento(MARTES, 10)):
            self.habilitar(MARTES, (self.o1, 30))
            self.api.post(f"{URL}{self.plan_id}/reprogramar/", {
                "motivo": "Se retira OT-00002", "lineas": [self.linea(self.o1, kg="120")],
            }, format="json")
        self.procesado[(self.o1.id, "Extrusión", LUNES)] = 90
        self.procesado[(self.o2.id, "Extrusión", LUNES)] = 10
        with reloj(momento(LUNES + timedelta(days=7), 8)):
            r = self.api.get(f"{URL}{self.plan_id}/evaluacion/")
        self.assertEqual(r.status_code, 200, r.data)
        res = r.data["resumen"]
        self.assertEqual((res["kg_plan_inicial"], res["kg_plan_final"], res["kg_procesados"], res["kg_saldo"]),
                         ("160.00", "120.00", "100.00", "30.00"))
        self.assertEqual(res["kg_habilitados"], "30.00")
        self.assertEqual(res["cumplimiento"], 75.0)
        self.assertEqual(r.data["versiones"], 2)
        filas = {f["orden_produccion"]["numero"]: f for f in r.data["filas"]}
        self.assertTrue(filas["OT-00002"]["retirado_del_plan"])
        self.assertEqual(filas["OT-00001"]["kg_saldo_area"], "150.00")

    def test_borrador_no_se_evalua(self):
        r = self.crear([self.linea(self.o1, kg="10")], fecha=LUNES + timedelta(days=7))
        self.assertEqual(self.api.get(f"{URL}{r.data['cronograma']['id']}/evaluacion/").status_code, 400)


class DatosDeAvanceTests(ProgramacionBase):
    def test_lineas_traen_ruta_fases_y_pt(self):
        self.cartera["results"][0]["productos"][0]["ids"][0]["kg_terminado"] = "20"
        r = self.crear([self.linea(self.o1, kg="100")])
        linea = r.data["maquinas"][0]["lineas"][0]
        self.assertEqual(linea["ruta"], ["Extrusión", "Flexografía"])
        self.assertEqual(linea["kg_pt"], "20.00")
        self.assertEqual(linea["objetivo"], "200.00")
        # Sin «avance» en la fase se calcula: 50 de 200 = 25 %.
        self.assertEqual([f["avance"] for f in linea["fases"]], [25.0, 0.0])
        self.assertEqual(PlanProduccion.objects.count(), 1)
