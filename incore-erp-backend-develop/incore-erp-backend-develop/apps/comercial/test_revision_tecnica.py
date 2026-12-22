from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from apps.viabilidad.models import EvaluacionViabilidad
from rest_framework.exceptions import ValidationError as SerializerValidationError

from apps.comercial.models import (
    Comunicacion,
    CuentaComercial,
    Cotizacion,
    CotizacionVersion,
    Pedido,
    PedidoDetalle,
    PedidoVersionAceptada,
    RevisionTecnicaOferta,
    RevisionTecnicaProducto,
    SolicitudComercial,
)
from apps.comercial.serializers import CotizacionVersionSerializer
from apps.comercial.services.pedido_service import (
    confirmar_pedido,
    habilitar_pedido_produccion,
)
from apps.comercial.services.revision_tecnica_service import (
    crear_revision_tecnica,
    evaluar_producto_revision,
    registrar_version_aceptada,
    _tiene_produccion_activa,
)
from apps.notificacion.models import Notificacion
from apps.produccion.models import BorradorRevisionFabricacion, OrdenProduccion
from apps.produccion.services.lote_service import asegurar_lote_pedido_detalle
from apps.viabilidad.services.revision_comercial_service import revisar_orden_produccion_comercial
from apps.productos.models import Producto, ProductoCategoria, ProductoVersion


User = get_user_model()


class RevisionTecnicaServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="revision-comercial", email="revision-comercial@example.test", password="test"
        )
        self.ejecutivo = User.objects.create_user(
            username="revision-ejecutivo",
            email="revision-ejecutivo@example.test",
            password="test",
            first_name="Juan",
            last_name="Perez",
        )
        grupo_jefe, _ = Group.objects.get_or_create(name="Jefe de Producción")
        self.jefe = User.objects.create_user(
            username="revision-jefe", email="revision-jefe@example.test", password="test"
        )
        grupo_jefe.user_set.add(self.jefe)
        self.cuenta = CuentaComercial.objects.create(
            usuario=self.user,
            ejecutivo_asignado=self.ejecutivo,
            razon_social="Cliente revisión",
            nombre_comercial="Cliente revisión",
            alias="Revisión",
            tipo_persona=CuentaComercial.TipoPersona.JURIDICA,
            codigo_cliente=781001,
            fecha_alta=timezone.now(),
        )
        self.solicitud = SolicitudComercial.objects.create(
            cuenta_comercial=self.cuenta,
            usuario=self.user,
            fecha=timezone.now(),
            descripcion="Solicitud con productos múltiples",
            prioridad=SolicitudComercial.Prioridad.NORMAL,
            estado=SolicitudComercial.Estado.CONFIRMADA,
        )
        self.cotizacion = Cotizacion.objects.create(
            solicitud_comercial=self.solicitud,
            numero="COT-REV-1",
            fecha_emision=timezone.now(),
            estado=Cotizacion.Estado.ACTIVA,
        )
        self.version = CotizacionVersion.objects.create(
            cotizacion=self.cotizacion,
            version=1,
            moneda=CotizacionVersion.Moneda.BOB,
            precio_total=Decimal("100.00"),
            estado=CotizacionVersion.Estado.ACEPTADA,
        )
        self.pedido = Pedido.objects.create(
            cotizacion_version=self.version,
            cotizacion=self.cotizacion,
            cuenta_comercial=self.cuenta,
            numero="PED-REV-1",
            fecha_pedido=timezone.now(),
            estado=Pedido.Estado.BORRADOR,
            fecha_entrega_comprometida=timezone.now(),
            anticipo_recibido=Decimal("25.00"),
        )
        self.version_aceptada = PedidoVersionAceptada.objects.create(
            pedido=self.pedido,
            cotizacion_version=self.version,
            moneda=self.version.moneda,
            precio_total=self.version.precio_total,
        )
        categoria = ProductoCategoria.objects.create(nombre="Categoría revisión")
        
        self.productos = []

        for index in range(2):
            producto = Producto.objects.create(
                categoria=categoria,
                codigo=f"PROD-REV-{index}",
                nombre=f"Producto {index}",
                unidad_medida=Producto.UnidadMedida.UNIDAD,
            )

            version_producto = ProductoVersion.objects.create(
                producto=producto,
                material="PEBD",
                numero_version=1,
            )

            detalle = PedidoDetalle.objects.create(
                pedido=self.pedido,
                version_aceptada=self.version_aceptada,
                producto_version=version_producto,
                cantidad=Decimal("1"),
                precio_unitario=Decimal("50"),
                precio_total=Decimal("50"),
                fecha_entrega_comprometida=timezone.now(),
            )

            self.productos.append(detalle)

            EvaluacionViabilidad.objects.create(
                producto_version=version_producto,
                usuario=self.user,
                resultado="no_viable",
                fecha_inicio=timezone.now(),
            )


    def test_revision_aprueba_solo_despues_de_aprobar_todos_los_productos(self):
        revision = crear_revision_tecnica(self.version_aceptada)
        evaluaciones = list(revision.productos.order_by("id"))

        evaluar_producto_revision(evaluaciones[0].id, self.user, "aprobado")
        revision.refresh_from_db()
        self.assertEqual(revision.estado, RevisionTecnicaOferta.Estado.PENDIENTE)

        evaluar_producto_revision(evaluaciones[1].id, self.user, "aprobado")
        revision.refresh_from_db()
        for evaluacion in evaluaciones:
            evaluacion.refresh_from_db()
        self.assertEqual(revision.estado, RevisionTecnicaOferta.Estado.APROBADA)
        self.assertIsNotNone(revision.fecha_finalizacion)
        self.assertTrue(all(item.estado == RevisionTecnicaProducto.Estado.APROBADO for item in evaluaciones))

    @patch("apps.viabilidad.services.produccion_service.crear_orden_produccion_desde_pedido")
    def test_pedido_no_homologado_se_confirma_y_notifica_jefe_sin_crear_ot(self, crear_orden):
        # Los productos permanecen pendientes de homologación. Como su evaluación
        # es no viable, primero se aprueba su revisión técnica individual.
        revision = crear_revision_tecnica(self.version_aceptada)
        for evaluacion in revision.productos.all():
            evaluar_producto_revision(evaluacion.id, self.user, "aprobado")

        resultado = confirmar_pedido(self.pedido.id, self.ejecutivo)

        self.assertTrue(resultado["exito"], resultado)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.CONFIRMADO)
        self.assertEqual(self.pedido.aprobado_comercialmente_por, self.ejecutivo)
        self.assertTrue(resultado["notificacion_jefe_produccion_enviada"])
        self.assertFalse(resultado["notificacion_almacenes_enviada"])
        self.assertEqual(resultado["cantidad_ordenes_produccion"], 0)
        crear_orden.assert_not_called()
        detalles_con_lote = list(self.pedido.detalles.order_by("id"))
        self.assertTrue(all(detalle.lote for detalle in detalles_con_lote))
        self.assertEqual(
            len({detalle.numero_registro_lote for detalle in detalles_con_lote}),
            len(detalles_con_lote),
        )
        self.assertTrue(
            all(detalle.lote.startswith("JP REV-1 ") for detalle in detalles_con_lote)
        )
        self.assertTrue(Notificacion.objects.filter(
            usuario=self.jefe,
            tipo="pedido_listo_orden_trabajo",
            entidad_id=self.pedido.id,
        ).exists())

    @patch("apps.viabilidad.services.produccion_service.crear_orden_produccion_desde_pedido")
    def test_confirmar_pedido_no_depende_de_generar_ordenes_de_produccion(self, crear_orden):
        revision = crear_revision_tecnica(self.version_aceptada)
        for evaluacion in revision.productos.all():
            evaluar_producto_revision(evaluacion.id, self.user, "aprobado")

        resultado = confirmar_pedido(self.pedido.id, self.ejecutivo)

        self.assertTrue(resultado["exito"], resultado)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.CONFIRMADO)
        self.assertEqual(self.pedido.detalles.first().ordenes_produccion.count(), 0)
        crear_orden.assert_not_called()

    def test_producto_existente_sin_revision_nueva_recibe_lote_al_confirmar(self):
        EvaluacionViabilidad.objects.filter(
            producto_version__in=[detalle.producto_version for detalle in self.productos]
        ).update(resultado="viable")

        resultado = confirmar_pedido(self.pedido.id, self.ejecutivo)

        self.assertTrue(resultado["exito"], resultado)
        detalles = list(self.pedido.detalles.order_by("id"))
        for detalle in detalles:
            detalle.refresh_from_db()
        self.assertTrue(all(detalle.lote for detalle in detalles))
        self.assertEqual(
            len({detalle.numero_registro_lote for detalle in detalles}), len(detalles)
        )

    def test_lote_existente_en_borrador_se_adopta_sin_reservar_otro(self):
        detalle = self.productos[0]
        borrador = BorradorRevisionFabricacion.objects.create(
            pedido_detalle=detalle,
            numero_registro_lote=987654,
            lote="JP REV-1 987654",
            creado_por=self.user,
            actualizado_por=self.user,
        )

        with patch(
            "apps.produccion.services.lote_service.reservar_lote_ot"
        ) as reservar:
            numero_registro, lote = asegurar_lote_pedido_detalle(detalle)

        detalle.refresh_from_db()
        borrador.refresh_from_db()
        reservar.assert_not_called()
        self.assertEqual((numero_registro, lote), (987654, "JP REV-1 987654"))
        self.assertEqual(detalle.numero_registro_lote, borrador.numero_registro_lote)
        self.assertEqual(detalle.lote, borrador.lote)

    def test_lote_canonico_se_copia_a_un_borrador_nuevo(self):
        detalle = self.productos[0]
        detalle.numero_registro_lote = 987657
        detalle.lote = "JP REV-1 987657"
        detalle.save(update_fields=["numero_registro_lote", "lote", "updated_at"])
        borrador = BorradorRevisionFabricacion.objects.create(
            pedido_detalle=detalle,
            creado_por=self.user,
            actualizado_por=self.user,
        )

        asignacion = asegurar_lote_pedido_detalle(detalle)

        borrador.refresh_from_db()
        self.assertEqual(asignacion, (987657, "JP REV-1 987657"))
        self.assertEqual(borrador.numero_registro_lote, detalle.numero_registro_lote)
        self.assertEqual(borrador.lote, detalle.lote)

    def test_crear_ot_copia_el_lote_canonico_del_detalle(self):
        from apps.produccion.serializers import OrdenProduccionSerializer

        detalle = self.productos[0]
        detalle.numero_registro_lote = 987658
        detalle.lote = "JP REV-1 987658"
        detalle.save(update_fields=["numero_registro_lote", "lote", "updated_at"])
        evaluacion = EvaluacionViabilidad.objects.get(
            producto_version=detalle.producto_version
        )
        evaluacion.resultado = "viable"
        evaluacion.estado_aprobacion = EvaluacionViabilidad.EstadoAprobacion.APROBADA
        evaluacion.save(update_fields=["resultado", "estado_aprobacion", "updated_at"])
        ahora = timezone.now()
        serializer = OrdenProduccionSerializer(data={
            "pedido_detalle": detalle.pk,
            "evaluacion_viabilidad": evaluacion.pk,
            "numero": "OT-LOT-CANON-TEST",
            "cantidad_planificada": "1.00",
            "fecha_inicio_planificada": ahora.isoformat(),
            "fecha_fin_planificada": (ahora + timedelta(days=7)).isoformat(),
        })

        serializer.is_valid(raise_exception=True)
        orden = serializer.save()

        self.assertEqual(orden.numero_registro_lote, 987658)
        self.assertEqual(orden.lote, "JP REV-1 987658")

    def test_lote_canonico_se_transfiere_a_ot_existente_sin_reservar_otro(self):
        detalle = self.productos[0]
        detalle.numero_registro_lote = 987655
        detalle.lote = "JP REV-1 987655"
        detalle.save(update_fields=["numero_registro_lote", "lote", "updated_at"])
        ahora = timezone.now()
        orden = OrdenProduccion.objects.create(
            pedido_detalle=detalle,
            numero="OT-LOT-TRANSFER-1",
            cantidad_planificada=Decimal("1"),
            fecha_inicio_planificada=ahora,
            fecha_fin_planificada=ahora + timedelta(days=7),
        )

        with patch(
            "apps.produccion.services.lote_service.reservar_lote_ot"
        ) as reservar:
            asignacion = asegurar_lote_pedido_detalle(detalle)

        orden.refresh_from_db()
        reservar.assert_not_called()
        self.assertEqual(asignacion, (987655, "JP REV-1 987655"))
        self.assertEqual(orden.numero_registro_lote, 987655)
        self.assertEqual(orden.lote, "JP REV-1 987655")

    def test_ot_existente_y_borrador_vacio_se_sincronizan_al_canonico(self):
        detalle = self.productos[0]
        borrador = BorradorRevisionFabricacion.objects.create(
            pedido_detalle=detalle,
            creado_por=self.user,
            actualizado_por=self.user,
        )
        ahora = timezone.now()
        orden = OrdenProduccion.objects.create(
            pedido_detalle=detalle,
            numero="OT-LOT-ADOPT-1",
            numero_registro_lote=987656,
            lote="JP REV-1 987656",
            cantidad_planificada=Decimal("1"),
            fecha_inicio_planificada=ahora,
            fecha_fin_planificada=ahora + timedelta(days=7),
        )

        with patch(
            "apps.produccion.services.lote_service.reservar_lote_ot"
        ) as reservar:
            asignacion = asegurar_lote_pedido_detalle(detalle)

        detalle.refresh_from_db()
        borrador.refresh_from_db()
        orden.refresh_from_db()
        reservar.assert_not_called()
        self.assertEqual(asignacion, (987656, "JP REV-1 987656"))
        self.assertEqual(
            (detalle.numero_registro_lote, detalle.lote),
            (987656, "JP REV-1 987656"),
        )
        self.assertEqual(
            (borrador.numero_registro_lote, borrador.lote),
            (987656, "JP REV-1 987656"),
        )
        self.assertEqual(orden.numero_registro_lote, detalle.numero_registro_lote)

    def test_aceptacion_individual_de_ot_notifica_a_almacenes(self):
        grupo_almacenes, _ = Group.objects.get_or_create(name="Almacenes")
        usuario_almacen = User.objects.create_user(
            username="revision-almacen", email="revision-almacen@example.test", password="test"
        )
        grupo_almacenes.user_set.add(usuario_almacen)
        ahora = timezone.now()
        orden = OrdenProduccion.objects.create(
            pedido_detalle=self.productos[0],
            numero="OP-REV-COM-1",
            cantidad_planificada=Decimal("1"),
            fecha_inicio_planificada=ahora,
            fecha_fin_planificada=ahora + timedelta(days=7),
        )

        resultado = revisar_orden_produccion_comercial(orden.id, self.ejecutivo, "aceptar")

        self.assertTrue(resultado["exito"], resultado)
        orden.refresh_from_db()
        self.assertEqual(orden.estado_revision_comercial, OrdenProduccion.EstadoRevisionComercial.ACEPTADA)
        self.assertEqual(orden.revisada_comercialmente_por, self.ejecutivo)
        self.assertTrue(resultado["notificacion_almacenes_enviada"])
        self.assertTrue(Notificacion.objects.filter(
            usuario=usuario_almacen,
            tipo="orden_trabajo_lista_homologacion",
            entidad_id=orden.id,
        ).exists())

    def test_observacion_exige_texto_y_notifica_al_ejecutivo_asignado(self):
        revision = crear_revision_tecnica(self.version_aceptada)
        evaluacion = revision.productos.order_by("id").first()

        with self.assertRaises(ValidationError):
            evaluar_producto_revision(evaluacion.id, self.user, "observado", "   ")
        evaluar_producto_revision(evaluacion.id, self.user, "observado", "El sello requiere revisión.")

        revision.refresh_from_db()
        self.assertEqual(revision.estado, RevisionTecnicaOferta.Estado.OBSERVADA)
        self.assertEqual(evaluacion.__class__.objects.get(pk=evaluacion.pk).evaluador, self.user)
        self.assertTrue(Notificacion.objects.filter(
            usuario=self.ejecutivo,
            tipo="revision_tecnica_observada",
            entidad_id=revision.id,
        ).exists())

    def test_aprobacion_comercial_y_habilitacion_productiva_son_dos_transiciones(self):
        revision = crear_revision_tecnica(self.version_aceptada)
        for evaluacion in revision.productos.all():
            evaluar_producto_revision(evaluacion.id, self.user, "aprobado")

        resultado = confirmar_pedido(self.pedido.id, self.user)
        self.assertTrue(resultado["exito"])
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.CONFIRMADO)
        self.assertIsNotNone(self.pedido.fecha_aprobacion_comercial)

        resultado = habilitar_pedido_produccion(self.pedido.id, self.user)
        self.assertFalse(resultado["exito"])
        self.assertIn("todavía no tiene una orden de trabajo", resultado["mensaje"])
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.CONFIRMADO)
        self.assertIsNone(self.pedido.fecha_habilitacion_produccion)

    def test_version_siguiente_reutiliza_pedido_preserva_origen_y_anticipo(self):
        revision = crear_revision_tecnica(self.version_aceptada)
        revision.estado = RevisionTecnicaOferta.Estado.OBSERVADA
        revision.save(update_fields=["estado"])
        version_dos = CotizacionVersion.objects.create(
            cotizacion=self.cotizacion,
            version=2,
            moneda=CotizacionVersion.Moneda.BOB,
            precio_total=Decimal("80.00"),
            estado=CotizacionVersion.Estado.ACEPTADA,
        )
        comunicacion = Comunicacion.objects.create(
            solicitud_comercial=self.solicitud,
            cotizacion_version=version_dos,
            evento_oferta=Comunicacion.EventoOferta.ACEPTACION,
            usuario=self.user,
            tipo=Comunicacion.Tipo.OTRO,
            medio=Comunicacion.Medio.OTRO,
            direccion=Comunicacion.Direccion.ENTRANTE,
            contenido="Aceptación de R02",
        )

        nueva = registrar_version_aceptada(self.pedido, version_dos, comunicacion)
        self.pedido.refresh_from_db()
        self.version_aceptada.refresh_from_db()
        self.assertEqual(self.pedido.cotizacion_version_id, self.version.id)
        self.assertEqual(self.pedido.anticipo_recibido, Decimal("25.00"))
        self.assertFalse(self.version_aceptada.vigente)
        self.assertTrue(nueva.vigente)
        self.assertEqual(nueva.precio_total, Decimal("80.00"))

        version_tres = CotizacionVersion.objects.create(
            cotizacion=self.cotizacion,
            version=3,
            moneda=CotizacionVersion.Moneda.USD,
            precio_total=Decimal("70.00"),
            estado=CotizacionVersion.Estado.ACEPTADA,
        )
        with self.assertRaises(ValidationError):
            registrar_version_aceptada(self.pedido, version_tres)

    def test_snapshot_tecnico_no_cambia_si_se_edita_la_version_de_catalogo(self):
        revision = crear_revision_tecnica(self.version_aceptada)
        evaluacion = revision.productos.order_by("id").first()
        material_original = evaluacion.especificacion_snapshot["version"]["material"]

        ProductoVersion.objects.filter(pk=self.productos[0].producto_version_id).update(material="PET")
        evaluacion.refresh_from_db()

        self.assertEqual(evaluacion.especificacion_snapshot["version"]["material"], material_original)
        from apps.produccion.revision_tecnica_serializers import RevisionTecnicaProductoSerializer
        self.assertEqual(
            RevisionTecnicaProductoSerializer(evaluacion).data["producto"]["version"]["material"],
            material_original,
        )

    def test_moneda_se_valida_al_crear_y_actualizar_version(self):
        with self.assertRaisesMessage(SerializerValidationError, "Las versiones deben conservar la moneda BOB."):
            CotizacionVersionSerializer().validate({
                "cotizacion": self.cotizacion,
                "moneda": CotizacionVersion.Moneda.USD,
            })
        with self.assertRaisesMessage(SerializerValidationError, "Las versiones deben conservar la moneda BOB."):
            CotizacionVersionSerializer(instance=self.version).validate({
                "moneda": CotizacionVersion.Moneda.USD,
            })

    def test_barrera_de_produccion_considera_solo_detalles_vigentes(self):
        from unittest.mock import patch, Mock

        resultado = Mock()
        resultado.exclude.return_value.exists.return_value = False
        with patch("apps.produccion.models.OrdenProduccion.objects.filter", return_value=resultado) as filtrar:
            self.assertFalse(_tiene_produccion_activa(self.pedido))
        self.assertEqual(
            filtrar.call_args.kwargs["pedido_detalle__version_aceptada__vigente"], True
        )


class LotePedidoDetalleConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.cliente = User.objects.create_user(
            username="lote-cliente", email="lote-cliente@example.test"
        )
        self.ejecutivo = User.objects.create_user(
            username="lote-ejecutivo",
            email="lote-ejecutivo@example.test",
            first_name="Julia",
            last_name="Perez",
        )
        cuenta = CuentaComercial.objects.create(
            usuario=self.cliente,
            ejecutivo_asignado=self.ejecutivo,
            razon_social="Cliente lote concurrente",
            nombre_comercial="Cliente lote concurrente",
            alias="Lote concurrente",
            tipo_persona=CuentaComercial.TipoPersona.JURIDICA,
            codigo_cliente=781099,
            fecha_alta=timezone.now(),
        )
        solicitud = SolicitudComercial.objects.create(
            cuenta_comercial=cuenta,
            usuario=self.cliente,
            fecha=timezone.now(),
            descripcion="Pedido para prueba concurrente de lote",
            prioridad=SolicitudComercial.Prioridad.NORMAL,
            estado=SolicitudComercial.Estado.CONFIRMADA,
        )
        cotizacion = Cotizacion.objects.create(
            solicitud_comercial=solicitud,
            numero="COT-LOTE-CONCURRENCIA",
            fecha_emision=timezone.now(),
            estado=Cotizacion.Estado.ACTIVA,
        )
        version = CotizacionVersion.objects.create(
            cotizacion=cotizacion,
            version=1,
            moneda=CotizacionVersion.Moneda.BOB,
            precio_total=Decimal("10.00"),
            estado=CotizacionVersion.Estado.ACEPTADA,
        )
        pedido = Pedido.objects.create(
            cotizacion_version=version,
            cotizacion=cotizacion,
            cuenta_comercial=cuenta,
            numero="PED-LOTE-CONCURRENCIA",
            fecha_pedido=timezone.now(),
            estado=Pedido.Estado.BORRADOR,
            fecha_entrega_comprometida=timezone.now(),
        )
        categoria = ProductoCategoria.objects.create(nombre="Categoría lote concurrente")
        producto = Producto.objects.create(
            categoria=categoria,
            codigo="PROD-LOTE-CONCURRENCIA",
            nombre="Producto lote concurrente",
            unidad_medida=Producto.UnidadMedida.UNIDAD,
        )
        version_producto = ProductoVersion.objects.create(
            producto=producto,
            material="PEBD",
            numero_version=1,
        )
        self.detalle = PedidoDetalle.objects.create(
            pedido=pedido,
            producto_version=version_producto,
            cantidad=Decimal("1"),
            precio_unitario=Decimal("10"),
            precio_total=Decimal("10"),
            fecha_entrega_comprometida=timezone.now(),
        )

    @skipUnlessDBFeature("has_select_for_update")
    def test_dos_reservas_concurrentes_reutilizan_el_lote_canonico(self):
        from concurrent.futures import ThreadPoolExecutor

        detalle_id = self.detalle.pk

        def reservar():
            close_old_connections()
            try:
                detalle = PedidoDetalle.objects.get(pk=detalle_id)
                return asegurar_lote_pedido_detalle(detalle)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            asignaciones = list(executor.map(lambda _: reservar(), range(2)))

        self.detalle.refresh_from_db()
        self.assertEqual(asignaciones[0], asignaciones[1])
        self.assertEqual(
            asignaciones[0],
            (self.detalle.numero_registro_lote, self.detalle.lote),
        )
