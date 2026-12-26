"""Pruebas de la base de prueba: qué bases acepta y que el escenario cargue cualquier día de la semana."""
from collections import Counter
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from openpyxl import Workbook

from apps.comercial.models import SolicitudComercial
from apps.inventario.models import MateriaPrima, Preparada
from apps.inventario.services.mezclado_service import saldos_materias
from apps.produccion.demo.escenario import cargar
from apps.produccion.management.commands.cargar_demo import exigir_base_demo
from apps.produccion.models import EntregaProduccion, OrdenProduccion, ParadaMaquina, PlanProduccion
from apps.produccion.services.pedidos_ids_service import obtener_cartera_pedidos_ids
from apps.productos.models import VersionDiseno
from apps.productos.services.importar_productos_service import COLUMNAS

LA_PAZ = ZoneInfo("America/La_Paz")
LUNES = datetime(2026, 9, 14, 7, 20, tzinfo=LA_PAZ)


def _guardar(ruta: Path, *hojas) -> Path:
    libro = Workbook()
    libro.remove(libro.active)
    for encabezado, filas in hojas:
        hoja = libro.create_sheet()
        for fila in (encabezado, *filas):
            hoja.append(fila)
    contenido = BytesIO()
    libro.save(contenido)
    ruta.write_bytes(contenido.getvalue())
    return ruta


def excel_productos(carpeta: Path) -> Path:
    encabezados = {campo: titulo for titulo, campo in COLUMNAS.items()}
    comun = {"material": "PEBD", "capas": "MONOCAPA", "espesor": "60 Micras", "color": "CRISTAL", "estado": "TRUE"}
    bolsa = comun | {"categoria": "BOLSAS BAJA", "unidad": "BOLSA", "ancho": "40 cm", "largo": "60 cm", "troquel": "Tipo bolsa", "sello": "Fondo"}
    tintas = {"tipo_impresion": "Dimensionada", "diseno_colores": "ARTE; AZUL, ROJO", "num_colores": 2, "arte_a": "ARTE"}
    filas = [bolsa | {"codigo": 100 + n, "nombre": f"Bolsa lisa {n}"} for n in range(7)]
    filas += [bolsa | tintas | {"codigo": 200 + n, "nombre": f"Bolsa impresa {n}"} for n in range(5)]
    filas += [comun | {"codigo": 300 + n, "nombre": f"Bobina {n}", "categoria": "ROLLOS BAJA", "unidad": "ROLLO",
                       "ancho": "60 cm", "largo": "400 Metros", "presentacion": "TUBULAR"} for n in range(2)]
    campos = list(encabezados)
    return _guardar(carpeta / "Productos.xlsx", ([encabezados[c] for c in campos], [[f.get(c) for c in campos] for f in filas]))


def excel_materias(carpeta: Path) -> Path:
    materias = [
        ("V1", "Virgen de prueba", "MATERIA PRIMA", "CRISTAL", "KILO", 12, 20000), ("R1", "Reciclado de prueba", "RECICLADOS", "CRISTAL", "KILO", 8, 20000),
        ("T1", "Tinta azul", "TINTAS Y DILUYENTES", "AZUL", "KILO", 60, 300), ("T2", "Tinta roja", "TINTAS Y DILUYENTES", "ROJO", "KILO", 60, 300),
        ("T3", "Diluyente", "TINTAS Y DILUYENTES", "N/C", "KILO", 20, 300),
    ]
    return _guardar(
        carpeta / "Materias.xlsx",
        (("CÓDIGO", "DESCRIPCIÓN1", "CATEGORIA2", "COLOR3", "U/MEDIDA4", "Costo", "Cantidad"), materias),
        (("CÓDIGO DOSIFICACIÓN", "MATERIAL RESULTANTE", "ESTADO"), [("DS-0001", "PRUEBA CRISTAL", True)]),
        (("CÓDIGO DOSIFICACIÓN", "CÓDIGO MP", "PORCENTAJE (%)"), [("DS-0001", "V1", 60), ("DS-0001", "R1", 40)]),
    )


class GuardaTests(SimpleTestCase):
    def test_solo_acepta_bases_de_demostracion(self):
        exigir_base_demo("incore_demo")
        exigir_base_demo("incore_demo_oficial")
        for nombre in ("incore_prueba", "incore_db", "postgres", "mi_incore_demo", ""):
            with self.assertRaises(CommandError, msg=nombre):
                exigir_base_demo(nombre)


class EscenarioTests(TestCase):
    def test_el_comando_no_toca_otra_base(self):
        get_user_model().objects.create_user(username="ana", email="ana@example.com", password="x")
        with self.assertRaisesMessage(CommandError, "No se tocó nada"):
            call_command("cargar_demo", rehacer=True, clave="x")
        self.assertTrue(get_user_model().objects.filter(username="ana").exists())

    def _cargar(self, ahora: datetime) -> list[str]:
        admin = get_user_model().objects.create_superuser(username="admin", email="admin@example.com", password="x")
        avisos: list[str] = []
        original = timezone.now
        with TemporaryDirectory() as temporal, override_settings(MEDIA_ROOT=temporal):
            carpeta = Path(temporal)
            cargar(admin, excel_productos(carpeta), excel_materias(carpeta), ahora, avisos.append)
        self.assertIs(timezone.now, original)
        return [a for a in avisos if not a.endswith("…")]

    def _comprobar(self, ahora: datetime) -> None:
        self.assertEqual(self._cargar(ahora), [])
        self.assertEqual(OrdenProduccion.objects.count(), 16)
        self.assertEqual(Counter(PlanProduccion.objects.values_list("estado", flat=True)), {"cerrado": 4, "publicado": 4})
        cartera = {p["numero"]: p for p in obtener_cartera_pedidos_ids({"page_size": 100})["results"]}
        self.assertIn("finalizado", {p["estado_seguimiento"] for p in cartera.values()})
        entregas = Counter(EntregaProduccion.objects.values_list("estado", flat=True))
        self.assertTrue({"recibida", "en_transito", "devuelta"} <= set(entregas), entregas)
        self.assertEqual(ParadaMaquina.objects.filter(fin__isnull=True).count(), 1)
        self.assertEqual(VersionDiseno.objects.count(), 2)
        self.assertTrue({"recibida", "en_negociacion", "esperando_respuesta", "rechazada", "cerrada_sin_respuesta"}
                        <= set(SolicitudComercial.objects.values_list("estado", flat=True)))
        # Nada queda en el futuro y el stock descuenta exactamente lo preparado.
        self.assertFalse(EntregaProduccion.objects.filter(entregada_en__gt=ahora).exists())
        materias = MateriaPrima.objects.filter(codigo__in=["V1", "R1"])
        preparado = sum(Preparada.objects.filter(estado="finalizada").values_list("kg_previstos", flat=True))
        self.assertEqual(sum(saldos_materias([m.id for m in materias]).values()), 40000 + 1000 - preparado)

    def test_jueves(self):
        self._comprobar(LUNES + timedelta(days=3, hours=8))

    def test_lunes_recien_empezado(self):
        self._comprobar(LUNES)
