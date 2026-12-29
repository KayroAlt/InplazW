"""Pruebas de la evaluación semanal con producción, calidad y entregas reales."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.produccion.models import (
    EntregaProduccion, MermaProduccion, PlanDetalle, PlanProduccion, ResultadoProduccion,
)
from apps.produccion.services import cola_trabajo_service as cola
from apps.produccion.services import programacion_service as prog
from apps.produccion.test_ejecucion import EjecucionBase
from apps.produccion.test_programacion import URL


class EvaluacionSemanalTests(EjecucionBase):
    """El ID pide 200 kg y pasa por Extrusión y Confección. Cada área tiene 100 kg en la semana."""

    def setUp(self):
        super().setUp()
        self.programar(self.orden, self.ext2)
        self.programar(self.orden, self.conf1)
        self.extrusion, self.confeccion = self.en_proceso()

    def plan(self, area):
        return PlanProduccion.objects.get(area_produccion__nombre=area)

    def evaluar(self, area):
        r = self.api.get(f"{URL}{self.plan(area).id}/evaluacion/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["resumen"], r.data["filas"][0]

    def confeccionar(self, unidades, kg):
        r = self.accion(self.confeccion, "registrar-produccion",
                        {"cantidad": str(unidades), "unidad_medida": "unidad", "peso_kg": str(kg)})
        self.assertEqual(r.status_code, 200, r.data)

    def rechazar(self, operacion, kg):
        r = self.accion(operacion, "registrar-merma", {"cantidad": str(kg), "clasificacion": "producto_no_conforme"})
        self.assertIn(r.status_code, (200, 201), r.data)

    def saldo(self, area):
        return prog.indice_cartera()[self.orden.id].saldo_area(area)

    def test_lo_rechazado_se_produjo_pero_sigue_pendiente(self):
        self.extruir(self.extrusion, 100)
        self.rechazar(self.extrusion, 10)
        resumen, fila = self.evaluar("Extrusión")
        self.assertEqual((fila["kg_procesados"], fila["kg_conformes"], fila["kg_no_conformes"], fila["kg_pendiente"]),
                         ("100.00", "90.00", "10.00", "10.00"))
        self.assertEqual((fila["cumplimiento"], resumen["cumplimiento"], resumen["kg_no_conformes"]), (90.0, 90.0, "10.00"))
        # Programación dice lo mismo que la evaluación y el ID vuelve a deber esos kg.
        self.assertEqual(prog.tablero(self.plan("Extrusión"))["totales"]["cumplimiento"], 90.0)
        self.assertEqual(self.saldo("Extrusión"), 110)
        candidato = cola.cola(self.plan("Extrusión"))["candidatos"][0]
        self.assertEqual((candidato["kg_no_conformes"], candidato["kg_habilitable"]), ("10.00", "10.00"))

    def test_reponer_lo_rechazado_completa_la_meta(self):
        self.extruir(self.extrusion, 200)
        self.rechazar(self.extrusion, 20)
        self.assertEqual(self.saldo("Extrusión"), 20)
        self.extruir(self.extrusion, 20)
        self.assertEqual(self.saldo("Extrusión"), 0)

    def test_el_faltante_del_area_anterior_se_ve_aparte(self):
        self.extruir(self.extrusion, 60)
        self.pasar(self.extrusion, 60)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(3000, 60)
        resumen, fila = self.evaluar("Confección")
        self.assertEqual((fila["cumplimiento"], fila["kg_procesados"], resumen["avance_area"]), (60.0, "60.00", 100.0))
        self.assertEqual((fila["kg_entrado"], fila["kg_falta_material"], fila["origen_material"]), ("60.00", "40.00", "Extrusión"))
        self.assertEqual((resumen["cumplimiento"], resumen["avance_area"], resumen["kg_falta_material"]),
                         (60.0, 100.0, "40.00"))

    def test_rechazo_y_faltante_a_la_vez(self):
        self.extruir(self.extrusion, 60)
        self.pasar(self.extrusion, 60)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(2500, 50)
        self.rechazar(self.confeccion, 5)
        resumen, fila = self.evaluar("Confección")
        self.assertEqual((fila["cumplimiento"], resumen["avance_area"], fila["kg_pendiente"], fila["kg_falta_material"]),
                         (45.0, 75.0, "55.00", "40.00"))

    def test_extrusion_se_mide_contra_la_mezcla(self):
        resumen, fila = self.evaluar("Extrusión")
        self.assertEqual((fila["kg_entrado"], fila["origen_material"], resumen["avance_area"], fila["kg_falta_material"]),
                         ("1000.00", "Materiales", 0.0, "0.00"))

    def test_sin_material_no_hay_porcentaje(self):
        resumen, fila = self.evaluar("Confección")
        self.assertEqual((fila["avance_id_area"], resumen["avance_area"], fila["kg_falta_material"]), (None, None, "100.00"))
        # Producir sin entrega registrada: no se sabe cuánto recibió ni si le faltó.
        ResultadoProduccion.objects.create(
            produccion_operacion=self.confeccion, codigo="R-1", cantidad=30, unidad_medida="kg")
        resumen, fila = self.evaluar("Confección")
        self.assertEqual((fila["avance_id_area"], resumen["avance_area"], fila["kg_falta_material"]), (None, None, "0.00"))

    def test_avance_del_id_es_lo_que_salio_contra_lo_que_entro(self):
        """Ejemplo de David: entran 600 y salen 580, 96,67 %."""
        orden = self.crear_orden("OT-2", 30000, "bolsa", 600)
        PlanDetalle.objects.update(orden_produccion=orden, cantidad_programada=600)
        self.accion(self.extrusion, "registrar-produccion", {"cantidad": "1", "bobinas": [{"peso": "1"}]})
        self.finalizar(self.extrusion)
        self.extrusion, self.confeccion = self.en_proceso(orden)
        self.extruir(self.extrusion, 600)
        self.pasar(self.extrusion, 600)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(29000, 580)
        # Producir no saca el material del área: sale con la NEPA.
        self.assertEqual(self.evaluar("Confección")[1]["avance_id_area"], 0.0)
        self.a_almacenes(self.confeccion, 580, 29000)
        _, fila = self.evaluar("Confección")
        self.assertEqual((fila["kg_entrado"], fila["kg_salido"], fila["avance_id_area"]), ("600.00", "580.00", 96.67))

    def test_avance_de_los_pendientes_incluye_lo_no_programado(self):
        """Ejemplo de David: había 500, entran 680 y se producen 300, 25,42 %."""
        self.extruir(self.extrusion, 700)
        self.pasar(self.extrusion, 500)
        EntregaProduccion.objects.update(cerrada_en=timezone.now() - timedelta(days=7))
        self.pasar(self.extrusion, 180)
        self.finalizar(self.extrusion)
        otra = self.crear_orden("OT-2", 25000, "bolsa", 500)  # No está en el cronograma.
        extrusion, _ = self.en_proceso(otra)
        self.extruir(extrusion, 500)
        self.pasar(extrusion, 500)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(15000, 300)
        resumen, _ = self.evaluar("Confección")
        self.assertEqual((resumen["area_kg_inicial"], resumen["area_kg_ingresos"], resumen["area_kg_hechos"], resumen["avance_area"]),
                         ("500.00", "680.00", "300.00", 25.42))

    def test_lo_que_sobro_de_un_id_terminado_no_queda_pendiente(self):
        self.extruir(self.extrusion, 60)
        self.pasar(self.extrusion, 60)
        antes = timezone.now() - timedelta(days=7)
        EntregaProduccion.objects.update(cerrada_en=antes)
        PlanDetalle.objects.filter(plan_produccion=self.plan("Confección")).delete()
        evaluar = lambda: prog.evaluacion(self.plan("Confección"))["resumen"]  # noqa: E731
        self.assertEqual(evaluar()["area_kg_inicial"], "60.00")
        type(self.confeccion).objects.filter(pk=self.confeccion.pk).update(estado="completada", fecha_fin_real=antes)
        self.assertEqual(evaluar()["area_kg_inicial"], "0.00")

    def test_calidad_final_rechazada_retiene_lo_no_entregado(self):
        self.extruir(self.extrusion, 80)
        self.pasar(self.extrusion, 30)
        self.finalizar(self.extrusion)
        self.accion(self.extrusion, "calidad-final", {"resultado": "rechazado", "observaciones": "Micraje"}, self.api)
        _, fila = self.evaluar("Extrusión")
        self.assertEqual((fila["kg_procesados"], fila["kg_conformes"], fila["cumplimiento"]), ("80.00", "30.00", 30.0))
        # Al reabrirla para corregir, vuelve a contar.
        self.assertEqual(self.accion(self.extrusion, "reabrir", {"motivo": "Corregir"}, self.api).status_code, 200)
        self.assertEqual(self.evaluar("Extrusión")[1]["kg_conformes"], "80.00")

    def test_la_semana_da_lo_mismo_aunque_se_reabra_despues(self):
        self.extruir(self.extrusion, 80)
        self.pasar(self.extrusion, 30)
        self.finalizar(self.extrusion)
        self.accion(self.extrusion, "calidad-final", {"resultado": "rechazado", "observaciones": "Micraje"}, self.api)
        corte = timezone.now()
        self.accion(self.extrusion, "reabrir", {"motivo": "Corregir"}, self.api)
        self.extruir(self.extrusion, 60)
        area, desde = "Extrusión", corte - timedelta(days=7)
        hecho = prog.kg_procesados([self.orden.id], area, desde, corte)
        self.assertEqual(prog.kg_conformes(hecho, area, desde, corte), {self.orden.id: Decimal("30")})

    def test_material_que_quedo_de_la_semana_anterior(self):
        self.extruir(self.extrusion, 60)
        self.pasar(self.extrusion, 60)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(1000, 20)
        self.accion(self.confeccion, "registrar-merma", {"cantidad": "5", "clasificacion": "merma_normal"})
        antes = timezone.now() - timedelta(days=7)
        EntregaProduccion.objects.update(cerrada_en=antes)
        ResultadoProduccion.objects.filter(produccion_operacion=self.confeccion).update(created_at=antes)
        MermaProduccion.objects.filter(produccion_operacion=self.confeccion).update(created_at=antes)
        # De los 60 kg usó 25: esta semana arranca con 35.
        self.confeccionar(1750, 35)
        resumen, fila = self.evaluar("Confección")
        self.assertEqual((fila["kg_procesados"], resumen["area_kg_inicial"], resumen["avance_area"]), ("35.00", "35.00", 100.0))

    def test_el_cierre_congela_lo_conforme(self):
        self.extruir(self.extrusion, 100)
        self.rechazar(self.extrusion, 10)
        plan = self.plan("Extrusión")
        prog._cerrar(plan, None, timezone.now(), None)
        self.assertEqual((plan.evaluacion_cierre["lineas"][0]["kg_conformes"], plan.evaluacion_cierre["lineas"][0]["kg_saldo"]),
                         ("90.00", "10.00"))
        # Un rechazo posterior es de la semana siguiente.
        self.rechazar(self.extrusion, 40)
        self.assertEqual(self.evaluar("Extrusión")[0]["cumplimiento"], 90.0)

    def test_un_cierre_antiguo_se_sigue_evaluando(self):
        self.extruir(self.extrusion, 100)
        plan = self.plan("Extrusión")
        prog._cerrar(plan, None, timezone.now(), None)
        for linea in plan.evaluacion_cierre["lineas"]:
            del linea["kg_conformes"]
        plan.save()
        self.assertEqual(self.evaluar("Extrusión")[0]["cumplimiento"], 100.0)

    def test_reprogramar_admite_lo_que_hay_que_reponer(self):
        PlanDetalle.objects.filter(plan_produccion=self.plan("Extrusión")).update(cantidad_programada=200)
        self.extruir(self.extrusion, 200)
        self.rechazar(self.extrusion, 20)
        plan = self.plan("Extrusión")
        linea = {"orden_produccion": self.orden.id, "equipo": self.ext2.id}
        validar = lambda kg: prog.validar_lineas(  # noqa: E731
            plan.area_produccion, plan.fecha_inicio, [{**linea, "cantidad_programada": kg}], plan.id, plan_vigente=plan)
        self.assertEqual(validar("200")[0].cantidad, Decimal("200"))
        with self.assertRaises(prog.ProgramacionError):
            validar("201")
