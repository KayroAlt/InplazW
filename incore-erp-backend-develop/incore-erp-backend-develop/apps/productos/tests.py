from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APITestCase

from apps.productos.models import Producto, ProductoCategoria, ProductoVersion
from apps.productos.serializers import ProductoSerializer, ProductoVersionSerializer


class ProductoCreacionHomologacionTests(TestCase):
    def setUp(self):
        self.categoria = ProductoCategoria.objects.create(
            nombre="Bolsas",
            descripcion="",
        )

    def test_producto_nuevo_nace_pendiente_sin_numero_de_homologacion(self):
        serializer = ProductoSerializer(data={
            "categoria": self.categoria.pk,
            "nombre": "Bolsa de prueba",
            "unidad_medida": Producto.UnidadMedida.UNIDAD,
            "estado_homologacion": Producto.EstadoHomologacion.HOMOLOGADO,
            "numero_homologacion": "NO-DEBE-ASIGNARSE",
        })
        serializer.is_valid(raise_exception=True)

        producto = serializer.save()

        self.assertEqual(
            producto.estado_homologacion,
            Producto.EstadoHomologacion.PENDIENTE,
        )
        self.assertIsNone(producto.numero_homologacion)
        self.assertIsNone(producto.homologado_por)
        self.assertIsNone(producto.fecha_homologacion)

    def test_producto_nuevo_recibe_codigo_interno_si_no_se_envia(self):
        serializer = ProductoSerializer(data={
            "categoria": self.categoria.pk,
            "nombre": "Bobina de prueba",
            "unidad_medida": Producto.UnidadMedida.ROLLOS,
        })
        serializer.is_valid(raise_exception=True)

        producto = serializer.save()

        self.assertRegex(producto.codigo, r"^\d{6}$")


class CrearProductoComercialWizardTests(APITestCase):
    def setUp(self):
        self.categoria = ProductoCategoria.objects.create(
            nombre="Bolsas wizard",
            descripcion="",
        )
        self.client.force_authenticate(
            get_user_model().objects.create_superuser(username="wizard-test")
        )

    def crear_bobina(self, nombre, impresion, cara=None, **campos_impresion):
        version = {
            "material": "PEBD",
            "capas": "monocapa",
            "apto_alimento": False,
            "impresion": impresion,
            "cara_impresion": cara,
            "tratamiento_impresion": "solido",
            "tipo_impresion": "corrida",
            **campos_impresion,
        }
        return self.client.post("/api/v1/productos/productos/crear-comercial/", {
            "producto": {
                "categoria": self.categoria.pk,
                "nombre": nombre,
                "unidad_medida": Producto.UnidadMedida.ROLLOS,
            },
            "version": version,
            "especificacion_bobina": {
                "ancho": "45",
                "configuracion_pelicula": "tubular",
                "longitud": "200",
            },
        }, format="json")

    def test_crea_bobina_impresa_a_dos_caras_y_expone_los_ocho_datos(self):
        datos = {
            "colores_cara_a": 2,
            "colores_cara_b": 4,
            "numero_rodillo_cara_a": "60A",
            "numero_rodillo_cara_b": "60B",
            "tipo_impresion_cara_a": "corrida",
            "tipo_impresion_cara_b": "dimensionada",
            "denominacion_arte_cara_a": "Arte frente",
            "denominacion_arte_cara_b": "Arte reverso",
        }
        response = self.crear_bobina(
            "Bobina dos caras", True, "dos_caras", **datos
        )

        self.assertEqual(response.status_code, 201, response.data)
        producto_id = response.data["id"]
        version = response.data["versiones"][0]
        for campo, valor in datos.items():
            self.assertEqual(version[campo], valor)

        recuperado = self.client.get(
            f"/api/v1/productos/productos/{producto_id}/"
        )
        self.assertEqual(recuperado.status_code, 200)
        for campo, valor in datos.items():
            self.assertEqual(recuperado.data["versiones"][0][campo], valor)

    def test_crea_bobina_impresa_a_una_cara_sin_exigir_datos_de_cara_b(self):
        response = self.crear_bobina(
            "Bobina una cara", True, "una_cara",
            colores_cara_a=3,
            tipo_impresion_cara_a="corrida",
        )

        self.assertEqual(response.status_code, 201, response.data)
        version = response.data["versiones"][0]
        self.assertEqual(version["colores_cara_a"], 3)
        self.assertIsNone(version["colores_cara_b"])
        self.assertEqual(version["tipo_impresion_cara_a"], "corrida")
        self.assertEqual(version["tipo_impresion_cara_b"], "")

    def test_crea_bobina_sin_impresion_sin_exigir_datos_por_cara(self):
        response = self.crear_bobina("Bobina sin impresión", False)

        self.assertEqual(response.status_code, 201, response.data)
        version = response.data["versiones"][0]
        self.assertFalse(version["impresion"])
        self.assertIsNone(version["colores_cara_a"])
        self.assertIsNone(version["colores_cara_b"])

    def test_edicion_crea_version_nueva_conservando_y_actualizando_datos_por_cara(self):
        iniciales = {
            "colores_cara_a": 2,
            "colores_cara_b": 2,
            "numero_rodillo_cara_a": "A-60",
            "numero_rodillo_cara_b": "B-60",
            "tipo_impresion_cara_a": "corrida",
            "tipo_impresion_cara_b": "corrida",
            "denominacion_arte_cara_a": "Arte A anterior",
            "denominacion_arte_cara_b": "Arte B anterior",
        }
        creado = self.crear_bobina(
            "Bobina editable", True, "dos_caras", **iniciales
        )
        self.assertEqual(creado.status_code, 201, creado.data)
        producto_id = creado.data["id"]
        actualizados = {
            "colores_cara_a": 5,
            "colores_cara_b": 3,
            "numero_rodillo_cara_a": "NUEVO-A",
            "numero_rodillo_cara_b": "NUEVO-B",
            "tipo_impresion_cara_a": "dimensionada",
            "tipo_impresion_cara_b": "corrida",
            "denominacion_arte_cara_a": "Arte A nuevo",
            "denominacion_arte_cara_b": "Arte B nuevo",
        }
        response = self.client.patch(
            f"/api/v1/productos/productos/{producto_id}/editar-comercial/",
            {
                "version": {
                    "impresion": True,
                    "cara_impresion": "dos_caras",
                    **actualizados,
                },
                "especificacion_bobina": {
                    "ancho": "45",
                    "configuracion_pelicula": "tubular",
                    "longitud": "200",
                },
            }, format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        versions = response.data["versiones"]
        self.assertEqual(len(versions), 2)
        nueva = versions[0]
        for campo, valor in actualizados.items():
            self.assertEqual(nueva[campo], valor)
        self.assertEqual(nueva["colores_cara_a"], 5)
        self.assertEqual(nueva["colores_cara_b"], 3)

        recuperado = self.client.get(
            f"/api/v1/productos/productos/{producto_id}/"
        )
        for campo, valor in actualizados.items():
            self.assertEqual(recuperado.data["versiones"][0][campo], valor)

    def test_rechaza_impresion_dos_caras_sin_colores_de_ambas_caras(self):
        response = self.crear_bobina(
            "Bobina con colores faltantes", True, "dos_caras",
            colores_cara_a=2,
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Producto.objects.filter(
            nombre="Bobina con colores faltantes"
        ).exists())

    def test_version_historica_sin_datos_por_cara_admite_actualizacion_no_relacionada(self):
        producto = Producto.objects.create(
            categoria=self.categoria,
            codigo="PROD-HISTORICO-IMPRESION",
            nombre="Bobina histórica",
            unidad_medida=Producto.UnidadMedida.ROLLOS,
        )
        version = ProductoVersion.objects.create(
            producto=producto,
            material="PEBD",
            capas="monocapa",
            impresion=True,
            cara_impresion="dos_caras",
            tratamiento_impresion="solido",
            numero_version=1,
        )
        serializer = ProductoVersionSerializer(
            version,
            data={"observaciones": "Actualización compatible"},
            partial=True,
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        version = serializer.save()
        self.assertIsNone(version.colores_cara_a)
        self.assertIsNone(version.colores_cara_b)
        self.assertEqual(version.numero_rodillo_cara_a, "")
        self.assertEqual(version.numero_rodillo_cara_b, "")

    def test_crea_producto_version_y_especificacion_en_un_solo_envio(self):
        response = self.client.post("/api/v1/productos/productos/crear-comercial/", {
            "producto": {
                "categoria": self.categoria.pk,
                "nombre": "Bolsa comercial",
                "descripcion": "Empaque general",
                "unidad_medida": Producto.UnidadMedida.UNIDAD,
            },
            "version": {
                "material": "PEBD",
                "capas": "monocapa",
                "apto_alimento": False,
                "impresion": False,
            },
            "especificacion_bolsa": {
                "ancho_doblado": "20",
                "ancho_desdoblado": "20",
                "largo_doblado": "30",
                "largo_desdoblado": "30",
                "fuelle": False,
                "tipo_troquel": "Plana",
                "tipo_sello": "fondo",
            },
            "presentacion": {
                "unidades_por_fajo": 50,
                "paquetes_por_jaba": 10,
                "jabas_por_bulto": 5,
            },
        }, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        producto = Producto.objects.get(pk=response.data["id"])
        version = producto.versiones.get()
        self.assertEqual(producto.estado_homologacion, Producto.EstadoHomologacion.PENDIENTE)
        self.assertIsNone(producto.numero_homologacion)
        self.assertEqual(version.numero_version, 1)
        self.assertEqual(str(version.especificacion_bolsa.ancho_doblado), "20.00")
        self.assertEqual(producto.presentacion.unidades_por_fajo, 50)
        self.assertEqual(producto.presentacion.paquetes_por_jaba, 10)
        self.assertEqual(producto.presentacion.jabas_por_bulto, 5)

    def test_error_de_version_no_deja_producto_parcial(self):
        response = self.client.post("/api/v1/productos/productos/crear-comercial/", {
            "producto": {
                "categoria": self.categoria.pk,
                "nombre": "Producto incompleto",
                "unidad_medida": Producto.UnidadMedida.UNIDAD,
            },
            "version": {
                "material": "PEBD",
                "capas": "",
                "apto_alimento": False,
                "impresion": False,
            },
            "especificacion_bolsa": {
                "ancho_doblado": "20",
                "ancho_desdoblado": "20",
                "largo_doblado": "30",
                "largo_desdoblado": "30",
                "fuelle": False,
                "tipo_troquel": "Plana",
                "tipo_sello": "fondo",
            },
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Producto.objects.filter(nombre="Producto incompleto").exists())
