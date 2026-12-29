"""Pruebas de Materiales y mezclas."""
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.inventario.models import MateriaPrima, Mezcla, MovimientoMezcla
from apps.inventario.services import mezclado_service as svc
from apps.produccion.services import cola_trabajo_service as cola_svc
from apps.produccion.test_programacion import LUNES, URL as CRONOGRAMAS, ProgramacionBase, momento, reloj

URL = "/api/v1/inventario/mezclado/"
MARTES = LUNES + timedelta(days=1)


class CalculoTests(SimpleTestCase):
    def test_cargas_de_250(self):
        casos = {"600": ["250", "250", "100"], "1000": ["250"] * 4, "250": ["250"], "250.5": ["250", "0.5"]}
        for kg, cargas in casos.items():
            self.assertEqual(svc.dividir_en_cargas(Decimal(kg)), [Decimal(c) for c in cargas])

    def test_reparto_exacto_con_redondeo(self):
        partes = svc.repartir(Decimal("100"), [Decimal("33.333"), Decimal("33.333"), Decimal("33.334")])
        self.assertEqual(sum(partes), Decimal("100"))
        partes = svc.repartir(Decimal("0.010"), [Decimal("33.333"), Decimal("33.333"), Decimal("33.334")])
        self.assertEqual(sum(partes), Decimal("0.010"))

    def test_categorias(self):
        casos = {"Master Batch": "MB", "MASTERBATCH": "MB", "Reciclado": "R", "RECUPERADA": "R", "VIRGEN": "otro", "": None}
        for categoria, tipo in casos.items():
            self.assertEqual(svc.tipo_categoria(categoria), tipo, categoria)


class MezcladoBase(ProgramacionBase):
    def setUp(self):
        super().setUp()
        self.cartera["results"][0]["productos"][0]["ids"][0]["fases"] = []
        self.resultados = []
        parche = patch.object(cola_svc, "resultados_por_maquina",
                              side_effect=lambda ids, area, desde, hasta, indice: [
                                  r for r in self.resultados if r["orden_id"] in ids and desde <= r["momento"] < hasta])
        parche.start()
        self.addCleanup(parche.stop)
        ingeniera = get_user_model().objects.create_user(username="costos", email="costos@inplaz.test", password="x")
        ingeniera.groups.add(Group.objects.get(name="Costos de materiales"))
        self.costos = self._cliente(ingeniera)
        self.lectura = self._cliente(self.operador)
        self.virgen = MateriaPrima.objects.create(codigo="BD-C", nombre="BD Convencional", unidad_medida="kg", categoria="VIRGEN", costo_kg="30")
        self.reciclado = MateriaPrima.objects.create(codigo="BD-RT", nombre="BD Recuperado natural", unidad_medida="kg", categoria="RECICLADO", costo_kg="18")
        self.mezcla = self.crear_mezcla().data
        reloj_martes = reloj(momento(MARTES, 10))
        reloj_martes.__enter__()
        self.addCleanup(reloj_martes.__exit__, None, None, None)

    def _cliente(self, usuario):
        cliente = APIClient()
        cliente.force_authenticate(usuario)
        return cliente

    def crear_mezcla(self, nombre="BD NATURAL C/REP", virgen="60", reciclado="40", cliente=None):
        return (cliente or self.api).post(f"{URL}mezclas/", {"nombre": nombre, "componentes": [
            {"materia_prima": self.virgen.id, "porcentaje": virgen},
            {"materia_prima": self.reciclado.id, "porcentaje": reciclado},
        ]}, format="json")

    def habilitar(self, orden, kg):
        """Publica un cronograma de Extrusión con el ID y habilita sus kg hoy."""
        r = self.crear([self.linea(orden, kg=str(kg))])
        self.assertEqual(r.status_code, 201, r.data)
        plan = r.data["cronograma"]["id"]
        self.assertEqual(self.api.post(f"{CRONOGRAMAS}{plan}/publicar/").status_code, 200)
        r = self.api.post(f"{CRONOGRAMAS}{plan}/habilitar/", {
            "jornada": MARTES.isoformat(), "lineas": [{"orden_produccion": orden.id, "kg": str(kg)}],
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)

    def asignar(self, orden, mezcla_id=None):
        return self.api.post(f"{URL}necesidades/asignar/", {
            "orden_produccion": orden.id, "mezcla": mezcla_id or self.mezcla["id"]}, format="json")

    def programar(self, kg, cliente=None, mezcla_id=None, fecha=MARTES):
        return (cliente or self.api).post(f"{URL}ordenes/", {
            "fecha": fecha.isoformat(), "lineas": [{"mezcla": mezcla_id or self.mezcla["id"], "kg": str(kg)}]}, format="json")

    def ejecutar(self, orden, carga, kg):
        for m in orden["materiales"]:
            r = self.api.post(f"{URL}preparadas/{carga['id']}/alistar/", {"material": m["id"], "listo": True}, format="json")
            self.assertEqual(r.status_code, 200, r.data)
        return self.api.post(f"{URL}preparadas/{carga['id']}/finalizar/", {"kg_reales": str(kg)}, format="json")

    def salida(self, orden, kg):
        return self.api.post(f"{URL}kardex/salida/", {"orden_produccion": orden.id, "kg": str(kg)}, format="json")

    def necesidad(self):
        r = self.api.get(f"{URL}necesidades/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def kardex(self, cliente=None, **params):
        r = (cliente or self.api).get(f"{URL}kardex/", params)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data


class MateriasPrimasTests(MezcladoBase):
    def test_jefe_ve_costos_y_no_los_cambia(self):
        r = self.api.get(f"{URL}materias-primas/")
        self.assertTrue(r.data["puede_ver_costos"])
        self.assertFalse(r.data["puede_cambiar_costos"])
        self.assertEqual(r.data["materias_primas"][0]["costo_kg"], "30.0000")
        self.assertEqual(self.api.post(f"{URL}materias-primas/{self.virgen.id}/costo/", {"costo_kg": "1"}).status_code, 403)
        r = self.api.patch(f"{URL}materias-primas/{self.virgen.id}/", {"costo_kg": "1", "color": "CRISTAL"}, format="json")
        self.assertEqual((r.status_code, r.data["costo_kg"], r.data["color"]), (200, "30.0000", "CRISTAL"))

    def test_responsable_de_costos_solo_cambia_costos(self):
        r = self.costos.post(f"{URL}materias-primas/{self.virgen.id}/costo/", {"costo_kg": "31.5"}, format="json")
        self.assertEqual((r.status_code, r.data["costo_kg"]), (200, "31.5000"))
        self.assertEqual(self.costos.patch(f"{URL}materias-primas/{self.virgen.id}/", {"nombre": "X"}, format="json").status_code, 403)
        self.assertEqual(self.crear_mezcla(cliente=self.costos).status_code, 403)

    def test_consulta_sin_costos_ni_escritura(self):
        r = self.lectura.get(f"{URL}materias-primas/")
        self.assertIsNone(r.data["materias_primas"][0]["costo_kg"])
        mezcla = self.lectura.get(f"{URL}mezclas/").data["mezclas"][0]
        self.assertIsNone(mezcla["costo_kg"])
        self.assertIsNone(mezcla["componentes"][0]["costo_kg"])
        self.assertEqual(self.lectura.post(f"{URL}materias-primas/", {"codigo": "X", "nombre": "X"}).status_code, 403)

    def test_api_anterior_no_expone_ni_cambia_el_costo(self):
        admin = self._cliente(get_user_model().objects.create_superuser(username="su", email="su@inplaz.test", password="x"))
        ruta = f"/api/v1/inventario/materias-primas/{self.virgen.id}/"
        self.assertNotIn("costo_kg", admin.get(ruta).data)
        admin.patch(ruta, {"costo_kg": "1"}, format="json")
        self.virgen.refresh_from_db()
        self.assertEqual(self.virgen.costo_kg, Decimal("30"))

    def test_codigo_repetido_sin_distinguir_mayusculas(self):
        r = self.api.post(f"{URL}materias-primas/", {"codigo": "bd-c", "nombre": "Otra"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("codigo", r.data)

    def _excel(self, *filas, encabezado=("CÓDIGO", "DESCRIPCION", "CATEGORIA", "COSTO", "ESTADO")):
        libro = Workbook()
        libro.active.append(["LISTA DE MATERIAS PRIMAS"])
        libro.active.append(encabezado)
        for fila in filas:
            libro.active.append(fila)
        salida = BytesIO()
        libro.save(salida)
        return SimpleUploadedFile("mp.xlsx", salida.getvalue())

    def _importar(self, cliente, simular, *filas):
        return cliente.post(f"{URL}materias-primas/importar/", {"archivo": self._excel(*filas), "simular": simular})

    def test_importar_excel(self):
        filas = [("BD-C", "BD Convencional 2", "VIRGEN", 99, "ACTIVO"), (1050, "Masterbatch", "MASTERBATCH", "1.044,5", "INACTIVO"),
                 ("X", None, None, None, None), ("Y", "Mala", "", "abc", "")]
        r = self._importar(self.api, True, *filas)
        self.assertEqual((r.data["nuevas"], r.data["actualizadas"], len(r.data["errores"])), (1, 1, 2))
        self.assertTrue(r.data["costos_ignorados"])
        self.assertFalse(MateriaPrima.objects.filter(codigo="1050").exists())
        # El Jefe importa la ficha, pero los costos quedan como estaban.
        self.assertEqual(self._importar(self.api, False, *filas).status_code, 200)
        self.virgen.refresh_from_db()
        self.assertEqual((self.virgen.nombre, self.virgen.costo_kg), ("BD Convencional 2", Decimal("30")))
        nueva = MateriaPrima.objects.get(codigo="1050")
        self.assertEqual((nueva.activo, nueva.costo_kg, nueva.unidad_medida), (False, None, "kg"))
        admin = self._cliente(get_user_model().objects.create_superuser(username="su", email="su@inplaz.test", password="x"))
        self.assertEqual(self._importar(admin, False, *filas).data["costos"], 2)
        nueva.refresh_from_db()
        self.assertEqual(nueva.costo_kg, Decimal("1044.5"))

    def _libro(self, cantidad=500, porcentaje=60, segunda=70):
        """Formato del Excel de la planta: encabezados numerados y hojas de mezclas."""
        libro = Workbook()
        hojas = [
            (("CÓDIGO", "DESCRIPCIÓN1", "CATEGORIA2", "U/MEDIDA3", "Unidad Compra", "Costo", "Cantidad", "Granel", "Estado"), [
                ("V1", "Virgen de prueba", "MATERIA PRIMA", "KILO", "KG", 12.5, cantidad, True, True),
                ("R1", "Reciclado de prueba", "RECICLADOS", "KILO", "KG", 8, 0, True, True)]),
            (("CÓDIGO MEZCLA", "MATERIAL RESULTANTE", "FAMILIA", "ESTADO"), [("MZ-0001", "PRUEBA C/REP", "BD", True)]),
            (("CÓDIGO DOSIFICACIÓN", "CÓDIGO MEZCLA", "MATERIAL RESULTANTE", "COMPOSICIÓN", "ESTADO"), [
                ("DS-0001", "MZ-0001", "PRUEBA C/REP", "REP40", True), ("DS-0002", "MZ-0001", "PRUEBA C/REP", "REP30", True)]),
            (("CÓDIGO DOSIFICACIÓN", "COMPOSICIÓN", "ORDEN", "CÓDIGO MP", "PORCENTAJE (%)"), [
                ("DS-0001", "REP40", 1, "V1", porcentaje), ("DS-0001", "REP40", 2, "R1", 40),
                ("DS-0002", "REP30", 1, "V1", segunda), ("DS-0002", "REP30", 2, "R1", 30)]),
        ]
        libro.remove(libro.active)
        for i, (encabezado, filas) in enumerate(hojas):
            hoja = libro.create_sheet(f"Hoja {i}")
            for fila in (encabezado, *filas):
                hoja.append(fila)
        salida = BytesIO()
        libro.save(salida)
        return SimpleUploadedFile("mp.xlsx", salida.getvalue())

    def _importar_libro(self, simular=False, **datos):
        r = self.api.post(f"{URL}materias-primas/importar/", {"archivo": self._libro(**datos), "simular": simular})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_importar_libro_con_stock_y_mezclas(self):
        self.assertEqual(self._importar_libro(simular=True)["mezclas_nuevas"], 2)
        self.assertFalse(MateriaPrima.objects.filter(codigo="V1").exists())
        r = self._importar_libro()
        self.assertEqual((r["nuevas"], r["stock"], r["mezclas_nuevas"], r["errores"]), (2, 1, 2, []))
        virgen = MateriaPrima.objects.get(codigo="V1")
        self.assertEqual((virgen.nombre, virgen.unidad_medida, virgen.unidad_compra, virgen.granel), ("Virgen de prueba", "KILO", "KG", "SI"))
        self.assertEqual(svc.saldos_materias([virgen.id]), {virgen.id: Decimal("500")})
        mezclas = Mezcla.objects.filter(general__nombre="PRUEBA C/REP").order_by("codigo")
        self.assertEqual([(m.codigo, m.version, m.componentes.count()) for m in mezclas], [("DS-0001", 1, 2), ("DS-0002", 1, 2)])
        # Repetirlo no duplica el stock ni sube la versión de las fórmulas iguales.
        r = self._importar_libro(cantidad=900)
        self.assertEqual((r["actualizadas"], r["stock"], r["stock_conservado"], r["mezclas_actualizadas"]), (2, 0, 1, 2))
        self.assertEqual(svc.saldos_materias([virgen.id]), {virgen.id: Decimal("500")})
        self.assertEqual({m.version for m in mezclas.all()}, {1})

    def test_importar_mezcla_con_error_no_detiene_el_resto(self):
        r = self._importar_libro(porcentaje=50)
        self.assertEqual((r["nuevas"], r["mezclas_nuevas"]), (2, 1))
        self.assertIn("DS-0001: Los porcentajes deben sumar 100 %", r["errores"][0])

    def test_importar_archivo_invalido(self):
        r = self.api.post(f"{URL}materias-primas/importar/", {"archivo": SimpleUploadedFile("mp.xlsx", b"no es excel")})
        self.assertEqual(r.status_code, 400)
        self.assertIn("No se pudo leer", r.data["detail"])


class MezclasTests(MezcladoBase):
    def test_codigo_nombre_y_costo(self):
        self.assertRegex(self.mezcla["codigo"], r"^MZ-\d{4}$")
        self.assertEqual(self.mezcla["nombre_completo"], "BD NATURAL C/REP R40MB0")
        self.assertEqual(self.mezcla["costo_kg"], "25.2000")

    def test_debe_sumar_100(self):
        r = self.crear_mezcla("OTRA", "60", "39.5")
        self.assertEqual(r.status_code, 400)
        self.assertIn("suman 99.5 %", r.data["detail"])

    def test_misma_formula_repetida_y_variante(self):
        self.assertEqual(self.crear_mezcla().status_code, 400)
        self.assertEqual(self.crear_mezcla(virgen="70", reciclado="30").status_code, 201)

    def test_editar_formula_no_cambia_ordenes_creadas(self):
        self.habilitar(self.o1, 100)
        self.asignar(self.o1)
        orden = self.programar(100).data["ordenes"][0]
        r = self.api.patch(f"{URL}mezclas/{self.mezcla['id']}/", {"componentes": [
            {"materia_prima": self.virgen.id, "porcentaje": "100"}]}, format="json")
        self.assertEqual((r.status_code, r.data["version"]), (200, 2))
        guardada = self.api.get(f"{URL}ordenes/").data["ordenes"][0]
        self.assertEqual(guardada["materiales"], orden["materiales"])
        self.assertEqual(guardada["mezcla"]["nombre_completo"], "BD NATURAL C/REP R40MB0")


class OrdenesTests(MezcladoBase):
    def test_programa_segun_la_cola(self):
        self.assertEqual(self.programar(10).status_code, 400)
        self.habilitar(self.o1, 200)
        pedido = self.necesidad()["ids"][0]
        self.assertIsNone(pedido["mezcla"])
        self.assertEqual(pedido["maquinas"], [self.ext1.codigo])
        self.assertEqual(self.asignar(self.o1).status_code, 200)
        self.assertEqual(self.necesidad()["mezclas"][0]["kg_por_preparar"], "200.000")
        excede = self.programar("200.001")
        self.assertEqual(excede.status_code, 400)
        self.assertIn("200 kg", excede.data["detail"])
        self.assertEqual(self.programar(150).status_code, 201)
        grupo = self.necesidad()["mezclas"][0]
        self.assertEqual((grupo["kg_pendientes"], grupo["kg_por_preparar"]), ("150.000", "50.000"))
        self.assertEqual(self.programar(60).status_code, 400)

    def test_extrusion_terminada_no_pide_mas_mezcla(self):
        self.habilitar(self.o1, 200)
        self.assertEqual(len(svc.necesidades(MARTES)["ids"]), 1)
        self.terminadas[self.o1.id] = {"Extrusión"}
        self.assertEqual(svc.necesidades(MARTES)["ids"], [])

    def test_no_programa_fecha_pasada_ni_sin_permiso(self):
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        self.assertEqual(self.programar(10, fecha=LUNES).status_code, 400)
        self.assertEqual(self.programar(10, cliente=self.lectura).status_code, 403)

    def test_reparto_de_600_kg(self):
        with patch.object(svc, "necesidades", return_value={"ids": [], "mezclas": [
                {"mezcla": type("M", (), {"id": self.mezcla["id"]}), "kg_por_preparar": Decimal("600")}]}):
            r = self.programar(600)
        orden = r.data["ordenes"][0]
        self.assertEqual([p["kg_previstos"] for p in orden["preparadas"]], ["250.000", "250.000", "100.000"])
        self.assertEqual([p["kg_materiales"] for p in orden["preparadas"]],
                         [["150.000", "100.000"], ["150.000", "100.000"], ["60.000", "40.000"]])
        self.assertEqual([m["kg"] for m in orden["materiales"]], ["360.000", "240.000"])

    def test_anular_pendientes_libera_la_necesidad(self):
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        orden = self.programar(200).data["ordenes"][0]
        self.assertEqual(self.api.post(f"{URL}ordenes/{orden['id']}/anular/", {}).status_code, 400)
        r = self.api.post(f"{URL}ordenes/{orden['id']}/anular/", {"motivo": "Cambio de plan"})
        self.assertEqual((r.status_code, r.data["estado"]), (200, "anulada"))
        self.assertEqual(self.necesidad()["mezclas"][0]["kg_por_preparar"], "200.000")


class EjecucionTests(MezcladoBase):
    def setUp(self):
        super().setUp()
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        self.orden = self.programar(200).data["ordenes"][0]
        self.carga = self.orden["preparadas"][0]

    def test_exige_materiales_alistados_y_tope(self):
        ruta = f"{URL}preparadas/{self.carga['id']}/"
        r = self.api.post(f"{ruta}finalizar/", {"kg_reales": "200"})
        self.assertIn("alistados", r.data["detail"])
        r = self.ejecutar(self.orden, self.carga, "250.001")
        self.assertIn("250 kg", r.data["detail"])
        self.assertEqual(self.api.post(f"{ruta}finalizar/", {"kg_reales": "0"}).status_code, 400)
        self.assertEqual(self.lectura.post(f"{ruta}finalizar/", {"kg_reales": "200"}).status_code, 403)
        self.assertFalse(MovimientoMezcla.objects.exists())

    def test_finalizar_ingresa_una_sola_vez(self):
        r = self.ejecutar(self.orden, self.carga, "198.5")
        self.assertEqual((r.status_code, r.data["estado"]), (200, "ejecutada"))
        self.assertEqual(r.data["preparadas"][0]["diferencia"], "-1.500")
        repetida = self.api.post(f"{URL}preparadas/{self.carga['id']}/finalizar/", {"kg_reales": "198.5"})
        self.assertEqual(repetida.status_code, 400)
        kardex = self.kardex()
        self.assertEqual((kardex["total"], kardex["existencias"][0]["saldo_kg"]), (1, "198.500"))
        # El importe es el de los insumos previstos: 120 × 30 + 80 × 18.
        self.assertEqual(kardex["existencias"][0]["saldo_bs"], "5040.00")
        self.assertIsNone(self.kardex(self.lectura)["existencias"][0]["saldo_bs"])

    def corregir(self, kg, motivo="Se escribió mal", cliente=None):
        return (cliente or self.api).post(
            f"{URL}preparadas/{self.carga['id']}/corregir-peso/", {"kg_reales": str(kg), "motivo": motivo}, format="json")

    def test_corregir_el_peso_de_una_carga_terminada(self):
        self.assertIn("no está terminada", self.corregir(60).data["detail"])
        self.ejecutar(self.orden, self.carga, 250)
        self.assertEqual(self.corregir(60, motivo="").status_code, 400)
        self.assertEqual(self.corregir(60, cliente=self.lectura).status_code, 403)
        self.assertEqual(self.corregir("250.001").status_code, 400)
        self.assertEqual(self.corregir(250).status_code, 400)
        r = self.corregir(200)
        self.assertEqual((r.status_code, r.data["kg_reales"]), (200, "200.000"))
        self.assertIn("Pesaba 250 kg", r.data["preparadas"][0]["observaciones"])
        kardex = self.kardex()
        self.assertEqual((kardex["total"], kardex["existencias"][0]["saldo_kg"]), (1, "200.000"))
        # No se baja de lo ya entregado, y una entrega anulada deja de contar.
        self.salida(self.o1, 150)
        self.assertIn("menos de 150 kg", self.corregir("149.999").data["detail"])
        self.assertEqual(self.corregir(150).status_code, 200)
        self.assertEqual(self.kardex()["existencias"][0]["saldo_kg"], "0.000")

    def test_salida_consume_saldo_y_se_anula(self):
        self.ejecutar(self.orden, self.carga, 200)
        self.assertEqual(self.salida(self.o2, 10).status_code, 400)  # sin mezcla asignada
        self.assertEqual(self.salida(self.o1, "200.001").status_code, 400)
        self.assertEqual(self.salida(self.o1, 150).status_code, 201)
        ids = self.necesidad()["ids"][0]
        self.assertEqual((ids["kg_entregados"], ids["kg_por_suministrar"]), ("150.000", "50.000"))
        kardex = self.kardex()
        self.assertEqual((kardex["movimientos"][0]["importe_bs"], kardex["movimientos"][0]["saldo_bs"]), ("-3780.00", "1260.00"))
        otra = self.crear_mezcla("OTRA", "50", "50").data["id"]
        self.assertEqual(self.asignar(self.o1, otra).status_code, 400)

        salida = kardex["movimientos"][0]["id"]
        r = self.api.post(f"{URL}kardex/{salida}/anular/", {"motivo": "Error"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.api.post(f"{URL}kardex/{salida}/anular/", {"motivo": "Error"}).status_code, 400)
        kardex = self.kardex()
        self.assertEqual((kardex["existencias"][0]["saldo_kg"], kardex["existencias"][0]["saldo_bs"]), ("200.000", "5040.00"))
        self.assertTrue(kardex["movimientos"][1]["anulada"])
        self.assertEqual(self.necesidad()["ids"][0]["kg_por_suministrar"], "200.000")

    def test_no_anula_salida_ya_consumida(self):
        self.ejecutar(self.orden, self.carga, 200)
        self.salida(self.o1, 200)
        salida = MovimientoMezcla.objects.get(tipo="salida")
        self.resultados.append({"orden_id": self.o1.id, "equipo_id": self.ext1.id, "kg": Decimal("50"),
                                "momento": momento(MARTES, 11)})
        with reloj(momento(MARTES, 12)):
            r = self.api.post(f"{URL}kardex/{salida.id}/anular/", {"motivo": "Error"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya consumió", r.data["detail"])


class CostosPendientesTests(MezcladoBase):
    def test_costo_vacio_se_completa_despues(self):
        MateriaPrima.objects.filter(pk=self.reciclado.pk).update(costo_kg=None)
        self.habilitar(self.o1, 200)
        self.asignar(self.o1)
        orden = self.programar(200).data["ordenes"][0]
        self.assertIsNone(orden["materiales"][1]["costo_kg"])
        self.ejecutar(orden, orden["preparadas"][0], 200)
        self.salida(self.o1, 50)
        fila = self.kardex()["existencias"][0]
        self.assertEqual((fila["saldo_kg"], fila["costo_kg"], fila["saldo_bs"]), ("150.000", None, None))

        r = self.costos.post(f"{URL}materias-primas/{self.reciclado.id}/costo/", {"costo_kg": "18"}, format="json")
        self.assertEqual(r.data["ordenes_completadas"], 1)
        fila = self.kardex()["existencias"][0]
        self.assertEqual((fila["costo_kg"], fila["saldo_bs"]), ("25.2000", "3780.00"))
        # Un cambio posterior no altera lo ya valorizado.
        self.costos.post(f"{URL}materias-primas/{self.reciclado.id}/costo/", {"costo_kg": "40"}, format="json")
        self.assertEqual(self.kardex()["existencias"][0]["saldo_bs"], "3780.00")

