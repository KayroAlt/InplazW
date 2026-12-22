"""Pruebas de la aceptación comercial, la homologación y la habilitación del pedido."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.comercial.services.pedido_service import habilitar_pedido_produccion
from apps.notificacion.models import Notificacion
from apps.produccion.models import OrdenProduccion
from apps.produccion.test_ejecucion import API, EjecucionBase
from apps.productos.models import Producto


class LiberacionTests(EjecucionBase):
    def setUp(self):
        super().setUp()
        self.ejecutivo = self.usuario("ejecutivo", "Ejecutivo Comercial")
        self.almacen = self.usuario("almacen", "Almacenes")
        self.com, self.alm = self.cliente(self.ejecutivo), self.cliente(self.almacen)
        cuenta = self.pedido.cuenta_comercial
        cuenta.ejecutivo_asignado = self.ejecutivo
        cuenta.save()
        self.producto = self.version.producto
        Producto.objects.filter(pk=self.producto.pk).update(estado_homologacion="pendiente")
        OrdenProduccion.objects.filter(pk=self.orden.pk).update(estado_revision_comercial="pendiente")

    def usuario(self, nombre, grupo):
        usuario = get_user_model().objects.create_user(username=nombre, email=f"{nombre}@inplaz.test", password="x")
        usuario.groups.add(Group.objects.get(name=grupo))
        return usuario

    def post(self, cliente, accion, datos=None):
        return cliente.post(f"{API}ordenes-produccion/{self.orden.id}/{accion}/", datos or {}, format="json")

    def aceptar(self):
        self.assertEqual(self.post(self.com, "revisar-comercialmente", {"decision": "aceptar"}).status_code, 200)

    def homologar(self, cliente=None, numero="PT-001"):
        return self.post(cliente or self.alm, "homologar", {"decision": "homologar", "numero": numero})

    def lista(self, cliente=None):
        return (cliente or self.api).get(f"{API}liberacion/").data

    def paso(self):
        return self.lista()["ordenes"][0]["paso"]

    def test_flujo_de_aceptar_a_lista(self):
        self.assertEqual(self.paso(), "aceptar")
        r = self.homologar()
        self.assertEqual((r.status_code, "Comercial debe aceptar" in r.data["mensaje"]), (400, True))
        self.aceptar()
        self.assertEqual(self.paso(), "homologar")
        self.assertEqual(self.homologar().status_code, 200)
        fila = self.lista()["ordenes"][0]
        self.assertEqual((fila["paso"], fila["homologacion"]["numero"], fila["homologacion"]["usuario"]),
                         ("lista", "PT-001", "almacen"))
        self.assertEqual(self.homologar(numero="PT-002").status_code, 400)
        self.assertEqual(set(Notificacion.objects.filter(tipo="producto_homologado").values_list("usuario__username", flat=True)),
                         {"jefe", "ejecutivo"})

    def test_cada_rol_solo_hace_su_parte(self):
        permisos = lambda c: [self.lista(c)[k] for k in ("puede_aceptar", "puede_homologar", "puede_reenviar")]
        self.assertEqual(permisos(self.com), [True, False, False])
        self.assertEqual(permisos(self.alm), [False, True, False])
        self.assertEqual(permisos(self.api), [False, False, True])
        self.assertEqual(self.post(self.alm, "revisar-comercialmente", {"decision": "aceptar"}).status_code, 403)
        self.aceptar()
        for cliente in (self.com, self.api, self.op):
            self.assertEqual(self.homologar(cliente).status_code, 403)

    def test_la_api_de_productos_no_homologa(self):
        url = f"/api/v1/productos/productos/{self.producto.id}/"
        for cliente in (self.com, self.alm):
            r = cliente.patch(url, {"estado_homologacion": "homologado", "numero_homologacion": "X"}, format="json")
            self.assertEqual(r.status_code, 200)
        self.producto.refresh_from_db()
        self.assertEqual((self.producto.estado_homologacion, self.producto.numero_homologacion), ("pendiente", None))

    def test_rechazo_comercial_y_reenvio(self):
        for _ in range(2):
            r = self.post(self.com, "revisar-comercialmente", {"decision": "rechazar", "observaciones": "Medida"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(self.paso(), "rechazada")
            self.assertEqual(self.post(self.com, "reenviar-revision-comercial").status_code, 403)
            self.assertEqual(self.post(self.api, "reenviar-revision-comercial").status_code, 200)
        fila = self.lista()["ordenes"][0]
        self.assertEqual((fila["paso"], fila["revision"]["observaciones"]), ("aceptar", "Medida"))
        self.assertEqual(self.post(self.api, "reenviar-revision-comercial").status_code, 400)
        # Cada vuelta avisa de nuevo a quien le toca.
        self.assertEqual(Notificacion.objects.filter(tipo="orden_trabajo_rechazada_comercial").count(), 2)
        self.assertEqual(Notificacion.objects.filter(titulo__startswith="Orden de trabajo corregida").count(), 2)

    def test_rechazar_homologacion_y_homologar_despues(self):
        self.aceptar()
        self.assertEqual(self.post(self.alm, "homologar", {"decision": "rechazar"}).status_code, 400)
        r = self.post(self.alm, "homologar", {"decision": "rechazar", "observaciones": "Falta arte"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.paso(), "no_homologado")
        self.assertEqual(self.homologar().status_code, 200)
        self.assertEqual(self.paso(), "lista")

    def test_numero_obligatorio_y_unico(self):
        self.aceptar()
        self.assertEqual(self.homologar(numero=" ").status_code, 400)
        Producto.objects.create(categoria=self.producto.categoria, codigo="BLS-2", nombre="Otra",
                                unidad_medida="unidad", numero_homologacion="PT-001")
        r = self.homologar(numero="pt-001")
        self.assertEqual((r.status_code, "ya pertenece" in r.data["mensaje"]), (400, True))

    def test_habilitar_pedido(self):
        type(self.pedido).objects.filter(pk=self.pedido.pk).update(
            aprobado_comercialmente_por=self.ejecutivo, fecha_aprobacion_comercial=timezone.now())
        self.assertIn("no fue aceptada", habilitar_pedido_produccion(self.pedido.id, self.jefe)["mensaje"])
        self.aceptar()
        self.assertIn("homologación", habilitar_pedido_produccion(self.pedido.id, self.jefe)["mensaje"])
        self.homologar()
        self.assertTrue(habilitar_pedido_produccion(self.pedido.id, self.jefe)["exito"])
        self.assertEqual(self.paso(), "lista")

    def test_la_lista_no_consulta_por_cada_orden(self):
        self.lista()  # deja en caché los permisos del usuario
        base = self._consultas()
        for i in range(3):
            self.crear_orden(f"OT-X{i}", 100, "kilo", 100)
        self.assertEqual(self._consultas(), base)

    def _consultas(self):
        with CaptureQueriesContext(connection) as consultas:
            self.lista()
        return len(consultas)
