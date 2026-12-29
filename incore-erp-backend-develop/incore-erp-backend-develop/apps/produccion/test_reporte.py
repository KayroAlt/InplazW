"""Pruebas del reporte de producción de un ID: lo que hizo cada área y dónde están los kg."""
from datetime import datetime
from decimal import Decimal
from unittest.mock import patch

from apps.inventario.models import RecepcionMezcla
from apps.produccion.models import RegistroPieza
from apps.produccion.services import programacion_service as prog
from apps.produccion.test_ejecucion import API
from apps.produccion.test_registro import RegistroBase
from apps.produccion.test_wip_fuera_de_ruta import FueraDeRutaBase


class ReporteMixin:
    def reporte(self, codigo=200, orden=None):
        r = self.op.get(f"{API}ejecucion/{orden or self.orden.id}/reporte/")
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def partes(self, datos):
        """Los kg de cada lugar; comprueba que entre todos sumen lo que entró."""
        cuadre = datos["cuadre"]
        self.assertEqual(cuadre["sin_cuadrar"], "0.00", cuadre)
        self.assertEqual(sum(Decimal(p["kg"]) for p in cuadre["partes"]), Decimal(cuadre["entrada"]))
        return {p["nombre"]: p["kg"] for p in cuadre["partes"]}


class RenglonesTests(ReporteMixin, RegistroBase):
    def a_las(self, dia, hora):
        return patch("apps.produccion.services.registro_service.timezone.now",
                     return_value=datetime(2026, 9, dia, hora, 0, tzinfo=prog.ZONA_OPERATIVA))

    def test_agrupa_por_jornada_turno_y_operador(self):
        for dia, hora, kg, operador, scrap in ((14, 10, 20, "Ana", "1"), (14, 11, 30, " ana ", "0"), (14, 12, 10, "Luis", "0"),
                                               (14, 22, 15, "Luis", "0"), (15, 3, 5, "Luis", "2")):
            with self.a_las(dia, hora):
                self.pieza(self.extrusion, kg, operadores=operador, **({"scrap_kg": scrap, "scrap_motivo": "Arranque"} if scrap != "0" else {}))
        extrusion = self.reporte()["areas"][0]
        # Lo de las 3 de la mañana es del turno noche de la jornada anterior.
        self.assertEqual(
            [(str(f["fecha"]), f["turno"], f["operadores"], f["bultos"], f["kg"], f["desperdicio"]) for f in extrusion["produccion"]],
            [("2026-09-14", "Diurno", "Ana", 2, "50.00", "1.00"), ("2026-09-14", "Diurno", "Luis", 1, "10.00", "0.00"),
             ("2026-09-14", "Nocturno", "Luis", 2, "20.00", "2.00")],
        )
        self.assertEqual((extrusion["kg_producido"], extrusion["kg_desperdicio"], extrusion["kg_recibido"]), ("80.00", "3.00", "1000.00"))

    def test_lo_anotado_en_ejecucion_va_sin_operador_ni_turno(self):
        self.pieza(self.extrusion, 30)
        self.extruir(self.extrusion, 40)
        r = self.accion(self.extrusion, "registrar-merma", {"cantidad": "2", "unidad_medida": "kg", "clasificacion": "merma_normal"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(
            [(f["turno"] != "", f["operadores"], f["bultos"], f["kg"], f["desperdicio"]) for f in self.reporte()["areas"][0]["produccion"]],
            [(True, "Ana", 1, "30.00", "0.00"), (False, "", 1, "40.00", "2.00")],
        )

    def test_lo_anulado_no_cuenta_y_lo_no_conforme_se_separa(self):
        anulada = self.pieza(self.extrusion, 90, scrap_kg="4", scrap_motivo="Arranque")["id"]
        self.assertEqual(self.enviar(self.extrusion, f"piezas/{anulada}/anular", {"motivo": "Error"}).status_code, 200)
        self.pieza(self.extrusion, 30, observaciones="Limpieza de color")
        self.pieza(self.extrusion, 20, conforme=False, defecto="Líneas")
        codigo = RegistroPieza.objects.get(conforme=False).codigo
        datos = self.reporte()
        area = datos["areas"][0]
        fila, = area["produccion"]
        self.assertEqual((fila["bultos"], fila["kg"], fila["no_conforme"], fila["desperdicio"]), (2, "50.00", "20.00", "0.00"))
        self.assertEqual(area["notas"], ["Limpieza de color", f"{codigo} no conforme: Líneas"])
        self.assertEqual(self.partes(datos), {"En Extrusión": "30.00", "Desperdicio": "20.00", "Mezcla sin usar": "950.00"})

    def test_separa_el_desperdicio_por_tipo(self):
        self.assertEqual(self.reporte()["desperdicio_tipos"], [])
        self.pieza(self.extrusion, 60, scrap_kg="5", scrap_tipo="color_malo")
        self.pieza(self.extrusion, 40, scrap_kg="1", scrap_tipo="merma_normal")
        self.pieza(self.extrusion, 20, conforme=False, defecto="Líneas")
        # Desde Ejecución, una clasificación de antes también es «otro».
        self.accion(self.extrusion, "registrar-merma", {"cantidad": "2", "clasificacion": "falla_tecnica"})
        self.abrir_confeccion(100)
        r = self.enviar(self.confeccion, "bobinas", {"bobina": "1", "peso": "60", "unidades": 900, "operadores": "Ana", "scrap_kg": "4", "scrap_tipo": "recorte"})
        self.assertEqual(r.status_code, 201, r.data)
        datos = self.reporte()
        tipos = lambda filas: {f["nombre"]: f["kg"] for f in filas}  # noqa: E731
        self.assertEqual([tipos(a["desperdicio_tipos"]) for a in datos["areas"]],
                         [{"Color malo": "5.00", "Otro": "3.00", "Con defecto": "20.00"}, {"Recorte": "4.00"}])
        self.assertEqual(tipos(datos["desperdicio_tipos"]), {"Color malo": "5.00", "Recorte": "4.00", "Otro": "3.00", "Con defecto": "20.00"})
        self.assertEqual(self.partes(datos)["Desperdicio"], "32.00")

    def test_confeccion_junta_paquetes_y_el_scrap_de_la_bobina(self):
        self.pieza(self.extrusion, 60)
        self.abrir_confeccion(60)
        self.pieza(self.confeccion, 20, unidades=1000)
        r = self.enviar(self.confeccion, "bobinas", {"bobina": "1", "peso": "60", "unidades": 1000, "operadores": "Ana", "scrap_kg": "3", "scrap_motivo": "Sello"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.enviar(self.confeccion, "detener", {"motivo": "Cambio de sello"}).status_code, 201)
        datos = self.reporte()
        area = datos["areas"][1]
        fila, = area["produccion"]
        self.assertEqual((fila["bultos"], fila["unidades"], fila["kg"], fila["desperdicio"]), (1, "1000.00", "20.00", "3.00"))
        self.assertEqual([(p["motivo"], p["fin"]) for p in area["paradas"]], [("Cambio de sello", None)])
        self.assertEqual((datos["kg_terminado"], datos["kg_falta"], datos["porcentaje"], datos["kg_almacenes"]), ("20.00", "180.00", 10.0, "0.00"))
        self.assertEqual(self.partes(datos), {"En Confección": "57.00", "Desperdicio": "3.00", "Mezcla sin usar": "940.00"})


class CuadreTests(ReporteMixin, FueraDeRutaBase):
    def test_dice_la_mezcla_que_no_llego(self):
        self.assertEqual(self.reporte()["mezcla_faltante"], [])
        recepcion = RecepcionMezcla.objects.get()
        RecepcionMezcla.objects.update(kg_recibidos=recepcion.kg_recibidos - 5, motivo_diferencia="Bolsa rota")
        self.assertEqual(self.reporte()["mezcla_faltante"], [
            {"kg": "5.00", "referencia": recepcion.salida.referencia, "destino": "Extrusión", "motivo": "Bolsa rota"},
        ])

    def test_id_sin_ruta_o_inexistente(self):
        self.reporte(404, 999999)
        datos = self.reporte(orden=self.crear_orden("OT-2", 100, "bolsa", 10).id)
        self.assertEqual((datos["areas"], datos["cuadre"], datos["kg_terminado"], datos["kg_falta"]), ([], None, "0.00", "10.00"))

    def test_los_kg_cuadran_en_cada_paso(self):
        RecepcionMezcla.objects.update(kg_recibidos=210)
        self.assertEqual(self.partes(self.reporte()), {"Mezcla sin usar": "210.00"})
        self.extruir(self.extrusion, 205)
        self.recibir(self.entregar(100).data["entrega"], 98, "La balanza marca distinto")
        pendiente = self.entregar(30).data["entrega"]
        datos = self.reporte()
        self.assertEqual(self.partes(datos), {
            "En Confección": "98.00", "En Extrusión": "75.00", "En camino entre áreas": "30.00", "Faltó en traspasos": "2.00", "Mezcla sin usar": "5.00",
        })
        self.assertEqual([(t["numero"], t["destino"], t["kg"], t["kg_recibidos"], t["kg_diferencia"]) for t in datos["areas"][0]["traspasos"]],
                         [("WIP-00001", "Confección", "100.00", "98.00", "2.00"), ("WIP-00002", "Confección", "30.00", None, None)])

        # Lo devuelto vuelve a Extrusión y lo que se desvía sigue contado donde está.
        self.assertEqual(self.wip(f"{pendiente}/devolver", {"motivo": "Sin etiqueta"}).status_code, 200)
        self.a_refilado(50)
        self.recibir(self.desde_refilado(20, kg_merma="3"), 20)
        self.a_refilado(10, self.confeccion, sin_procesar=True)
        self.assertEqual(self.partes(self.reporte()), {
            "En Confección": "108.00", "En Extrusión": "55.00", "De paso en Refilado": "37.00", "Desperdicio": "3.00",
            "Faltó en traspasos": "2.00", "Mezcla sin usar": "5.00",
        })
        self.assertEqual([(d["nombre"], d["kg"]) for d in self.reporte()["desperdicio_tipos"]], [("Desperdicio fuera de la ruta", "3.00")])

    def test_almacenes_y_las_diferencias_de_nepa(self):
        RecepcionMezcla.objects.update(kg_recibidos=100)
        self.extruir(self.extrusion, 100)
        self.pasar(self.extrusion, 100)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(90)
        nota = self.emitir((self.confeccion, 50, 5, 2)).data["nota"]
        self.assertEqual(self.partes(self.reporte()), {"En camino a Almacenes": "50.00", "En Confección": "50.00"})
        nepa = self.diferencia_anterior(nota, 46, "Paquete roto")
        datos = self.reporte()
        self.assertEqual(datos["kg_almacenes"], "46.00")
        self.assertEqual(self.partes(datos), {"En Almacenes": "46.00", "Por aclarar en NEPA": "4.00", "En Confección": "50.00"})
        self.assertEqual(self.wip(f"{nepa}/aclarar", {"resultado": "baja", "nota": "Roto"}).status_code, 200)
        self.assertEqual(self.partes(self.reporte()), {"En Almacenes": "46.00", "En Confección": "50.00", "Faltó en traspasos": "4.00"})

    def test_la_diferencia_de_nepa_que_vuelve_queda_en_la_etapa(self):
        RecepcionMezcla.objects.update(kg_recibidos=100)
        self.extruir(self.extrusion, 100)
        self.pasar(self.extrusion, 100)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(100)
        r = self.emitir((self.confeccion, 50, 5, 2))
        nepa = self.diferencia_anterior(r.data["nota"], 46, "Paquete roto")
        self.assertEqual(self.wip(f"{nepa}/aclarar", {"resultado": "retornada", "nota": "Se arregla"}).status_code, 200)
        self.assertEqual(self.partes(self.reporte()), {"En Almacenes": "46.00", "En Confección": "54.00"})

    def test_avisa_si_se_anoto_mas_de_lo_recibido(self):
        self.extruir(self.extrusion, 100)
        self.pasar(self.extrusion, 50)
        self.accion(self.confeccion, "iniciar")
        self.confeccionar(60)
        self.assertEqual(self.reporte()["cuadre"]["sin_cuadrar"], "-10.00")

    def test_sin_control_de_mezcla_parte_de_lo_anotado(self):
        self.extruir(self.extrusion, 80)
        RecepcionMezcla.objects.all().delete()
        datos = self.reporte()
        self.assertEqual((datos["cuadre"]["entrada"], datos["cuadre"]["es_mezcla"], datos["areas"][0]["kg_recibido"]), ("80.00", False, None))
        self.assertEqual(self.partes(datos), {"En Extrusión": "80.00"})
