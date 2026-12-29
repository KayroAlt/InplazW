"""
API del módulo Programación: /api/v1/produccion/cronogramas/

Lectura: cualquier usuario autenticado.
Escritura (crear, editar, publicar, reprogramar, cerrar, siguiente ciclo):
superusuario, grupo «Jefe de Producción» o permiso produccion.change_planproduccion.
"""
from datetime import date

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.produccion.models import PlanProduccion
from apps.produccion.programacion_serializers import (
    CronogramaCrearSerializer,
    CronogramaEditarSerializer,
    CronogramaReprogramarSerializer,
    HabilitarJornadaSerializer,
    ReordenarColaSerializer,
    RetirarHabilitacionSerializer,
)
from apps.produccion.services import cola_trabajo_service as cola_svc
from apps.produccion.services import panel_service
from apps.produccion.services import programacion_service as svc
from apps.produccion.services import trabajos_dia_service
from apps.recursos.models import AreaProduccion


class ProgramacionPermission(BasePermission):
    message = "Solo el Jefe de Producción puede modificar cronogramas."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return svc.puede_programar(request.user)


def _error(exc: svc.ProgramacionError) -> Response:
    data = {"detail": exc.mensaje}
    if exc.campo:
        data["campo"] = exc.campo
    return Response(data, status=status.HTTP_400_BAD_REQUEST)


def _fecha_param(valor: str | None, nombre: str):
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        raise svc.ProgramacionError(f"El parámetro «{nombre}» debe tener formato AAAA-MM-DD.", nombre)


def _entero_param(valor: str | None, nombre: str):
    if valor in (None, ""):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise svc.ProgramacionError(f"El parámetro «{nombre}» debe ser un número.", nombre)


def _lineas(validated: list[dict]) -> list[dict]:
    return [dict(linea) for linea in validated]


class CronogramaViewSet(viewsets.GenericViewSet):
    queryset = PlanProduccion.objects.select_related(
        "area_produccion", "origen", "creado_por", "publicado_por", "cerrado_por",
    )
    permission_classes = [IsAuthenticated, ProgramacionPermission]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        # Corte del lunes 07:00: lo cierra la primera consulta posterior, sin tareas programadas.
        svc.cerrar_vencidos()

    # ------------------------------------------------------------------ CRUD

    def list(self, request):
        """Cronogramas para el calendario. Filtros: area, desde, hasta, estado."""
        try:
            data = svc.listar(
                area_id=request.query_params.get("area") or None,
                desde=_fecha_param(request.query_params.get("desde"), "desde"),
                hasta=_fecha_param(request.query_params.get("hasta"), "hasta"),
                estado=request.query_params.get("estado") or None,
            )
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(data)

    def retrieve(self, request, pk=None):
        """Cronograma con sus líneas en formato editable."""
        plan = self.get_object()
        lineas = [
            {
                "linea_id": d.id,
                "orden_produccion": d.orden_produccion_id,
                "numero": d.orden_produccion.numero,
                "equipo": d.equipo_id,
                "cantidad_programada": str(d.cantidad_programada),
                "fecha_programada": d.fecha_programada.isoformat() if d.fecha_programada else None,
                "posicion": d.posicion,
                "observaciones": d.observaciones,
            }
            for d in plan.detalles.select_related("orden_produccion").order_by("posicion", "id")
        ]
        return Response({**svc.cronograma_json(plan), "lineas": lineas})

    def create(self, request):
        """Crea un borrador para un área y una semana."""
        entrada = CronogramaCrearSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        try:
            plan = svc.crear_borrador(
                request.user, datos["area_produccion"], datos["fecha_inicio"],
                _lineas(datos.get("lineas", [])), datos.get("observaciones", ""),
            )
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(svc.tablero(plan), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        """Edita líneas u observaciones de un borrador (las líneas se reemplazan completas)."""
        plan = self.get_object()
        entrada = CronogramaEditarSerializer(data=request.data, partial=True)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        try:
            plan = svc.actualizar_borrador(
                plan, request.user,
                _lineas(datos["lineas"]) if "lineas" in datos else None,
                datos.get("observaciones"),
                visto=datos.get("visto"),
            )
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(svc.tablero(plan))

    def update(self, request, pk=None):
        return self.partial_update(request, pk)

    def destroy(self, request, pk=None):
        plan = self.get_object()
        try:
            svc.eliminar_borrador(plan)
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # --------------------------------------------------------------- acciones

    @action(detail=True, methods=["post"])
    def publicar(self, request, pk=None):
        try:
            plan = svc.publicar(self.get_object(), request.user)
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(svc.tablero(plan))

    @action(detail=True, methods=["post"])
    def reprogramar(self, request, pk=None):
        entrada = CronogramaReprogramarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        try:
            plan = svc.reprogramar(
                self.get_object(), request.user, datos["motivo"], _lineas(datos["lineas"]),
                datos.get("observaciones"), version=datos.get("version"),
            )
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(svc.tablero(plan))

    @action(detail=True, methods=["post"])
    def cerrar(self, request, pk=None):
        try:
            plan = svc.cerrar(self.get_object(), request.user)
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(svc.tablero(plan))

    @action(detail=True, methods=["post"], url_path="siguiente-ciclo")
    def siguiente_ciclo(self, request, pk=None):
        try:
            nuevo = svc.siguiente_ciclo(self.get_object(), request.user)
        except svc.ProgramacionError as exc:
            return _error(exc)
        return Response(svc.tablero(nuevo), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def tablero(self, request, pk=None):
        return Response(svc.tablero(self.get_object()))

    @action(detail=True, methods=["get"])
    def historial(self, request, pk=None):
        return Response(svc.historial(self.get_object()))

    @action(detail=True, methods=["get"])
    def documento(self, request, pk=None):
        """«Ver cronograma». Parámetro opcional: version (para una versión anterior)."""
        try:
            version = _entero_param(request.query_params.get("version"), "version")
            return Response(svc.documento(self.get_object(), version=version))
        except svc.ProgramacionError as exc:
            return _error(exc)

    @action(detail=True, methods=["get"])
    def evaluacion(self, request, pk=None):
        try:
            return Response(svc.evaluacion(self.get_object()))
        except svc.ProgramacionError as exc:
            return _error(exc)

    @action(detail=True, methods=["get"])
    def cola(self, request, pk=None):
        """Cola de trabajo. Parámetros opcionales: jornada, equipo, version, historial (1)."""
        try:
            return Response(cola_svc.cola(
                self.get_object(),
                jornada=_fecha_param(request.query_params.get("jornada"), "jornada"),
                equipo_id=_entero_param(request.query_params.get("equipo"), "equipo"),
                version=_entero_param(request.query_params.get("version"), "version"),
                con_historial=request.query_params.get("historial", "").lower() in {"1", "true"},
            ))
        except svc.ProgramacionError as exc:
            return _error(exc)

    @action(detail=True, methods=["post"])
    def habilitar(self, request, pk=None):
        entrada = HabilitarJornadaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        plan = self.get_object()
        try:
            creadas = cola_svc.habilitar(
                plan, request.user, entrada.validated_data["jornada"],
                [dict(l) for l in entrada.validated_data["lineas"]],
            )
            datos = cola_svc.cola(plan, jornada=entrada.validated_data["jornada"])
        except svc.ProgramacionError as exc:
            return _error(exc)
        datos["mensaje"] = f"Jornada habilitada: {len(creadas)} trabajo(s) en {creadas[0].referencia}."
        return Response(datos, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="retirar-habilitacion")
    def retirar_habilitacion(self, request, pk=None):
        entrada = RetirarHabilitacionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        plan = self.get_object()
        try:
            retiradas = cola_svc.retirar_varias(plan, request.user, entrada.validated_data["habilitaciones"],
                                                entrada.validated_data["motivo"])
            datos = cola_svc.cola(plan, jornada=_fecha_param(request.query_params.get("jornada"), "jornada"))
        except svc.ProgramacionError as exc:
            return _error(exc)
        datos["mensaje"] = f"Saldo de {', '.join(h.referencia for h in retiradas)} retirado. Lo hecho se conserva."
        return Response(datos)

    @action(detail=True, methods=["post"], url_path="reordenar-cola")
    def reordenar_cola(self, request, pk=None):
        """Orden de los trabajos abiertos de una máquina: todos sus ids, del primero al último."""
        entrada = ReordenarColaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        plan = self.get_object()
        datos = entrada.validated_data
        try:
            cola_svc.reordenar(plan, request.user, datos["jornada"], datos["equipo"], datos["habilitaciones"])
            return Response(cola_svc.cola(plan, jornada=datos["jornada"]))
        except svc.ProgramacionError as exc:
            return _error(exc)

    # ------------------------------------------------------------ colecciones

    @action(detail=False, methods=["get"], url_path="tablero-integral")
    def tablero_integral(self, request):
        """Suma de todas las áreas. Parámetros: semana (cualquier día), incluir_borradores."""
        try:
            fecha = _fecha_param(request.query_params.get("semana"), "semana") or svc.jornada_operativa()
        except svc.ProgramacionError as exc:
            return _error(exc)
        incluir = request.query_params.get("incluir_borradores", "").lower() in {"1", "true", "si", "sí"}
        return Response(svc.tablero_integral(fecha, incluir_borradores=incluir))

    @action(detail=False, methods=["get"])
    def pendientes(self, request):
        """IDs del área con saldo por programar. Parámetros: area (obligatorio), cronograma, search."""
        try:
            area = AreaProduccion.objects.get(pk=request.query_params.get("area"))
        except (AreaProduccion.DoesNotExist, ValueError, TypeError):
            return Response({"detail": "Indica un área válida.", "campo": "area"}, status=status.HTTP_400_BAD_REQUEST)
        plan = None
        if request.query_params.get("cronograma"):
            plan = PlanProduccion.objects.filter(pk=request.query_params["cronograma"]).first()
        return Response(svc.pendientes(area, plan, request.query_params.get("search", "")))

    @action(detail=False, methods=["get"])
    def panel(self, request):
        """Panel aeropuerto: estado y trabajo de cada máquina en la jornada en curso. Parámetro: area (obligatorio)."""
        try:
            area = AreaProduccion.objects.get(pk=request.query_params.get("area"))
        except (AreaProduccion.DoesNotExist, ValueError, TypeError):
            return Response({"detail": "Indica un área válida.", "campo": "area"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(panel_service.panel(area))

    @action(detail=False, methods=["get"], url_path="trabajos-dia")
    def trabajos_dia(self, request):
        """Trabajos del día por máquina y resumen de cada área. Parámetros opcionales: jornada, area (su detalle)."""
        try:
            return Response(trabajos_dia_service.trabajos_dia(
                jornada=_fecha_param(request.query_params.get("jornada"), "jornada"),
                area_id=_entero_param(request.query_params.get("area"), "area"),
            ))
        except svc.ProgramacionError as exc:
            return _error(exc)

    @action(detail=False, methods=["get"])
    def areas(self, request):
        """Áreas de producción con sus máquinas (para los tableros)."""
        return Response({
            "areas": svc.areas_con_maquinas(),
            "jornada_operativa": svc.jornada_operativa().isoformat(),
            "puede_programar": svc.puede_programar(request.user),
        })
