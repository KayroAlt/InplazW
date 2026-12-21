from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comercial.models import (
    CuentaComercial,
    Cotizacion,
    CotizacionVersion,
    Pedido,
    PedidoVersionAceptada,
    SolicitudComercial,
)


class PedidoPageApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="pedido-page-test",
            email="pedido-page@example.test",
            password="test-password",
        )
        self.account = CuentaComercial.objects.create(
            usuario=self.user,
            razon_social="Cuenta pedidos",
            nombre_comercial="Cliente de prueba",
            alias="Cliente test",
            tipo_persona=CuentaComercial.TipoPersona.JURIDICA,
            codigo_cliente=780001,
            fecha_alta=timezone.now(),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def crear_pedido(self, numero, estado, monto, anticipo, moneda="BOB", dias=0):
        solicitud = SolicitudComercial.objects.create(
            cuenta_comercial=self.account,
            usuario=self.user,
            fecha=timezone.now(),
            descripcion=f"Solicitud {numero}",
            prioridad=SolicitudComercial.Prioridad.NORMAL,
            estado=SolicitudComercial.Estado.CONFIRMADA,
        )
        cotizacion = Cotizacion.objects.create(
            solicitud_comercial=solicitud,
            numero=f"COT-{numero}",
            fecha_emision=timezone.now(),
            estado=Cotizacion.Estado.ACTIVA,
        )
        version = CotizacionVersion.objects.create(
            cotizacion=cotizacion,
            version=1,
            estado=CotizacionVersion.Estado.ACEPTADA,
            moneda=moneda,
            precio_total=Decimal(monto),
        )
        pedido = Pedido.objects.create(
            cotizacion_version=version,
            cotizacion=cotizacion,
            cuenta_comercial=self.account,
            numero=numero,
            fecha_pedido=timezone.now() - timedelta(days=dias),
            estado=estado,
            fecha_entrega_comprometida=timezone.now() + timedelta(days=10),
            anticipo_recibido=Decimal(anticipo),
        )
        PedidoVersionAceptada.objects.create(
            pedido=pedido,
            cotizacion_version=version,
            moneda=moneda,
            precio_total=Decimal(monto),
        )
        return pedido

    def test_lista_y_resumen_usan_estados_confirmados_y_agregan_por_moneda(self):
        self.crear_pedido("PED-B1", Pedido.Estado.CONFIRMADO, "100", "30")
        self.crear_pedido("PED-B2", Pedido.Estado.FINALIZADO, "200", "50")
        self.crear_pedido("PED-U1", Pedido.Estado.EN_PRODUCCION, "50", "10", "USD")
        self.crear_pedido("PED-DRAFT", Pedido.Estado.BORRADOR, "900", "0")
        self.crear_pedido("PED-CANCEL", Pedido.Estado.CANCELADO, "700", "0")

        listado = self.client.get("/api/v1/comercial/pedidos/", {
            "estado": "confirmados",
            "page": 1,
            "page_size": 2,
        })
        resumen = self.client.get("/api/v1/comercial/pedidos/resumen/", {
            "estado": "confirmados",
        })

        self.assertEqual(listado.status_code, 200)
        self.assertEqual(listado.data["count"], 3)
        self.assertEqual(len(listado.data["results"]), 2)
        self.assertTrue(all(item["estado"] in {"confirmado", "en_produccion", "finalizado"} for item in listado.data["results"]))
        self.assertEqual(resumen.status_code, 200)
        self.assertEqual(resumen.data["pedidos_registrados"], 3)
        self.assertEqual(resumen.data["por_moneda"]["BOB"], {
            "pedidos": 2,
            "valor_comprometido": "300.00",
            "anticipos_recibidos": "80.00",
            "saldo_por_cobrar": "220.00",
            "excedente_anticipo": "0.00",
            "alerta_excedente_anticipo": False,
        })
        self.assertEqual(resumen.data["por_moneda"]["USD"], {
            "pedidos": 1,
            "valor_comprometido": "50.00",
            "anticipos_recibidos": "10.00",
            "saldo_por_cobrar": "40.00",
            "excedente_anticipo": "0.00",
            "alerta_excedente_anticipo": False,
        })

    def test_busqueda_y_rango_de_fecha_filtran_pedidos_y_resumen(self):
        self.crear_pedido("PED-FILTRAR", Pedido.Estado.FINALIZADO, "75", "5", dias=3)
        self.crear_pedido("PED-OTRO", Pedido.Estado.FINALIZADO, "150", "0", dias=30)
        params = {
            "estado": "confirmados",
            "search": "PED-FILTRAR",
            "desde": (timezone.localdate() - timedelta(days=4)).isoformat(),
            "hasta": (timezone.localdate() - timedelta(days=2)).isoformat(),
        }

        listado = self.client.get("/api/v1/comercial/pedidos/", params)
        resumen = self.client.get("/api/v1/comercial/pedidos/resumen/", params)

        self.assertEqual(listado.status_code, 200)
        self.assertEqual(listado.data["count"], 1)
        self.assertEqual(listado.data["results"][0]["numero"], "PED-FILTRAR")
        self.assertEqual(resumen.data["pedidos_registrados"], 1)
        self.assertEqual(resumen.data["por_moneda"]["BOB"]["valor_comprometido"], "75.00")
