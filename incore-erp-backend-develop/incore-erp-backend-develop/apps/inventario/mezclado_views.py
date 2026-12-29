"""
API de Materiales y mezclas: /api/v1/inventario/mezclado/

Lectura: cualquier usuario autenticado, sin importes salvo con permiso de verlos.
Escritura: Jefe de Producción. Costos: permiso inventario.cambiar_costo_materiaprima.
Recepción de entregas: Operador de Producción. Devolución: Operador o Jefe; la recibe Almacenes.
"""
from datetime import date

from django.db.models import Count, F, Q, Sum, Window
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.inventario.mezclado_serializers import (
    AlistarSerializer,
    ConteoMateriaSerializer,
    CorregirPesoSerializer,
    CostoSerializer,
    CrearOrdenesSerializer,
    DevolucionEntradaSerializer,
    FinalizarSerializer,
    ImportarSerializer,
    IngresoMateriaSerializer,
    MateriaPrimaMezcladoSerializer,
    MezclaEntradaSerializer,
    MotivoSerializer,
    NecesidadEntradaSerializer,
    NombreGeneralSerializer,
    PoliticaCostoSerializer,
    RecepcionSerializer,
    SalidaSerializer,
    consumo_json,
    devolucion_json,
    entrega_json,
    general_json,
    mezcla_json,
    movimiento_materia_json,
    movimiento_json,
    orden_json,
)
from apps.inventario.models import (
    DevolucionMezcla,
    MateriaPrima,
    MaterialGeneral,
    Mezcla,
    MovimientoMateria,
    MovimientoMezcla,
    OrdenMezclado,
    Preparada,
)
from apps.inventario.services import mezclado_service as svc
from apps.inventario.services.importar_materias_service import importar
from apps.produccion.permisos import EjecucionProduccionPermission, GestionProduccionPermission
from apps.produccion.services import programacion_service as prog_svc

ORDENES_RECIENTES = 100
MOVIMIENTOS_POR_PAGINA = 100
DOCUMENTOS_RECIENTES = 100


class CostosPermission(BasePermission):
    message = "Tu usuario no puede cambiar los costos."

    def has_permission(self, request, view):
        return svc.puede_cambiar_costos(request.user)


class RecepcionPermission(BasePermission):
    message = "La recepción la confirma el Operador de Producción."

    def has_permission(self, request, view):
        return svc.puede_recibir(request.user)


class RecepcionDevolucionPermission(BasePermission):
    message = "Las devoluciones las recibe Almacenes."

    def has_permission(self, request, view):
        return svc.puede_recibir_devolucion(request.user)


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

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        contexto["comprometidos"] = svc.materias_comprometidas()
        if self.action == "list":
            contexto["saldos"] = svc.saldos_materias()
        return contexto

    def list(self, request):
        return Response({
            **svc.permisos(request.user),
            "materias_primas": self.get_serializer(self.get_queryset(), many=True).data,
        })

    def _ficha(self, materia: MateriaPrima, codigo: int = status.HTTP_200_OK) -> Response:
        materia.refresh_from_db()
        return Response(self.get_serializer(materia).data, status=codigo)

    @action(detail=True, methods=["post"])
    def ingreso(self, request, pk=None):
        materia, datos = self.get_object(), self.entrada(IngresoMateriaSerializer)
        svc.ingresar_materia(request.user, materia, datos["kg"], datos["costo_kg"], datos["observaciones"])
        return self._ficha(materia, status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def conteo(self, request, pk=None):
        """Corrige el saldo con lo contado físicamente."""
        materia, datos = self.get_object(), self.entrada(ConteoMateriaSerializer)
        svc.contar_materia(request.user, materia, datos["kg_contados"], datos["motivo"])
        return self._ficha(materia, status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def movimientos(self, request, pk=None):
        """Últimos movimientos, del más nuevo al más viejo, con el saldo que dejó cada uno."""
        movimientos = (
            MovimientoMateria.objects.filter(materia_prima=self.get_object())
            .select_related("preparada__orden", "usuario")
            .annotate(saldo=Window(Sum("kg"), order_by=F("id").asc()))
            .order_by("-id")
        )
        return Response({
            "total": movimientos.count(),
            "movimientos": [movimiento_materia_json(m, m.saldo, self.ve_costos) for m in movimientos[:MOVIMIENTOS_POR_PAGINA]],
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
        return Response(importar(datos["archivo"], request.user, svc.puede_cambiar_costos(request.user), datos["simular"]))


class MezclaViewSet(MezcladoBase):
    queryset = Mezcla.objects.prefetch_related("componentes__materia_prima")

    def _json(self, mezcla_id: int) -> dict:
        return mezcla_json(self.get_queryset().get(pk=mezcla_id), self.ve_costos, svc._saldos().get(mezcla_id))

    def _generales(self) -> list[dict]:
        generales = list(MaterialGeneral.objects.prefetch_related("mezclas__componentes__materia_prima"))
        costos = svc.costos_generales(generales)
        return [general_json(g, costos[g.id], self.ve_costos) for g in generales]

    def list(self, request):
        saldos = svc._saldos()
        usos = {
            f["orden__mezcla_id"]: f
            for f in Preparada.objects.filter(estado=Preparada.Estado.FINALIZADA).order_by()
            .values("orden__mezcla_id").annotate(usos=Count("id"), kg=Sum("kg_reales"))
        }
        return Response({
            **svc.permisos(request.user),
            "generales": self._generales(),
            "mezclas": [mezcla_json(m, self.ve_costos, saldos.get(m.id), usos.get(m.id)) for m in self.get_queryset()],
        })

    def create(self, request):
        mezcla = svc.guardar_mezcla(request.user, self.entrada(MezclaEntradaSerializer))
        return Response(self._json(mezcla.id), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        datos = self.entrada(MezclaEntradaSerializer, partial=True)
        mezcla = svc.guardar_mezcla(request.user, datos, self.get_object())
        return Response(self._json(mezcla.id))


class MaterialGeneralViewSet(MezcladoBase):
    """Las altas salen de las mezclas: guardar una con un nombre nuevo crea su material general."""

    queryset = MaterialGeneral.objects.prefetch_related("mezclas__componentes__materia_prima")

    def _json(self, pk: int) -> Response:
        general = self.get_queryset().get(pk=pk)
        return Response(general_json(general, svc.costos_generales([general])[general.id], self.ve_costos))

    def partial_update(self, request, pk=None):
        general = svc.renombrar_general(self.get_object(), self.entrada(NombreGeneralSerializer)["nombre"])
        return self._json(general.pk)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, CostosPermission])
    def politica(self, request, pk=None):
        """Cómo se obtiene el costo oficial."""
        general = self.get_object()
        general.politica_costo = self.entrada(PoliticaCostoSerializer)["politica_costo"]
        general.save(update_fields=["politica_costo", "updated_at"])
        return self._json(general.pk)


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

    @action(detail=True, methods=["post"], url_path="corregir-peso")
    def corregir_peso(self, request, pk=None):
        datos = self.entrada(CorregirPesoSerializer)
        return self._orden(svc.corregir_peso(request.user, self.get_object().pk, datos["kg_reales"], datos["motivo"]))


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
        return Response({"mensaje": f"{m.referencia}: {svc.texto_mensaje(m.kg)} kg entregados al ID {m.orden_produccion.numero}."},
                        status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        if not self.get_queryset().filter(pk=pk).exists():
            raise NotFound()
        m = svc.anular_salida(request.user, int(pk), self.entrada(MotivoSerializer)["motivo"])
        return Response({"mensaje": f"Salida {m.referencia} anulada. La mezcla volvió al saldo."})


class DistribucionMezclaViewSet(MezcladoBase):
    """Entregas a Extrusión, devoluciones a Almacenes y consumo por ID."""

    queryset = MovimientoMezcla.objects.filter(
        tipo=MovimientoMezcla.Tipo.SALIDA, anulacion__isnull=True,
    ).select_related("recepcion__recibido_por", "orden_produccion", "mezcla", "usuario").order_by("-id")

    def list(self, request):
        """Todo lo pendiente y lo más reciente. El consumo cubre los IDs de esos documentos."""
        def recientes(consulta, pendientes):
            ids = list(consulta.values_list("id", flat=True)[:DOCUMENTOS_RECIENTES])
            return list(consulta.filter(Q(pk__in=ids) | pendientes))

        entregas = recientes(self.get_queryset(), Q(recepcion__isnull=True))
        devoluciones = recientes(
            DevolucionMezcla.objects.select_related("orden_produccion", "mezcla", "emitida_por", "cerrada_por"),
            Q(estado=DevolucionMezcla.Estado.PENDIENTE),
        )
        ids = {d.orden_produccion_id for d in (*entregas, *devoluciones)}
        indice = prog_svc.indice_cartera()
        flujos = svc.flujo_por_id(ids, indice)
        terminados = {i for i in flujos if i in indice and indice[i].termino_en(svc.AREA_MEZCLA)}
        return Response({
            **svc.permisos(request.user),
            "entregas": [entrega_json(m) for m in entregas],
            "devoluciones": [devolucion_json(d) for d in devoluciones],
            "consumos": [
                {**consumo_json(f), "terminado": f.orden_produccion.id in terminados}
                for f in sorted(flujos.values(), key=lambda f: f.orden_produccion.numero, reverse=True)
            ],
        })

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, RecepcionPermission])
    def recibir(self, request, pk=None):
        salida, datos = self.get_object(), self.entrada(RecepcionSerializer)
        svc.recibir_salida(request.user, salida.pk, datos["kg_recibidos"], datos["motivo"])
        return Response(entrega_json(self.get_queryset().get(pk=salida.pk)))


class DevolucionMezclaViewSet(MezcladoBase):
    permission_classes = [IsAuthenticated, EjecucionProduccionPermission]
    queryset = DevolucionMezcla.objects.all()

    def create(self, request):
        datos = self.entrada(DevolucionEntradaSerializer)
        d = svc.emitir_devolucion(request.user, datos["orden_produccion"], datos["kg"], datos["motivo"])
        return Response(devolucion_json(d), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, RecepcionDevolucionPermission])
    def recibir(self, request, pk=None):
        datos = self.entrada(RecepcionSerializer)
        d = svc.recibir_devolucion(request.user, self.get_object().pk, datos["kg_recibidos"], datos["motivo"])
        return Response(devolucion_json(d))

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        d = svc.anular_devolucion(request.user, self.get_object().pk, self.entrada(MotivoSerializer)["motivo"])
        return Response(devolucion_json(d))
