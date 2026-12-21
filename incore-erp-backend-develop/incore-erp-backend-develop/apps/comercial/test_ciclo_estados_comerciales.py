from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comercial.models import (
    Comunicacion,
    CuentaComercial,
    Cotizacion,
    CotizacionDetalle,
    CotizacionVersion,
    SolicitudComercial,
)
from apps.comercial.services.cotizacion_service import (
    aceptar_cotizacion,
    crear_version_cotizacion,
    enviar_cotizacion,
    rechazar_cotizacion,
    sincronizar_ofertas_vencidas,
)
from apps.productos.models import Producto, ProductoCategoria, ProductoVersion


class CicloEstadosComercialesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="ciclo-comercial",
            email="ciclo-comercial@example.test",
            password="test-password",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.cuenta = CuentaComercial.objects.create(
            usuario=self.user,
            razon_social="Cliente ciclo comercial",
            tipo_persona=CuentaComercial.TipoPersona.JURIDICA,
            codigo_cliente=990001,
            fecha_alta=timezone.now(),
        )
        self.solicitud = SolicitudComercial.objects.create(
            cuenta_comercial=self.cuenta,
            usuario=self.user,
            fecha=timezone.now(),
            descripcion="Oferta ciclo comercial",
            prioridad=SolicitudComercial.Prioridad.NORMAL,
            estado=SolicitudComercial.Estado.EN_NEGOCIACION,
        )
        self.cotizacion = Cotizacion.objects.create(
            solicitud_comercial=self.solicitud,
            numero="CICLO-990001",
            fecha_emision=timezone.now(),
            estado=Cotizacion.Estado.ACTIVA,
        )
        self.categoria = ProductoCategoria.objects.create(nombre="Ciclo comercial")
        self.producto = Producto.objects.create(
            categoria=self.categoria,
            codigo="CICLO-990001",
            nombre="Producto de prueba",
            unidad_medida=Producto.UnidadMedida.UNIDAD,
            estado="activo",
        )
        self.producto_version = ProductoVersion.objects.create(
            producto=self.producto,
            material="PEBD",
            capas="monocapa",
            numero_version=1,
        )
        self.version = self.crear_version(1, CotizacionVersion.Estado.BORRADOR, con_detalle=True)

    def crear_version(self, numero, estado, con_detalle=False):
        version = CotizacionVersion.objects.create(
            cotizacion=self.cotizacion,
            version=numero,
            moneda=CotizacionVersion.Moneda.BOB,
            precio_total=Decimal("200.00"),
            estado=estado,
        )
        if con_detalle:
            CotizacionDetalle.objects.create(
                cotizacion_version=version,
                producto_version=self.producto_version,
                cantidad=Decimal("100"),
                precio_lista=Decimal("2.00"),
                precio_unitario=Decimal("2.00"),
                precio_total=Decimal("200.00"),
            )
        return version

    def registrar_evento(self, version, evento, fecha=None, direccion=None):
        comunicacion = Comunicacion.objects.create(
            solicitud_comercial=self.solicitud,
            cotizacion_version=version,
            evento_oferta=evento,
            usuario=self.user,
            tipo=Comunicacion.Tipo.OTRO,
            medio=Comunicacion.Medio.OTRO,
            direccion=direccion or Comunicacion.Direccion.SALIENTE,
            contenido="Evento comercial de prueba",
        )
        if fecha:
            Comunicacion.objects.filter(pk=comunicacion.pk).update(created_at=fecha)
        return comunicacion

    def test_endpoint_envio_actualiza_solicitud_y_conserva_historial(self):
        self.version.estado = CotizacionVersion.Estado.ENVIADA
        self.version.save(update_fields=["estado", "updated_at"])
        self.registrar_evento(self.version, Comunicacion.EventoOferta.ENVIO)
        self.solicitud.estado = SolicitudComercial.Estado.ESPERANDO_RESPUESTA
        self.solicitud.save(update_fields=["estado", "updated_at"])

        with patch(
            "apps.comercial.services.revision_tecnica_service.validar_nueva_version_cotizacion",
            return_value={"exito": True},
        ):
            creada = crear_version_cotizacion(self.cotizacion.id, self.user)

        version_nueva = CotizacionVersion.objects.get(pk=creada["cotizacion_version"])
        self.assertEqual(version_nueva.estado, CotizacionVersion.Estado.BORRADOR)
        self.assertEqual(version_nueva.detalles.count(), 1)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.EN_NEGOCIACION)
        self.assertEqual(
            self.version.comunicaciones.filter(evento_oferta=Comunicacion.EventoOferta.ENVIO).count(),
            1,
        )
        self.assertEqual(version_nueva.comunicaciones.count(), 0)

        response = self.client.post(
            f"/api/v1/comercial/cotizaciones-versiones/{version_nueva.id}/enviar/"
        )
        self.assertEqual(response.status_code, 200, response.data)
        version_nueva.refresh_from_db()
        self.solicitud.refresh_from_db()
        self.assertEqual(version_nueva.estado, CotizacionVersion.Estado.ENVIADA)
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.ESPERANDO_RESPUESTA)
        self.assertEqual(
            Comunicacion.objects.filter(
                cotizacion_version__cotizacion=self.cotizacion,
                evento_oferta=Comunicacion.EventoOferta.ENVIO,
            ).count(),
            2,
        )

    def test_envio_de_servicio_mantiene_estados_terminales(self):
        self.solicitud.estado = SolicitudComercial.Estado.CONFIRMADA
        self.solicitud.save(update_fields=["estado", "updated_at"])

        resultado = enviar_cotizacion(self.version.id, self.user)

        self.assertTrue(resultado["exito"])
        self.version.refresh_from_db()
        self.solicitud.refresh_from_db()
        self.assertEqual(self.version.estado, CotizacionVersion.Estado.ENVIADA)
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.CONFIRMADA)

    def test_registro_de_comunicacion_de_envio_usa_transicion_central(self):
        response = self.client.post(
            "/api/v1/comercial/comunicaciones/",
            {
                "solicitud_comercial": self.solicitud.id,
                "cotizacion_version_id": self.version.id,
                "tipo": Comunicacion.Tipo.CORREO,
                "medio": Comunicacion.Medio.EMAIL,
                "direccion": Comunicacion.Direccion.SALIENTE,
                "contenido": "Oferta enviada al cliente.",
                "accion_cotizacion": "enviar",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.version.refresh_from_db()
        self.solicitud.refresh_from_db()
        self.assertEqual(self.version.estado, CotizacionVersion.Estado.ENVIADA)
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.ESPERANDO_RESPUESTA)
        self.assertEqual(response.data["evento_oferta"], Comunicacion.EventoOferta.ENVIO)

    def test_comunicacion_informativa_no_cambia_estado_y_negociacion_si(self):
        self.solicitud.estado = SolicitudComercial.Estado.ESPERANDO_RESPUESTA
        self.solicitud.save(update_fields=["estado", "updated_at"])
        base = {
            "solicitud_comercial": self.solicitud.id,
            "cotizacion_version_id": self.version.id,
            "tipo": Comunicacion.Tipo.LLAMADA,
            "medio": Comunicacion.Medio.TELEFONO,
            "direccion": Comunicacion.Direccion.ENTRANTE,
            "contenido": "El cliente llamó.",
        }

        informativa = self.client.post(
            "/api/v1/comercial/comunicaciones/",
            {**base, "accion_cotizacion": "ninguna"},
            format="json",
        )
        self.assertEqual(informativa.status_code, 201, informativa.data)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.ESPERANDO_RESPUESTA)
        self.assertEqual(informativa.data["evento_oferta"], "")

        negociacion = self.client.post(
            "/api/v1/comercial/comunicaciones/",
            {**base, "contenido": "El cliente solicita revisar el precio.", "accion_cotizacion": "negociar"},
            format="json",
        )
        self.assertEqual(negociacion.status_code, 201, negociacion.data)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.EN_NEGOCIACION)
        self.assertEqual(negociacion.data["evento_oferta"], Comunicacion.EventoOferta.NEGOCIACION)

    def test_negociacion_requiere_comunicacion_entrante_y_no_reabre_terminal(self):
        response = self.client.post(
            "/api/v1/comercial/comunicaciones/",
            {
                "solicitud_comercial": self.solicitud.id,
                "cotizacion_version_id": self.version.id,
                "tipo": Comunicacion.Tipo.LLAMADA,
                "medio": Comunicacion.Medio.TELEFONO,
                "direccion": Comunicacion.Direccion.SALIENTE,
                "contenido": "Intento de llamada saliente.",
                "accion_cotizacion": "negociar",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

        self.solicitud.estado = SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA
        self.solicitud.save(update_fields=["estado", "updated_at"])
        response = self.client.post(
            "/api/v1/comercial/comunicaciones/",
            {
                "solicitud_comercial": self.solicitud.id,
                "cotizacion_version_id": self.version.id,
                "tipo": Comunicacion.Tipo.LLAMADA,
                "medio": Comunicacion.Medio.TELEFONO,
                "direccion": Comunicacion.Direccion.ENTRANTE,
                "contenido": "Respuesta tardía.",
                "accion_cotizacion": "negociar",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA)

    def test_negociacion_detiene_cierre_y_nuevo_envio_reinicia_plazo(self):
        ahora = timezone.now()
        self.version.estado = CotizacionVersion.Estado.ENVIADA
        self.version.save(update_fields=["estado", "updated_at"])
        self.registrar_evento(self.version, Comunicacion.EventoOferta.ENVIO, ahora - timedelta(days=5))
        self.solicitud.estado = SolicitudComercial.Estado.ESPERANDO_RESPUESTA
        self.solicitud.save(update_fields=["estado", "updated_at"])
        response = self.client.post(
            "/api/v1/comercial/comunicaciones/",
            {
                "solicitud_comercial": self.solicitud.id,
                "cotizacion_version_id": self.version.id,
                "tipo": Comunicacion.Tipo.CORREO,
                "medio": Comunicacion.Medio.EMAIL,
                "direccion": Comunicacion.Direccion.ENTRANTE,
                "contenido": "Solicita una revisión de la oferta.",
                "accion_cotizacion": "negociar",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(sincronizar_ofertas_vencidas(), 0)
        self.cotizacion.refresh_from_db()
        self.assertEqual(self.cotizacion.estado, Cotizacion.Estado.ACTIVA)

        with patch(
            "apps.comercial.services.revision_tecnica_service.validar_nueva_version_cotizacion",
            return_value={"exito": True},
        ):
            creada = crear_version_cotizacion(self.cotizacion.id, self.user)
        version_nueva = CotizacionVersion.objects.get(pk=creada["cotizacion_version"])
        self.assertEqual(version_nueva.estado, CotizacionVersion.Estado.BORRADOR)
        response = self.client.post(
            f"/api/v1/comercial/cotizaciones-versiones/{version_nueva.id}/enviar/"
        )
        self.assertEqual(response.status_code, 200, response.data)
        envio_nuevo = Comunicacion.objects.get(
            cotizacion_version=version_nueva,
            evento_oferta=Comunicacion.EventoOferta.ENVIO,
        )
        Comunicacion.objects.filter(pk=envio_nuevo.pk).update(created_at=ahora - timedelta(days=2))
        self.assertEqual(sincronizar_ofertas_vencidas(), 0)
        Comunicacion.objects.filter(pk=envio_nuevo.pk).update(created_at=ahora - timedelta(days=4))
        self.assertEqual(sincronizar_ofertas_vencidas(), 1)
        self.solicitud.refresh_from_db()
        self.cotizacion.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA)
        self.assertEqual(self.cotizacion.estado, Cotizacion.Estado.CERRADA)

    def test_rechazo_vigente_y_historico_conservan_reglas(self):
        self.version.estado = CotizacionVersion.Estado.ENVIADA
        self.version.save(update_fields=["estado", "updated_at"])
        version_historica = self.version
        version_vigente = self.crear_version(2, CotizacionVersion.Estado.ENVIADA)
        self.solicitud.estado = SolicitudComercial.Estado.EN_NEGOCIACION
        self.solicitud.save(update_fields=["estado", "updated_at"])

        rechazar_cotizacion(version_historica.id, self.user, motivo_rechazo="precio")
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.EN_NEGOCIACION)
        self.assertEqual(self.cotizacion.estado, Cotizacion.Estado.ACTIVA)

        rechazar_cotizacion(version_vigente.id, self.user, motivo_rechazo="precio")
        self.solicitud.refresh_from_db()
        self.cotizacion.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.RECHAZADA)
        self.assertEqual(self.cotizacion.estado, Cotizacion.Estado.CERRADA)

    def test_aceptacion_conserva_pedido_y_estado_confirmado(self):
        self.version.estado = CotizacionVersion.Estado.ENVIADA
        self.version.save(update_fields=["estado", "updated_at"])

        with patch(
            "apps.comercial.services.cotizacion_service.crear_detalles_pedido_desde_cotizacion",
            return_value={"detalles_creados": 1, "productos_creados": []},
        ):
            resultado = aceptar_cotizacion(self.version.id, self.user)

        self.assertTrue(resultado["exito"], resultado)
        self.assertTrue(resultado["pedido"])
        self.solicitud.refresh_from_db()
        self.version.refresh_from_db()
        self.assertEqual(self.solicitud.estado, SolicitudComercial.Estado.CONFIRMADA)
        self.assertEqual(self.version.estado, CotizacionVersion.Estado.ACEPTADA)

