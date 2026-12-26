import shutil
import tempfile
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image as ImagenExcel
from PIL import Image as PILImage
from rest_framework.test import APITestCase

from apps.cotizador.models import MaterialCotizador, TarifaImpresion
from apps.productos.models import Producto, ProductoCategoria
from apps.productos.services.precio_service import Precios

URL = "/api/v1/productos/productos/"
BOLSA = {
    "CODIGO": 1234, "DETALLE": "BLS. PEAD 30x40x20 - BLANCO (Fajo de 50 unidades)", "CATEGORIA": "BOLSAS ALTA",
    "SUBCATEGORIA": "TIPO CAMISETA", "UNIDAD MEDIDA": "BOLSA", "COLOR": "BLANCO", "MATERIAL": "PEAD",
    "ANCHO (DOBLADO)": "20 cm", "ANCHO (DESDOBLADO)": "30 cm", "LARGO (DESDOBLADO)": "40 cm", "ESPESOR": "20 Micras",
    "TIPO SELLO": "Fondo con pestaña", "DESCRIPCION FUELLE": "5 cm a cada lado", "DESCRIPCION DE TROQUEL": "Tipo camiseta.",
    "PRECIO": 999,
}
BOBINA = {
    "CODIGO": 654321, "DETALLE": "BOB. PEBD 100x70x50 - NEGRO", "CATEGORIA": "ROLLOS BAJA", "UNIDAD MEDIDA": "ROLLO",
    "COLOR": "NEGRO", "MATERIAL": "PEBD", "ANCHO (DESDOBLADO)": "100 cm", "LARGO (DESDOBLADO)": "50 Metros", "ESPESOR": "70 Micras",
}


def foto(color="red", lado=200, formato="PNG"):
    salida = BytesIO()
    PILImage.new("RGB", (lado, lado), color).save(salida, formato)
    return salida


def excel(*filas, fotos=None):
    """fotos: {celda: imagen}, con la imagen sobre las celdas como la inserta Excel."""
    libro = Workbook()
    columnas = list(dict.fromkeys(c for f in filas for c in f))
    libro.active.append(columnas)
    for fila in filas:
        libro.active.append([fila.get(c) for c in columnas])
    for celda, imagen in (fotos or {}).items():
        libro.active.add_image(ImagenExcel(imagen), celda)
    salida = BytesIO()
    libro.save(salida)
    return SimpleUploadedFile("productos.xlsx", salida.getvalue())


class Base(APITestCase):
    def setUp(self):
        self.client.force_authenticate(get_user_model().objects.create_superuser(username="admin", password="x", email="a@a.bo"))

    def importar(self, *filas, simular=False, fotos=None):
        return self.client.post(f"{URL}importar/", {"archivo": excel(*filas, fotos=fotos), "simular": simular}, format="multipart")

    def dejar_pendientes(self):
        """Como quedaron los productos importados antes de que el CODIGO fuera el número de homologación."""
        Producto.objects.update(estado_homologacion="pendiente", numero_homologacion=None, homologado_por=None)

    def version(self, codigo):
        return Producto.objects.get(codigo=codigo).versiones.order_by("-numero_version").first()


class CostoPorColorTests(APITestCase):
    def nombre(self, material, color):
        fila = Precios().fila_costo(material, color)
        return fila.nombre if fila else None

    def test_regla_de_baja_y_alta(self):
        casos = {
            ("PEBD", "BLANCO"): "Blanco", ("PEAD", "Blanco"): "Alta", ("PEAD", "NEGRO"): "Negro alta",
            ("PP", "Cristal"): "PP", ("BOPP", "Blanco"): "BOPP", ("PEBD", "verde lechuga"): "Verde lechuga",
            ("PEBD", "Fuxia"): None, ("PEBD", "Cristal repro"): None, ("PEBD", ""): None, ("OTRO", "Cristal"): None,
            ("PEBD", "Alta"): None,
        }
        for (material, color), esperado in casos.items():
            with self.subTest(material=material, color=color):
                self.assertEqual(self.nombre(material, color), esperado)

    def test_una_fila_nueva_de_alta_gana_a_la_general(self):
        MaterialCotizador.objects.create(nombre="Blanco alta", categoria="COLOR", tipo_material="PEAD", costo_por_kg=30)
        self.assertEqual(self.nombre("PEAD", "Blanco"), "Blanco alta")


class ImportarProductosTests(Base):
    def test_simular_no_guarda(self):
        r = self.importar(BOLSA, BOBINA, simular=True)
        self.assertEqual((r.status_code, r.data["nuevo"], r.data["simulado"]), (200, 2, True))
        self.assertFalse(Producto.objects.exists())
        self.assertFalse(ProductoCategoria.objects.exists())

    def test_crea_bolsa_y_bobina(self):
        r = self.importar(BOLSA, BOBINA)
        self.assertEqual((r.data["nuevo"], r.data["error"], r.data["detalle"]), (2, 0, []))
        version = self.version("1234")
        bolsa = version.especificacion_bolsa
        self.assertEqual((version.color_bolsa, version.material_cotizador.nombre, version.micraje), ("Blanco", "Alta", 20))
        self.assertEqual((bolsa.fuelle_izquierdo, bolsa.fuelle_derecho, bolsa.ancho_doblado), (5, 5, 20))
        self.assertEqual((bolsa.tipo_troquel, bolsa.tipo_sello, bolsa.pestana), ("camiseta", "fondo", "inferior"))
        self.assertEqual(version.producto.presentacion.unidades_por_fajo, 50)
        self.assertEqual(self.version("654321").especificacion_bobina.longitud, 50)

    def test_guarda_los_textos_de_la_ficha_sin_crear_otra_version(self):
        self.importar(BOLSA)
        self.dejar_pendientes()
        textos = {"uso 1": "Empaque", "uso 3": "Transporte", "Ventaja 1": "Resistente", "ALM UV": "Evitar el sol",
                  "DIMENSIONES AREA DE IMPRESION": "4 cm a la izquierda", "PRESENTACION": "Paquete"}
        self.assertEqual(self.importar(BOLSA | textos).data["actualizado"], 1)
        self.dejar_pendientes()
        self.assertEqual(self.importar(BOLSA | {"uso 1": ""}).data["actualizado"], 1)
        producto = Producto.objects.get(codigo="1234")
        self.assertEqual(producto.versiones.count(), 1)
        ficha = self.client.get(f"{URL}{producto.id}/").data["ficha_tecnica"]
        self.assertEqual((ficha["usos"], ficha["ventajas"], ficha["proteccion_uv"], ficha["presentacion"], ficha["area_impresion"]),
                         (["Empaque", "Transporte"], ["Resistente"], "Evitar el sol", "Paquete", "4 cm a la izquierda"))

    def test_lo_importado_queda_homologado_con_su_codigo(self):
        self.importar(BOLSA)
        producto = Producto.objects.get()
        self.assertEqual((producto.estado_homologacion, producto.numero_homologacion, producto.homologado_por.username),
                         ("homologado", "1234", "admin"))
        self.assertIsNotNone(producto.fecha_homologacion)

    def test_homologa_los_que_ya_estaban_pendientes(self):
        self.importar(BOLSA)
        self.dejar_pendientes()
        self.assertEqual(self.importar(BOLSA).data["actualizado"], 1)
        producto = Producto.objects.get()
        self.assertEqual((producto.numero_homologacion, producto.versiones.count()), ("1234", 1))
        self.assertEqual(self.importar(BOLSA).data["sin_cambios"], 1)

    def test_no_confunde_el_codigo_interno_de_un_producto_creado_a_mano(self):
        categoria = ProductoCategoria.objects.create(nombre="Bolsas")
        a_mano = Producto.objects.create(categoria=categoria, codigo="001234", nombre="Bolsa de otro cliente", unidad_medida="unidad")
        r = self.importar(BOLSA)
        self.assertEqual((r.data["error"], "otro producto" in r.data["detalle"][0]["mensajes"][0]), (1, True))
        a_mano.refresh_from_db()
        self.assertEqual((a_mano.estado_homologacion, a_mano.numero_homologacion), ("pendiente", None))
        # Homologado con el número del Excel sí es el mismo, aunque su código interno sea otro.
        Producto.objects.update(codigo="000009", estado_homologacion="homologado", numero_homologacion="1234")
        self.assertEqual(self.importar(BOLSA).data["actualizado"], 1)

    def test_no_homologa_un_producto_rechazado(self):
        self.importar(BOLSA)
        Producto.objects.update(estado_homologacion="rechazado", numero_homologacion=None)
        self.assertEqual(self.importar(BOLSA).data["error"], 1)
        self.assertEqual(Producto.objects.get().estado_homologacion, "rechazado")

    def test_importar_exige_el_permiso_de_homologar(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username="ventas", password="x", email="v@a.bo"))
        self.assertEqual(self.importar(BOLSA).status_code, 403)
        self.assertFalse(Producto.objects.exists())

    def test_reimportar_no_repite_versiones_ni_cambia_fuelle_troquel_y_pestana(self):
        self.importar(BOLSA)
        self.dejar_pendientes()
        r = self.importar({**BOLSA, "COLOR": "NEGRO", "DESCRIPCION FUELLE": "3 cm a cada lado", "DESCRIPCION DE TROQUEL": "Tipo boutique",
                           "TIPO SELLO": "Lateral"})
        self.assertEqual(r.data["actualizado"], 1)
        version = self.version("1234")
        bolsa = version.especificacion_bolsa
        self.assertEqual((version.numero_version, version.material_cotizador.nombre), (2, "Negro alta"))
        self.assertEqual((bolsa.fuelle_izquierdo, bolsa.tipo_troquel, bolsa.pestana, bolsa.tipo_sello), (5, "camiseta", "inferior", "lateral"))
        self.assertEqual(version.producto.versiones.filter(estado="activa").count(), 1)

    def test_celda_vacia_no_borra_lo_completado(self):
        impresa = {**BOLSA, "TIPO IMPRESION": "Dimensionada", "DISEÑO DE IMPRESION": "LOGO; ROJO"}
        self.importar(impresa)
        version = self.version("1234")
        version.colores_cara_a = 2
        version.save()
        self.dejar_pendientes()
        r = self.importar({**impresa, "COLOR": None})
        self.assertEqual((r.data["actualizado"], Producto.objects.get().versiones.count()), (1, 1))
        version = self.version("1234")
        self.assertEqual((version.colores_cara_a, version.color_bolsa, version.color_impresion), (2, "Blanco", ["ROJO"]))

    def test_el_excel_completa_y_corrige_un_homologado(self):
        incompleta = {**BOLSA, "TIPO IMPRESION": "Dimensionada", "DISEÑO DE IMPRESION": "LOGO; ROJO", "DISEÑO POSTERIOR": "LOGO",
                      "DESCRIPCION DE TROQUEL": None, "DESCRIPCION FUELLE": None, "ANCHO (DOBLADO)": None}
        self.importar(incompleta)
        antes = Producto.objects.get()
        self.assertEqual(self.importar(incompleta).data["sin_cambios"], 1)
        completa = {**incompleta, "COLORES DE IMPRESIÓN": 2, "COLORES CARA POSTERIOR": 1, "ESPESOR": "25 Micras",
                    "DESCRIPCION DE TROQUEL": "Tipo camiseta", "DESCRIPCION FUELLE": "5 cm a cada lado"}
        self.assertEqual(self.importar(completa).data["actualizado"], 1)
        version, producto = self.version("1234"), Producto.objects.get()
        bolsa = version.especificacion_bolsa
        self.assertEqual((version.numero_version, version.colores_cara_a, version.colores_cara_b, version.micraje), (2, 2, 1, 25))
        self.assertEqual((bolsa.tipo_troquel, bolsa.fuelle_izquierdo, bolsa.ancho_doblado), ("camiseta", 5, 20))
        self.assertEqual((producto.numero_homologacion, producto.estado_homologacion, producto.fecha_homologacion),
                         ("1234", "homologado", antes.fecha_homologacion))
        self.assertEqual(self.importar(completa).data["sin_cambios"], 1)

    def test_conserva_el_numero_puesto_en_aceptar_y_homologar(self):
        self.importar(BOLSA)
        Producto.objects.update(codigo="000009")
        self.assertEqual(self.importar({**BOLSA, "COLOR": "NEGRO"}).data["actualizado"], 1)
        producto = Producto.objects.get()
        self.assertEqual((producto.codigo, producto.numero_homologacion), ("000009", "1234"))

    def test_codigo_con_ceros_es_el_mismo(self):
        self.importar({**BOLSA, "CODIGO": "001234"})
        self.assertEqual(self.importar(BOLSA).data["sin_cambios"], 1)

    def test_filas_con_error_se_informan_y_no_se_importan(self):
        r = self.importar(
            BOLSA, BOLSA,
            {**BOLSA, "CODIGO": 1, "DETALLE": 'BOLSA 18"X21"X1.4MM'},
            {**BOLSA, "CODIGO": 2, "DETALLE": "BOLSA SIN MEDIDAS", "ANCHO (DESDOBLADO)": None},
            {**BOLSA, "CODIGO": 3, "ESPESOR": "35 cm"},
            {**BOLSA, "CODIGO": 4, "DESCRIPCION FUELLE": "20 cm a cada lado"},
        )
        self.assertEqual((r.data["nuevo"], r.data["error"]), (1, 5))
        self.assertEqual({d["codigo"] for d in r.data["detalle"]}, {"1234", "1", "2", "3", "4"})

    def test_completa_desde_el_nombre_y_avisa(self):
        self.importar({**BOLSA, "ANCHO (DESDOBLADO)": None, "LARGO (DESDOBLADO)": None, "ESPESOR": "20 cm", "MATERIAL": None,
                       "ANCHO (DOBLADO)": None, "DESCRIPCION FUELLE": None})
        version = self.version("1234")
        bolsa = version.especificacion_bolsa
        self.assertEqual((version.material, bolsa.ancho_desdoblado, bolsa.largo_desdoblado, version.micraje), ("PEAD", 30, 40, 20))

    def test_archivo_que_no_es_excel(self):
        r = self.client.post(f"{URL}importar/", {"archivo": SimpleUploadedFile("a.xlsx", b"no")}, format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_los_ejemplos_de_la_plantilla_se_importan(self):
        r = self.client.get(f"{URL}plantilla/")
        libro = load_workbook(BytesIO(r.content))
        libro.remove(libro["Productos"])
        salida = BytesIO()
        libro.save(salida)
        r = self.client.post(f"{URL}importar/", {"archivo": SimpleUploadedFile("p.xlsx", salida.getvalue())}, format="multipart")
        self.assertEqual((r.data["nuevo"], r.data["detalle"]), (2, []))


class FotosTests(Base):
    """La columna A lleva la foto y las filas de datos empiezan en la 2."""

    BOLSA, BOBINA = {"FOTO DEL PRODUCTO": None, **BOLSA}, {"FOTO DEL PRODUCTO": None, **BOBINA}

    def setUp(self):
        super().setUp()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)

    def imagen(self, codigo):
        return Producto.objects.get(codigo=codigo).imagen

    def test_cada_foto_va_al_producto_de_su_fila(self):
        r = self.importar(self.BOLSA, self.BOBINA, fotos={"A3": foto("blue"), "D2": foto("red")})
        self.assertEqual((r.data["nuevo"], r.data["fotos"], r.data["detalle"]), (2, 1, []))
        self.assertFalse(self.imagen("1234"))  # la de D2 está en otra columna
        with self.imagen("654321").open("rb") as archivo, PILImage.open(archivo) as guardada:
            self.assertEqual((guardada.format, guardada.size), ("JPEG", (200, 200)))
            self.assertGreater(guardada.getpixel((5, 5))[2], 200)

    def test_reimportar_agrega_y_cambia_la_foto_sin_otra_version(self):
        self.importar(self.BOLSA)
        self.assertEqual(self.importar(self.BOLSA, fotos={"A2": foto()}).data["actualizado"], 1)
        primera = self.imagen("1234").name
        r = self.importar(self.BOLSA, fotos={"A2": foto()})
        self.assertEqual((r.data["sin_cambios"], r.data["fotos"]), (1, 0))
        self.importar(self.BOLSA)  # sin foto en el Excel, se conserva
        self.assertEqual(self.imagen("1234").name, primera)
        with self.captureOnCommitCallbacks(execute=True):
            self.importar(self.BOLSA, fotos={"A2": foto("green")})
        self.assertNotEqual(self.imagen("1234").name, primera)
        self.assertFalse(self.imagen("1234").storage.exists(primera))
        self.assertEqual(Producto.objects.get().versiones.count(), 1)

    def subir(self, archivo):
        archivo.name = "foto.png"
        archivo.seek(0)
        return self.client.post(f"{URL}{Producto.objects.get().id}/foto/", {"foto": archivo}, format="multipart")

    def test_subir_la_foto_de_un_homologado_y_conservarla_al_reimportar(self):
        self.importar(self.BOLSA, fotos={"A2": foto("red")})
        r = self.subir(foto("blue", 2000))
        self.assertEqual((r.status_code, r.data["estado_homologacion"], r.data["numero_homologacion"]), (200, "homologado", "1234"))
        self.assertIn("/media/productos/", r.data["imagen"])
        with self.imagen("1234").open("rb") as archivo, PILImage.open(archivo) as guardada:
            self.assertEqual(guardada.size, (1200, 1200))
        subida = self.imagen("1234").name
        r = self.importar(self.BOLSA, fotos={"A2": foto("green")})
        self.assertEqual((r.data["sin_cambios"], r.data["fotos"], r.data["detalle"][0]["mensajes"]), (1, 0, ["Se conserva la foto subida a mano."]))
        self.assertEqual(self.imagen("1234").name, subida)
        # El resto de sus datos sigue bloqueado.
        r = self.client.patch(f"{URL}{Producto.objects.get().id}/", {"nombre": "Otro"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_rechaza_lo_que_no_es_una_foto(self):
        self.importar(self.BOLSA)
        self.assertEqual(self.subir(BytesIO(b"no es imagen")).status_code, 400)
        self.assertEqual(self.subir(foto(lado=20)).status_code, 400)
        self.assertFalse(self.imagen("1234"))

    def test_simular_cuenta_las_fotos_y_no_las_guarda(self):
        self.importar(self.BOLSA)
        r = self.importar(self.BOLSA, fotos={"A2": foto()}, simular=True)
        self.assertEqual((r.data["actualizado"], r.data["fotos"]), (1, 1))
        self.assertFalse(self.imagen("1234"))

    def test_avisa_si_la_foto_es_miniatura_o_esta_dentro_de_la_celda(self):
        r = self.importar(self.BOLSA, {**self.BOBINA, "FOTO DEL PRODUCTO": "#VALUE!"}, fotos={"A2": foto(lado=20)})
        mensajes = {d["codigo"]: d["mensajes"][0] for d in r.data["detalle"]}
        self.assertIn("miniatura de 20×20", mensajes["1234"])
        self.assertIn("dentro de la celda", mensajes["654321"])
        self.assertEqual((r.data["nuevo"], r.data["fotos"]), (2, 0))


class PrecioTests(Base):
    def precio(self, codigo):
        producto = Producto.objects.get(codigo=codigo)
        return self.client.get(f"{URL}precios/", {"ids": producto.id}).data[str(producto.id)]

    def test_precio_sale_del_color(self):
        self.importar({**BOLSA, "MATERIAL": "PEBD", "CATEGORIA": "BOLSAS BAJA"})
        precio = self.precio("1234")
        final = next(p for p in precio["precios"] if p["margen"] == "Cliente final")
        # (26,49 + 6,15 + 1,39) × 1,25 = 42,54 Bs/kg; 30 × 40 × 20 × 1,84 / 10⁷ = 0,004416 kg.
        self.assertEqual((precio["estado"], precio["costo_nombre"], final["por_kg"]), ("calculado", "Blanco", "42.54"))
        self.assertEqual((final["por_unidad"], final["por_fajo"]), ("0.1878", "9.39"))

    def test_impresion_suma_la_tarifa_o_queda_pendiente(self):
        self.importar({**BOLSA, "COLORES DE IMPRESIÓN": 1, "TIPO IMPRESION": "Corrido"})
        self.assertEqual(self.precio("1234")["estado"], "pendiente")
        TarifaImpresion.objects.filter(nombre="1 a 2 colores").update(categoria_colores="1")
        # (24,43 + 2,15 + 6,15 + 1,39) × 1,25
        self.assertEqual(self.precio("1234")["precios"][-1]["por_kg"], "42.65")

    def test_color_sin_costo_queda_pendiente_hasta_agregarlo(self):
        self.importar({**BOBINA, "COLOR": "FUXIA"})
        self.assertEqual(self.precio("654321")["estado"], "pendiente")
        MaterialCotizador.objects.create(nombre="Fuxia", categoria="COLOR", tipo_material="PEBD", costo_por_kg=Decimal("30"))
        self.assertEqual(self.precio("654321")["costo_nombre"], "Fuxia")

    def test_crear_desde_productos_enlaza_el_color(self):
        categoria = ProductoCategoria.objects.create(nombre="Bolsas")
        r = self.client.post(f"{URL}crear-comercial/", {
            "producto": {"categoria": categoria.id, "nombre": "BLS", "unidad_medida": "unidad"},
            "version": {"material": "PEAD", "capas": "monocapa", "color_bolsa": "Blanco", "micraje": "20", "impresion": False},
            "especificacion_bolsa": {"ancho_doblado": 30, "ancho_desdoblado": 30, "largo_doblado": 40, "largo_desdoblado": 40, "fuelle": False},
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Precios()._por_id[r.data["versiones"][0]["material_cotizador"]].nombre, "Alta")

    def test_listado_no_consulta_por_producto(self):
        self.importar(BOLSA)
        with self.assertNumQueries(3):
            self.client.get(URL)
        self.importar(*({**BOLSA, "CODIGO": 2000 + i} for i in range(5)))
        with self.assertNumQueries(3):
            self.assertEqual(len(self.client.get(URL).data), 6)
