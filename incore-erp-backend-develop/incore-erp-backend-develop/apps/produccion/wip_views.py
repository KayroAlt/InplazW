"""
API de las pantallas WIP y NEPA: /api/v1/produccion/wip/

Lectura: cualquier usuario autenticado. Entregar, recibir, devolver y aclarar: Operador o Jefe de
Producción. La última etapa entrega a Almacenes con notas NEPA: /api/v1/produccion/wip/notas/
"""
from datetime import date, timedelta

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
    EmitirNepaInputSerializer,
    EntregarWipInputSerializer,
    MermaDePasoInputSerializer,
    RecibirNepaInputSerializer,
    RecibirWipInputSerializer,
)
from apps.produccion.services import nota_nepa_service as nepas
from apps.produccion.services import wip_consulta_service as consulta
from apps.produccion.services import wip_service as svc
from apps.produccion.services.formato import cantidad_texto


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


def _filtros(request) -> dict:
    """Los que comparten los movimientos y las notas."""
    estado = request.query_params.get("estado", "")
    if estado and estado not in EntregaProduccion.Estado.values:
        raise ValidationError({"estado": "Estado no válido."})
    try:
        pagina = max(int(request.query_params.get("pagina", 1)), 1)
    except ValueError:
        raise ValidationError({"pagina": "Debe ser un número."})
    return {
        "estado": estado, "desde": _fecha(request, "desde"), "hasta": _fecha(request, "hasta"), "pagina": pagina,
        "busqueda": request.query_params.get("busqueda", "").strip(), "con_diferencia": request.query_params.get("con_diferencia") == "1",
    }


class NotaNepaViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, EjecucionProduccionPermission]
    lookup_value_regex = r"\d+"

    def _ejecutar(self, fn, mensaje, codigo=status.HTTP_200_OK):
        try:
            nota = fn()
        except svc.WipError as error:
            return Response({"exito": False, "mensaje": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"exito": True, "mensaje": f"{nota.numero} {mensaje}", "nota": nota.id, "numero": nota.numero}, status=codigo)

    def list(self, request):
        return Response(consulta.notas_nepa(**_filtros(request)))

    def retrieve(self, request, pk=None):
        data = consulta.nota_nepa(int(pk))
        if data is None:
            raise NotFound("La nota no existe.")
        return Response(data)

    def create(self, request):
        """Producción entrega uno o más ID de una misma área."""
        datos = _validar(EmitirNepaInputSerializer, request)
        lineas = [nepas.Linea(**linea) for linea in datos.pop("lineas")]
        return self._ejecutar(lambda: nepas.emitir(request.user, lineas, **datos), "va en camino a Almacenes.", status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        """El encargado de Almacenes autoriza la nota completa."""
        datos = _validar(RecibirNepaInputSerializer, request)
        return self._ejecutar(lambda: nepas.recibir(request.user, int(pk), datos["recibio"]), "quedó recibida en Almacenes.")

    @action(detail=True, methods=["post"], url_path="no-recibir")
    def no_recibir(self, request, pk=None):
        datos = _validar(DevolverWipInputSerializer, request)
        return self._ejecutar(lambda: nepas.no_recibir(request.user, int(pk), datos["motivo"]), "no se recibió: el producto sigue en su área.")


class WipViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, EjecucionProduccionPermission]
    lookup_value_regex = r"\d+"

    def _ejecutar(self, fn, mensaje, codigo=status.HTTP_200_OK):
        try:
            entrega = fn()
        except svc.WipError as error:
            return Response({"exito": False, "mensaje": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"exito": True, "mensaje": mensaje(entrega), "entrega": entrega.id, "numero": entrega.numero}, status=codigo)

    def list(self, request):
        """Listo para entregar, fuera de la ruta y en tránsito."""
        return Response(consulta.entregas(request.user))

    def retrieve(self, request, pk=None):
        """Comprobante de una entrega: qué se entregó, qué se recibió y quiénes respondieron por ello."""
        data = consulta.comprobante(int(pk))
        if data is None:
            raise NotFound("El comprobante no existe.")
        return Response(data)

    @action(detail=False, methods=["get"])
    def nepa(self, request):
        """Producto terminado: por entregar a Almacenes, por recibir y diferencias por aclarar."""
        return Response(consulta.nepa(request.user))

    @action(detail=False, methods=["get"])
    def movimientos(self, request):
        tipo = request.query_params.get("tipo", "")
        if tipo and tipo not in consulta.TIPOS:
            raise ValidationError({"tipo": "Tipo no válido."})
        return Response(consulta.movimientos(tipo=tipo, **_filtros(request)))

    @action(detail=False, methods=["get"], url_path=r"kardex/(?P<orden_id>\d+)")
    def kardex(self, request, orden_id=None):
        data = consulta.kardex(int(orden_id))
        if data is None:
            raise NotFound("El ID no existe o no está en seguimiento productivo.")
        return Response(data)

    @action(detail=False, methods=["get"], url_path="kardex-area")
    def kardex_area(self, request):
        """Entradas, salidas y saldo de un área entre dos fechas; por defecto, los últimos siete días."""
        area = request.query_params.get("area", "")
        if area and not area.isdigit():
            raise ValidationError({"area": "Área no válida."})
        hasta = _fecha(request, "hasta") or consulta.hoy()
        desde = _fecha(request, "desde") or hasta - timedelta(days=6)
        if desde > hasta:
            raise ValidationError({"desde": "Debe ser anterior a «hasta»."})
        if (hasta - desde).days >= consulta.DIAS_KARDEX:
            raise ValidationError({"desde": "Elija un período de hasta un año."})
        data = consulta.kardex_area(int(area) if area else None, desde, hasta)
        if data is None:
            raise NotFound("El área no existe o no recibe material por WIP.")
        return Response(data)

    @action(detail=False, methods=["post"])
    def entregar(self, request):
        datos = _validar(EntregarWipInputSerializer, request)
        return self._ejecutar(
            lambda: svc.entregar(
                request.user, datos["operacion"], datos["kg"], datos["calidad_por"], datos["observaciones"],
                destino=datos["destino"], area_origen=datos["area_origen"], sin_procesar=datos["sin_procesar"],
                motivo=datos["motivo"], kg_merma=datos["kg_merma"], bultos=datos["bultos"],
                bobinas=datos["bobinas"],
            ),
            lambda e: f"{e.numero}: {cantidad_texto(e.kg)} kg en tránsito a {svc.nombre_destino(e)}.",
            status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="merma-de-paso")
    def merma_de_paso(self, request):
        """Kg que se perdieron en un área fuera de la ruta."""
        datos = _validar(MermaDePasoInputSerializer, request)
        return self._ejecutar(
            lambda: svc.registrar_merma_de_paso(
                request.user, datos["operacion"], datos["area_origen"], datos["sin_procesar"], datos["kg"], datos["motivo"],
            ),
            lambda e: f"{e.numero}: {cantidad_texto(e.kg)} kg de merma en {svc.nombre_origen(e)}.",
            status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        datos = _validar(RecibirWipInputSerializer, request)
        return self._ejecutar(
            lambda: svc.recibir(request.user, int(pk), datos["kg"], datos["motivo"], datos["bobinas"]),
            lambda e: f"{e.numero}: {cantidad_texto(e.kg_recibidos)} kg recibidos en {svc.nombre_destino(e)}.",
        )

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        datos = _validar(DevolverWipInputSerializer, request)
        return self._ejecutar(
            lambda: svc.devolver(request.user, int(pk), datos["motivo"]),
            lambda e: f"{e.numero}: los {cantidad_texto(e.kg)} kg vuelven a {svc.nombre_origen(e)}.",
        )

    @action(detail=True, methods=["post"])
    def aclarar(self, request, pk=None):
        datos = _validar(AclararDiferenciaInputSerializer, request)
        return self._ejecutar(
            lambda: svc.aclarar_diferencia(request.user, int(pk), datos["resultado"], datos["nota"]),
            lambda e: f"{e.numero}: {cantidad_texto(e.kg - e.kg_recibidos)} kg "
            + (f"vuelven a {svc.nombre_origen(e)}." if e.diferencia_estado == "retornada" else "dados de baja."),
        )
