from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase
from rest_framework.exceptions import ValidationError

from apps.productos.models import Producto
from apps.productos.services.homologacion_service import (
    mensaje_bloqueo_homologacion,
    producto_version_de_pedido_detalle,
)
from apps.viabilidad.services import produccion_service
from apps.produccion.services import ejecucion_produccion_service
from apps.produccion.serializers import (
    OrdenProduccionSerializer,
    ParametrosFlexografiaOTSerializer,
)


class ParametrosFlexografiaFormatoSerializerTests(SimpleTestCase):
    def test_acepta_nuevos_parametros_y_conserva_valores_vacios_historicos(self):
        serializer = ParametrosFlexografiaOTSerializer(data={
            "metros_min": "120.50",
            "tipo_tratado": "ambas",
            "tipo_trabajo": "con_cambios",
            "modalidad_impresion": "laminacion",
            "peso_inicial": "1.250",
            "peso_final": "0.875",
        })

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(str(serializer.validated_data["metros_min"]), "120.50")
        self.assertEqual(serializer.validated_data["tipo_tratado"], "ambas")
        self.assertEqual(serializer.validated_data["tipo_trabajo"], "con_cambios")
        self.assertEqual(serializer.validated_data["modalidad_impresion"], "laminacion")
        self.assertEqual(str(serializer.validated_data["peso_inicial"]), "1.250")
        self.assertEqual(str(serializer.validated_data["peso_final"]), "0.875")

        historico = ParametrosFlexografiaOTSerializer(data={})
        self.assertTrue(historico.is_valid(), historico.errors)

    def test_valida_parametros_independientes_por_color_y_cara(self):
        serializer = ParametrosFlexografiaOTSerializer(data={
            "detalles_color": [
                {
                    "cara": "cara_a", "numero_color": 1, "color": "Azul",
                    "lpi": "120.00", "bcm": "4.50", "peso_inicial": "1.250",
                    "peso_final": "0.850", "aplicacion": "Rodillo 1",
                    "viscosidad": "22.00",
                },
                {
                    "cara": "cara_b", "numero_color": 1, "color": "Rojo",
                    "lpi": "180.00", "bcm": "3.20", "peso_inicial": "0.950",
                    "peso_final": "0.700", "aplicacion": "Rodillo 2",
                    "viscosidad": "18.00",
                },
            ],
        })

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(len(serializer.validated_data["detalles_color"]), 2)
        self.assertEqual(
            str(serializer.validated_data["detalles_color"][0]["lpi"]), "120.00"
        )
        self.assertEqual(
            serializer.validated_data["detalles_color"][1]["cara"], "cara_b"
        )

    def test_rechaza_colores_duplicados_en_una_misma_cara(self):
        row = {"cara": "cara_a", "numero_color": 2}
        serializer = ParametrosFlexografiaOTSerializer(data={
            "detalles_color": [row, row],
        })

        self.assertFalse(serializer.is_valid())
        self.assertIn("detalles_color", serializer.errors)

    def test_rechaza_opciones_fuera_del_catalogo(self):
        serializer = ParametrosFlexografiaOTSerializer(data={
            "tipo_tratado": "exterior_total",
            "tipo_trabajo": "reimpresion",
            "modalidad_impresion": "laminado_extrusion",
        })

        self.assertFalse(serializer.is_valid())
        self.assertEqual(
            set(serializer.errors),
            {"tipo_tratado", "tipo_trabajo", "modalidad_impresion"},
        )


class HomologacionAntesDeProduccionTests(TestCase):
    def crear_version(self, estado, codigo="CAT-001", nombre="Bolsa muestra"):
        producto = SimpleNamespace(
            EstadoHomologacion=Producto.EstadoHomologacion,
            estado_homologacion=estado,
            codigo=codigo,
            nombre=nombre,
            get_estado_homologacion_display=lambda: estado,
        )
        return SimpleNamespace(id=17, pk=17, producto=producto)

    def test_pendiente_y_rechazado_se_bloquean_con_identidad_del_producto(self):
        for estado in (
            Producto.EstadoHomologacion.PENDIENTE,
            Producto.EstadoHomologacion.RECHAZADO,
        ):
            with self.subTest(estado=estado):
                mensaje = mensaje_bloqueo_homologacion(self.crear_version(estado))
                self.assertIn("CAT-001 - Bolsa muestra", mensaje)
                self.assertIn(estado, mensaje)

    def test_homologado_puede_continuar(self):
        version = self.crear_version(Producto.EstadoHomologacion.HOMOLOGADO)
        self.assertIsNone(mensaje_bloqueo_homologacion(version))

    def test_resuelve_producto_de_catalogo_o_producto_creado_desde_solicitud(self):
        version = self.crear_version(Producto.EstadoHomologacion.PENDIENTE)
        self.assertIs(
            producto_version_de_pedido_detalle(
                SimpleNamespace(producto_version=version),
            ),
            version,
        )
        self.assertIs(
            producto_version_de_pedido_detalle(
                SimpleNamespace(
                    producto_version=None,
                    especificacion_producto_solicitado_version=SimpleNamespace(
                        producto_version_creado=version,
                    ),
                ),
            ),
            version,
        )

    def test_creacion_desde_pedido_permite_producto_pendiente_o_rechazado_de_homologacion(self):
        for codigo, estado in (
            ("CAT-PEND", Producto.EstadoHomologacion.PENDIENTE),
            ("CAT-RECH", Producto.EstadoHomologacion.RECHAZADO),
        ):
            version = self.crear_version(estado, codigo=codigo)
            detalle = SimpleNamespace(
                id=23,
                version_aceptada_id=None,
                pedido=SimpleNamespace(
                    estado="confirmado", id=9, habilitado_produccion_por_id=None,
                    aprobado_comercialmente_por_id=7,
                ),
                producto_version=version,
                especificacion_producto_solicitado_version=None,
                ordenes_produccion=Mock(exclude=Mock(return_value=[])),
                cantidad=100,
            )
            evaluacion = SimpleNamespace(id=31, resultado="viable")
            evaluaciones = Mock()
            evaluaciones.first.return_value = evaluacion
            evaluaciones.select_related.return_value = evaluaciones
            evaluaciones.order_by.return_value = evaluaciones
            orden = SimpleNamespace(id=45, numero="OT-00001")

            with self.subTest(codigo=codigo):
                query_pedido = Mock()
                query_pedido.select_related.return_value.get.return_value = detalle

                with (
                    patch.object(
                        produccion_service.PedidoDetalle.objects,
                        "select_for_update",
                        return_value=query_pedido,
                    ),
                    patch.object(produccion_service.EvaluacionViabilidad.objects, "filter", return_value=evaluaciones),
                    patch.object(produccion_service, "obtener_siguiente_numero_ot", return_value="OT-00001"),
                    patch("apps.produccion.services.lote_service.obtener_lote_para_crear_ot", return_value=(1, "L-1")),
                    patch.object(produccion_service.OrdenProduccion.objects, "create", return_value=orden),
                    patch.object(produccion_service.OrdenProduccionDetalle.objects, "create"),
                    patch.object(produccion_service,"_crear_parametros_iniciales_ot")
                ):
                    resultado = produccion_service.crear_orden_produccion_desde_pedido(
                        pedido_detalle_id=detalle.id,
                        usuario=None,
                    )
            self.assertTrue(resultado["exito"], resultado)
            self.assertEqual(resultado["numero_orden"], "OT-00001")

    def test_inicio_de_operacion_bloquea_producto_pendiente(self):
        version = self.crear_version(Producto.EstadoHomologacion.PENDIENTE)
        detalle = SimpleNamespace(id=23, producto_version=version)
        orden = SimpleNamespace(
            id=45,
            pedido_detalle_id=23,
            pedido_detalle=detalle,
            evaluacion_viabilidad=None,
            estado_revision_comercial="aceptada",
            EstadoRevisionComercial=SimpleNamespace(ACEPTADA="aceptada"),
        )
        operacion = SimpleNamespace(
            id=56,
            estado=ejecucion_produccion_service.ProduccionOperacion.Estado.PENDIENTE,
            orden_ruta=SimpleNamespace(
                orden_produccion=orden,
                orden_produccion_id=orden.id,
            ),
        )
        query = Mock()
        query.select_related.return_value.get.return_value = operacion
        query_orden_id = Mock()
        query_orden_id.values_list.return_value.get.return_value = orden.id
        query_orden = Mock()
        query_orden.get.return_value = orden

        with (
            patch.object(
                ejecucion_produccion_service.ProduccionOperacion.objects,
                "filter",
                return_value=query_orden_id,
            ),
            patch.object(
                ejecucion_produccion_service.ProduccionOperacion.objects,
                "select_for_update",
                return_value=query,
            ),
            patch.object(
                ejecucion_produccion_service.OrdenProduccion.objects,
                "select_for_update",
                return_value=query_orden,
            ),
        ):
            resultado = ejecucion_produccion_service.iniciar_operacion(
                produccion_operacion_id=operacion.id,
                usuario=None,
            )

        self.assertFalse(resultado["exito"])
        self.assertIn("CAT-001 - Bolsa muestra", resultado["mensaje"])

    def test_serializer_permite_crear_ot_sin_homologacion(self):
        version = self.crear_version(Producto.EstadoHomologacion.PENDIENTE)
        detalle = SimpleNamespace(
            producto_version=version,
            producto_version_id=version.id,
            especificacion_producto_solicitado_version_id=None,
        )
        evaluacion = SimpleNamespace(
            evaluacion_comercial=None,
            producto_version_id=version.id,
            resultado="viable",
            estado_aprobacion="aprobada",
        )

        resultado = OrdenProduccionSerializer().validate({
            "pedido_detalle": detalle,
            "evaluacion_viabilidad": evaluacion,
        })
        self.assertEqual(resultado["pedido_detalle"], detalle)



class SecuenciaOrdenProduccionTests(TestCase):
    def test_asigna_correlativos_consecutivos(self):
        from apps.produccion.models import SecuenciaOrdenProduccion
        from apps.produccion.services.numeracion_service import obtener_siguiente_numero_ot

        secuencia, _ = SecuenciaOrdenProduccion.objects.get_or_create(
            clave="orden_produccion",
            defaults={"ultimo_numero": 0},
        )

        secuencia.ultimo_numero = 0
        secuencia.save(update_fields=["ultimo_numero"])

        self.assertEqual(obtener_siguiente_numero_ot(), "OT-00001")
        self.assertEqual(obtener_siguiente_numero_ot(), "OT-00002")

        secuencia = SecuenciaOrdenProduccion.objects.get(
            clave="orden_produccion"
        )
        self.assertEqual(secuencia.ultimo_numero, 2)
