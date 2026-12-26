from decimal import Decimal
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase

from apps.comercial.services.peso_service import calcular_pesos_detalle
from apps.productos.models import (
    EspecificacionBolsa,
    Producto,
    ProductoCategoria,
    ProductoVersion,
)
from apps.productos.services.bolsa_dimensions import (
    dimension_para_maquinaria,
    normalizar_y_calcular_ancho_doblado,
    normalizar_y_calcular_dimensiones_bobina,
)


class CalculoDimensionesBolsaTests(SimpleTestCase):
    def test_ancho_doblado_sin_fuelle(self):
        resultado = normalizar_y_calcular_ancho_doblado({"ancho_desdoblado": "50", "fuelle": False})
        self.assertEqual(resultado["ancho_doblado"], Decimal("50"))

    def test_ancho_doblado_con_fuelle_simetrico(self):
        resultado = normalizar_y_calcular_ancho_doblado({
            "ancho_desdoblado": "50", "fuelle": True,
            "fuelle_izquierdo": "5", "fuelle_derecho": "5",
        })
        self.assertEqual(resultado["ancho_doblado"], Decimal("40"))

    def test_ancho_doblado_con_fuelle_asimetrico(self):
        resultado = normalizar_y_calcular_ancho_doblado({
            "ancho_desdoblado": "50", "fuelle": True,
            "fuelle_izquierdo": "5", "fuelle_derecho": "8",
        })
        self.assertEqual(resultado["ancho_doblado"], Decimal("37"))

    def test_fuelle_residual_se_ignora_si_esta_desactivado(self):
        resultado = normalizar_y_calcular_ancho_doblado({
            "ancho_desdoblado": "50", "fuelle": False,
            "fuelle_izquierdo": "-20", "fuelle_derecho": "40",
        })
        self.assertEqual(resultado["ancho_doblado"], Decimal("50"))

    def test_rechaza_medidas_invalidas(self):
        casos = (
            {"ancho_desdoblado": "0"},
            {"ancho_desdoblado": "50", "fuelle": True, "fuelle_izquierdo": "-1"},
            {"ancho_desdoblado": "10", "fuelle": True, "fuelle_izquierdo": "5", "fuelle_derecho": "5"},
        )
        for datos in casos:
            with self.subTest(datos=datos), self.assertRaises(ValidationError):
                normalizar_y_calcular_ancho_doblado(datos)

    def test_maquinaria_prioriza_medida_doblada_y_recurre_a_desdoblada(self):
        self.assertEqual(dimension_para_maquinaria(
            SimpleNamespace(ancho_doblado=Decimal("37"), ancho_desdoblado=Decimal("50")),
            "ancho_doblado", "ancho_desdoblado",
        ), Decimal("37"))
        self.assertEqual(dimension_para_maquinaria(
            SimpleNamespace(ancho_doblado=None, ancho_desdoblado=Decimal("50")),
            "ancho_doblado", "ancho_desdoblado",
        ), Decimal("50"))

    def test_peso_no_recurre_a_dimensiones_dobladas(self):
        detalle = SimpleNamespace(cantidad=Decimal("10"), producto_version=None,
                                  especificacion_producto_solicitado_version=None)
        resultado = calcular_pesos_detalle(detalle, datos_especificacion={
            "tipo_producto": "bolsa", "material": "PEBD", "micraje": "30",
            "especificacion_bolsa": {
                "ancho_doblado": "35", "largo_doblado": "60",
            },
        })
        self.assertIsNone(resultado)

    def test_peso_usa_dimensiones_desdobladas_sin_cambiar_formula(self):
        detalle = SimpleNamespace(cantidad=Decimal("10"), producto_version=None,
                                  especificacion_producto_solicitado_version=None)
        resultado = calcular_pesos_detalle(detalle, datos_especificacion={
            "tipo_producto": "bolsa", "material": "PEBD", "micraje": "30",
            "especificacion_bolsa": {
                "ancho_doblado": "37", "ancho_desdoblado": "50",
                "largo_doblado": "40", "largo_desdoblado": "60",
            },
        })
        self.assertEqual(resultado["peso_unitario_kg"], Decimal("0.016560"))
        self.assertEqual(resultado["peso_total_kg"], Decimal("0.17"))


class CalculoDimensionesBobinaTests(SimpleTestCase):
    def test_bobina_sin_fuelle_usa_ancho_desdoblado(self):
        resultado = normalizar_y_calcular_dimensiones_bobina({"ancho": "50"})
        self.assertEqual(resultado["ancho_desdoblado"], Decimal("50"))
        self.assertEqual(resultado["ancho_doblado"], Decimal("50"))

    def test_bobina_con_fuelles_simetrico_y_asimetrico(self):
        simetrica = normalizar_y_calcular_dimensiones_bobina({
            "ancho": "50", "fuelle_izquierdo": "7.5", "fuelle_derecho": "7.5",
        })
        asimetrica = normalizar_y_calcular_dimensiones_bobina({
            "ancho": "50", "fuelle_izquierdo": "5", "fuelle_derecho": "8",
        })
        self.assertEqual(simetrica["ancho_doblado"], Decimal("35"))
        self.assertEqual(asimetrica["ancho_doblado"], Decimal("37"))

    def test_bobina_calcula_largo_con_y_sin_fuelles(self):
        sin_fuelles = normalizar_y_calcular_dimensiones_bobina({
            "ancho": "50", "largo_desdoblado": "60",
        })
        con_fuelles = normalizar_y_calcular_dimensiones_bobina({
            "ancho": "50", "largo_desdoblado": "60",
            "fuelle_superior": "0", "fuelle_inferior": "5",
        })
        self.assertEqual(sin_fuelles["largo_doblado"], Decimal("60"))
        self.assertEqual(con_fuelles["largo_doblado"], Decimal("55"))

    def test_largo_historico_ausente_no_inventa_dimension_doblada(self):
        resultado = normalizar_y_calcular_dimensiones_bobina({"ancho": "50"})
        self.assertIsNone(resultado["largo_doblado"])

    def test_rechaza_ancho_o_fuelles_invalidos(self):
        for datos in (
            {"ancho": "0"},
            {"ancho": "50", "fuelle_izquierdo": "-1"},
            {"ancho": "10", "fuelle_izquierdo": "6", "fuelle_derecho": "5"},
            {"ancho": "50", "largo_desdoblado": "10", "fuelle_superior": "6", "fuelle_inferior": "5"},
            {"ancho": "50", "fuelle_superior": "1"},
        ):
            with self.subTest(datos=datos), self.assertRaises(ValidationError):
                normalizar_y_calcular_dimensiones_bobina(datos)


class PersistenciaAnchoDobladoTests(TestCase):
    def setUp(self):
        categoria = ProductoCategoria.objects.create(nombre="Bolsas test")
        producto = Producto.objects.create(
            categoria=categoria, codigo="BOL-DIM-TEST", nombre="Bolsa test",
            unidad_medida=Producto.UnidadMedida.UNIDAD,
        )
        self.version = ProductoVersion.objects.create(
            producto=producto, material="PEBD", numero_version=1,
        )

    def test_creacion_y_actualizacion_persisten_el_ancho_derivado(self):
        bolsa = EspecificacionBolsa.objects.create(
            producto_version=self.version, ancho_doblado=Decimal("999"),
            ancho_desdoblado=Decimal("50"), largo_desdoblado=Decimal("60"),
            fuelle=True, fuelle_izquierdo=Decimal("5"), fuelle_derecho=Decimal("8"),
        )
        self.assertEqual(bolsa.ancho_doblado, Decimal("37"))

        bolsa.ancho_desdoblado = Decimal("40")
        bolsa.save()
        self.assertEqual(bolsa.ancho_doblado, Decimal("27"))

        bolsa.fuelle_derecho = Decimal("3")
        bolsa.save()
        self.assertEqual(bolsa.ancho_doblado, Decimal("32"))

    def test_serializer_permite_omitir_ancho_doblado_y_lo_calcula(self):
        from apps.productos.serializers import EspecificacionBolsaSerializer
        serializer = EspecificacionBolsaSerializer(data={
            "producto_version": self.version.pk,
            "ancho_desdoblado": "50", "largo_desdoblado": "60",
            "fuelle": True, "fuelle_izquierdo": "5", "fuelle_derecho": "8",
        })
        self.assertTrue(serializer.is_valid(), serializer.errors)
        bolsa = serializer.save()
        self.assertEqual(bolsa.ancho_doblado, Decimal("37"))


class PersistenciaDimensionesBobinaTests(TestCase):
    def setUp(self):
        from apps.productos.models import EspecificacionBobina

        categoria = ProductoCategoria.objects.create(nombre="Bobinas test")
        producto = Producto.objects.create(
            categoria=categoria, codigo="BOB-DIM-TEST", nombre="Bobina test",
            unidad_medida=Producto.UnidadMedida.ROLLOS,
        )
        self.version = ProductoVersion.objects.create(
            producto=producto, material="PEBD", numero_version=1,
        )
        self.model = EspecificacionBobina

    def test_creacion_y_actualizacion_recalcula_el_ancho_doblado(self):
        bobina = self.model.objects.create(
            producto_version=self.version, ancho=Decimal("50"),
            largo_desdoblado=Decimal("60"),
            fuelle_izquierdo=Decimal("5"), fuelle_derecho=Decimal("7.5"),
            fuelle_inferior=Decimal("5"), fuelle_superior=Decimal("0"),
        )
        self.assertEqual(bobina.ancho_doblado, Decimal("37.50"))
        self.assertEqual(bobina.largo_doblado, Decimal("55.00"))

        bobina.ancho = Decimal("60")
        bobina.largo_desdoblado = Decimal("70")
        bobina.save(update_fields={"ancho", "largo_desdoblado"})
        self.assertEqual(bobina.ancho_doblado, Decimal("47.50"))
        self.assertEqual(bobina.largo_doblado, Decimal("65.00"))

    def test_serializer_patch_actualiza_fuelle_y_ancho_derivado(self):
        from apps.productos.serializers import EspecificacionBobinaSerializer

        bobina = self.model.objects.create(producto_version=self.version, ancho=Decimal("50"))
        serializer = EspecificacionBobinaSerializer(
            bobina, data={
                "fuelle_izquierdo": "5", "fuelle_derecho": "7.5",
                "largo_desdoblado": "60", "fuelle_inferior": "5",
            }, partial=True,
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        bobina = serializer.save()
        self.assertEqual(bobina.ancho_doblado, Decimal("37.50"))
        self.assertEqual(bobina.largo_doblado, Decimal("55.00"))
