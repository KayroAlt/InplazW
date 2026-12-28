"""
Liberación de una OT antes de producir: Comercial la acepta y Almacenes homologa su producto.

La aceptación está en `revision_comercial_service`; aquí van la homologación y la lectura
de la pantalla. Sin ambas, `iniciar` rechaza la primera etapa.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.notificacion.services import crear_notificacion_unica
from apps.produccion.models import OrdenProduccion
from apps.produccion.permisos import GRUPO_JEFE, puede_gestionar
from apps.produccion.services import programacion_service as prog
from apps.productos.models import Producto
from apps.productos.services.homologacion_service import producto_version_de_pedido_detalle

Revision = OrdenProduccion.EstadoRevisionComercial
Homologacion = Producto.EstadoHomologacion

PASOS = {
    "aceptar": "Por aceptar",
    "rechazada": "Rechazada por Comercial",
    "homologar": "Por homologar",
    "no_homologado": "Homologación rechazada",
    "lista": "Lista para producir",
}

_ESPEC = "pedido_detalle__especificacion_producto_solicitado_version__especificacion_producto_solicitado"
_ESPEC_EVALUADA = (
    "evaluacion_viabilidad__evaluacion_comercial"
    "__especificacion_producto_solicitado_version__especificacion_producto_solicitado"
)
RUTAS_VERSION = (
    "pedido_detalle__producto_version",
    f"{_ESPEC}__producto_version_creado",
    "evaluacion_viabilidad__producto_version",
    f"{_ESPEC_EVALUADA}__producto_version_creado",
)

FICHA_VERSION = (
    ("Capas", "capas"), ("Micraje", "micraje"), ("Color", "color_bolsa"),
    ("Impresión", "impresion"), ("Cara de impresión", "cara_impresion"),
    ("Colores de impresión", "color_impresion"), ("Tratamiento", "tratamiento_impresion"),
    ("Arte cara A", "denominacion_arte_cara_a"), ("Arte cara B", "denominacion_arte_cara_b"),
    ("Refilado", "refilado"), ("Laminado", "laminado"), ("Apto para alimentos", "apto_alimento"),
)
FICHA_BOLSA = (
    ("Fuelle", "fuelle"), ("Tipo de sello", "tipo_sello"), ("Troquel", "tipo_troquel"),
    ("Pestaña", "pestana"), ("Acabado especial", "acabado_especial"),
)


def _ordenes():
    return OrdenProduccion.objects.select_related(
        "pedido_detalle__pedido__cuenta_comercial__ejecutivo_asignado",
        *[f"{ruta}__producto__homologado_por" for ruta in RUTAS_VERSION],
        *[f"{ruta}__especificacion_bolsa" for ruta in RUTAS_VERSION],
        "revisada_comercialmente_por",
    )


def _version(orden):
    return producto_version_de_pedido_detalle(orden.pedido_detalle, orden.evaluacion_viabilidad)


def _nombre(usuario):
    return (usuario.get_full_name() or usuario.username) if usuario else ""


def _legible(objeto, campo):
    display = getattr(objeto, f"get_{campo}_display", None)
    valor = display() if display else getattr(objeto, campo)
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, (list, tuple)):
        return ", ".join(str(v) for v in valor)
    return "" if valor is None else str(valor)


def _ficha(version):
    if version is None:
        return []
    filas = [(etiqueta, _legible(version, campo)) for etiqueta, campo in FICHA_VERSION]
    bolsa = getattr(version, "especificacion_bolsa", None)
    if bolsa is not None:
        filas += [(etiqueta, _legible(bolsa, campo)) for etiqueta, campo in FICHA_BOLSA]
    return [{"campo": etiqueta, "valor": valor} for etiqueta, valor in filas if valor]


def _paso(orden, producto):
    if orden.estado_revision_comercial == Revision.PENDIENTE:
        return "aceptar"
    if orden.estado_revision_comercial == Revision.RECHAZADA:
        return "rechazada"
    if producto is None or producto.estado_homologacion == Homologacion.PENDIENTE:
        return "homologar"
    return "lista" if producto.estado_homologacion == Homologacion.HOMOLOGADO else "no_homologado"


def _orden_json(orden, ctx):
    version = _version(orden)
    producto = version.producto if version else None
    paso = _paso(orden, producto)
    basico = ctx.json_basico()
    return {
        **{k: basico[k] for k in ("orden_produccion", "pedido", "producto", "objetivo", "kg_objetivo", "ruta")},
        "lote": orden.lote or "",
        "observaciones": orden.observaciones,
        "ficha": _ficha(version),
        "paso": paso,
        "paso_label": PASOS[paso],
        "revision": {
            "estado": orden.estado_revision_comercial,
            "usuario": _nombre(orden.revisada_comercialmente_por),
            "fecha": orden.fecha_revision_comercial,
            "observaciones": orden.observaciones_revision_comercial,
        },
        # None: el detalle no tiene un producto de catálogo que se pueda homologar.
        "homologacion": {
            "producto": {"id": producto.id, "codigo": producto.codigo, "nombre": producto.nombre},
            "estado": producto.estado_homologacion,
            "numero": producto.numero_homologacion or "",
            "usuario": _nombre(producto.homologado_por),
            "fecha": producto.fecha_homologacion,
            "observaciones": producto.observaciones_homologacion,
            "impreso": version.impresion,
        } if producto else None,
    }


def listar(usuario):
    """OT de pedidos en seguimiento que aún no terminaron, con lo que falta para producirlas."""
    indice = prog.indice_cartera()
    ordenes = (
        _ordenes().filter(id__in=list(indice), pedido_detalle__isnull=False)
        .exclude(estado__in=(OrdenProduccion.Estado.CANCELADA, OrdenProduccion.Estado.COMPLETADA))
        .order_by("id")
    )
    return {
        "puede_aceptar": usuario.has_perm("comercial.approve_pedido_comercial"),
        "puede_homologar": usuario.has_perm("productos.homologar_producto"),
        "puede_reenviar": puede_gestionar(usuario),
        "ordenes": [_orden_json(orden, indice[orden.id]) for orden in ordenes],
    }


def _avisar(orden, producto, homologado, motivo, ahora):
    """Avisa al Jefe de Producción y al ejecutivo del pedido del resultado de la homologación."""
    destinatarios = {
        u.id: u for u in get_user_model().objects.filter(groups__name=GRUPO_JEFE, is_active=True)
    }
    ejecutivo = orden.pedido_detalle.pedido.cuenta_comercial.ejecutivo_asignado
    if ejecutivo is not None and ejecutivo.is_active:
        destinatarios[ejecutivo.id] = ejecutivo
    for usuario in destinatarios.values():
        crear_notificacion_unica(
            usuario=usuario,
            clave_evento=f"producto:{producto.id}:homologacion:{usuario.id}:{ahora:%Y%m%d%H%M%S%f}",
            tipo="producto_homologado" if homologado else "producto_homologacion_rechazada",
            titulo="Producto homologado" if homologado else "Homologación rechazada",
            mensaje=(
                f"El producto {producto.nombre} de la orden {orden.numero} fue homologado "
                f"con el número {producto.numero_homologacion}."
                if homologado else
                f"Almacenes rechazó la homologación de {producto.nombre}, orden {orden.numero}. Motivo: {motivo}"
            ),
            prioridad="media" if homologado else "alta",
            entidad_tipo="orden_produccion",
            entidad_id=orden.id,
        )


@transaction.atomic
def homologar_producto_de_orden(orden_id, usuario, decision, numero="", observaciones=""):
    """Homologa o rechaza el producto de la OT. Vale para todas las OT de ese producto."""
    orden = _ordenes().select_for_update(of=("self",)).get(pk=orden_id)
    if orden.pedido_detalle_id is None:
        return {"exito": False, "mensaje": "La orden no está vinculada a un producto de un pedido."}
    if orden.estado in (OrdenProduccion.Estado.CANCELADA, OrdenProduccion.Estado.COMPLETADA):
        return {"exito": False, "mensaje": "La orden de trabajo ya está cancelada o completada."}
    if orden.estado_revision_comercial != Revision.ACEPTADA:
        return {"exito": False, "mensaje": "Comercial debe aceptar la orden de trabajo antes de homologar."}
    version = _version(orden)
    if version is None:
        return {"exito": False, "mensaje": "La orden no tiene un producto de catálogo asociado para homologar."}

    producto = Producto.objects.select_for_update().get(pk=version.producto_id)
    if producto.estado_homologacion == Homologacion.HOMOLOGADO:
        return {"exito": False, "mensaje": "El producto ya está homologado."}

    homologado = decision == "homologar"
    if homologado:
        if Producto.objects.filter(numero_homologacion__iexact=numero).exclude(pk=producto.pk).exists():
            return {"exito": False, "mensaje": f"El número de homologación {numero} ya pertenece a otro producto."}
        producto.numero_homologacion = numero
    ahora = timezone.now()
    producto.estado_homologacion = Homologacion.HOMOLOGADO if homologado else Homologacion.RECHAZADO
    producto.homologado_por = usuario
    producto.fecha_homologacion = ahora
    producto.observaciones_homologacion = observaciones
    producto.save(update_fields=[
        "estado_homologacion", "numero_homologacion", "homologado_por",
        "fecha_homologacion", "observaciones_homologacion", "updated_at",
    ])
    _avisar(orden, producto, homologado, observaciones, ahora)
    return {
        "exito": True,
        "mensaje": (
            f"{producto.nombre} quedó homologado con el número {numero}." if homologado
            else f"Se rechazó la homologación de {producto.nombre}."
        ),
        "orden_produccion": orden.id,
        "producto": producto.id,
        "estado_homologacion": producto.estado_homologacion,
    }
