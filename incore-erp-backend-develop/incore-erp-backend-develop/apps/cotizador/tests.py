from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.exceptions import ValidationError

from apps.cotizador.models import (
    CalculoCotizador,
    MargenComercial,
    MaterialCotizador,
    ParametroCotizador,
    TarifaImpresion,
)
from apps.cotizador.services.cotizador_service import calcular_cotizacion


class CalculoCotizadorTest(TestCase):
    
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="cotizador_test",
            password="test-password-123",
        )

        # Reutilizar los registros cargados por las migraciones.
        self.material = MaterialCotizador.objects.get(
            nombre="Amarillo"
        )

        self.impresion = TarifaImpresion.objects.get(
            nombre="1 a 2 colores"
        )

        self.margen = MargenComercial.objects.get(
            nombre="Mayorista"
        )

        self.parametro_mano_obra = ParametroCotizador.objects.get(
            codigo=ParametroCotizador.Codigo.MANO_OBRA
        )

        self.parametro_indirectos = ParametroCotizador.objects.get(
            codigo=ParametroCotizador.Codigo.COSTOS_INDIRECTOS
        )

        self.parametro_factor = ParametroCotizador.objects.get(
            codigo=ParametroCotizador.Codigo.FACTOR_FACTURA
        )


    def test_reproduce_cotizador_gerencia_sin_factura(self):
        calculo = calcular_cotizacion(
            usuario=self.usuario,
            datos={
                "material_id": self.material.pk,
                "tarifa_impresion_id": self.impresion.pk,
                "margen_comercial_id": self.margen.pk,
                "cantidad_kg": Decimal("100.000"),
                "mano_obra_kg": Decimal("6.1500"),
                "costos_indirectos_kg": Decimal("1.3900"),
                "factura": False,
            },
        )
        self.assertEqual(calculo.costo_base_kg, Decimal("35.2900"))
        self.assertEqual(calculo.precio_venta_kg, Decimal("40.583500"))
        self.assertEqual(calculo.precio_total, Decimal("4058.350000"))

    def test_aplica_factor_factura_solo_si_se_solicita(self):
        calculo = calcular_cotizacion(
            usuario=self.usuario,
            datos={
                "material_id": self.material.pk,
                "tarifa_impresion_id": self.impresion.pk,
                "margen_comercial_id": self.margen.pk,
                "cantidad_kg": Decimal("100.000"),
                "factura": True,
            },
        )
        self.assertEqual(calculo.factor_factura, Decimal("1.1600"))
        self.assertEqual(calculo.precio_venta_kg, Decimal("47.07686000"))
    
    def test_rechaza_personalizacion_si_parametro_no_es_editable(self):
        parametro = ParametroCotizador.objects.get(
            codigo=ParametroCotizador.Codigo.MANO_OBRA
        )
        parametro.editable_en_calculo = False
        parametro.save(update_fields=["editable_en_calculo"])

        datos = {
            "material_id": self.material.pk,
            "tarifa_impresion_id": self.impresion.pk,
            "margen_comercial_id": self.margen.pk,
            "cantidad_kg": Decimal("100"),
            "mano_obra_kg": Decimal("7.00"),
            "costos_indirectos_kg": Decimal("1.39"),
            "factura": False,
        }

        with self.assertRaises(ValidationError) as contexto:
            calcular_cotizacion(
                usuario=self.usuario,
                datos=datos,
            )

        self.assertIn("mano_obra_kg", contexto.exception.message_dict)
        self.assertEqual(CalculoCotizador.objects.count(), 0)

    def test_permite_personalizacion_si_parametro_es_editable(self):
        datos = {
            "material_id": self.material.pk,
            "tarifa_impresion_id": self.impresion.pk,
            "margen_comercial_id": self.margen.pk,
            "cantidad_kg": Decimal("100"),
            "mano_obra_kg": Decimal("7.00"),
            "costos_indirectos_kg": Decimal("2.00"),
            "factura": False,
        }

        calculo = calcular_cotizacion(
            usuario=self.usuario,
            datos=datos,
        )

        self.assertEqual(calculo.mano_obra_kg, Decimal("7.00"))
        self.assertEqual(calculo.costos_indirectos_kg, Decimal("2.00"))
        self.assertEqual(calculo.costo_base_kg, Decimal("36.75"))
        self.assertEqual(calculo.precio_venta_kg, Decimal("42.262500"))

