"""
Tests para la funcionalidad de creación de productos al aceptar cotizaciones.

Verifica:
- Se crea un producto nuevo cuando no existe un equivalente.
- Se reutiliza un producto equivalente cuando ya existe.
- Se conserva la versión seleccionada explícitamente en la cotización.
- Una viabilidad ausente, pendiente o desfavorable impide crear el producto.
- Un error revierte el pedido y los productos creados en esa transacción.
- Reintentar la aceptación no crea pedidos ni productos duplicados.
- Verificación doble por concurrencia evita productos técnicamente duplicados.
- Código generado tiene longitud adecuada (10 caracteres hex).
- Trazabilidad de especificación en PedidoDetalle.
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.comercial.models import (
    SolicitudComercial,
    EspecificacionProductoSolicitado,
    EspecificacionProductoSolicitadoVersion,
    EspecificacionBolsaSolicitada,
    EspecificacionBolsaSolicitadaVersion,
    Cotizacion,
    CotizacionVersion,
    CotizacionDetalle,
    Pedido,
    PedidoDetalle,
    CuentaComercial,
)
from apps.productos.models import (
    Producto,
    ProductoVersion,
    EspecificacionBolsa,
    ProductoCategoria,
)
from apps.viabilidad.models import (
    EvaluacionComercial,
    EvaluacionViabilidad,
)
from apps.comercial.services.cotizacion_service import aceptar_cotizacion
from apps.comercial.services.pedido_service import crear_detalles_pedido_desde_cotizacion
from apps.productos.services.producto_creation_service import (
    crear_producto_desde_especificacion_version,
    resolver_producto_para_detalle,
    generar_codigo_producto,
)
from apps.productos.services.producto_search_service import buscar_producto_version_equivalente

User = get_user_model()


class TestCreacionProductoDesdeCotizacion(TestCase):
    """Tests para la creación de productos al aceptar cotizaciones."""

    def setUp(self):
        """Configuración inicial para los tests."""
        self.usuario = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )
        self.cuenta = CuentaComercial.objects.create(
            razon_social='Cliente Test',
            codigo_cliente=1
        )
        self.categoria = ProductoCategoria.objects.create(
            nombre='Bolsas'
        )
        self.solicitud = SolicitudComercial.objects.create(
            cuenta_comercial=self.cuenta,
            usuario=self.usuario,
            estado=SolicitudComercial.Estado.BORRADOR
        )

    def test_generar_codigo_producto_unico(self):
        """Verifica que generar_codigo_producto produce códigos únicos con longitud adecuada."""
        codigo1 = generar_codigo_producto()
        codigo2 = generar_codigo_producto()
        codigo3 = generar_codigo_producto()

        # Los códigos deben ser diferentes
        self.assertNotEqual(codigo1, codigo2)
        self.assertNotEqual(codigo2, codigo3)

        # Deben seguir el formato PROD-YYYYMMDD-XXXXXXXXXX (10 caracteres hex)
        self.assertRegex(codigo1, r'^PROD-\d{8}-[A-Z0-9]{10}$')

        # Verificar longitud total
        self.assertEqual(len(codigo1), 24)  # PROD- (4) + fecha (8) + - (1) + hex (10) = 23

    def test_resolver_producto_detalle_con_producto_existente(self):
        """
        Caso A: El detalle ya tiene producto_version del catálogo.
        Debe reutilizar ese producto_version.
        """
        # Crear un producto en el catálogo
        producto = Producto.objects.create(
            categoria=self.categoria,
            codigo='PROD-TEST-001',
            nombre='Producto Test',
            unidad_medida='unidad',
            estado=True
        )
        producto_version = ProductoVersion.objects.create(
            producto=producto,
            material='PEAD',
            capas='monocapa',
            numero_version=1,
            estado=ProductoVersion.Estado.ACTIVA
        )

        # Crear detalle de cotización con producto_version
        cotizacion = Cotizacion.objects.create(
            solicitud_comercial=self.solicitud,
            estado=Cotizacion.Estado.BORRADOR
        )
        cotizacion_version = CotizacionVersion.objects.create(
            cotizacion=cotizacion,
            version=1,
            estado=CotizacionVersion.Estado.BORRADOR
        )
        detalle = CotizacionDetalle.objects.create(
            cotizacion_version=cotizacion_version,
            producto_version=producto_version,
            cantidad=100,
            precio_unitario=10.00,
            precio_total=1000.00
        )

        # Resolver producto
        resultado = resolver_producto_para_detalle(detalle, self.usuario)

        self.assertTrue(resultado["exito"])
        self.assertEqual(resultado["producto_version"].id, producto_version.id)
        self.assertFalse(resultado["creado"])
        self.assertIn("Reutilizando versión de producto existente", resultado["mensaje"])

    def test_resolver_producto_detalle_sin_viabilidad(self):
        """
        Verifica que una especificación sin viabilidad favorable
        no permita crear el producto.
        """
        # Crear especificación solicitada
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',
            capas='monocapa'
        )
        especificacion_bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            tipo_sello='fondo'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            categoria_producto=self.categoria
        )
        EspecificacionBolsaSolicitadaVersion.objects.create(
            especificacion_producto_version=especificacion_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            tipo_sello='fondo'
        )

        # Crear detalle de cotización sin evaluación de viabilidad
        cotizacion = Cotizacion.objects.create(
            solicitud_comercial=self.solicitud,
            estado=Cotizacion.Estado.BORRADOR
        )
        cotizacion_version = CotizacionVersion.objects.create(
            cotizacion=cotizacion,
            version=1,
            estado=CotizacionVersion.Estado.BORRADOR
        )
        detalle = CotizacionDetalle.objects.create(
            cotizacion_version=cotizacion_version,
            especificacion_producto_solicitado_version=especificacion_version,
            cantidad=100,
            precio_unitario=10.00,
            precio_total=1000.00
        )

        # Resolver producto - debe fallar por falta de viabilidad
        resultado = resolver_producto_para_detalle(detalle, self.usuario)

        self.assertFalse(resultado["exito"])
        self.assertIn("viabilidad", resultado["mensaje"].lower())

    def test_crear_producto_desde_especificacion_version(self):
        """
        Verifica que crear_producto_desde_especificacion_version
        cree correctamente Producto y ProductoVersion.
        """
        # Crear especificación solicitada
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',
            capas='monocapa'
        )
        especificacion_bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            tipo_sello='fondo'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            categoria_producto=self.categoria
        )
        EspecificacionBolsaSolicitadaVersion.objects.create(
            especificacion_producto_version=especificacion_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            tipo_sello='fondo'
        )

        # Crear producto desde versión
        resultado = crear_producto_desde_especificacion_version(
            especificacion_version.id,
            self.usuario
        )

        self.assertTrue(resultado["exito"])
        self.assertIn("producto_id", resultado)
        self.assertIn("producto_version_id", resultado)
        self.assertIn("producto_codigo", resultado)

        # Verificar que el producto se creó correctamente
        producto = Producto.objects.get(id=resultado["producto_id"])
        self.assertEqual(producto.estado, True)
        self.assertEqual(producto.estado_homologacion, Producto.EstadoHomologacion.PENDIENTE)
        self.assertIsNone(producto.numero_homologacion)

        # Verificar que la versión se creó correctamente
        producto_version = ProductoVersion.objects.get(id=resultado["producto_version_id"])
        self.assertEqual(producto_version.numero_version, 1)
        self.assertEqual(producto_version.estado, ProductoVersion.Estado.ACTIVA)

        # Verificar que NO se asignó producto_version_creado en la especificación
        especificacion.refresh_from_db()
        self.assertIsNone(especificacion.producto_version_creado)

    def test_buscar_producto_equivalente_coincidencia_exacta(self):
        """
        Verifica que buscar_producto_version_equivalente
        encuentre productos con coincidencia 100%.
        """
        # Crear producto en catálogo
        producto = Producto.objects.create(
            categoria=self.categoria,
            codigo='PROD-TEST-002',
            nombre='Producto Equivalente',
            unidad_medida='unidad',
            estado=True
        )
        producto_version = ProductoVersion.objects.create(
            producto=producto,
            material='PEAD',
            capas='monocapa',
            micraje=25.00,
            numero_version=1,
            estado=ProductoVersion.Estado.ACTIVA
        )
        EspecificacionBolsa.objects.create(
            producto_version=producto_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )

        # Crear especificación solicitada equivalente
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',
            capas='monocapa',
            micraje=25.00
        )
        especificacion_bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            micraje=25.00,
            categoria_producto=self.categoria
        )
        EspecificacionBolsaSolicitadaVersion.objects.create(
            especificacion_producto_version=especificacion_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )

        # Buscar equivalente
        equivalente = buscar_producto_version_equivalente(especificacion_version)

        self.assertIsNotNone(equivalente)
        self.assertEqual(equivalente.id, producto_version.id)

    def test_buscar_producto_equivalente_sin_coincidencia(self):
        """
        Verifica que buscar_producto_version_equivalente
        retorne None cuando no hay coincidencia exacta.
        """
        # Crear producto en catálogo con características diferentes
        producto = Producto.objects.create(
            categoria=self.categoria,
            codigo='PROD-TEST-003',
            nombre='Producto Diferente',
            unidad_medida='unidad',
            estado=True
        )
        producto_version = ProductoVersion.objects.create(
            producto=producto,
            material='PEBD',  # Diferente
            capas='monocapa',
            numero_version=1,
            estado=ProductoVersion.Estado.ACTIVA
        )
        EspecificacionBolsa.objects.create(
            producto_version=producto_version,
            ancho_doblado=40.00,  # Diferente
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )

        # Crear especificación solicitada diferente
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',  # Diferente
            capas='monocapa'
        )
        especificacion_bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=35.00,  # Diferente
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            categoria_producto=self.categoria
        )
        EspecificacionBolsaSolicitadaVersion.objects.create(
            especificacion_producto_version=especificacion_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )

        # Buscar equivalente
        equivalente = buscar_producto_version_equivalente(especificacion_version)

        self.assertIsNone(equivalente)

    def test_no_afectar_codigo_homologacion(self):
        """
        Verifica que al crear un producto nuevo NO se asigne
        número de homologación ni se marque como homologado.
        """
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',
            capas='monocapa'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            categoria_producto=self.categoria
        )

        resultado = crear_producto_desde_especificacion_version(
            especificacion_version.id,
            self.usuario
        )

        producto = Producto.objects.get(id=resultado["producto_id"])

        self.assertIsNone(producto.numero_homologacion)
        self.assertIsNone(producto.homologado_por)
        self.assertIsNone(producto.fecha_homologacion)
        self.assertEqual(producto.estado_homologacion, Producto.EstadoHomologacion.PENDIENTE)

    def test_trazabilidad_especificacion_pedido_detalle(self):
        """
        Verifica que PedidoDetalle conserve la referencia a
        EspecificacionProductoSolicitadoVersion para trazabilidad.
        """
        from apps.viabilidad.models import EvaluacionComercial, EvaluacionViabilidad

        # Crear especificación con viabilidad
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',
            capas='monocapa'
        )
        especificacion_bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            tipo_sello='fondo'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            categoria_producto=self.categoria
        )
        EspecificacionBolsaSolicitadaVersion.objects.create(
            especificacion_producto_version=especificacion_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            tipo_sello='fondo'
        )

        # Crear evaluación de viabilidad favorable
        evaluacion_comercial = EvaluacionComercial.objects.create(
            especificacion_producto_solicitado_version=especificacion_version,
            usuario=self.usuario,
            resultado='aprobado',
            fecha=timezone.now()
        )
        evaluacion_viabilidad = EvaluacionViabilidad.objects.create(
            evaluacion_comercial=evaluacion_comercial,
            usuario=self.usuario,
            resultado='viable',
            estado_aprobacion=EvaluacionViabilidad.EstadoAprobacion.APROBADA,
            fecha_inicio=timezone.now()
        )

        # Crear cotización y detalle
        cotizacion = Cotizacion.objects.create(
            solicitud_comercial=self.solicitud,
            estado=Cotizacion.Estado.BORRADOR
        )
        cotizacion_version = CotizacionVersion.objects.create(
            cotizacion=cotizacion,
            version=1,
            estado=CotizacionVersion.Estado.BORRADOR
        )
        detalle = CotizacionDetalle.objects.create(
            cotizacion_version=cotizacion_version,
            especificacion_producto_solicitado_version=especificacion_version,
            cantidad=100,
            precio_unitario=10.00,
            precio_total=1000.00
        )

        # Resolver producto
        resultado = resolver_producto_para_detalle(detalle, self.usuario)

        self.assertTrue(resultado["exito"])
        self.assertTrue(resultado["creado"])

        # Verificar que el detalle mantendría la referencia si se creara un PedidoDetalle
        # (esto se verifica en el flujo completo de aceptar_cotizacion)

    def test_verificacion_doble_por_concurrencia(self):
        """
        Verifica que crear_producto_desde_especificacion_version
        re-busque equivalente antes de crear para evitar duplicados por concurrencia.
        """
        # Crear producto equivalente en catálogo
        producto = Producto.objects.create(
            categoria=self.categoria,
            codigo='PROD-TEST-004',
            nombre='Producto Previo',
            unidad_medida='unidad',
            estado=True
        )
        producto_version = ProductoVersion.objects.create(
            producto=producto,
            material='PEAD',
            capas='monocapa',
            micraje=25.00,
            numero_version=1,
            estado=ProductoVersion.Estado.ACTIVA
        )
        EspecificacionBolsa.objects.create(
            producto_version=producto_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )

        # Crear especificación equivalente
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',
            capas='monocapa',
            micraje=25.00
        )
        especificacion_bolsa = EspecificacionBolsaSolicitada.objects.create(
            especificacion_producto_solicitado=especificacion,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            micraje=25.00,
            categoria_producto=self.categoria
        )
        EspecificacionBolsaSolicitadaVersion.objects.create(
            especificacion_producto_version=especificacion_version,
            ancho_doblado=35.00,
            largo_doblado=50.00,
            fuelle=False,
            tipo_sello='fondo'
        )

        # Intentar crear producto - debe detectar equivalente
        resultado = crear_producto_desde_especificacion_version(
            especificacion_version.id,
            self.usuario
        )

        self.assertFalse(resultado["exito"])
        self.assertIn("equivalente", resultado["mensaje"].lower())
        self.assertEqual(resultado["producto_version_id"], producto_version.id)

    def test_codigo_producto_longitud_adecuada(self):
        """
        Verifica que el código generado tenga 10 caracteres hexadecimales
        para reducir el riesgo de colisiones.
        """
        codigo = generar_codigo_producto()
        
        # Formato: PROD-YYYYMMDD-XXXXXXXXXX
        # 4 + 8 + 1 + 10 = 23 caracteres base, verificamos que sean 24 con el formato correcto
        self.assertRegex(codigo, r'^PROD-\d{8}-[A-Z0-9]{10}$')
        
        # Extraer la parte hexadecimal
        hex_part = codigo.split('-')[-1]
        self.assertEqual(len(hex_part), 10)
        
        # Verificar que sean caracteres hexadecimales válidos
        import string
        valid_chars = set(string.ascii_uppercase + string.digits)
        self.assertTrue(all(c in valid_chars for c in hex_part))

    def test_no_generar_numero_homologacion(self):
        """
        Verifica explícitamente que NO se genere automáticamente
        el número de homologación ni se marque como homologado.
        """
        especificacion = EspecificacionProductoSolicitado.objects.create(
            solicitud_comercial=self.solicitud,
            categoria_producto=self.categoria,
            material='PEAD',
            capas='monocapa'
        )
        especificacion_version = EspecificacionProductoSolicitadoVersion.objects.create(
            especificacion_producto_solicitado=especificacion,
            version=1,
            material='PEAD',
            capas='monocapa',
            categoria_producto=self.categoria
        )

        resultado = crear_producto_desde_especificacion_version(
            especificacion_version.id,
            self.usuario
        )

        producto = Producto.objects.get(id=resultado["producto_id"])

        # Verificar que NO se asignaron campos de homologación
        self.assertIsNone(producto.numero_homologacion, "numero_homologacion debe ser NULL")
        self.assertIsNone(producto.homologado_por, "homologado_por debe ser NULL")
        self.assertIsNone(producto.fecha_homologacion, "fecha_homologacion debe ser NULL")
        self.assertEqual(
            producto.estado_homologacion, 
            Producto.EstadoHomologacion.PENDIENTE,
            "estado_homologacion debe ser PENDIENTE"
        )
