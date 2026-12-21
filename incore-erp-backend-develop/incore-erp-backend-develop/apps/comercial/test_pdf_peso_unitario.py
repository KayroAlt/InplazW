from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.comercial.models import Pedido
from apps.comercial.services.pdf_requerimiento_service import (
    obtener_datos_pdf_requerimiento_pedido_detalle,
)


class FakeRelatedRows:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, **filters):
        rows = [
            row for row in self.rows
            if all(getattr(row, key) == value for key, value in filters.items())
        ]
        return FakeQuery(rows)

    def all(self):
        return self.rows


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def first(self):
        return self.rows[0] if self.rows else None

    def order_by(self, *_args):
        return self


class FakeOrderProductions:
    def __init__(self, order=None):
        self.order = order

    def select_related(self, *_fields):
        return self

    def order_by(self, *_args):
        return self

    def first(self):
        return self.order


class TestPesoUnitarioPdfOrdenTrabajo(SimpleTestCase):
    def setUp(self):
        self.solicitud = SimpleNamespace(created_at=None, cantidad_kg=None, cantidad_unidades=None)
        self.cliente = SimpleNamespace(
            razon_social="Cliente de prueba",
            nombres="",
            apellido_paterno="",
        )
        self.pedido = SimpleNamespace(
            Estado=Pedido.Estado,
            estado=Pedido.Estado.CONFIRMADO,
            cuenta_comercial=self.cliente,
            numero="PED-TEST",
            fecha_pedido=datetime.now(timezone.utc),
            fecha_entrega_comprometida=None,
        )

    def crear_detalle_pedido(
        self, *, detalle_cotizacion, spec_id=None, producto_id=None, orden=None,
        lote=None,
    ):
        cotizacion = SimpleNamespace(solicitud_comercial=self.solicitud)
        version = SimpleNamespace(
            cotizacion=cotizacion,
            detalles=FakeRelatedRows([detalle_cotizacion]),
        )
        aceptada = SimpleNamespace(vigente=True, cotizacion_version=version)
        spec = None
        if spec_id is not None:
            spec = SimpleNamespace(
                especificacion_bolsa_version=FakeQuery([]),
                especificacion_bobina_version=FakeQuery([]),
                categoria_producto=SimpleNamespace(nombre="Producto"),
                micraje=None,
                material="PEBD",
                color_bolsa="Natural",
                impresion=False,
                color_impresion=[],
                tratamiento_impresion="",
                apto_alimento=False,
            )
        return SimpleNamespace(
            id=spec_id or producto_id,
            pedido=self.pedido,
            lote=lote,
            ordenes_produccion=FakeOrderProductions(orden),
            version_aceptada=aceptada,
            especificacion_producto_solicitado_version=spec,
            especificacion_producto_solicitado_version_id=spec_id,
            producto_version=SimpleNamespace(
                producto=SimpleNamespace(categoria=None),
                material="PEBD",
                color_bolsa="Natural",
                micraje=None,
                impresion=False,
                color_impresion=[],
                tratamiento_impresion="",
                especificacion_bolsa=None,
                especificacion_bobina=None,
            ) if producto_id is not None else None,
            producto_version_id=producto_id,
            peso_kg=Decimal("1.000"),
            cantidad=Decimal("10.00"),
            unidad_comercial="unidad",
            fecha_entrega_comprometida=None,
        )

    def obtener_datos(self, detalle):
        with patch(
            "django.shortcuts.get_object_or_404", return_value=detalle
        ):
            return obtener_datos_pdf_requerimiento_pedido_detalle(detalle.id)

    def pdf_html(self, datos):
        from apps.comercial.services import pdf_requerimiento_generator

        rendered = []

        def capture_html(html, dest, **_kwargs):
            rendered.append(html)
            dest.write(b"PDF test")
            return SimpleNamespace(err=False)

        with patch.object(
            pdf_requerimiento_generator.pisa,
            "CreatePDF",
            side_effect=capture_html,
        ):
            pdf_requerimiento_generator.generar_pdf_requerimiento(datos)
        return rendered[0]

    def cotizacion_detalle(self, *, spec_id=None, producto_id=None, peso="0.024840"):
        return SimpleNamespace(
            especificacion_producto_solicitado_version_id=spec_id,
            producto_version_id=producto_id,
            peso_unitario_kg=Decimal(peso) if peso is not None else None,
        )

    def test_muestra_peso_unitario_de_producto_cotizado(self):
        quote_line = self.cotizacion_detalle(spec_id=170, peso="0.024840")
        detalle = self.crear_detalle_pedido(
            detalle_cotizacion=quote_line, spec_id=170, producto_id=50
        )

        datos = self.obtener_datos(detalle)
        html = self.pdf_html(datos)

        self.assertEqual(datos["peso_unitario_kg_pdf"], "0.024840")
        self.assertIn("Peso por unidad:</strong> 0.024840 kg", html)
        self.assertIn("ORDEN DE TRABAJO", html)
        self.assertNotIn("FICHA TÉCNICA DE APROBACIÓN", html)
        self.assertIn("EXTRUSIÓN", html)
        self.assertNotIn("BITÁCORA DE PRODUCCIÓN", html)
        self.assertNotIn("APLICACIÓN PLACA", html)
        self.assertLess(html.index("DATOS GENERALES"), html.index("EXTRUSIÓN"))
        self.assertLess(html.index("PLANO MECÁNICO"), html.index("VALIDACIONES"))

    def test_nuevo_formato_de_impresion_muestra_colores_y_parametros_globales_una_vez(self):
        detalle = self.crear_detalle_pedido(
            detalle_cotizacion=self.cotizacion_detalle(producto_id=150),
            producto_id=150,
        )
        datos = self.obtener_datos(detalle)
        datos["datos_revision"] = {
            "tipo_impresion": "corrida",
            "__parametros_ot": {
                "mostrar_flexografia": True,
                "flexografia": {
                    "colores_impresion": ["Azul", "Blanco"],
                    "cantidad_colores": 2,
                    "lpi": "120",
                    "bcm": "3.20",
                    "peso_inicial": "1.250",
                    "peso_final": "0.875",
                    "aplicacion_placa": "Superficie",
                    "viscosidad": "24.50",
                    "metros_min": "85.00",
                    "tipo_tratado": "ambas",
                    "tipo_trabajo": "con_cambios",
                    "modalidad_impresion": "laminacion",
                    "tratamiento": "trameado",
                },
            },
        }

        html = self.pdf_html(datos)

        self.assertIn("DISEÑO Y COLORES DE IMPRESIÓN", html)
        self.assertIn("Azul", html)
        self.assertIn("Blanco", html)
        self.assertIn("Metros/min:</strong> 85.00", html)
        self.assertIn("Lineatura: 120", html)
        self.assertIn("BCM: 3.20", html)
        self.assertEqual(html.count("Lineatura: 120"), 1)
        self.assertIn("Peso Inicial", html)
        self.assertIn("1.250", html)
        self.assertIn("0.875", html)
        self.assertIn("Aplicación", html)
        self.assertIn("24.50", html)
        self.assertIn("Corrida", html)
        self.assertIn("Laminación", html)
        self.assertIn("CORTADO", html)
        self.assertIn("REBOBINADO", html)
        self.assertIn("FIGURA FINAL", html)

    def test_pdf_usa_el_lote_canonico_del_detalle_del_pedido(self):
        detalle = self.crear_detalle_pedido(
            detalle_cotizacion=self.cotizacion_detalle(spec_id=170),
            spec_id=170,
            producto_id=50,
            lote="JP 00144 0001",
        )

        datos = self.obtener_datos(detalle)
        html = self.pdf_html(datos)

        self.assertEqual(datos["lote_pdf"], "JP 00144 0001")
        self.assertIn("Lote:</strong> JP 00144 0001", html)

    def test_pesos_distintos_se_asocian_a_cada_producto(self):
        quote_rows = [
            self.cotizacion_detalle(spec_id=170, peso="0.024840"),
            self.cotizacion_detalle(spec_id=171, peso="0.010500"),
        ]
        outputs = []
        for spec_id in (170, 171):
            detalle = self.crear_detalle_pedido(
                detalle_cotizacion=quote_rows[0], spec_id=spec_id,
                producto_id=spec_id + 100,
            )
            # Both products share the accepted quote version; match by spec.
            detalle.version_aceptada.cotizacion_version.detalles = FakeRelatedRows(quote_rows)
            datos = self.obtener_datos(detalle)
            outputs.append((datos["peso_unitario_kg_pdf"], self.pdf_html(datos)))

        self.assertEqual(outputs[0][0], "0.024840")
        self.assertEqual(outputs[1][0], "0.010500")
        self.assertIn("0.024840 kg", outputs[0][1])
        self.assertNotIn("0.010500 kg", outputs[0][1])
        self.assertIn("0.010500 kg", outputs[1][1])
        self.assertNotIn("0.024840 kg", outputs[1][1])

    def test_linea_de_producto_de_catalogo_recupera_el_peso_de_la_cotizacion(self):
        quote_line = self.cotizacion_detalle(producto_id=50, peso="0.018250")
        detalle = self.crear_detalle_pedido(
            detalle_cotizacion=quote_line, producto_id=50
        )

        datos = self.obtener_datos(detalle)

        self.assertEqual(datos["peso_unitario_kg_pdf"], "0.018250")

    def test_reabrir_y_generar_pdf_nuevamente_conserva_el_peso_y_compatibilidad(self):
        quote_line = self.cotizacion_detalle(producto_id=50, peso="0.018250")
        detalle = self.crear_detalle_pedido(
            detalle_cotizacion=quote_line,
            producto_id=50,
            orden=SimpleNamespace(numero="OT-TEST"),
        )

        primera = self.obtener_datos(detalle)
        segunda = self.obtener_datos(detalle)
        html = self.pdf_html(segunda)

        self.assertEqual(primera["peso_unitario_kg_pdf"], "0.018250")
        self.assertEqual(segunda["peso_unitario_kg_pdf"], "0.018250")
        self.assertIn("0.018250 kg", html)

        quote_line.peso_unitario_kg = None
        sin_peso = self.pdf_html(self.obtener_datos(detalle))
        self.assertIn("Peso por unidad:</strong> -", sin_peso)
        self.assertNotIn("None kg", sin_peso)
