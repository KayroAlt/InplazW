from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils import timezone

from apps.viabilidad.models import (
    EvaluacionComercial,
    EvaluacionViabilidad,
    EvaluacionProceso,
    ResultadoViabilidad,
)

from apps.viabilidad.serializers import (
    EvaluacionComercialSerializer,
    EvaluacionViabilidadSerializer,
    EvaluacionProcesoSerializer,
    ResultadoViabilidadSerializer,
)

from apps.viabilidad.services.viabilidad_service import (
    evaluar_viabilidad_producto,
    evaluar_viabilidad_previa,
    obtener_resumen_evaluacion,
)

from apps.viabilidad.services.seleccion_service import (
    seleccionar_maquina_proceso,
    obtener_alternativas_seleccion,
    seleccionar_maquinas_evaluacion_completa,
)

from apps.viabilidad.services.produccion_service import (
    aprobar_evaluacion_viabilidad,
    rechazar_evaluacion_viabilidad,
)


class EvaluacionComercialViewSet(viewsets.ModelViewSet):
    queryset = EvaluacionComercial.objects.all()
    serializer_class = EvaluacionComercialSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):
        """Registra una evaluación versionada y actualiza la solicitud."""
        payload = request.data.copy()
        payload["usuario"] = request.user.pk
        payload.setdefault("fecha", timezone.now().isoformat())
        serializer = self.get_serializer(data=payload)
        serializer.is_valid(raise_exception=True)

        from apps.comercial.services.evaluacion_comercial_service import (
            crear_evaluacion_comercial,
        )

        resultado = crear_evaluacion_comercial(
            especificacion_producto_version_id=serializer.validated_data[
                "especificacion_producto_solicitado_version"
            ].pk,
            usuario=request.user,
            resultado=serializer.validated_data["resultado"],
            observaciones=serializer.validated_data.get("observaciones", ""),
            fecha=serializer.validated_data.get("fecha"),
        )
        evaluacion = EvaluacionComercial.objects.get(
            pk=resultado["evaluacion_comercial"]
        )
        return Response(
            self.get_serializer(evaluacion).data,
            status=status.HTTP_201_CREATED,
        )


class EvaluacionViabilidadViewSet(viewsets.ModelViewSet):
    queryset = EvaluacionViabilidad.objects.all()
    serializer_class = EvaluacionViabilidadSerializer
    permission_classes = [IsAuthenticated]

    @action(
        detail=False,
        methods=["post"],
        url_path="evaluar-producto",
    )
    def evaluar_producto(self, request):
        """
        Ejecuta la evaluación completa de viabilidad
        para una especificación de producto.
        """

        version_id = request.data.get("especificacion_producto_solicitado_version")
        evaluacion_comercial_id = request.data.get("evaluacion_comercial")
        producto_version_id = request.data.get("producto_version")
        datos_especificacion = request.data.get("datos_especificacion")
        previsualizar = request.data.get("previsualizar", False)
        if producto_version_id and (version_id or evaluacion_comercial_id):
            return Response(
                {"exito": False, "mensaje": "Envíe ProductoVersion o especificación versionada con evaluación comercial, no ambos."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if producto_version_id:
            from apps.productos.models import ProductoVersion
            try:
                especificacion_producto = ProductoVersion.objects.select_related(
                    "producto"
                ).get(id=producto_version_id)
            except ProductoVersion.DoesNotExist:
                return Response(
                    {"exito": False, "mensaje": "La ProductoVersion indicada no existe."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            evaluacion_comercial = None
            if previsualizar:
                resultado = evaluar_viabilidad_previa(especificacion_producto)
                if not resultado.get("exito", True):
                    return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
                return Response(resultado, status=status.HTTP_200_OK)
        else:
            if datos_especificacion:
                resultado = evaluar_viabilidad_previa(
                    especificacion_producto=None,
                    datos_especificacion=datos_especificacion,
                )
                if not resultado.get("exito", True):
                    return Response(resultado, status=status.HTTP_400_BAD_REQUEST)
                return Response(resultado, status=status.HTTP_200_OK)
            if not version_id or not evaluacion_comercial_id:
                return Response(
                    {
                        "exito": False,
                        "mensaje": "Envíe 'producto_version' o los campos 'especificacion_producto_solicitado_version' y 'evaluacion_comercial'.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            from apps.comercial.models import EspecificacionProductoSolicitadoVersion
            try:
                especificacion_producto = EspecificacionProductoSolicitadoVersion.objects.get(id=version_id)
                evaluacion_comercial = EvaluacionComercial.objects.get(id=evaluacion_comercial_id)
            except (EspecificacionProductoSolicitadoVersion.DoesNotExist, EvaluacionComercial.DoesNotExist):
                return Response(
                    {"exito": False, "mensaje": "La especificación o evaluación comercial indicada no existe."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        resultado = evaluar_viabilidad_producto(
            especificacion_producto=especificacion_producto,
            usuario=request.user,
            evaluacion_comercial=evaluacion_comercial,
        )

        if not resultado.get("exito", True):
            return Response(
                resultado,
                status=status.HTTP_400_BAD_REQUEST,
            )

        evaluacion = resultado["evaluacion_viabilidad"]

        return Response(
            {
                "exito": True,
                "evaluacion_viabilidad": evaluacion.id,
                "ruta": resultado["ruta"],
                "descripcion_ruta": resultado["descripcion_ruta"],
                "viable_global": resultado["viable_global"],
                "procesos_viables": resultado["procesos_viables"],
                "procesos_no_viables": resultado[
                    "procesos_no_viables"
                ],
                "resultados_por_proceso": resultado[
                    "resultados_por_proceso"
                ],
            },
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="resumen",
    )
    def resumen(self, request, pk=None):
        """
        Obtiene el resumen de una evaluación de viabilidad.
        """

        resultado = obtener_resumen_evaluacion(
            evaluacion_viabilidad_id=pk
        )

        return Response(
            resultado,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="aprobar",
    )
    def aprobar(self, request, pk=None):
        """
        Aprueba una evaluación de viabilidad.
        """

        observaciones = request.data.get(
            "observaciones",
            "",
        )

        resultado = aprobar_evaluacion_viabilidad(
            evaluacion_viabilidad_id=pk,
            usuario=request.user,
            observaciones=observaciones,
        )

        if not resultado["exito"]:
            return Response(
                resultado,
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            resultado,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="rechazar",
    )
    def rechazar(self, request, pk=None):
        """
        Rechaza una evaluación de viabilidad.
        """

        observaciones = request.data.get(
            "observaciones",
            "",
        )

        resultado = rechazar_evaluacion_viabilidad(
            evaluacion_viabilidad_id=pk,
            usuario=request.user,
            observaciones=observaciones,
        )

        return Response(
            resultado,
            status=(
                status.HTTP_200_OK
                if resultado["exito"]
                else status.HTTP_400_BAD_REQUEST
            ),
        )


class EvaluacionProcesoViewSet(viewsets.ModelViewSet):
    queryset = EvaluacionProceso.objects.all()
    serializer_class = EvaluacionProcesoSerializer
    permission_classes = [IsAuthenticated]

    @action(
        detail=True,
        methods=["get"],
        url_path="alternativas",
    )
    def alternativas(self, request, pk=None):
        """
        Obtiene las máquinas viables disponibles
        para un proceso.
        """

        resultado = obtener_alternativas_seleccion(
            evaluacion_proceso_id=pk
        )

        return Response(
            resultado,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="seleccionar-maquina",
    )
    def seleccionar_maquina(self, request, pk=None):
        """
        Selecciona una máquina para el proceso.
        """

        equipo_id = request.data.get("equipo_id")

        if not equipo_id:
            return Response(
                {
                    "exito": False,
                    "mensaje": "El campo 'equipo_id' es obligatorio.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        resultado = seleccionar_maquina_proceso(
            evaluacion_proceso_id=pk,
            equipo_id=equipo_id,
            usuario=request.user,
        )

        return Response(
            resultado,
            status=(
                status.HTTP_200_OK
                if resultado["exito"]
                else status.HTTP_400_BAD_REQUEST
            ),
        )


class ResultadoViabilidadViewSet(viewsets.ModelViewSet):
    queryset = ResultadoViabilidad.objects.all()
    serializer_class = ResultadoViabilidadSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):
        """Crea evaluaciones versionadas mediante el service comercial."""
        payload = request.data.copy()
        payload["usuario"] = request.user.pk
        payload.setdefault("fecha", timezone.now().isoformat())
        serializer = self.get_serializer(data=payload)
        serializer.is_valid(raise_exception=True)

        from apps.comercial.services.evaluacion_comercial_service import (
            crear_evaluacion_comercial,
        )

        resultado = crear_evaluacion_comercial(
            especificacion_producto_version_id=(
                serializer.validated_data[
                    "especificacion_producto_solicitado_version"
                ].pk
            ),
            usuario=request.user,
            resultado=serializer.validated_data["resultado"],
            observaciones=serializer.validated_data.get("observaciones", ""),
            fecha=serializer.validated_data.get("fecha"),
        )
        evaluacion = EvaluacionComercial.objects.get(
            pk=resultado["evaluacion_comercial"]
        )
        return Response(
            self.get_serializer(evaluacion).data,
            status=status.HTTP_201_CREATED,
        )
