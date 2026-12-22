"""
API de Materiales y mezclas: /api/v1/inventario/mezclado/

Lectura: cualquier usuario autenticado, sin importes salvo con permiso de verlos.
Escritura: Jefe de Producción. Costos: permiso inventario.cambiar_costo_materiaprima.
"""
from datetime import date

from django.db.models import Count, Q, Sum
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.inventario.mezclado_serializers import (
    AlistarSerializer,
    CostoSerializer,
    CrearOrdenesSerializer,
    FinalizarSerializer,
    ImportarSerializer,
    MateriaPrimaMezcladoSerializer,
    MezclaEntradaSerializer,
    MotivoSerializer,
    NecesidadEntradaSerializer,
    SalidaSerializer,
    mezcla_json,
    movimiento_json,
    orden_json,
)
from apps.inventario.models import MateriaPrima, Mezcla, MovimientoMezcla, OrdenMezclado, Preparada
from apps.inventario.services import mezclado_service as svc
from apps.inventario.services.importar_materias_service import importar
from apps.produccion.permisos import GestionProduccionPermission
from apps.produccion.services import programacion_service as prog_svc

ORDENES_RECIENTES = 100
MOVIMIENTOS_POR_PAGINA = 100


class CostosPermission(BasePermission):
    message = "Tu usuario no puede cambiar los costos."

    def has_permission(self, request, view):
        return svc.puede_cambiar_costos(request.user)


def _fecha(request, nombre: str, defecto: date | None = None) -> date | None:
    valor = request.query_params.get(nombre)
    if not valor:
        return defecto
    try:
        return date.fromisoformat(valor)
    except ValueError:
        raise ValidationError({"detail": f"El parámetro «{nombre}» debe tener formato AAAA-MM-DD."})


class MezcladoBase(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, GestionProduccionPermission]

    @property
    def ve_costos(self) -> bool:
        return svc.puede_ver_costos(self.request.user)

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "ve_costos": self.ve_costos}

    def entrada(self, clase, **kwargs) -> dict:
        serializer = clase(data=self.request.data, **kwargs)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def handle_exception(self, exc):
        if isinstance(exc, svc.MezcladoError):
            exc = ValidationError({"detail": str(exc)})
        return super().handle_exception(exc)


class MateriaPrimaMezcladoViewSet(mixins.CreateModelMixin, mixins.UpdateModelMixin, MezcladoBase):
    queryset = MateriaPrima.objects.order_by("codigo")
    serializer_class = MateriaPrimaMezcladoSerializer

    def list(self, request):
        return Response({
            **svc.permisos(request.user),
            "materias_primas": self.get_serializer(self.get_queryset(), many=True).data,
        })

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, CostosPermission])
    def costo(self, request, pk=None):
        materia = self.get_object()
        completadas = svc.cambiar_costo(materia, self.entrada(CostoSerializer)["costo_kg"])
        materia.refresh_from_db()
        return Response({**self.get_serializer(materia).data, "ordenes_completadas": completadas})

    @action(detail=False, methods=["post"])
    def importar(self, request):
        """Excel (.xlsx). Con simular=true solo informa lo que haría."""
        datos = self.entrada(ImportarSerializer)
        return Response(importar(datos["archivo"], svc.puede_cambiar_costos(request.user), datos["simular"]))


class MezclaViewSet(MezcladoBase):
    queryset = Mezcla.objects.prefetch_related("componentes__materia_prima")

    def _json(self, mezcla_id: int) -> dict:
        return mezcla_json(self.get_queryset().get(pk=mezcla_id), self.ve_costos, svc._saldos().get(mezcla_id))

    def list(self, request):
        saldos = svc._saldos()
        usos = {
            f["orden__mezcla_id"]: f
            for f in Preparada.objects.filter(estado=Preparada.Estado.FINALIZADA).order_by()
            .values("orden__mezcla_id").annotate(usos=Count("id"), kg=Sum("kg_reales"))
        }
        return Response({
            **svc.permisos(request.user),
            "mezclas": [mezcla_json(m, self.ve_costos, saldos.get(m.id), usos.get(m.id)) for m in self.get_queryset()],
        })

    def create(self, request):
        mezcla = svc.guardar_mezcla(request.user, self.entrada(MezclaEntradaSerializer))
        return Response(self._json(mezcla.id), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        datos = self.entrada(MezclaEntradaSerializer, partial=True)
        mezcla = svc.guardar_mezcla(request.user, datos, self.get_object())
        return Response(self._json(mezcla.id))


class NecesidadesMezclaViewSet(MezcladoBase):
    queryset = Mezcla.objects.none()

    def list(self, request):
        """Mezcla que falta para la cola de Extrusión. Parámetro opcional: fecha."""
        hoy = prog_svc.jornada_operativa()
        fecha = _fecha(request, "fecha", hoy)
        datos = svc.necesidades(fecha)
        campos = ("kg_por_procesar", "kg_entregados", "kg_por_suministrar")
        grupos = ("kg_por_suministrar", "kg_disponibles", "kg_pendientes", "kg_por_preparar")
        return Response({
            "fecha": fecha,
            "hoy": hoy,
            "ids": [{**i, **{c: svc.texto_kg(i[c]) for c in campos}} for i in datos["ids"]],
            "mezclas": [{"mezcla": g["mezcla"].id, **{c: svc.texto_kg(g[c]) for c in grupos}} for g in datos["mezclas"]],
        })

    @action(detail=False, methods=["post"])
    def asignar(self, request):
        datos = self.entrada(NecesidadEntradaSerializer)
        svc.asignar_mezcla(request.user, datos["orden_produccion"], datos["mezcla"])
        return Response({"mensaje": f"{datos['mezcla'].nombre} asignada al ID {datos['orden_produccion'].numero}."})


class OrdenMezcladoViewSet(MezcladoBase):
    queryset = OrdenMezclado.objects.select_related("mezcla", "creado_por").prefetch_related(
        "materiales__materia_prima", "preparadas__alistados", "preparadas__finalizada_por",
    )

    def list(self, request):
        """Todas las órdenes con cargas pendientes y las más recientes."""
        recientes = list(OrdenMezclado.objects.values_list("id", flat=True)[:ORDENES_RECIENTES])
        ordenes = self.get_queryset().filter(
            Q(pk__in=recientes) | Q(preparadas__estado=Preparada.Estado.PENDIENTE)
        ).distinct()
        return Response({
            **svc.permisos(request.user),
            "capacidad_kg": svc.texto_kg(Preparada.CAPACIDAD_KG),
            "ordenes": [orden_json(o, self.ve_costos) for o in ordenes],
        })

    def create(self, request):
        datos = self.entrada(CrearOrdenesSerializer)
        creadas = svc.crear_ordenes(request.user, datos["fecha"], datos["lineas"])
        ordenes = self.get_queryset().filter(pk__in=[o.pk for o in creadas]).order_by("id")
        return Response({"ordenes": [orden_json(o, self.ve_costos) for o in ordenes]}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        orden = svc.anular_pendientes(request.user, self.get_object(), self.entrada(MotivoSerializer)["motivo"])
        return Response(orden_json(self.get_queryset().get(pk=orden.pk), self.ve_costos))


class PreparadaViewSet(MezcladoBase):
    queryset = Preparada.objects.all()

    def _orden(self, preparada: Preparada) -> Response:
        orden = OrdenMezcladoViewSet.queryset.all().get(pk=preparada.orden_id)
        return Response(orden_json(orden, self.ve_costos))

    @action(detail=True, methods=["post"])
    def alistar(self, request, pk=None):
        datos = self.entrada(AlistarSerializer)
        return self._orden(svc.alistar(self.get_object().pk, datos["material"], datos["listo"]))

    @action(detail=True, methods=["post"])
    def finalizar(self, request, pk=None):
        datos = self.entrada(FinalizarSerializer)
        return self._orden(svc.finalizar(request.user, self.get_object().pk, datos["kg_reales"], datos["observaciones"]))


class KardexMezclaViewSet(MezcladoBase):
    queryset = MovimientoMezcla.objects.all()

    def list(self, request):
        """Existencias por mezcla y movimientos. Filtros: mezcla, desde, hasta, pagina."""
        desde, hasta = _fecha(request, "desde"), _fecha(request, "hasta")
        try:
            mezcla_id = int(request.query_params.get("mezcla") or 0)
            pagina = max(int(request.query_params.get("pagina") or 1), 1)
        except ValueError:
            raise ValidationError({"detail": "Los parámetros «mezcla» y «pagina» deben ser números."})

        filas = svc.movimientos_valorizados()
        anuladas = {f["movimiento"].anula_id for f in filas if f["movimiento"].anula_id}
        existencias, visibles = {}, []
        for f in filas:
            m = f["movimiento"]
            f["anulada"] = m.id in anuladas
            existencias[m.mezcla_id] = f
            dia = prog_svc.timezone.localtime(m.fecha, prog_svc.ZONA_OPERATIVA).date()
            if (not mezcla_id or m.mezcla_id == mezcla_id) and (not desde or dia >= desde) and (not hasta or dia <= hasta):
                visibles.append(f)
        visibles.reverse()
        inicio = (pagina - 1) * MOVIMIENTOS_POR_PAGINA
        entradas = sum((f["movimiento"].kg for f in visibles if f["signo"] > 0), svc.CERO)
        salidas = sum((f["movimiento"].kg for f in visibles if f["signo"] < 0), svc.CERO)
        return Response({
            **svc.permisos(request.user),
            "existencias": [
                {
                    "mezcla": {"id": f["movimiento"].mezcla_id, "codigo": f["movimiento"].mezcla.codigo,
                               "nombre": f["movimiento"].mezcla.nombre},
                    "saldo_kg": svc.texto_kg(f["saldo_kg"]),
                    "costo_kg": svc._texto(
                        f["saldo_bs"] / f["saldo_kg"]
                        if self.ve_costos and f["saldo_kg"] > 0 and f["saldo_bs"] is not None else None, "0.0001"),
                    "saldo_bs": svc._texto(f["saldo_bs"] if self.ve_costos else None, "0.01"),
                }
                for f in sorted(existencias.values(), key=lambda f: f["movimiento"].mezcla.codigo)
            ],
            "total": len(visibles),
            "por_pagina": MOVIMIENTOS_POR_PAGINA,
            "kg_entradas": svc.texto_kg(entradas),
            "kg_salidas": svc.texto_kg(salidas),
            "movimientos": [movimiento_json(f, self.ve_costos) for f in visibles[inicio:inicio + MOVIMIENTOS_POR_PAGINA]],
        })

    @action(detail=False, methods=["post"])
    def salida(self, request):
        datos = self.entrada(SalidaSerializer)
        m = svc.registrar_salida(request.user, datos["orden_produccion"], datos["kg"], datos["observaciones"])
        return Response({"mensaje": f"{m.referencia}: {svc.texto_kg(m.kg)} kg entregados al ID {m.orden_produccion.numero}."},
                        status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        if not self.get_queryset().filter(pk=pk).exists():
            raise NotFound()
        m = svc.anular_salida(request.user, int(pk), self.entrada(MotivoSerializer)["motivo"])
        return Response({"mensaje": f"Salida {m.referencia} anulada. La mezcla volvió al saldo."})
