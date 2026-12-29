"""
API de tintas y solventes de Flexografía: /api/v1/inventario/tintas/

Lectura: cualquier usuario autenticado. Pedir, recibir y devolver: Operador o Jefe de Producción.
Entregar, recibir devoluciones y manejar catálogo y existencias: Almacenes.
"""
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.inventario.mezclado_serializers import MotivoSerializer
from apps.inventario.models import DevolucionTintas, Disolvente, MovimientoInventario, PedidoTintas, Pintura
from apps.inventario.services import tintas_service as svc
from apps.inventario.tintas_serializers import (
    AjusteSerializer,
    ArticuloEdicionSerializer,
    ArticuloEntradaSerializer,
    ArticuloField,
    CantidadesSerializer,
    RecepcionSerializer,
    DevolucionEntradaSerializer,
    DevolucionRecepcionSerializer,
    IngresoSerializer,
    PedidoEntradaSerializer,
    articulo_json,
    devolucion_json,
    en_area_json,
    movimiento_json,
    pedido_json,
)

RECIENTES = 50
TRABAJO = ("produccion_operacion__orden_ruta__orden_produccion", "produccion_operacion__equipo")
PEDIDOS = PedidoTintas.objects.select_related(*TRABAJO, "pedido_por", "entregado_por", "recibido_por").prefetch_related(
    "lineas__pintura", "lineas__disolvente",
)
DEVOLUCIONES = DevolucionTintas.objects.select_related(*TRABAJO, "pintura", "disolvente", "emitida_por")


def _articulos(solo_activos: bool = False) -> list[dict]:
    saldos, otros = svc.existencias(), svc.en_otros_almacenes()
    filas = [*Pintura.objects.order_by("nombre"), *Disolvente.objects.order_by("nombre")]
    return [articulo_json(a, saldos.get(svc.clave_de(a)), otros.get(svc.clave_de(a), 0)) for a in filas if a.activo or not solo_activos]


def _recientes(consulta, abiertos: Q) -> list:
    """Todo lo abierto y lo más reciente."""
    ids = list(consulta.values_list("id", flat=True)[:RECIENTES])
    return list(consulta.filter(Q(pk__in=ids) | abiertos))


class TintasBase(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    lookup_value_regex = r"\d+"

    def entrada(self, clase, **kwargs) -> dict:
        serializer = clase(data=self.request.data, **kwargs)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def exigir(self, *permisos: str) -> None:
        """Basta con uno de los permisos."""
        actuales = svc.permisos(self.request.user)
        if not any(actuales[p] for p in permisos):
            raise PermissionDenied(
                "Esta acción la hace Almacenes." if permisos == ("puede_entregar",)
                else "Esta acción la hace un Operador o el Jefe de Producción."
            )

    def handle_exception(self, exc):
        if isinstance(exc, svc.TintasError):
            exc = ValidationError({"detail": str(exc)})
        return super().handle_exception(exc)


class TintasViewSet(TintasBase):
    """Vista de Almacenes y datos de una etapa de Flexografía."""

    def list(self, request):
        movimientos = MovimientoInventario.objects.filter(
            Q(inventario__pintura__isnull=False) | Q(inventario__disolvente__isnull=False),
        ).select_related(
            "inventario__pintura", "inventario__disolvente", "usuario", "produccion_operacion__orden_ruta__orden_produccion",
        ).order_by("-id")[:RECIENTES]
        E = PedidoTintas.Estado
        return Response({
            **svc.permisos(request.user),
            "articulos": _articulos(),
            "pedidos": [pedido_json(p) for p in _recientes(PEDIDOS, Q(estado__in=[E.PENDIENTE, E.ENTREGADO]))],
            "devoluciones": [devolucion_json(d) for d in _recientes(DEVOLUCIONES, Q(estado=DevolucionTintas.Estado.PENDIENTE))],
            "movimientos": [movimiento_json(m) for m in movimientos],
        })

    @action(detail=False, methods=["get"], url_path=r"etapa/(?P<operacion_id>\d+)")
    def etapa(self, request, operacion_id=None):
        try:
            operacion = svc.etapa_flexografia(int(operacion_id))
        except svc.TintasError as error:
            raise NotFound(str(error))
        return Response({
            **svc.permisos(request.user),
            "admite_pedidos": svc.admite_pedidos(operacion),
            "articulos": _articulos(solo_activos=True),
            "propuesta": svc.propuesta(operacion),
            "pedidos": [pedido_json(p) for p in PEDIDOS.filter(produccion_operacion=operacion)],
            "en_area": [en_area_json(f) for f in svc.en_area(operacion)],
            "devoluciones": [devolucion_json(d) for d in DEVOLUCIONES.filter(produccion_operacion=operacion)],
        })


class ArticuloTintasViewSet(TintasBase):
    lookup_value_regex = r"(?:tinta|solvente)-\d+"

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.exigir("puede_entregar")

    def _articulo(self, pk):
        try:
            return ArticuloField().to_internal_value(pk)
        except ValidationError:
            raise NotFound()

    def _json(self, articulo, codigo=status.HTTP_200_OK) -> Response:
        return Response(articulo_json(articulo, svc.existencias().get(svc.clave_de(articulo))), status=codigo)

    def create(self, request):
        return self._json(svc.guardar_articulo(request.user, self.entrada(ArticuloEntradaSerializer)), status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        articulo = self._articulo(pk)
        return self._json(svc.guardar_articulo(request.user, self.entrada(ArticuloEdicionSerializer, partial=True), articulo))

    @action(detail=True, methods=["post"])
    def ingreso(self, request, pk=None):
        articulo, datos = self._articulo(pk), self.entrada(IngresoSerializer)
        svc.ingresar(request.user, articulo, datos["cantidad"], datos["observaciones"])
        return self._json(articulo)

    @action(detail=True, methods=["post"])
    def ajuste(self, request, pk=None):
        articulo, datos = self._articulo(pk), self.entrada(AjusteSerializer)
        svc.ajustar(request.user, articulo, datos["contado"], datos["motivo"])
        return self._json(articulo)


class PedidoTintasViewSet(TintasBase):
    queryset = PEDIDOS

    def _json(self, pedido, codigo=status.HTTP_200_OK) -> Response:
        return Response(pedido_json(self.get_queryset().get(pk=pedido.pk)), status=codigo)

    def _cantidades(self, clase=CantidadesSerializer) -> tuple:
        datos = self.entrada(clase)
        return {l["linea"]: l["cantidad"] for l in datos["lineas"]}, datos["motivo"], *([datos["incluidas"]] if "incluidas" in datos else [])

    def create(self, request):
        self.exigir("puede_pedir")
        datos = self.entrada(PedidoEntradaSerializer)
        return self._json(
            svc.pedir(request.user, datos["operacion"], datos["lineas"], datos["observaciones"]), status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def entregar(self, request, pk=None):
        self.exigir("puede_entregar")
        return self._json(svc.entregar(request.user, self.get_object().pk, *self._cantidades()))

    @action(detail=True, methods=["post"], url_path="anular-entrega")
    def anular_entrega(self, request, pk=None):
        self.exigir("puede_entregar")
        return self._json(svc.anular_entrega(request.user, self.get_object().pk, self.entrada(MotivoSerializer)["motivo"]))

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        self.exigir("puede_pedir")
        return self._json(svc.recibir(request.user, self.get_object().pk, *self._cantidades(RecepcionSerializer)))

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        self.exigir("puede_pedir", "puede_entregar")
        return self._json(svc.anular(request.user, self.get_object().pk, self.entrada(MotivoSerializer)["motivo"]))


class DevolucionTintasViewSet(TintasBase):
    queryset = DEVOLUCIONES

    def _json(self, devolucion, codigo=status.HTTP_200_OK) -> Response:
        return Response(devolucion_json(self.get_queryset().get(pk=devolucion.pk)), status=codigo)

    def create(self, request):
        self.exigir("puede_pedir")
        d = self.entrada(DevolucionEntradaSerializer)
        return self._json(
            svc.devolver(request.user, d["operacion"], d["articulo"], d["cantidad"], d["motivo"]), status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        self.exigir("puede_entregar")
        datos = self.entrada(DevolucionRecepcionSerializer)
        return self._json(svc.recibir_devolucion(request.user, self.get_object().pk, datos["recibida"], datos["motivo"]))

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        self.exigir("puede_pedir")
        return self._json(svc.anular_devolucion(request.user, self.get_object().pk, self.entrada(MotivoSerializer)["motivo"]))
