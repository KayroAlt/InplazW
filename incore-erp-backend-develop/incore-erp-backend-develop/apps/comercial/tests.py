from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comercial.models import (
    CuentaComercial,
    Cotizacion,
    CotizacionDetalle,
    CotizacionVersion,
    EspecificacionBolsaSolicitada,
    EspecificacionBolsaSolicitadaVersion,
    EspecificacionProductoSolicitado,
    SolicitudComercial,
)
from apps.productos.models import (
    EspecificacionBobina,
    EspecificacionBolsa,
    Producto,
    ProductoCategoria,
    ProductoVersion,
)


class SolicitudComercialDetalleApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="detalle-api-test",
            email="detalle-api-test@example.test",
            password="test-password",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.categoria_bolsa = ProductoCategoria.objects.create(
            nombre="Bolsa API test",
        )
        self.categoria_bobina = ProductoCategoria.objects.create(
            nombre="Bobina API test",
        )

    def crear_solicitud(self, descripcion):
        cuenta = CuentaComercial.objects.create(
            usuario=self.user,
            razon_social="Cuenta API test",
            tipo_persona=CuentaComercial.TipoPersona.JURIDICA,
            codigo_cliente=900001,
            fecha_alta=timezone.now(),
        )
        return SolicitudComercial.objects.create(
            cuenta_comercial=cuenta,
            usuario=self.user,
            fecha=timezone.now(),
            descripcion=descripcion,
            prioridad=SolicitudComercial.Prioridad.NORMAL,
            estado=SolicitudComercial.Estado.RECIBIDA,
        )

    def crear_producto_version(self, categoria, codigo, nombre):
        producto = Producto.objects.create(
            categoria=categoria,
            codigo=codigo,
            nombre=nombre,
            unidad_medida=Producto.UnidadMedida.UNIDAD,
            estado="activo",
        )
        return ProductoVersion.objects.create(
            producto=producto,
            material="PEBD",
            capas="monocapa",
            numero_version=1,
        )

    def crear_cotizacion_con_detalle(self, solicitud, producto_version):
        cotizacion = Cotizacion.objects.create(
            solicitud_comercial=solicitud,
            numero=f"TEST-{solicitud.id}",
            fecha_emision=timezone.now(),
            estado=Cotizacion.Estado.BORRADOR,
        )
        version = CotizacionVersion.objects.create(
            cotizacion=cotizacion,
            version=1,
            estado=CotizacionVersion.Estado.BORRADOR,
        )
        return CotizacionDetalle.objects.create(
            cotizacion_version=version,
            producto_version=producto_version,
            cantidad=Decimal("100"),
            precio_lista=Decimal("2.00"),
            precio_unitario=Decimal("2.00"),
            precio_total=Decimal("200.00"),
        )

    def obtener_detalle(self, solicitud):
        return self.client.get(
            f"/api/v1/comercial/solicitudes/{solicitud.id}/detalle/"
        )

    def crear_especificacion_bolsa_solicitada(self, solicitud):
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=solicitud,
            categoria_producto=self.categoria_bolsa,
            material="PEBD",
        )
        bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=Decimal("999"),
            ancho_desdoblado=Decimal("50"),
            largo_doblado=Decimal("60"),
            largo_desdoblado=Decimal("60"),
            fuelle=True,
            fuelle_izquierdo=Decimal("5"),
            fuelle_derecho=Decimal("8"),
            tipo_sello="fondo",
        )
        return especificacion, bolsa

    def test_especificacion_solicitada_calcula_ancho_al_guardar(self):
        solicitud = self.crear_solicitud("Bolsa con fuelles asimétricos")
        _especificacion, bolsa = self.crear_especificacion_bolsa_solicitada(solicitud)
        self.assertEqual(bolsa.ancho_doblado, Decimal("37"))

        bolsa.fuelle_derecho = Decimal("3")
        bolsa.save(update_fields=["fuelle_derecho"])
        bolsa.refresh_from_db()
        self.assertEqual(bolsa.ancho_doblado, Decimal("42"))

    def test_version_nueva_y_copia_a_catalogo_conservan_ancho_calculado(self):
        from apps.comercial.services.especificacion_service import crear_version_especificacion
        from apps.productos.services.producto_creation_service import crear_producto_desde_especificacion

        solicitud = self.crear_solicitud("Versionar y catalogar bolsa")
        especificacion, _bolsa = self.crear_especificacion_bolsa_solicitada(solicitud)
        resultado = crear_version_especificacion(
            solicitud_id=solicitud.id,
            especificacion_producto_solicitado_id=especificacion.id,
            usuario=self.user,
            motivo_cambio="Actualizar fuelles",
            datos_nuevos={"especificacion_bolsa": {
                "ancho_desdoblado": "40",
                "fuelle_izquierdo": "4",
                "fuelle_derecho": "6",
            }},
        )
        self.assertTrue(resultado["exito"])
        version_bolsa = EspecificacionBolsaSolicitadaVersion.objects.get(
            especificacion_producto_version_id=resultado["version_id"]
        )
        self.assertEqual(version_bolsa.ancho_doblado, Decimal("30"))

        creado = crear_producto_desde_especificacion(especificacion.id, self.user)
        self.assertTrue(creado["exito"])
        bolsa_catalogo = EspecificacionBolsa.objects.get(
            producto_version_id=creado["producto_version_id"]
        )
        self.assertEqual(bolsa_catalogo.ancho_doblado, Decimal("30"))

    def test_producto_nuevo_conserva_especificaciones_solicitadas(self):
        solicitud = self.crear_solicitud("Producto nuevo API test")
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=solicitud,
            categoria_producto=self.categoria_bolsa,
            material=EspecificacionProductoSolicitado.Material.PEBD,
        )
        bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=Decimal("35"),
            largo_doblado=Decimal("60"),
            tipo_sello="fondo",
        )

        response = self.obtener_detalle(solicitud)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["especificacionProducto"]["id"], especificacion.id)
        self.assertEqual(response.data["especificacionBolsa"]["id"], bolsa.id)
        self.assertIsNone(response.data["especificacionBobina"])
        self.assertEqual(response.data["productosCotizados"], [])

    def test_producto_existente_bolsa_devuelve_datos_reales_del_catalogo(self):
        solicitud = self.crear_solicitud("Cotización de bolsa existente")
        version = self.crear_producto_version(
            self.categoria_bolsa,
            "BOL-API-TEST",
            "Bolsa API",
        )
        bolsa = EspecificacionBolsa.objects.create(
            producto_version=version,
            ancho_doblado=Decimal("35"),
            ancho_desdoblado=Decimal("50"),
            largo_doblado=Decimal("60"),
            largo_desdoblado=Decimal("60"),
            fuelle=True,
            tipo_troquel="camiseta",
            tipo_sello="fondo",
        )
        detalle = self.crear_cotizacion_con_detalle(solicitud, version)

        response = self.obtener_detalle(solicitud)

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["especificacionProducto"])
        self.assertIsNone(response.data["especificacionBolsa"])
        self.assertIsNone(response.data["especificacionBobina"])
        self.assertEqual(len(response.data["productosCotizados"]), 1)
        cotizado = response.data["productosCotizados"][0]
        self.assertEqual(cotizado["cotizacionDetalle"]["id"], detalle.id)
        self.assertEqual(cotizado["productoVersion"]["id"], version.id)
        self.assertEqual(cotizado["producto"]["codigo"], "BOL-API-TEST")
        self.assertEqual(cotizado["categoria"]["nombre"], "Bolsa API test")
        self.assertEqual(cotizado["especificacionBolsa"]["id"], bolsa.id)
        self.assertEqual(
            cotizado["especificacionBolsa"]["ancho_desdoblado"],
            "50.00",
        )
        self.assertIsNone(cotizado["especificacionBobina"])

    def test_producto_existente_bobina_devuelve_datos_reales_del_catalogo(self):
        solicitud = self.crear_solicitud("Cotización de bobina existente")
        version = self.crear_producto_version(
            self.categoria_bobina,
            "BOB-API-TEST",
            "Bobina API",
        )
        bobina = EspecificacionBobina.objects.create(
            producto_version=version,
            ancho=Decimal("100"),
            diametro=Decimal("40"),
        )
        self.crear_cotizacion_con_detalle(solicitud, version)

        response = self.obtener_detalle(solicitud)

        self.assertEqual(response.status_code, 200)
        cotizado = response.data["productosCotizados"][0]
        self.assertEqual(cotizado["productoVersion"]["id"], version.id)
        self.assertEqual(cotizado["producto"]["codigo"], "BOB-API-TEST")
        self.assertEqual(cotizado["especificacionBobina"]["id"], bobina.id)
        self.assertEqual(cotizado["especificacionBobina"]["ancho"], "100.00")
        self.assertIsNone(cotizado["especificacionBolsa"])

    def test_solicitud_sin_producto_cotizado_devuelve_lista_vacia(self):
        solicitud = self.crear_solicitud("Solicitud sin cotización")

        response = self.obtener_detalle(solicitud)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["productosCotizados"], [])
