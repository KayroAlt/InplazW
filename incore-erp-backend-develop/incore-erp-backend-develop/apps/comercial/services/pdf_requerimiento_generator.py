from io import BytesIO
from django.core.exceptions import ObjectDoesNotExist
from django.template.loader import render_to_string
from xhtml2pdf import pisa
from django.conf import settings
from django.contrib.staticfiles import finders
from django.utils import timezone

def obtener_ruta_archivo(uri, rel):
    """
    Resuelve las rutas de archivos estáticos para xhtml2pdf.
    """
    if uri.startswith(settings.STATIC_URL):
        ruta_relativa = uri[len(settings.STATIC_URL):]
        ruta = finders.find(ruta_relativa)

        if ruta:
            return ruta

    if uri.startswith(settings.MEDIA_URL):
        ruta_relativa = uri[len(settings.MEDIA_URL):]
        from pathlib import Path
        media_root = settings.MEDIA_ROOT if isinstance(settings.MEDIA_ROOT, Path) else Path(settings.MEDIA_ROOT)
        return str(media_root / ruta_relativa)

    return uri

def generar_pdf_requerimiento(datos):
    """
    Genera PDF de requerimiento usando Django templates + xhtml2pdf.
    """
    # Extraer datos para el template
    solicitud = datos["solicitud"]
    especificacion = datos.get("especificacion_producto")
    producto_version = datos.get("producto_version")
    bolsa = datos.get("especificacion_bolsa")
    bobina = datos.get("especificacion_bobina")
    cotizacion = datos.get("cotizacion")
    cotizacion_version = datos.get("cotizacion_version")
    pedido = datos.get("pedido")
    pedido_detalle = datos.get("pedido_detalle")
    orden_produccion = datos.get("orden_produccion")
    numero_orden_pdf = (
        orden_produccion.numero
        if orden_produccion
        else "Se asignará al confirmar"
    )

    cliente = (pedido.cuenta_comercial if pedido else solicitud.cuenta_comercial)
    cliente_nombre = cliente.razon_social or f"{cliente.nombres} {cliente.apellido_paterno}".strip()
    
    # Construir nombre del producto
    if especificacion or producto_version:
        if especificacion:
            categoria = especificacion.categoria_producto
            nombre_categoria = categoria.nombre if categoria else ""
            material = especificacion.material or ""
            color = especificacion.color_bolsa or ""
        else:
            producto = producto_version.producto
            nombre_categoria = producto.categoria.nombre if producto and producto.categoria else ""
            material = producto_version.material or ""
            color = getattr(producto_version, "color_bolsa", "") or ""
        
        nombre_producto = f"{nombre_categoria} {material} COLOR {color}".upper()
    else:
        nombre_producto = ""
    
    # Datos de extrusión
    ancho_extrusion = None
    micraje_extrusion = None
    tiene_fuelle = False
    fuelle_izquierdo = None
    fuelle_derecho = None
    
    if especificacion or producto_version:
        if especificacion:
            micraje_extrusion = especificacion.micraje
        else:
            micraje_extrusion = producto_version.micraje
        
        if bolsa:
            ancho_extrusion = bolsa.ancho_doblado
            tiene_fuelle = bolsa.fuelle
            fuelle_izquierdo = bolsa.fuelle_izquierdo
            fuelle_derecho = bolsa.fuelle_derecho
        elif bobina:
            ancho_extrusion = bobina.ancho
    
    # Datos de impresión
    impresion = False
    colores_impresion = ""
    tratamiento_impresion = ""
    
    if especificacion:
        impresion = especificacion.impresion
        if especificacion.color_impresion:
            if isinstance(especificacion.color_impresion, list):
                colores_impresion = ", ".join(str(c) for c in especificacion.color_impresion)
            else:
                colores_impresion = str(especificacion.color_impresion)
        tratamiento_impresion = especificacion.tratamiento_impresion or ""
    elif producto_version:
        impresion = producto_version.impresion
        colores_impresion = getattr(producto_version, "color_impresion", "")
        if isinstance(colores_impresion, list):
            colores_impresion = ", ".join(str(c) for c in colores_impresion)
        tratamiento_impresion = getattr(producto_version, "tratamiento_impresion", "") or ""

    datos_revision = datos.get("datos_revision") or {}
    parametros_ot = dict(datos_revision.get("__parametros_ot") or {})
    if pedido_detalle:
        # Reuse the area serializers so persisted OT parameters and the form's
        # unsaved preview share the same field names and FK representations.
        from apps.produccion.serializers import (
            ParametrosExtrusionOTSerializer,
            ParametrosFlexografiaOTSerializer,
            ParametrosConfeccionOTSerializer,
        )

        for area, related_name, serializer_class in (
            ("extrusion", "parametros_extrusion", ParametrosExtrusionOTSerializer),
            ("flexografia", "parametros_flexografia", ParametrosFlexografiaOTSerializer),
            ("confeccion", "parametros_confeccion", ParametrosConfeccionOTSerializer),
        ):
            parametros_guardados = {}
            if orden_produccion:
                try:
                    instancia = getattr(orden_produccion, related_name)
                except (ObjectDoesNotExist, AttributeError):
                    instancia = None
                if instancia:
                    parametros_guardados = dict(serializer_class(instancia).data)
            parametros_temporales = parametros_ot.get(area) or {}
            parametros_ot[area] = {**parametros_guardados, **parametros_temporales}

    extrusion_ot = parametros_ot.get("extrusion") or {}
    flexografia_ot = parametros_ot.get("flexografia") or {}
    confeccion_ot = parametros_ot.get("confeccion") or {}
    mostrar_confeccion = parametros_ot.get("mostrar_confeccion", bool(bolsa))

    def valor_parametro(
        parametros, campo, valor_original=None, campo_revision=None
    ):
        # An explicit empty/null value is an edit and must replace the original.
        if campo in parametros:
            return parametros[campo]
        campo_revision = campo_revision or campo
        if campo_revision in datos_revision:
            return datos_revision[campo_revision]
        return valor_original

    def etiqueta_catalogo(modelo, valor):
        if valor in (None, ""):
            return None
        try:
            objeto = modelo.objects.filter(pk=valor).first()
        except (TypeError, ValueError):
            objeto = None
        return str(objeto) if objeto else valor

    if "impresion" in datos_revision:
        impresion = datos_revision["impresion"]
    mostrar_flexografia = parametros_ot.get("mostrar_flexografia", impresion)
    cara_impresion = (
        datos_revision.get("cara_impresion")
        or getattr(especificacion, "cara_impresion", None)
        or getattr(producto_version, "cara_impresion", None)
    )
    mostrar_cara_b = cara_impresion != "una_cara"
    etiqueta_caras_impresion = {
        "una_cara": "1 Cara",
        "dos_caras": "2 Caras",
    }.get(cara_impresion, "No registrado")

    ancho_extrusion = valor_parametro(
        extrusion_ot, "ancho_extrusion", ancho_extrusion,
        campo_revision="ancho_requerido_extrusion",
    )
    micraje_extrusion = valor_parametro(
        extrusion_ot, "micraje", micraje_extrusion
    )
    tiene_fuelle = valor_parametro(
        extrusion_ot, "fuelle", tiene_fuelle
    )
    fuelle_izquierdo = valor_parametro(
        extrusion_ot, "fuelle_izquierdo", fuelle_izquierdo
    )
    fuelle_derecho = valor_parametro(
        extrusion_ot, "fuelle_derecho", fuelle_derecho
    )
    extrusion_pdf = {
        "ancho_desdoblado": valor_parametro(extrusion_ot, "ancho_desdoblado"),
        "ancho_extrusion": ancho_extrusion,
        "material": valor_parametro(
            extrusion_ot,
            "material",
            getattr(especificacion, "material", None)
            or getattr(producto_version, "material", None),
        ),
        "tratado": valor_parametro(extrusion_ot, "tratado", "NO"),
        "refilado": valor_parametro(extrusion_ot, "refilado", "NO"),
        "laminado": valor_parametro(extrusion_ot, "laminado", "NO"),
        "medio": valor_parametro(extrusion_ot, "medio"),
        "micraje": micraje_extrusion,
        "metros": valor_parametro(extrusion_ot, "metros"),
        "rodillo": None,
        "fuelle": tiene_fuelle,
        "fuelle_izquierdo": fuelle_izquierdo,
        "fuelle_derecho": fuelle_derecho,
        "fuelle_superior": valor_parametro(extrusion_ot, "fuelle_superior"),
        "fuelle_inferior": valor_parametro(extrusion_ot, "fuelle_inferior"),
        "configuracion_pelicula": valor_parametro(extrusion_ot, "configuracion_pelicula"),
        "diametro_nucleo": valor_parametro(extrusion_ot, "diametro_nucleo"),
        "tipo_nucleo": valor_parametro(extrusion_ot, "tipo_nucleo"),
    }
    if extrusion_pdf["rodillo"] is None:
        rodillo_id = valor_parametro(extrusion_ot, "rodillo")
        if rodillo_id not in (None, ""):
            from apps.recursos.models import RodilloExtrusion
            extrusion_pdf["rodillo"] = etiqueta_catalogo(RodilloExtrusion, rodillo_id)

    colores_guardados = flexografia_ot.get("colores_impresion")
    if isinstance(colores_guardados, str):
        colores_impresion_filas = [
            color.strip() for color in colores_guardados.split(",") if color.strip()
        ]
    elif isinstance(colores_guardados, (list, tuple)):
        colores_impresion_filas = [
            str(color).strip() for color in colores_guardados if color not in (None, "")
        ]
    else:
        colores_impresion_filas = []
    if not colores_impresion_filas and colores_impresion:
        colores_impresion_filas = [
            color.strip() for color in colores_impresion.split(",") if color.strip()
        ]

    cantidad_colores_pdf = valor_parametro(flexografia_ot, "cantidad_colores", 0) or 0
    try:
        cantidad_filas_colores = max(1, len(colores_impresion_filas), int(cantidad_colores_pdf))
    except (TypeError, ValueError):
        cantidad_filas_colores = max(1, len(colores_impresion_filas))
    filas_colores_impresion = [
        {"color": colores_impresion_filas[index] if index < len(colores_impresion_filas) else ""}
        for index in range(cantidad_filas_colores)
    ]

    tratamiento_impresion = valor_parametro(
        flexografia_ot, "tratamiento", tratamiento_impresion
    )

    tipo_impresion_producto = (
        datos_revision.get("tipo_impresion")
        or getattr(especificacion, "tipo_impresion", None)
        or getattr(producto_version, "tipo_impresion", None)
    )
    tipo_impresion_display = {
        "corrida": "Corrida",
        "dimensionada": "Dimensionada",
    }.get(tipo_impresion_producto, tipo_impresion_producto)

    def valor_fk(parametros, campo, modelo):
        valor = valor_parametro(parametros, campo)
        return etiqueta_catalogo(modelo, valor)

    from apps.recursos.models import Diseno, Rodillo
    from apps.inventario.models import Disolvente, Pintura, Tesa

    flexografia_pdf = {
        "arte_a": valor_fk(flexografia_ot, "arte_a", Diseno),
        "arte_b": valor_fk(flexografia_ot, "arte_b", Diseno),
        "colores_impresion": colores_impresion_filas,
        "cantidad_colores": cantidad_colores_pdf,
        "tratamiento": tratamiento_impresion,
        "metros_min": valor_parametro(flexografia_ot, "metros_min"),
        "tipo_tratado": valor_parametro(flexografia_ot, "tipo_tratado"),
        "tipo_trabajo": valor_parametro(flexografia_ot, "tipo_trabajo"),
        "modalidad_impresion": valor_parametro(flexografia_ot, "modalidad_impresion"),
        "peso_inicial": valor_parametro(flexografia_ot, "peso_inicial"),
        "peso_final": valor_parametro(flexografia_ot, "peso_final"),
        "tipo_impresion_producto": tipo_impresion_display,
        "fecha": valor_parametro(flexografia_ot, "fecha"),
        "rodillo_cara_a": valor_fk(flexografia_ot, "rodillo_cara_a", Rodillo),
        "rodillo_cara_b": valor_fk(flexografia_ot, "rodillo_cara_b", Rodillo),
        "tesa": valor_parametro(flexografia_ot, "tesa"),
        "tesa_catalogo": valor_fk(flexografia_ot, "tesa_catalogo", Tesa),
        "espesor_tesa": valor_parametro(flexografia_ot, "espesor_tesa"),
        "pintura": valor_fk(flexografia_ot, "pintura", Pintura),
        "alcohol": valor_fk(flexografia_ot, "alcohol", Disolvente),
        "solvente": valor_fk(flexografia_ot, "solvente", Disolvente),
        "acetato": valor_fk(flexografia_ot, "acetato", Disolvente),
        "espesor_cliche": valor_parametro(flexografia_ot, "espesor_cliche"),
        "pz": valor_parametro(flexografia_ot, "pz"),
        "lpi": valor_parametro(flexografia_ot, "lpi"),
        "bcm": valor_parametro(flexografia_ot, "bcm"),
        "aplicacion_placa": valor_parametro(flexografia_ot, "aplicacion_placa"),
        "viscosidad": valor_parametro(flexografia_ot, "viscosidad"),
        "observaciones": valor_parametro(flexografia_ot, "observaciones"),
    }

    confeccion_pdf = {
        "tipo_troquel": valor_parametro(
            confeccion_ot, "tipo_troquel", getattr(bolsa, "tipo_troquel", None)
        ),
        "tipo_sello": valor_parametro(
            confeccion_ot, "tipo_sello", getattr(bolsa, "tipo_sello", None)
        ),
        "ancho": valor_parametro(
            confeccion_ot, "ancho_confeccion", getattr(bolsa, "ancho_doblado", None)
        ),
        "largo": valor_parametro(
            confeccion_ot, "largo_confeccion", getattr(bolsa, "largo_doblado", None)
        ),
        "asa": valor_parametro(confeccion_ot, "asa", getattr(bolsa, "pestana", None)),
        "numero_troquel": valor_parametro(confeccion_ot, "numero_troquel"),
    }

    bobina_revision_pdf = {
        "ancho": valor_parametro(extrusion_ot, "ancho_bobina", getattr(bobina, "ancho", None)),
        "ancho_doblado": valor_parametro(extrusion_ot, "ancho_doblado_bobina", getattr(bobina, "ancho_doblado", None)),
        "largo_desdoblado": valor_parametro(extrusion_ot, "largo_desdoblado_bobina", getattr(bobina, "largo_desdoblado", None)),
        "largo_doblado": valor_parametro(extrusion_ot, "largo_doblado_bobina", getattr(bobina, "largo_doblado", None)),
        "fuelle_izquierdo": valor_parametro(extrusion_ot, "fuelle_izquierdo_bobina", getattr(bobina, "fuelle_izquierdo", None)),
        "fuelle_derecho": valor_parametro(extrusion_ot, "fuelle_derecho_bobina", getattr(bobina, "fuelle_derecho", None)),
        "fuelle_superior": valor_parametro(extrusion_ot, "fuelle_superior_bobina", getattr(bobina, "fuelle_superior", None)),
        "fuelle_inferior": valor_parametro(extrusion_ot, "fuelle_inferior_bobina", getattr(bobina, "fuelle_inferior", None)),
        "configuracion_pelicula": valor_parametro(extrusion_ot, "configuracion_pelicula", getattr(bobina, "configuracion_pelicula", None)),
        "diametro": valor_parametro(extrusion_ot, "diametro", getattr(bobina, "diametro", None)),
        "diametro_nucleo": valor_parametro(extrusion_ot, "diametro_nucleo", getattr(bobina, "diametro_nucleo", None)),
        "tipo_nucleo": valor_parametro(extrusion_ot, "tipo_nucleo", getattr(bobina, "tipo_nucleo", None)),
        "peso": valor_parametro(extrusion_ot, "peso_bobina", getattr(bobina, "peso", None)),
        "longitud": valor_parametro(extrusion_ot, "longitud", getattr(bobina, "longitud", None)),
        "otras_caracteristicas": valor_parametro(extrusion_ot, "otras_caracteristicas_bobina", getattr(bobina, "otras_caracteristicas", None)),
    }
    
    # En la ficha de OT se usa el dato comercial del detalle aceptado.
    if pedido_detalle:
        obtener_venta_por = getattr(pedido_detalle, "get_venta_por_display", None)
        venta_por = (
            obtener_venta_por()
            if obtener_venta_por
            else getattr(pedido_detalle, "venta_por", "")
        )
    else:
        venta_por = "BOLSA" if bolsa else "BOBINA" if bobina else ""

    producto_codigo = ""
    producto = getattr(producto_version, "producto", None)
    if producto:
        producto_codigo = getattr(producto, "codigo", "")

    capas = (
        getattr(especificacion, "capas", None)
        or getattr(producto_version, "capas", None)
    )
    
    # Contexto para el template
    context = {
        "solicitud": solicitud,
        "cotizacion": cotizacion,
        "cotizacion_version": cotizacion_version,
        "pedido": pedido,
        "pedido_detalle": pedido_detalle,
        "orden_produccion": orden_produccion,
        "numero_orden_pdf": numero_orden_pdf,
        "lote_pdf": (
            datos.get("lote_pdf")
            or getattr(pedido_detalle, "lote", None)
            or getattr(orden_produccion, "lote", None)
        ),
        "numero_solicitud_pdf": getattr(solicitud, "id", None),
        "codigo_producto_pdf": producto_codigo,
        "fecha_generacion_pdf": timezone.localtime(timezone.now()),
        "fecha_entrega_pdf": (
            pedido.fecha_entrega_comprometida if pedido else solicitud.fecha_entrega
        ),
        "numero_documento_autorizado_pdf": pedido.numero if pedido else None,
        "unidad_producto_pdf": datos.get("unidad_comercial_pdf", ""),
        "observaciones_tecnicas_pdf": (
            getattr(orden_produccion, "observaciones", "")
            if orden_produccion else ""
        ),
        "capas_pdf": capas,
        "cantidad_kg_pdf": datos.get("cantidad_kg_pdf"),
        "peso_unitario_kg_pdf": datos.get("peso_unitario_kg_pdf"),
        "cantidad_solicitada_pdf": datos.get("cantidad_solicitada_pdf"),
        "unidad_comercial_pdf": datos.get("unidad_comercial_pdf", ""),
        "fecha_emision_pdf": datos.get("fecha_emision_pdf"),
        "cliente_nombre": cliente_nombre,
        "nombre_producto": nombre_producto,
        "venta_por": venta_por,
        "especificacion": especificacion,
        "producto_version": producto_version,
        "bolsa": bolsa,
        "bobina": bobina,
        "ancho_extrusion": ancho_extrusion,
        "micraje_extrusion": micraje_extrusion,
        "tiene_fuelle": tiene_fuelle,
        "fuelle_izquierdo": fuelle_izquierdo,
        "fuelle_derecho": fuelle_derecho,
        "impresion": impresion,
        "colores_impresion": colores_impresion_filas,
        "filas_colores_impresion": filas_colores_impresion,
        "cantidad_filas_colores": cantidad_filas_colores,
        "tratamiento_impresion": tratamiento_impresion,
        "extrusion_ot": extrusion_pdf,
        "flexografia_ot": flexografia_pdf,
        "confeccion_ot": confeccion_pdf,
        "bobina_revision_ot": bobina_revision_pdf,
        "mostrar_flexografia": mostrar_flexografia,
        "mostrar_cara_b": mostrar_cara_b,
        "etiqueta_caras_impresion": etiqueta_caras_impresion,
        "mostrar_confeccion": mostrar_confeccion,
    }
    
    # Renderizar template
    plantilla = (
        "comercial/pdf/requerimiento.html"
        if pedido_detalle
        else "comercial/pdf/requerimiento.html"
    )
    html_string = render_to_string(plantilla, context)

    buffer = BytesIO()

    resultado = pisa.CreatePDF(
        html_string,
        dest=buffer,
        encoding="UTF-8",
        link_callback=obtener_ruta_archivo,
    )

    if resultado.err:
        raise RuntimeError("Error al generar el PDF del requerimiento.")

    buffer.seek(0)
    return buffer
