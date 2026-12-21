from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.productos.models import ProductoVersion
from apps.viabilidad.services.viabilidad_service import evaluar_viabilidad_previa
from apps.viabilidad.rules.confeccion_rules import validar_acabado_especial, validar_tipo_troquel

from decimal import Decimal

class ReglasConfeccionTests(SimpleTestCase):
    def test_troquel_canonico_coincide_con_capacidad_de_maquina(self):
        resultado = validar_tipo_troquel(
            SimpleNamespace(tipo_troquel="normal"),
            SimpleNamespace(tipo_troquel="camiseta, normal, refuerzo"),
        )
        self.assertTrue(resultado["cumple"])

    def test_acabados_multiples_requieren_que_maquina_soporte_todos(self):
        producto = SimpleNamespace(acabado_especial="perforada, aromatizada")
        compatible = validar_acabado_especial(
            producto, SimpleNamespace(acabado_especial="aromatizada, perforada, antideslizante")
        )
        incompatible = validar_acabado_especial(
            producto, SimpleNamespace(acabado_especial="aromatizada")
        )
        self.assertTrue(compatible["cumple"])
        self.assertFalse(incompatible["cumple"])


class EvaluacionViabilidadPreviaTests(SimpleTestCase):
    def _resultado_proceso(self, **kwargs):
        return {"proceso": kwargs.get("proceso", "extrusion"), "viable": True,
                "resultados_evaluacion": [], "resultados": [], "recomendada": None}

    @patch("apps.viabilidad.services.viabilidad_service.evaluar_confeccion_completa")
    @patch("apps.viabilidad.services.viabilidad_service.evaluar_extrusion_completa")
    def test_bolsa_nueva_se_evalua_con_especificacion_en_memoria(self, extrusion, confeccion):
        extrusion.side_effect = self._resultado_proceso
        confeccion.side_effect = self._resultado_proceso
        datos = {
            "tipo_producto": "bolsa",
            "especificacion": {"material": "PEBD", "capas": "monocapa", "micraje": "30", "impresion": False},
            "especificacion_bolsa": {"ancho_doblado": "35", "ancho_desdoblado": "50", "fuelle": True, "fuelle_izquierdo": "5"},
        }

        resultado = evaluar_viabilidad_previa(None, datos_especificacion=datos)

        self.assertTrue(resultado["exito"])
        self.assertEqual(resultado["ruta"], ["extrusion", "confeccion"])
        bolsa_usada = extrusion.call_args.kwargs["especificacion_bolsa"]
        self.assertEqual(str(bolsa_usada.ancho_doblado), "35")
        self.assertTrue(bolsa_usada.fuelle)
        self.assertEqual(str(bolsa_usada.fuelle_izquierdo), "5")
        self.assertEqual(confeccion.call_args.kwargs["especificacion_bolsa"], bolsa_usada)

    @patch("apps.viabilidad.services.viabilidad_service.evaluar_extrusion_completa")
    def test_bobina_nueva_adapta_ancho_a_entrada_de_extrusion(self, extrusion):
        extrusion.side_effect = self._resultado_proceso
        datos = {
            "tipo_producto": "bobina",
            "especificacion": {"material": "PEBD", "capas": "monocapa", "micraje": "25"},
            "especificacion_bobina": {"ancho": "80", "diametro": "40"},
        }

        resultado = evaluar_viabilidad_previa(None, datos_especificacion=datos)

        self.assertTrue(resultado["exito"])
        self.assertEqual(resultado["ruta"], ["extrusion"])
        bolsa_adaptada = extrusion.call_args.kwargs["especificacion_bolsa"]
        self.assertEqual(bolsa_adaptada.ancho_doblado, Decimal("80"))
        self.assertEqual(str(bolsa_adaptada.ancho_desdoblado), "80")
        self.assertFalse(bolsa_adaptada.fuelle)

    @patch("apps.viabilidad.services.viabilidad_service.evaluar_extrusion_completa")
    @patch("apps.viabilidad.services.viabilidad_service.determinar_ruta_producto", return_value=["extrusion"])
    def test_producto_existente_usa_su_especificacion_de_catalogo(self, _ruta, extrusion):
        extrusion.side_effect = self._resultado_proceso
        producto = ProductoVersion(
            id=999001,
            material="PEBD",
            capas="monocapa",
            impresion=False,
        )
        bolsa = SimpleNamespace(ancho_doblado=35, ancho_desdoblado=50, fuelle=False)
        producto._state.fields_cache["especificacion_bolsa"] = bolsa
        producto._state.fields_cache["especificacion_bobina"] = None

        resultado = evaluar_viabilidad_previa(producto)

        self.assertTrue(resultado["exito"])
        self.assertIs(extrusion.call_args.kwargs["especificacion"], producto)
        self.assertIs(extrusion.call_args.kwargs["especificacion_bolsa"], bolsa)

    @patch("apps.viabilidad.services.viabilidad_service.evaluar_extrusion_completa")
    @patch("apps.viabilidad.services.viabilidad_service.determinar_ruta_producto", return_value=["extrusion"])
    def test_bobina_existente_usa_producto_version_y_adapta_su_ancho(self, _ruta, extrusion):
        extrusion.side_effect = self._resultado_proceso
        producto = ProductoVersion(
            id=999002,
            material="PEBD",
            capas="monocapa",
            impresion=False,
        )
        bobina = SimpleNamespace(ancho=80)
        producto._state.fields_cache["especificacion_bolsa"] = None
        producto._state.fields_cache["especificacion_bobina"] = bobina

        resultado = evaluar_viabilidad_previa(producto)

        self.assertTrue(resultado["exito"])
        self.assertIs(extrusion.call_args.kwargs["especificacion"], producto)
        self.assertEqual(extrusion.call_args.kwargs["especificacion_bolsa"].ancho_doblado, 80)
        self.assertFalse(extrusion.call_args.kwargs["especificacion_bolsa"].fuelle)

# Create your tests here.
