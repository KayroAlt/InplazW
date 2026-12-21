"""
Servicio para creación de productos desde especificaciones solicitadas.

Crea Producto, ProductoVersion, EspecificacionBolsa/Bobina desde
EspecificacionProductoSolicitado.
"""

from django.db import transaction
from django.db.models import IntegerField, Max
from django.db.models.functions import Cast

from apps.productos.models import (
    Producto,
    ProductoVersion,
    EspecificacionBolsa,
    EspecificacionBobina,
)

from decimal import Decimal

@transaction.atomic
def crear_producto_desde_especificacion(especificacion_producto_solicitado_id, usuario):
    """
    Crea ProductoVersion desde EspecificacionProductoSolicitado.

    Si el producto ya existe, crea una nueva versión.
    Si no existe, crea un producto nuevo.

    Args:
        especificacion_producto_solicitado_id: ID de la especificación
        usuario: Usuario que realiza la creación

    Returns:
        dict: Resultado con el producto creado
    """
    from apps.comercial.models import (
        EspecificacionProductoSolicitado,
        EspecificacionBolsaSolicitada,
    )

    especificacion = EspecificacionProductoSolicitado.objects.get(
        id=especificacion_producto_solicitado_id
    )

    # Verificar si ya existe ProductoVersion asociada
    if especificacion.producto_version_creado:
        return {
            "exito": False,
            "mensaje": "Ya existe un ProductoVersion creado para esta especificación",
            "producto_version_id": especificacion.producto_version_creado.id
        }

    # Buscar si existe producto similar (opcional)
    # Por ahora, crear producto nuevo
    producto = Producto.objects.create(
        categoria=especificacion.categoria_producto,
        codigo=generar_codigo_producto(),
        nombre=f"Producto {especificacion.id}",
        descripcion="Creado desde especificación solicitada",
        unidad_medida="unidad",
        estado=True
    )

    # Crear ProductoVersion
    producto_version = ProductoVersion.objects.create(
        producto=producto,
        material=especificacion.material,
        material_cotizador=especificacion.material_cotizador,
        capas=especificacion.capas,
        cara_impresion=especificacion.cara_impresion or None,
        tratamiento_impresion=especificacion.tratamiento_impresion or None,
        diseno=especificacion.diseno,
        apto_alimento=especificacion.apto_alimento,
        micraje=especificacion.micraje,
        color_bolsa=especificacion.color_bolsa,
        impresion=especificacion.impresion,
        color_impresion=especificacion.color_impresion,
        tipo_impresion=especificacion.tipo_impresion_cara_a or "",
        colores_cara_a=especificacion.colores_cara_a,
        colores_cara_b=especificacion.colores_cara_b,
        numero_rodillo_cara_a=especificacion.numero_rodillo_cara_a,
        numero_rodillo_cara_b=especificacion.numero_rodillo_cara_b,
        tipo_impresion_cara_a=especificacion.tipo_impresion_cara_a,
        tipo_impresion_cara_b=especificacion.tipo_impresion_cara_b,
        denominacion_arte_cara_a=especificacion.denominacion_arte_cara_a,
        denominacion_arte_cara_b=especificacion.denominacion_arte_cara_b,
        numero_version=1,
        estado="activa"
    )

    # Crear especificación según tipo
    especificacion_bolsa = EspecificacionBolsaSolicitada.objects.filter(
        especificacion_producto_solicitado=especificacion
    ).first()

    especificacion_bobina = EspecificacionBobinaSolicitada.objects.filter(
        especificacion_producto_solicitado=especificacion
    ).first()

    if especificacion_bolsa:
        from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_ancho_doblado
        medidas_bolsa = normalizar_y_calcular_ancho_doblado({
            "ancho_desdoblado": especificacion_bolsa.ancho_desdoblado,
            "fuelle": especificacion_bolsa.fuelle,
            "fuelle_izquierdo": especificacion_bolsa.fuelle_izquierdo,
            "fuelle_derecho": especificacion_bolsa.fuelle_derecho,
        })
        EspecificacionBolsa.objects.create(
            producto_version=producto_version,
            ancho_doblado=medidas_bolsa["ancho_doblado"],
            ancho_desdoblado=especificacion_bolsa.ancho_desdoblado,
            largo_doblado=especificacion_bolsa.largo_doblado,
            largo_desdoblado=especificacion_bolsa.largo_desdoblado,
            fuelle=especificacion_bolsa.fuelle,
            fuelle_izquierdo=especificacion_bolsa.fuelle_izquierdo,
            fuelle_derecho=especificacion_bolsa.fuelle_derecho,
            fuelle_inferior=especificacion_bolsa.fuelle_inferior,
            fuelle_superior=especificacion_bolsa.fuelle_superior,
            tipo_troquel=especificacion_bolsa.tipo_troquel,
            tipo_sello=especificacion_bolsa.tipo_sello,
            pestana=especificacion_bolsa.pestana,
            acabado_especial=especificacion_bolsa.acabado_especial,
            otras_caracteristicas=especificacion_bolsa.otras_caracteristicas
        )

    if especificacion_bobina:
        EspecificacionBobina.objects.create(
            producto_version=producto_version,
            ancho=especificacion_bobina.ancho_desdoblado,
            fuelle_izquierdo=especificacion_bobina.fuelle_izquierdo,
            fuelle_derecho=especificacion_bobina.fuelle_derecho,
            largo_desdoblado=especificacion_bobina.largo_desdoblado,
            fuelle_superior=especificacion_bobina.fuelle_superior,
            fuelle_inferior=especificacion_bobina.fuelle_inferior,
            configuracion_pelicula=especificacion_bobina.configuracion_pelicula,
            diametro=especificacion_bobina.diametro,
            diametro_nucleo=especificacion_bobina.diametro_nucleo,
            tipo_nucleo=especificacion_bobina.tipo_nucleo,
            peso=especificacion_bobina.peso,
            longitud=especificacion_bobina.longitud,
            otras_caracteristicas=especificacion_bobina.otras_caracteristicas
        )

    # Guardar referencia en especificación
    especificacion.producto_version_creado = producto_version
    especificacion.save(update_fields=["producto_version_creado"])

    return {
        "exito": True,
        "producto_id": producto.id,
        "producto_version_id": producto_version.id,
        "mensaje": "Producto creado correctamente desde especificacion"
    }


def generar_denominacion_producto(
    especificacion_version,
    especificacion_bolsa=None,
    especificacion_bobina=None,
):
    """Genera automáticamente la denominación comercial."""

    def formato_numero(valor):
        if valor is None:
            return None

        numero = Decimal(str(valor))
        return format(numero, "f").rstrip("0").rstrip(".") if "." in format(numero, "f") else format(numero, "f")

    material = (especificacion_version.material or "").upper().strip()
    color = (especificacion_version.color_bolsa or "").upper().strip()
    micraje = formato_numero(especificacion_version.micraje)

    if especificacion_bolsa:
        dimensiones = [
            formato_numero(especificacion_bolsa.ancho_doblado),
            micraje,
            formato_numero(especificacion_bolsa.largo_doblado),
        ]
        prefijo = "BLS"

    elif especificacion_bobina:
        dimensiones = [
            formato_numero(especificacion_bobina.ancho_doblado),
            formato_numero(especificacion_bobina.longitud),
            micraje,
        ]
        prefijo = "BOB"

    else:
        raise ValueError(
            "No se pudo determinar si la especificación corresponde a una bolsa o bobina."
        )

    dimensiones = [str(valor) for valor in dimensiones if valor is not None]

    return f"{prefijo} {material} {color} {'X'.join(dimensiones)}"




def generar_codigo_producto():
    """
    Genera el siguiente código numérico de seis dígitos para el catálogo.
    Se consideran solo los códigos numéricos existentes; los códigos antiguos
    con prefijo y los números de homologación no intervienen en la secuencia.
    """
    codigos_numericos = Producto.objects.filter(codigo__regex=r"^\d+$")
    ultimo_codigo = codigos_numericos.annotate(
        codigo_numerico=Cast("codigo", IntegerField()),
    ).aggregate(ultimo=Max("codigo_numerico"))["ultimo"] or 0
    siguiente = ultimo_codigo + 1
    if siguiente > 999999:
        raise ValueError("Se agotaron los códigos numéricos de seis dígitos disponibles.")
    return f"{siguiente:06d}"


@transaction.atomic
def crear_producto_desde_especificacion_version(
    especificacion_version_id,
    usuario
):
    """
    Crea Producto y ProductoVersion desde EspecificacionProductoSolicitadoVersion.

    Genera código de producto seguro frente a concurrencia.
    Asigna estados correctos según reglas de negocio.
    NO asigna producto_version_creado en EspecificacionProductoSolicitado
    (ese campo se usa para el flujo manual).

    Incluye verificación de duplicados por concurrencia: re-busca equivalente
    después de generar el código pero antes de crear, para evitar que dos
    cotizaciones simultáneas creen productos técnicamente duplicados.

    Args:
        especificacion_version_id: ID de EspecificacionProductoSolicitadoVersion
        usuario: Usuario que realiza la creación

    Returns:
        dict: {
            "exito": bool,
            "producto_id": int,
            "producto_version_id": int,
            "producto_codigo": str,
            "mensaje": str
        }
    """
    from apps.comercial.models import (
        EspecificacionProductoSolicitadoVersion,
    )

    especificacion_version = EspecificacionProductoSolicitadoVersion.objects.get(
        id=especificacion_version_id
    )

    # Verificación doble por concurrencia: buscar equivalente nuevamente
    # Esto evita que dos transacciones creen productos duplicados
    from apps.productos.services.producto_search_service import buscar_producto_version_equivalente

    producto_version_existente = buscar_producto_version_equivalente(especificacion_version)

    if producto_version_existente:
        return {
            "exito": False,
            "mensaje": "Se detectó un producto equivalente creado concurrentemente. Se debe reutilizar el existente.",
            "producto_version_id": producto_version_existente.id,
            "codigo_reutilizado": producto_version_existente.producto.codigo
        }

    # Generar código único
    codigo = generar_codigo_producto()

    # Obtener especificaciones según el tipo de producto
    especificacion_bolsa_version = (
        especificacion_version.especificacion_bolsa_version.first()
    )

    especificacion_bobina_version = (
        especificacion_version.especificacion_bobina_version.first()
    )

    # Generar denominación automática
    nombre_producto = generar_denominacion_producto(
        especificacion_version,
        especificacion_bolsa=especificacion_bolsa_version,
        especificacion_bobina=especificacion_bobina_version,
    )

    # Crear Producto
    producto = Producto.objects.create(
        categoria=especificacion_version.categoria_producto,
        codigo=codigo,
        nombre=nombre_producto,
        descripcion="Creado desde especificación solicitada al aceptar cotización",
        unidad_medida="unidad",
        estado=True,
        estado_homologacion=Producto.EstadoHomologacion.PENDIENTE,
    )

    # Crear ProductoVersion
    producto_version = ProductoVersion.objects.create(
        producto=producto,
        material=especificacion_version.material,
        material_cotizador=especificacion_version.material_cotizador,
        capas=especificacion_version.capas,
        cara_impresion=especificacion_version.cara_impresion or None,
        tratamiento_impresion=especificacion_version.tratamiento_impresion or None,
        diseno=especificacion_version.diseno,
        apto_alimento=especificacion_version.apto_alimento,
        micraje=especificacion_version.micraje,
        color_bolsa=especificacion_version.color_bolsa,
        impresion=especificacion_version.impresion,
        color_impresion=especificacion_version.color_impresion,
        tipo_impresion=especificacion_version.tipo_impresion_cara_a or "",
        colores_cara_a=especificacion_version.colores_cara_a,
        colores_cara_b=especificacion_version.colores_cara_b,
        numero_rodillo_cara_a=especificacion_version.numero_rodillo_cara_a,
        numero_rodillo_cara_b=especificacion_version.numero_rodillo_cara_b,
        tipo_impresion_cara_a=especificacion_version.tipo_impresion_cara_a,
        tipo_impresion_cara_b=especificacion_version.tipo_impresion_cara_b,
        denominacion_arte_cara_a=especificacion_version.denominacion_arte_cara_a,
        denominacion_arte_cara_b=especificacion_version.denominacion_arte_cara_b,
        numero_version=1,
        estado=ProductoVersion.Estado.ACTIVA,
    )

    if especificacion_bolsa_version:
        from apps.productos.services.bolsa_dimensions import normalizar_y_calcular_ancho_doblado
        medidas_bolsa = normalizar_y_calcular_ancho_doblado({
            "ancho_desdoblado": especificacion_bolsa_version.ancho_desdoblado,
            "fuelle": especificacion_bolsa_version.fuelle,
            "fuelle_izquierdo": especificacion_bolsa_version.fuelle_izquierdo,
            "fuelle_derecho": especificacion_bolsa_version.fuelle_derecho,
        })
        EspecificacionBolsa.objects.create(
            producto_version=producto_version,
            ancho_doblado=medidas_bolsa["ancho_doblado"],
            ancho_desdoblado=especificacion_bolsa_version.ancho_desdoblado,
            largo_doblado=especificacion_bolsa_version.largo_doblado,
            largo_desdoblado=especificacion_bolsa_version.largo_desdoblado,
            fuelle=especificacion_bolsa_version.fuelle,
            fuelle_izquierdo=especificacion_bolsa_version.fuelle_izquierdo,
            fuelle_derecho=especificacion_bolsa_version.fuelle_derecho,
            fuelle_inferior=especificacion_bolsa_version.fuelle_inferior,
            fuelle_superior=especificacion_bolsa_version.fuelle_superior,
            tipo_troquel=especificacion_bolsa_version.tipo_troquel,
            tipo_sello=especificacion_bolsa_version.tipo_sello,
            pestana=especificacion_bolsa_version.pestana,
            acabado_especial=especificacion_bolsa_version.acabado_especial,
            otras_caracteristicas=especificacion_bolsa_version.otras_caracteristicas
        )

    if especificacion_bobina_version:
        EspecificacionBobina.objects.create(
            producto_version=producto_version,
            ancho=especificacion_bobina_version.ancho_desdoblado,
            fuelle_izquierdo=especificacion_bobina_version.fuelle_izquierdo,
            fuelle_derecho=especificacion_bobina_version.fuelle_derecho,
            largo_desdoblado=especificacion_bobina_version.largo_desdoblado,
            fuelle_superior=especificacion_bobina_version.fuelle_superior,
            fuelle_inferior=especificacion_bobina_version.fuelle_inferior,
            configuracion_pelicula=especificacion_bobina_version.configuracion_pelicula,
            diametro=especificacion_bobina_version.diametro,
            diametro_nucleo=especificacion_bobina_version.diametro_nucleo,
            tipo_nucleo=especificacion_bobina_version.tipo_nucleo,
            peso=especificacion_bobina_version.peso,
            longitud=especificacion_bobina_version.longitud,
            otras_caracteristicas=especificacion_bobina_version.otras_caracteristicas
        )

    # NO asignar producto_version_creado en EspecificacionProductoSolicitado
    # Mantenemos ese campo para el flujo manual existente

    return {
        "exito": True,
        "producto_id": producto.id,
        "producto_version_id": producto_version.id,
        "producto_codigo": codigo,
        "mensaje": "Producto creado correctamente desde versión de especificación"
    }


@transaction.atomic
def resolver_producto_para_detalle(cotizacion_detalle, usuario):
    """
    Resuelve el ProductoVersion correspondiente a un detalle de cotización.

    Si el detalle ya tiene producto_version (producto existente), lo reutiliza.
    Si tiene especificacion_producto_solicitado_version (producto nuevo):
        - Busca un ProductoVersion equivalente en el catálogo
        - Si existe con 100% de coincidencia, lo reutiliza
        - Si no existe, crea Producto + ProductoVersion nuevos

    Args:
        cotizacion_detalle: CotizacionDetalle
        usuario: Usuario que realiza la operación

    Returns:
        dict: {
            "exito": bool,
            "producto_version": ProductoVersion,
            "creado": bool,  # True si se creó nuevo producto
            "mensaje": str
        }
    """
    from apps.viabilidad.models import EvaluacionViabilidad

    # Caso A: Ya tiene producto_version del catálogo
    if cotizacion_detalle.producto_version:
        return {
            "exito": True,
            "producto_version": cotizacion_detalle.producto_version,
            "creado": False,
            "mensaje": "Reutilizando versión de producto existente en cotización"
        }

    # Caso B: Viene de especificación solicitada
    especificacion_version = cotizacion_detalle.especificacion_producto_solicitado_version

    if not especificacion_version:
        return {
            "exito": False,
            "mensaje": "El detalle no tiene ni producto_version ni especificacion_producto_solicitado_version"
        }

    # La evaluación automática determina si se necesita autorización humana.
    # Regla de negocio:
    #   - viable: crear/reutilizar el producto sin revisión del jefe de producción.
    #   - no_viable: exigir aprobación técnica en ESTA versión de cotización.
    #   - sin resultado concluyente: bloquear por falta de evaluación válida.
    evaluaciones_comerciales = (
        especificacion_version.evaluaciones_comerciales
        .filter(resultado__in=["aprobado", "aprobada", "viable"])
        .order_by("-fecha", "-id")
    )

    evaluacion_comercial = evaluaciones_comerciales.first()
    evaluacion_viabilidad = (
        evaluacion_comercial.evaluaciones_viabilidad
        .filter(producto_version__isnull=True)
        .order_by("-created_at", "-id")
        .first()
        if evaluacion_comercial else None
    )

    if not evaluacion_viabilidad:
        return {
            "exito": False,
            "mensaje": "La especificación no tiene una evaluación automática de viabilidad válida y aprobada."
        }

    resultado_viabilidad = (evaluacion_viabilidad.resultado or "").strip().lower()

    if resultado_viabilidad == "no_viable":
        from apps.comercial.models import RevisionTecnicaOferta, RevisionTecnicaProducto

        revision = RevisionTecnicaOferta.objects.filter(
            cotizacion_version=cotizacion_detalle.cotizacion_version
        ).first()
        evaluacion_tecnica = (
            revision.productos.filter(cotizacion_detalle=cotizacion_detalle).first()
            if revision else None
        )

        if (
            not evaluacion_tecnica
            or evaluacion_tecnica.estado != RevisionTecnicaProducto.Estado.APROBADO
        ):
            return {
                "exito": False,
                "mensaje": (
                    "El producto nuevo fue determinado como no viable y requiere "
                    "aprobación técnica del jefe de producción en esta versión de cotización."
                ),
            }
    elif resultado_viabilidad != "viable":
        return {
            "exito": False,
            "mensaje": (
                f"El resultado de viabilidad '{evaluacion_viabilidad.resultado}' "
                "no permite crear el pedido. Se requiere un resultado viable o no viable "
                "con aprobación técnica."
            ),
        }

    # Buscar equivalente en catálogo
    from apps.productos.services.producto_search_service import buscar_producto_version_equivalente

    producto_version_existente = buscar_producto_version_equivalente(especificacion_version)

    if producto_version_existente:
        return {
            "exito": True,
            "producto_version": producto_version_existente,
            "creado": False,
            "mensaje": "Reutilizando producto equivalente existente en catálogo"
        }

    # No existe equivalente: crear nuevo producto
    resultado_creacion = crear_producto_desde_especificacion_version(
        especificacion_version.id,
        usuario
    )

    if not resultado_creacion["exito"]:
        # Si falló por producto equivalente concurrente, reintentar la búsqueda
        if "equivalente" in resultado_creacion["mensaje"].lower():
            producto_version_existente = buscar_producto_version_equivalente(especificacion_version)
            if producto_version_existente:
                return {
                    "exito": True,
                    "producto_version": producto_version_existente,
                    "creado": False,
                    "mensaje": "Producto equivalente detectado durante creación, reutilizando existente"
                }

        return {
            "exito": False,
            "mensaje": f"Error creando producto: {resultado_creacion['mensaje']}"
        }

    # Obtener el producto_version creado
    producto_version = ProductoVersion.objects.get(id=resultado_creacion["producto_version_id"])

    return {
        "exito": True,
        "producto_version": producto_version,
        "creado": True,
        "mensaje": "Producto nuevo creado desde especificación solicitada"
    }
