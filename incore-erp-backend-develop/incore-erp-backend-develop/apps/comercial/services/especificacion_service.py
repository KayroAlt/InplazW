"""
Servicio para gestión de versionamiento de especificaciones de producto.

Maneja el versionamiento de especificaciones cuando el cliente modifica el requerimiento
y detecta si los cambios requieren nueva evaluación de viabilidad.
"""

from django.db import transaction
from apps.comercial.models import (
    SolicitudComercial,
    EspecificacionProductoSolicitado,
    EspecificacionProductoSolicitadoVersion,
    EspecificacionBolsaSolicitada,
    EspecificacionBolsaSolicitadaVersion,
    EspecificacionBobinaSolicitada,
    EspecificacionBobinaSolicitadaVersion,
)


def _snapshot_values(instance, overrides, excluded_fields):
    """Return concrete model fields suitable for creating a historical copy."""
    values = {}
    for field in instance._meta.concrete_fields:
        if field.primary_key or field.name in excluded_fields or field.name in {
            "created_at", "updated_at", "fecha_version", "usuario",
            "motivo_cambio", "version",
        }:
            continue
        key = field.name
        value = getattr(instance, field.attname)
        if key in overrides:
            value = overrides[key]
        elif field.attname in overrides:
            value = overrides[field.attname]
        values[field.attname] = value
    return values


@transaction.atomic
def crear_version_especificacion(
    solicitud_id,
    especificacion_producto_solicitado_id,
    usuario,
    motivo_cambio,
    datos_nuevos,
):
    solicitud = SolicitudComercial.objects.get(id=solicitud_id)

    especificacion = solicitud.especificaciones_producto.filter(
        id=especificacion_producto_solicitado_id
    ).first()

    if not especificacion:
        return {
            "exito": False,
            "mensaje": (
                "La especificación indicada no pertenece a esta solicitud."
            ),
            "solicitud_id": solicitud_id,
            "especificacion_id": especificacion_producto_solicitado_id,
        }
    
    datos_nuevos = dict(datos_nuevos or {})

    # Si la versión cambia el material/color comercial, resolverlo desde el
    # catálogo y congelar también su tipo de plástico en la versión.
    if "material_cotizador" in datos_nuevos:
        from apps.cotizador.models import MaterialCotizador

        material_id = datos_nuevos.get("material_cotizador")
        if material_id in (None, ""):
            return {
                "exito": False,
                "mensaje": "Debe seleccionar un material activo del Cotizador.",
                "solicitud_id": solicitud_id,
                "especificacion_id": especificacion_producto_solicitado_id,
            }
        material_cotizador = MaterialCotizador.objects.filter(
            pk=material_id,
            activo=True,
        ).first()
        if not material_cotizador:
            return {
                "exito": False,
                "mensaje": "El material seleccionado no existe o está inactivo.",
                "solicitud_id": solicitud_id,
                "especificacion_id": especificacion_producto_solicitado_id,
            }
        if not material_cotizador.tipo_material:
            return {
                "exito": False,
                "mensaje": "El material seleccionado no tiene un tipo de plástico configurado.",
                "solicitud_id": solicitud_id,
                "especificacion_id": especificacion_producto_solicitado_id,
            }
        if material_cotizador.tipo_material not in dict(
            EspecificacionProductoSolicitado.Material.choices
        ):
            return {
                "exito": False,
                "mensaje": "El tipo de plástico del material seleccionado no es válido para Comercial.",
                "solicitud_id": solicitud_id,
                "especificacion_id": especificacion_producto_solicitado_id,
            }
        datos_nuevos["material_cotizador"] = material_cotizador.pk
        datos_nuevos["material"] = material_cotizador.tipo_material
        datos_nuevos["color_bolsa"] = material_cotizador.nombre

    # Las características específicas se reciben anidadas; también se admiten
    # sus nombres planos para conservar compatibilidad con el endpoint actual.
    bolsa_datos = datos_nuevos.get("especificacion_bolsa", {}) or {}
    bobina_datos = datos_nuevos.get("especificacion_bobina", {}) or {}
    bolsa_campos = {field.name for field in EspecificacionBolsaSolicitada._meta.concrete_fields}
    bobina_campos = {field.name for field in EspecificacionBobinaSolicitada._meta.concrete_fields}
    bolsa_datos = dict(bolsa_datos)
    bobina_datos = dict(bobina_datos)
    for key, value in datos_nuevos.items():
        if key in bolsa_campos:
            bolsa_datos[key] = value
        if key in bobina_campos:
            bobina_datos[key] = value

    campos_raiz = {
        field.name for field in EspecificacionProductoSolicitado._meta.concrete_fields
        if not field.primary_key and field.name not in {
            "solicitud_comercial", "producto_version_creado", "created_at", "updated_at"
        }
    }
    datos_raiz = {key: value for key, value in datos_nuevos.items() if key in campos_raiz}

    especificacion_bolsa = EspecificacionBolsaSolicitada.objects.filter(
        especificacion_producto_solicitado=especificacion
    ).first()
    especificacion_bobina = EspecificacionBobinaSolicitada.objects.filter(
        especificacion_producto_solicitado=especificacion
    ).first()

    
    if especificacion_bolsa:
        from apps.productos.services.bolsa_dimensions import (
            normalizar_y_calcular_dimensiones_bolsa,
        )

        dimensiones_actuales = {
            campo: getattr(especificacion_bolsa, campo)
            for campo in (
                "ancho_desdoblado",
                "largo_desdoblado",
                "fuelle",
                "fuelle_izquierdo",
                "fuelle_derecho",
                "fuelle_inferior",
                "fuelle_superior",
            )
        }

        dimensiones_actuales.update(bolsa_datos)

        calculadas = normalizar_y_calcular_dimensiones_bolsa(
            dimensiones_actuales
        )

        bolsa_datos["ancho_doblado"] = calculadas["ancho_doblado"]
        bolsa_datos["largo_doblado"] = calculadas["largo_doblado"]


    # Construir el snapshot usando el estado propuesto sin tocar todavía la
    # especificación vigente. Así la versión nueva refleja los cambios y las
    # versiones históricas permanecen inmutables.
    ultima_version = especificacion.versiones.order_by('-version').first()
    nuevo_numero = 1 if not ultima_version else ultima_version.version + 1

    valores_version = _snapshot_values(
        especificacion,
        datos_raiz,
        {"solicitud_comercial", "producto_version_creado"},
    )
    version = EspecificacionProductoSolicitadoVersion.objects.create(
        especificacion_producto_solicitado=especificacion,
        version=nuevo_numero,
        usuario=usuario,
        motivo_cambio=motivo_cambio,
        **valores_version,
    )

    if especificacion_bolsa:
        EspecificacionBolsaSolicitadaVersion.objects.create(
            especificacion_producto_version=version,
            **_snapshot_values(especificacion_bolsa, bolsa_datos, {"especificacion_producto_solicitado"}),
        )
    if especificacion_bobina:
        EspecificacionBobinaSolicitadaVersion.objects.create(
            especificacion_producto_version=version,
            **_snapshot_values(especificacion_bobina, bobina_datos, {"especificacion_producto_solicitado"}),
        )

    # Actualizar el registro vigente únicamente después de congelar el snapshot.
    for campo, valor in datos_raiz.items():
        field = EspecificacionProductoSolicitado._meta.get_field(campo.removesuffix("_id"))
        setattr(especificacion, field.attname, valor)
    especificacion.save()
    if especificacion_bolsa:
        for campo, valor in bolsa_datos.items():
            if campo in bolsa_campos and campo not in {"id", "especificacion_producto_solicitado", "created_at", "updated_at"}:
                setattr(especificacion_bolsa, campo, valor)
        especificacion_bolsa.save()
    if especificacion_bobina:
        for campo, valor in bobina_datos.items():
            if campo in bobina_campos and campo not in {"id", "especificacion_producto_solicitado", "created_at", "updated_at"}:
                setattr(especificacion_bobina, campo, valor)
        especificacion_bobina.save()
    
    # Detectar si cambio técnico requiere nueva viabilidad
    cambios_tecnicos = detectar_cambios_tecnicos(datos_nuevos)
    
    return {
        "exito": True,
        "version_id": version.id,
        "version_numero": version.version,
        "especificacion_producto_solicitado_id": especificacion.id,
        "requiere_nueva_viabilidad": cambios_tecnicos,
        "cambios_tecnicos": cambios_tecnicos,
        "mensaje": f"Versión {nuevo_numero} creada correctamente",
    }


def detectar_cambios_tecnicos(datos_nuevos):
    """
    Detecta si los cambios son técnicos (requieren nueva viabilidad)
    o comerciales (cantidad, fecha de entrega, lugar de entrega).
    """
    cambios_tecnicos = [
        "material", "material_cotizador", "micraje", "capas", "impresion", "color_impresion",
        "cara_impresion", "tratamiento_impresion", "diseno",
        "acabado_especial", "categoria_producto", "diametro_nucleo",
        "tipo_nucleo", "peso", "longitud",

        # Impresión por cara
        "tipo_impresion_cara_a",
        "tipo_impresion_cara_b",
        "colores_cara_a",
        "colores_cara_b",
        "numero_rodillo_cara_a",
        "numero_rodillo_cara_b",
        "denominacion_arte_cara_a",
        "denominacion_arte_cara_b",
        "referencia_diseno",

        "ancho_doblado", "largo_doblado", "fuelle",
        "fuelle_izquierdo", "fuelle_derecho", "fuelle_superior", "fuelle_inferior",
        "fuelle_inferior", "fuelle_superior",
        "tipo_troquel", "tipo_sello", "pestana",
        "ancho", "ancho_desdoblado", "largo_desdoblado", "diametro",
    ]

    campos_cambiados = set(datos_nuevos)

    for nombre_anidado in (
        "especificacion_bolsa",
        "especificacion_bobina",
    ):
        campos_cambiados.update(
            (datos_nuevos.get(nombre_anidado) or {}).keys()
        )

    return any(
        campo in cambios_tecnicos
        for campo in campos_cambiados
    )


def obtener_versiones_especificacion(especificacion_producto_solicitado_id):
    """
    Obtiene todas las versiones de una especificación de producto.
    
    Args:
        especificacion_producto_solicitado_id: ID de la especificación
    
    Returns:
        dict: Lista de versiones ordenadas de más reciente a más antigua
    """
    especificacion = EspecificacionProductoSolicitado.objects.get(
        id=especificacion_producto_solicitado_id
    )
    
    versiones = especificacion.versiones.order_by('-version')
    
    versiones_data = []
    for version in versiones:
        versiones_data.append({
            "id": version.id,
            "version": version.version,
            "motivo_cambio": version.motivo_cambio,
            "fecha_version": version.fecha_version,
            "usuario": version.usuario.get_full_name() if version.usuario else None,
            "material": version.material,
            "material_cotizador": version.material_cotizador_id,
            "color_bolsa": version.color_bolsa,
            "micraje": version.micraje,
            "impresion": version.impresion,
        })
    
    return {
        "exito": True,
        "especificacion_id": especificacion_producto_solicitado_id,
        "versiones": versiones_data,
        "cantidad": len(versiones_data)
    }
