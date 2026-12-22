"""
API de la pantalla WIP: /api/v1/produccion/wip/

Lectura: cualquier usuario autenticado. Entregar, recibir, devolver y aclarar: Operador o Jefe de
Producción. La última etapa entrega a Almacenes (NEPA) con las mismas acciones.
"""
from datetime import date

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.produccion.models import EntregaProduccion
from apps.produccion.permisos import EjecucionProduccionPermission
from apps.produccion.serializers import (
    AclararDiferenciaInputSerializer,
    DevolverWipInputSerializer,
    EntregarWipInputSerializer,
    RecibirWipInputSerializer,
)
from apps.produccion.services import wip_consulta_service as consulta
from apps.produccion.services import wip_service as svc


def _validar(serializer, request) -> dict:
    entrada = serializer(data=request.data)
    entrada.is_valid(raise_exception=True)
    return entrada.validated_data


def _fecha(request, nombre: str) -> date | None:
    valor = request.query_params.get(nombre)
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        raise ValidationError({nombre: "Use el formato AAAA-MM-DD."})


class WipViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, EjecucionProduccionPermission]
    lookup_value_regex = r"\d+"

    def _ejecutar(self, fn, mensaje, codigo=status.HTTP_200_OK):
        try:
            entrega = fn()
        except svc.WipError as error:
            return Response({"exito": False, "mensaje": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"exito": True, "mensaje": mensaje(entrega), "entrega": entrega.id}, status=codigo)

    def list(self, request):
        """Listo para entregar y en tránsito."""
        return Response(consulta.entregas(request.user))

    @action(detail=False, methods=["get"])
    def nepa(self, request):
        """Producto terminado: por entregar a Almacenes, por recibir y diferencias por aclarar."""
        return Response(consulta.nepa(request.user))

    @action(detail=False, methods=["get"])
    def movimientos(self, request):
        estado = request.query_params.get("estado", "")
        if estado and estado not in EntregaProduccion.Estado.values:
            raise ValidationError({"estado": "Estado no válido."})
        tipo = request.query_params.get("tipo", "")
        if tipo and tipo not in consulta.TIPOS:
            raise ValidationError({"tipo": "Tipo no válido."})
        try:
            pagina = max(int(request.query_params.get("pagina", 1)), 1)
        except ValueError:
            raise ValidationError({"pagina": "Debe ser un número."})
        return Response(consulta.movimientos(
            estado, _fecha(request, "desde"), _fecha(request, "hasta"),
            request.query_params.get("busqueda", "").strip(), pagina, tipo,
        ))

    @action(detail=False, methods=["get"], url_path=r"kardex/(?P<orden_id>\d+)")
    def kardex(self, request, orden_id=None):
        data = consulta.kardex(int(orden_id))
        if data is None:
            raise NotFound("El ID no existe o no está en seguimiento productivo.")
        return Response(data)

    @action(detail=False, methods=["post"])
    def entregar(self, request):
        datos = _validar(EntregarWipInputSerializer, request)
        return self._ejecutar(
            lambda: svc.entregar(
                request.user, datos["operacion"], datos["kg"], datos["calidad_por"], datos["observaciones"],
            ),
            lambda e: f"{e.numero}: {e.kg} kg en tránsito a {svc.nombre_destino(e)}.",
            status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        datos = _validar(RecibirWipInputSerializer, request)
        return self._ejecutar(
            lambda: svc.recibir(request.user, int(pk), datos["kg"], datos["motivo"]),
            lambda e: f"{e.numero}: {e.kg_recibidos} kg recibidos en {svc.nombre_destino(e)}.",
        )

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        datos = _validar(DevolverWipInputSerializer, request)
        return self._ejecutar(
            lambda: svc.devolver(request.user, int(pk), datos["motivo"]),
            lambda e: f"{e.numero}: los {e.kg} kg vuelven a {svc.nombre_etapa(e.operacion_origen)}.",
        )

    @action(detail=True, methods=["post"])
    def aclarar(self, request, pk=None):
        datos = _validar(AclararDiferenciaInputSerializer, request)
        return self._ejecutar(
            lambda: svc.aclarar_diferencia(request.user, int(pk), datos["resultado"], datos["nota"]),
            lambda e: f"{e.numero}: {e.kg - e.kg_recibidos} kg "
            + (f"vuelven a {svc.nombre_etapa(e.operacion_origen)}." if e.diferencia_estado == "retornada" else "dados de baja."),
        )
