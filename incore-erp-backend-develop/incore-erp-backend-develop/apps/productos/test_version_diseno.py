import shutil
import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.productos.models import Producto, ProductoVersion
from apps.productos.test_importar_productos import BOBINA, BOLSA, URL, Base, foto

IMPRESA = BOLSA | {"TIPO IMPRESION": "Corrida", "DISEÑO DE IMPRESION": "LOGO; ROJO", "COLORES DE IMPRESIÓN": 1, "MARCA": "ACME", "USO 1": "Panadería"}


class VersionDisenoTests(Base):
    def setUp(self):
        super().setUp()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajustes = override_settings(MEDIA_ROOT=carpeta)
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        self.importar(IMPRESA, BOBINA)
        self.producto = Producto.objects.get(codigo="1234")

    def cambiar(self, producto=None, color="blue", cambio="Logo nuevo", archivo=None):
        archivo = archivo or SimpleUploadedFile("arte.html", foto(color).getvalue())
        return self.client.post(
            f"{URL}{(producto or self.producto).id}/cambiar-diseno/", {"arte": archivo, "cambio": cambio}, format="multipart")

    def test_sube_la_version_y_conserva_codigo_medidas_y_original(self):
        self.client.post(f"{URL}{self.producto.id}/foto/", {"foto": SimpleUploadedFile("a.png", foto("red").getvalue())}, format="multipart")
        anterior = self.version("1234")
        respuesta = self.cambiar()
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.assertEqual(respuesta.data["numero_homologacion"], "1234")
        self.assertEqual([d["version"] for d in respuesta.data["disenos"]], ["1.1", "1.0"])
        nuevo, original = respuesta.data["disenos"]
        self.assertEqual((nuevo["cambio"], nuevo["usuario"]), ("Logo nuevo", "admin"))
        self.assertTrue(nuevo["arte"].endswith(".png"))  # la extensión sale del contenido, no del nombre
        self.assertTrue(original["arte"])
        original = self.producto.disenos.get(numero=0)
        self.assertTrue(original.arte.storage.exists(original.arte.name))

        actual = self.version("1234")
        self.assertEqual(self.producto.disenos.get(numero=1).desde, actual)
        self.assertEqual(actual.numero_version, anterior.numero_version + 1)
        self.assertEqual(actual.especificacion_bolsa.ancho_desdoblado, anterior.especificacion_bolsa.ancho_desdoblado)
        self.assertEqual(actual.color_impresion, anterior.color_impresion)
        self.assertEqual(actual.material_cotizador_id, anterior.material_cotizador_id)
        self.assertEqual(list(self.producto.versiones.filter(estado="activa")), [actual])
        anterior.refresh_from_db()  # la de los pedidos ya hechos sigue existiendo
        self.assertEqual(anterior.estado, ProductoVersion.Estado.INACTIVA)

    def test_segundo_cambio_y_reimportar_no_sube_la_version(self):
        self.cambiar()
        self.assertEqual(self.cambiar(color="green").data["disenos"][0]["version"], "1.2")
        self.assertEqual(self.importar(IMPRESA | {"ESPESOR": "25 Micras"}).data["actualizado"], 1)
        self.assertEqual(self.version("1234").micraje, Decimal("25"))
        datos = self.client.get(f"{URL}{self.producto.id}/").data
        self.assertEqual([d["version"] for d in datos["disenos"]], ["1.2", "1.1", "1.0"])

    def test_rechaza_sin_impresion_pendientes_y_datos_malos(self):
        casos = {
            "sin impresión": self.cambiar(Producto.objects.get(codigo="654321")),
            "no es imagen": self.cambiar(archivo=SimpleUploadedFile("arte.png", b"hola")),
            "miniatura": self.cambiar(archivo=SimpleUploadedFile("arte.png", foto(lado=20).getvalue())),
            "formato": self.cambiar(archivo=SimpleUploadedFile("arte.png", foto(formato="GIF").getvalue())),
            "sin motivo": self.cambiar(cambio="  "),
        }
        self.dejar_pendientes()
        casos["pendiente"] = self.cambiar()
        for caso, respuesta in casos.items():
            with self.subTest(caso):
                self.assertEqual(respuesta.status_code, 400)
        self.assertFalse(self.producto.disenos.exists())
        self.assertEqual(self.producto.versiones.count(), 1)

    def test_exige_el_permiso_de_homologar(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username="ventas", password="x"))
        self.assertEqual(self.cambiar().status_code, 403)

    def test_el_listado_no_consulta_por_producto(self):
        self.cambiar()
        with self.assertNumQueries(3):  # productos, versiones y diseños
            self.client.get(URL)

    def crear_copia(self, **extra):
        return self.client.post(f"{URL}crear-comercial/", {
            "producto": {"categoria": self.producto.categoria_id, "nombre": "Copia", "unidad_medida": "unidad"},
            "version": {"material": "PEAD", "capas": "monocapa", "color_bolsa": "Blanco", "micraje": "20", "impresion": False},
            "especificacion_bolsa": {"ancho_doblado": "35", "ancho_desdoblado": "35", "largo_doblado": "40", "largo_desdoblado": "40", "tipo_sello": "fondo", "tipo_troquel": "camiseta"},
            **extra,
        }, format="json")

    def test_crear_a_partir_de_copia_la_ficha_y_queda_pendiente_en_1_0(self):
        self.producto.versiones.update(laminado="BOPP")
        self.cambiar()
        respuesta = self.crear_copia(a_partir_de=self.producto.id)
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["estado_homologacion"], "pendiente")
        self.assertIsNone(respuesta.data["numero_homologacion"])
        self.assertEqual(respuesta.data["disenos"], [])
        self.assertEqual(respuesta.data["ficha_tecnica"]["marca"], "ACME")
        self.assertEqual(respuesta.data["versiones"][0]["laminado"], "BOPP")
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.ficha_tecnica.marca, "ACME")
        self.assertNotEqual(respuesta.data["codigo"], self.producto.codigo)

    def test_crear_sin_origen_sigue_igual_y_con_origen_inexistente_falla(self):
        self.assertIsNone(self.crear_copia().data["ficha_tecnica"])
        for malo in (999999, "x"):
            self.assertEqual(self.crear_copia(a_partir_de=malo).status_code, 400)
