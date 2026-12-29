"""
API del Registro por área: /api/v1/produccion/registro/{etapa}/

Lectura: cualquier usuario autenticado. Registrar, anular, detener y reanudar: Operador o Jefe de
Producción. Iniciar, scrap y finalizar usan los endpoints de `producciones-operaciones`.
"""
from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.produccion.permisos import EjecucionProduccionPermission
from apps.produccion.serializers import (
    BobinaConfeccionadaInputSerializer,
    CorteRefiladoInputSerializer,
    InsumoFlexografiaSerializer,
    MotivoRegistroInputSerializer,
    RegistrarPiezaInputSerializer,
)
from apps.produccion.services import registro_service as svc
from apps.produccion.services.formato import cantidad_texto


def _validar(serializer, request) -> dict:
    entrada = serializer(data=request.data)
    entrada.is_valid(raise_exception=True)
    return entrada.validated_data


class RegistroViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, EjecucionProduccionPermission]
    lookup_value_regex = r"\d+"

    def _ejecutar(self, fn, mensaje, codigo=status.HTTP_200_OK):
        try:
            fila = fn()
        except svc.RegistroError as error:
            return Response({"exito": False, "mensaje": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        except ProtectedError:
            return Response(
                {"exito": False, "mensaje": "La pieza ya se usó en otro registro y no se puede anular."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"exito": True, "mensaje": mensaje(fila), "id": fila.id}, status=codigo)

    def retrieve(self, request, pk=None):
        """Hoja de trabajo de la etapa: instrucciones, renglones, insumos, totales y paradas."""
        data = svc.hoja(int(pk), request.user)
        if data is None:
            raise NotFound("La etapa no existe o no usa el registro por área.")
        return Response(data)

    @action(detail=True, methods=["post"])
    def piezas(self, request, pk=None):
        datos = _validar(RegistrarPiezaInputSerializer, request)
        return self._ejecutar(
            lambda: svc.registrar_pieza(int(pk), request.user, datos),
            lambda p: f"{p.codigo}: {cantidad_texto(p.peso_neto)} kg netos registrados.",
            status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path=r"piezas/(?P<pieza_id>\d+)/anular")
    def anular(self, request, pk=None, pieza_id=None):
        motivo = _validar(MotivoRegistroInputSerializer, request)["motivo"]
        return self._ejecutar(
            lambda: svc.anular_pieza(int(pk), int(pieza_id), request.user, motivo), lambda p: f"{p.codigo} anulada.",
        )

    @action(detail=True, methods=["post"])
    def bobinas(self, request, pk=None):
        """Confección: bobina convertida en bolsas."""
        datos = _validar(BobinaConfeccionadaInputSerializer, request)
        return self._ejecutar(
            lambda: svc.registrar_bobina(int(pk), request.user, datos),
            lambda b: f"Bobina {b.bobina}: {b.unidades} bolsas confeccionadas.",
            status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path=r"bobinas/(?P<bobina_id>\d+)/anular")
    def anular_bobina(self, request, pk=None, bobina_id=None):
        motivo = _validar(MotivoRegistroInputSerializer, request)["motivo"]
        return self._ejecutar(
            lambda: svc.anular_bobina(int(pk), int(bobina_id), request.user, motivo), lambda b: f"Bobina {b.bobina} anulada.",
        )

    @action(detail=True, methods=["post"])
    def cortes(self, request, pk=None):
        """Refilado: bobina que entra y las que salen."""
        datos = _validar(CorteRefiladoInputSerializer, request)
        return self._ejecutar(
            lambda: svc.registrar_corte(int(pk), request.user, datos),
            lambda c: f"Bobina {c.bobina} cortada en {len(datos['salidas'])}. Scrap: {cantidad_texto(c.scrap.cantidad if c.scrap else 0)} kg.",
            status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path=r"cortes/(?P<corte_id>\d+)/anular")
    def anular_corte(self, request, pk=None, corte_id=None):
        motivo = _validar(MotivoRegistroInputSerializer, request)["motivo"]
        return self._ejecutar(
            lambda: svc.anular_corte(int(pk), int(corte_id), request.user, motivo), lambda c: f"Corte de la bobina {c.bobina} anulado.",
        )

    @action(detail=True, methods=["post"], url_path=r"desperdicios/(?P<merma_id>\d+)/anular")
    def anular_desperdicio(self, request, pk=None, merma_id=None):
        motivo = _validar(MotivoRegistroInputSerializer, request)["motivo"]
        return self._ejecutar(
            lambda: svc.anular_desperdicio(int(pk), int(merma_id), request.user, motivo), lambda m: "Desperdicio anulado.",
        )

    @action(detail=True, methods=["post"])
    def insumos(self, request, pk=None):
        """Flexografía: guarda una cámara (crea o reemplaza)."""
        datos = _validar(InsumoFlexografiaSerializer, request)
        return self._ejecutar(
            lambda: svc.guardar_insumo(int(pk), request.user, datos), lambda i: f"Cámara {i.camara} guardada.",
        )

    @action(detail=True, methods=["post"])
    def detener(self, request, pk=None):
        motivo = _validar(MotivoRegistroInputSerializer, request)["motivo"]
        return self._ejecutar(
            lambda: svc.detener(int(pk), request.user, motivo), lambda p: "Máquina detenida.", status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def reanudar(self, request, pk=None):
        return self._ejecutar(lambda: svc.reanudar(int(pk), request.user), lambda p: "Máquina en marcha.")
