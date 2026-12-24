from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import render
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from apps.comercial.permissions import IsAuthenticatedAndDenyTechnicalProductionWrites
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from drf_spectacular.utils import extend_schema, OpenApiParameter
from drf_spectacular.types import OpenApiTypes
#Las Views son las encargadas de recibir las solicitudes de la API,
#procesar la petición usando los modelos y serializers, y devolver una 
#respuesta al cliente. 

from apps.productos.models import (
    ProductoCategoria,
    Producto,
    ProductoVersion,
    EspecificacionBobina,
    EspecificacionBolsa,
    ProductoSubcategoria,
    PresentacionProducto,
    VersionDiseno,
)
from apps.productos.serializers import (
    CambiarDisenoSerializer,
    ProductoCategoriaSerializer,
    ProductoSerializer,
    ProductoVersionSerializer,
    EspecificacionBobinaSerializer,
    EspecificacionBolsaSerializer,
    FotoProductoSerializer,
    ImportarProductosSerializer,
    ProductoSubcategoriaSerializer,
    PresentacionProductoSerializer,
)
from apps.productos.services.diseno_service import cambiar_diseno
from apps.productos.services.foto_producto_service import subir as subir_foto
from apps.productos.services.importar_productos_service import (
    importar as importar_productos,
    plantilla as plantilla_productos,
)
from apps.productos.services.precio_service import Precios
#DRF automaticamente nos proporciona las operaciones CRUD

class ProductoCategoriaViewSet(viewsets.ModelViewSet):
    queryset = ProductoCategoria.objects.all()
    serializer_class = ProductoCategoriaSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]


class ProductoViewSet(viewsets.ModelViewSet):
    queryset = Producto.objects.all()
    serializer_class = ProductoSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    def get_queryset(self):
        if self.action != "list":
            return super().get_queryset()
        # El listado trae todas las versiones: sin esto son varias consultas por producto.
        return super().get_queryset().select_related("subcategoria", "presentacion", "ficha_tecnica").prefetch_related(
            Prefetch(
                "versiones",
                queryset=ProductoVersion.objects.select_related("especificacion_bolsa", "especificacion_bobina"),
            ),
            Prefetch("disenos", queryset=VersionDiseno.objects.select_related("usuario")),
        )

    @action(detail=False, methods=["get"])
    def precios(self, request):
        """Precio calculado de la última versión. Parámetro: ids=1,2,3 (hasta 100)."""
        ids = [int(i) for i in request.query_params.get("ids", "").split(",") if i.strip().isdigit()][:100]
        versiones = (
            ProductoVersion.objects.filter(producto_id__in=ids)
            .order_by("producto_id", "-numero_version")
            .distinct("producto_id")
            .select_related(
                "producto__categoria", "producto__presentacion", "especificacion_bolsa", "especificacion_bobina",
            )
        )
        precios = Precios()
        return Response({str(v.producto_id): precios.calcular(v) for v in versiones})

    @action(detail=False, methods=["get"], url_path="costo-color")
    def costo_color(self, request):
        """Fila del Cotizador que da el costo de un color y material."""
        fila = Precios().fila_costo(request.query_params.get("material"), request.query_params.get("color"))
        return Response({"nombre": fila.nombre if fila else None, "costo_kg": str(fila.costo_por_kg) if fila else None})

    @action(detail=False, methods=["post"])
    def importar(self, request):
        """Excel (.xlsx). Con simular=true solo informa lo que haría. Lo importado queda homologado."""
        if not request.user.has_perm("productos.homologar_producto"):
            raise PermissionDenied("La importación homologa los productos: necesitas el permiso de homologar.")
        entrada = ImportarProductosSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return Response(importar_productos(**entrada.validated_data, usuario=request.user))

    @action(detail=False, methods=["get"])
    def plantilla(self, request):
        return HttpResponse(
            plantilla_productos(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="plantilla-productos.xlsx"'},
        )

    @action(detail=True, methods=["post"])
    def foto(self, request, pk=None):
        """Sube o cambia la foto. No pasa por la edición: un producto homologado también la recibe."""
        entrada = FotoProductoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        producto = self.get_object()
        subir_foto(producto, entrada.validated_data["foto"])
        return Response(self.get_serializer(producto).data)

    @action(detail=True, methods=["post"], url_path="cambiar-diseno")
    def cambiar_diseno(self, request, pk=None):
        """Arte nuevo en un homologado impreso: 1.0 → 1.1, con el mismo número de homologación."""
        if not request.user.has_perm("productos.homologar_producto"):
            raise PermissionDenied("Cambiar el diseño de un producto homologado necesita el permiso de homologar.")
        entrada = CambiarDisenoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        cambiar_diseno(self.get_object().id, datos["arte"], datos["cambio"], request.user)
        return Response(self.get_serializer(self.get_object()).data)

    @staticmethod
    def _enlazar_costo(version_data):
        """El costo sale del color y el material, salvo que se envíe una fila concreta del Cotizador."""
        if not version_data.get("material_cotizador"):
            fila = Precios().fila_costo(version_data.get("material"), version_data.get("color_bolsa"))
            version_data["material_cotizador"] = fila.id if fila else None

    def _validar_producto_editable(self, producto):
        from rest_framework.exceptions import ValidationError
        if producto.estado_homologacion == Producto.EstadoHomologacion.HOMOLOGADO:
            raise ValidationError({
                "producto": "Un producto homologado no se puede editar."
            })

    @extend_schema(
        request={
            "multipart/form-data": ProductoSerializer,
        }
    )
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @extend_schema(
        request={
            "multipart/form-data": ProductoSerializer,
        }
    )
    def update(self, request, *args, **kwargs):
        self._validar_producto_editable(self.get_object())
        return super().update(request, *args, **kwargs)

    @extend_schema(
    request={
        "application/json": ProductoSerializer(partial=True),
        "multipart/form-data": ProductoSerializer(partial=True),
    }
    )
    def partial_update(self, request, *args, **kwargs):
        self._validar_producto_editable(self.get_object())
        return super().partial_update(request, *args, **kwargs)

    @action(detail=True, methods=["patch"], url_path="editar-comercial")
    def editar_comercial(self, request, pk=None):
        """Actualiza la ficha y registra una nueva versión técnica histórica."""
        from django.db import transaction
        from rest_framework.exceptions import ValidationError

        producto = self.get_object()
        self._validar_producto_editable(producto)
        datos = request.data
        with transaction.atomic():
            ficha = ProductoSerializer(
                producto, data=datos.get("producto", {}), partial=True,
                context=self.get_serializer_context(),
            )
            ficha.is_valid(raise_exception=True)
            ficha.save()

            anterior = producto.versiones.order_by("-numero_version").first()
            version_data = dict(datos.get("version", {}))
            if not version_data:
                raise ValidationError({"version": "Envía los datos de la versión técnica."})
            if anterior:
                # Los campos técnicos que el wizard no edita se heredan para
                # que la nueva versión no los borre accidentalmente.
                for campo in (
                    "material", "capas", "cara_impresion", "tratamiento_impresion",
                    "diseno", "apto_alimento", "micraje", "color_bolsa", "impresion",
                    "color_impresion", "tipo_impresion", "metros", "refilado",
                    "laminado", "medio", "observaciones", "colores_cara_a",
                    "colores_cara_b", "numero_rodillo_cara_a",
                    "numero_rodillo_cara_b", "tipo_impresion_cara_a",
                    "tipo_impresion_cara_b", "denominacion_arte_cara_a",
                    "denominacion_arte_cara_b",
                ):
                    version_data.setdefault(
                        campo,
                        getattr(anterior, "diseno_id") if campo == "diseno" else getattr(anterior, campo),
                    )
            version_data.update({
                "producto": producto.pk,
                "numero_version": (anterior.numero_version + 1) if anterior else 1,
                "estado": ProductoVersion.Estado.ACTIVA,
            })
            self._enlazar_costo(version_data)
            version_serializer = ProductoVersionSerializer(data=version_data)
            version_serializer.is_valid(raise_exception=True)
            if anterior:
                anterior.estado = ProductoVersion.Estado.INACTIVA
                anterior.save(update_fields=["estado", "updated_at"])
            version = version_serializer.save()

            bolsa_data = datos.get("especificacion_bolsa")
            bobina_data = datos.get("especificacion_bobina")
            if bool(bolsa_data) == bool(bobina_data):
                raise ValidationError({
                    "especificacion": "Envía exactamente una especificación de bolsa o de bobina."
                })
            serializer_cls, spec_data = (
                (EspecificacionBolsaSerializer, bolsa_data)
                if bolsa_data else (EspecificacionBobinaSerializer, bobina_data)
            )
            especificacion = serializer_cls(data={
                **spec_data, "producto_version": version.pk,
            })
            especificacion.is_valid(raise_exception=True)
            especificacion.save()

            presentacion_data = datos.get("presentacion")
            if presentacion_data is not None:
                presentacion, _ = PresentacionProducto.objects.get_or_create(
                    producto=producto,
                )
                presentacion_serializer = PresentacionProductoSerializer(
                    presentacion, data=presentacion_data, partial=True,
                )
                presentacion_serializer.is_valid(raise_exception=True)
                presentacion_serializer.save()

        return Response(self.get_serializer(producto).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="crear-comercial")
    def crear_comercial(self, request):
        """Crea ficha, versión técnica y especificación en una transacción.

        `a_partir_de` (id de un producto) completa lo que el formulario no pide: textos de la
        ficha técnica, país de origen, laminado, medio y refilado.
        """
        from django.db import transaction
        from rest_framework.exceptions import ValidationError

        origen = None
        if a_partir_de := request.data.get("a_partir_de"):
            origen = Producto.objects.filter(pk=a_partir_de).first() if str(a_partir_de).isdigit() else None
            if origen is None:
                raise ValidationError({"a_partir_de": "El producto de origen no existe."})
        version_origen = origen.versiones.order_by("-numero_version").first() if origen else None
        heredados = {c: getattr(version_origen, c) for c in ("laminado", "medio", "refilado")} if version_origen else {}

        with transaction.atomic():
            producto_serializer = self.get_serializer(data=request.data.get("producto", {}))
            producto_serializer.is_valid(raise_exception=True)
            producto = producto_serializer.save(
                **({"pais_origen": origen.pais_origen} if origen and not producto_serializer.validated_data.get("pais_origen") else {})
            )
            if ficha := getattr(origen, "ficha_tecnica", None):
                ficha.pk, ficha.producto, ficha._state.adding = None, producto, True
                ficha.save()

            version_data = {
                **heredados,
                **request.data.get("version", {}),
                "producto": producto.pk,
                "numero_version": 1,
                "estado": ProductoVersion.Estado.ACTIVA,
            }
            self._enlazar_costo(version_data)
            version_serializer = ProductoVersionSerializer(data=version_data)
            version_serializer.is_valid(raise_exception=True)
            version = version_serializer.save()

            bolsa_data = request.data.get("especificacion_bolsa")
            bobina_data = request.data.get("especificacion_bobina")
            if bool(bolsa_data) == bool(bobina_data):
                raise ValidationError({
                    "especificacion": "Envía una especificación de bolsa o de bobina, no ambas."
                })

            if bolsa_data:
                serializer = EspecificacionBolsaSerializer(data={
                    **bolsa_data,
                    "producto_version": version.pk,
                })
            else:
                serializer = EspecificacionBobinaSerializer(data={
                    **bobina_data,
                    "producto_version": version.pk,
                })
            serializer.is_valid(raise_exception=True)
            serializer.save()

            presentacion_data = request.data.get("presentacion")
            if presentacion_data:
                presentacion_serializer = PresentacionProductoSerializer(data={
                    **presentacion_data,
                    "producto": producto.pk,
                })
                presentacion_serializer.is_valid(raise_exception=True)
                presentacion_serializer.save()

        return Response(self.get_serializer(producto).data, status=status.HTTP_201_CREATED)


class ProductoVersionViewSet(viewsets.ModelViewSet):
    queryset = ProductoVersion.objects.all()
    serializer_class = ProductoVersionSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

class PresentacionProductoViewSet(viewsets.ModelViewSet):
    queryset = PresentacionProducto.objects.select_related(
        "producto"
    ).all()
    serializer_class = PresentacionProductoSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

class EspecificacionBolsaViewSet(viewsets.ModelViewSet):
    queryset = EspecificacionBolsa.objects.all()
    serializer_class = EspecificacionBolsaSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

class EspecificacionBobinaViewSet(viewsets.ModelViewSet):
    queryset = EspecificacionBobina.objects.all()
    serializer_class = EspecificacionBobinaSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

class ProductoSearchViewSet(viewsets.ViewSet):
    """
    Endpoints para búsqueda de productos del catálogo
    y búsqueda de productos similares.
    """

    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="categoria",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Nombre de la categoría. Ejemplo: Bolsas",
            ),
            OpenApiParameter(
                name="subcategoria",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description="ID de la subcategoría",
            ),
            OpenApiParameter(
                name="q",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Buscar por código, nombre o descripción",
            ),
            OpenApiParameter(
                name="material",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Material del producto. Ejemplo: PEBD",
            ),
            OpenApiParameter(
                name="micraje",
                type=OpenApiTypes.NUMBER,
                location=OpenApiParameter.QUERY,
                description="Micraje del producto",
            ),
            OpenApiParameter(
                name="impresion",
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                description="Indica si el producto tiene impresión",
            ),
            OpenApiParameter(
                name="capas",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Cantidad de capas",
            ),
        ],
        description="Busca productos existentes en el catálogo.",
    )

    @action(detail=False, methods=["get"])
    def catalogo(self, request):
        """
        Busca productos existentes en el catálogo.

        Ejemplo:

        GET /api/v1/productos/busqueda-productos/catalogo/
        ?categoria=bolsas
        &material=PEBD
        &micraje=50
        &impresion=true
        &ancho_bolsa_min=30
        &ancho_bolsa_max=50
        """
        pagina = request.query_params.get("pagina", 1)
        por_pagina = request.query_params.get("por_pagina", 12)

        from apps.productos.services.producto_search_service import (
            buscar_productos_catalogo
        )

        # Filtros generales
        categoria = request.query_params.get("categoria")
        texto = request.query_params.get("q")
        material = request.query_params.get("material")
        micraje = request.query_params.get("micraje")
        capas = request.query_params.get("capas")
        subcategoria = request.query_params.get("subcategoria")

        impresion = request.query_params.get("impresion")
        if impresion is not None:
            impresion = impresion.lower() == "true"

        # Filtros específicos para bolsas
        ancho_bolsa_min = request.query_params.get("ancho_bolsa_min")
        ancho_bolsa_max = request.query_params.get("ancho_bolsa_max")
        largo_bolsa_min = request.query_params.get("largo_bolsa_min")
        largo_bolsa_max = request.query_params.get("largo_bolsa_max")

        tipo_troquel = request.query_params.get("tipo_troquel")
        tipo_sello = request.query_params.get("tipo_sello")
        fuelle = request.query_params.get("fuelle")
        pestana = request.query_params.get("pestana")

        # Filtros específicos para bobinas
        ancho_bobina_min = request.query_params.get("ancho_bobina_min")
        ancho_bobina_max = request.query_params.get("ancho_bobina_max")
        largo_bobina_min = request.query_params.get("largo_bobina_min")
        largo_bobina_max = request.query_params.get("largo_bobina_max")

        diametro_min = request.query_params.get("diametro_min")
        diametro_max = request.query_params.get("diametro_max")
        diametro_nucleo_min = request.query_params.get("diametro_nucleo_min")
        diametro_nucleo_max = request.query_params.get("diametro_nucleo_max")

        tipo_nucleo = request.query_params.get("tipo_nucleo")
        configuracion_pelicula = request.query_params.get("configuracion_pelicula")

        peso_min = request.query_params.get("peso_min")
        peso_max = request.query_params.get("peso_max")
        longitud_min = request.query_params.get("longitud_min")
        longitud_max = request.query_params.get("longitud_max")

        # Convertir booleanos
        if fuelle is not None:
            fuelle = fuelle.lower() == "true"

        resultado = buscar_productos_catalogo(
            # Generales
            categoria=categoria,
            texto=texto,
            material=material,
            micraje=micraje,
            impresion=impresion,
            capas=capas,
            subcategoria=subcategoria,

            # Bolsas
            ancho_bolsa_min=ancho_bolsa_min,
            ancho_bolsa_max=ancho_bolsa_max,
            largo_bolsa_min=largo_bolsa_min,
            largo_bolsa_max=largo_bolsa_max,
            tipo_troquel=tipo_troquel,
            tipo_sello=tipo_sello,
            fuelle=fuelle,
            pestana=pestana,

            # Bobinas
            ancho_bobina_min=ancho_bobina_min,
            ancho_bobina_max=ancho_bobina_max,
            largo_bobina_min=largo_bobina_min,
            largo_bobina_max=largo_bobina_max,
            diametro_min=diametro_min,
            diametro_max=diametro_max,
            diametro_nucleo_min=diametro_nucleo_min,
            diametro_nucleo_max=diametro_nucleo_max,
            tipo_nucleo=tipo_nucleo,
            configuracion_pelicula=configuracion_pelicula,
            peso_min=peso_min,
            peso_max=peso_max,
            longitud_min=longitud_min,
            longitud_max=longitud_max,

            # Paginación
            pagina=pagina,
            por_pagina=por_pagina,
        )

        # Construir URL absolutas para las imágenes del catálogo
        for producto in resultado["productos"]:
            if producto.get("imagen"):
                producto["imagen"] = request.build_absolute_uri(
                    producto["imagen"]
                )

        return Response(
            resultado,
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["post"])
    def buscar_similares(self, request):
        """
        Busca productos existentes similares
        a una especificación solicitada.
        """

        from apps.productos.services.producto_search_service import (
            buscar_producto_similar
        )

        especificacion_producto_id = request.data.get(
            "especificacion_producto_id"
        )

        especificacion_version_id = request.data.get(
            "especificacion_producto_solicitado_version_id"
        )

        resultado = buscar_producto_similar(
            especificacion_producto_solicitado_id=(
                especificacion_producto_id
            ),
            especificacion_producto_solicitado_version_id=(
                especificacion_version_id
            ),
        )

        if resultado["exito"]:
            return Response(
                resultado,
                status=status.HTTP_200_OK,
            )

        return Response(
            resultado,
            status=status.HTTP_400_BAD_REQUEST,
        )
     


class ProductoSubcategoriaViewSet(viewsets.ModelViewSet):
    queryset = ProductoSubcategoria.objects.select_related(
        "categoria"
    ).all()
    serializer_class = ProductoSubcategoriaSerializer
    permission_classes = [IsAuthenticatedAndDenyTechnicalProductionWrites]

    def get_queryset(self):
        queryset = super().get_queryset()

        categoria = self.request.query_params.get("categoria")
        activo = self.request.query_params.get("activo")

        if categoria:
            queryset = queryset.filter(categoria_id=categoria)

        if activo is not None:
            activo_bool = activo.lower() in ("true", "1", "yes")
            queryset = queryset.filter(activo=activo_bool)

        return queryset
