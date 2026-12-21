from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock, patch

from django.test import SimpleTestCase

from apps.productos.models import ProductoVersion
from apps.comercial.models import EspecificacionProductoSolicitadoVersion
from apps.viabilidad.services.ruta_service import (
    EspecificacionComercialAmbigua,
    determinar_ruta_producto,
    validar_ruta_completa,
)
from apps.viabilidad.services.viabilidad_service import _preparar_especificacion_previa
from apps.viabilidad.services.produccion_service import _procesos_evaluados_en_orden


class RutasComercialesTests(SimpleTestCase):
    def _version_catalogo(self, tipo, impresion):
        version = ProductoVersion(material="PEBD", numero_version=1, impresion=impresion)
        version._state.fields_cache["especificacion_bolsa"] = SimpleNamespace() if tipo == "bolsa" else None
        version._state.fields_cache["especificacion_bobina"] = SimpleNamespace() if tipo == "bobina" else None
        return version

    def _version_previa(self, tipo, impresion):
        datos = {
            "tipo_producto": tipo,
            "especificacion": {
                "material": "PEBD", "capas": "monocapa", "impresion": impresion,
                # A design reference alone must not decide whether printing is needed.
                "diseno": "referencia-sin-impresion",
            },
        }
        if tipo == "bolsa":
            datos["especificacion_bolsa"] = {"ancho_desdoblado": "50"}
        else:
            datos["especificacion_bobina"] = {"ancho": "80"}
        version, _bolsa, _bobina = _preparar_especificacion_previa(datos)
        return version

    def test_cuatro_rutas_comerciales(self):
        escenarios = (
            ("bolsa", False, ["extrusion", "confeccion"]),
            ("bolsa", True, ["extrusion", "flexografia", "confeccion"]),
            ("bobina", False, ["extrusion"]),
            ("bobina", True, ["extrusion", "flexografia"]),
        )
        for tipo, impresion, esperado in escenarios:
            with self.subTest(tipo=tipo, impresion=impresion):
                self.assertEqual(determinar_ruta_producto(self._version_catalogo(tipo, impresion)), esperado)
                self.assertEqual(
                    determinar_ruta_producto(self._version_previa(tipo, impresion)),
                    esperado,
                )
                self.assertTrue(validar_ruta_completa(esperado)["valida"])

    def test_catalogo_y_previsualizacion_comparten_criterio_de_impresion(self):
        # Design does not turn printing on; the explicit `impresion` flag does.
        previa = self._version_previa("bolsa", False)
        self.assertEqual(determinar_ruta_producto(previa), ["extrusion", "confeccion"])

        for impresion, esperado in (
            (False, ["extrusion", "confeccion"]),
            (True, ["extrusion", "flexografia", "confeccion"]),
        ):
            catalogo = self._version_catalogo("bolsa", impresion)
            self.assertEqual(determinar_ruta_producto(catalogo), esperado)
            self.assertEqual(
                determinar_ruta_producto(self._version_previa("bolsa", impresion)),
                esperado,
            )

    def test_version_solicitada_usa_impresion_y_tipo_de_especificacion(self):
        escenarios = (
            (True, False, ["extrusion", "confeccion"]),
            (True, True, ["extrusion", "flexografia", "confeccion"]),
            (False, False, ["extrusion"]),
            (False, True, ["extrusion", "flexografia"]),
        )
        for es_bolsa, impresion, esperado in escenarios:
            with self.subTest(es_bolsa=es_bolsa, impresion=impresion):
                version = EspecificacionProductoSolicitadoVersion(impresion=impresion)
                manager_bolsa = Mock()
                manager_bobina = Mock()
                manager_bolsa.first.return_value = object() if es_bolsa else None
                manager_bobina.first.return_value = None if es_bolsa else object()
                with (
                    patch.object(
                        EspecificacionProductoSolicitadoVersion,
                        "especificacion_bolsa_version",
                        new_callable=PropertyMock,
                        return_value=manager_bolsa,
                    ),
                    patch.object(
                        EspecificacionProductoSolicitadoVersion,
                        "especificacion_bobina_version",
                        new_callable=PropertyMock,
                        return_value=manager_bobina,
                    ),
                ):
                    self.assertEqual(determinar_ruta_producto(version), esperado)

    def test_producto_sin_o_con_doble_especificacion_no_se_clasifica_como_bobina(self):
        sin_especificacion = ProductoVersion(material="PEBD", numero_version=1)
        sin_especificacion._state.fields_cache["especificacion_bolsa"] = None
        sin_especificacion._state.fields_cache["especificacion_bobina"] = None
        with self.assertRaises(EspecificacionComercialAmbigua):
            determinar_ruta_producto(sin_especificacion)

        ambas = ProductoVersion(material="PEBD", numero_version=1)
        ambas._state.fields_cache["especificacion_bolsa"] = SimpleNamespace()
        ambas._state.fields_cache["especificacion_bobina"] = SimpleNamespace()
        with self.assertRaises(EspecificacionComercialAmbigua):
            determinar_ruta_producto(ambas)

        version_solicitada = EspecificacionProductoSolicitadoVersion(impresion=False)
        manager_bolsa = Mock()
        manager_bobina = Mock()
        manager_bolsa.first.return_value = None
        manager_bobina.first.return_value = None
        with (
            patch.object(
                EspecificacionProductoSolicitadoVersion,
                "especificacion_bolsa_version",
                new_callable=PropertyMock,
                return_value=manager_bolsa,
            ),
            patch.object(
                EspecificacionProductoSolicitadoVersion,
                "especificacion_bobina_version",
                new_callable=PropertyMock,
                return_value=manager_bobina,
            ),
        ):
            with self.assertRaises(EspecificacionComercialAmbigua):
                determinar_ruta_producto(version_solicitada)

        manager_bolsa.first.return_value = object()
        manager_bobina.first.return_value = object()
        with (
            patch.object(
                EspecificacionProductoSolicitadoVersion,
                "especificacion_bolsa_version",
                new_callable=PropertyMock,
                return_value=manager_bolsa,
            ),
            patch.object(
                EspecificacionProductoSolicitadoVersion,
                "especificacion_bobina_version",
                new_callable=PropertyMock,
                return_value=manager_bobina,
            ),
        ):
            with self.assertRaises(EspecificacionComercialAmbigua):
                determinar_ruta_producto(version_solicitada)

    def test_bobina_intermedia_no_es_entrada_valida_para_determinar_ruta_comercial(self):
        with self.assertRaises(EspecificacionComercialAmbigua):
            determinar_ruta_producto(SimpleNamespace(produccion_operacion=object()))

    def test_produccion_lee_la_secuencia_persistida_en_viabilidad_en_orden(self):
        queryset = Mock()
        queryset.order_by.return_value = queryset
        queryset.values_list.return_value = ["extrusion", "flexografia"]
        evaluacion = SimpleNamespace(evaluaciones_proceso=queryset)
        self.assertEqual(
            _procesos_evaluados_en_orden(evaluacion),
            ["extrusion", "flexografia"],
        )

