from io import BytesIO
from decimal import Decimal

from django.template.loader import render_to_string
from xhtml2pdf import pisa

from apps.comercial.models import CotizacionVersion


def _formatear_importe(valor, decimales=2):
    importe = Decimal(str(valor or 0))
    return f"{importe:,.{decimales}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def _etiqueta_unidad(unidad, cantidad):
    etiquetas = {
        "unidad": ("unidad", "unidades"),
        "bobina": ("bobina", "bobinas"),
        "fajo": ("fajo", "fajos"),
        "metro": ("metro", "metros"),
    }
    opciones = etiquetas.get(unidad)
    if not opciones:
        return unidad
    return opciones[0] if cantidad == 1 else opciones[1]


def obtener_datos_pdf_cotizacion(cotizacion_version_id):
    version = CotizacionVersion.objects.select_related(
        "cotizacion__solicitud_comercial__cuenta_comercial",
        "ubicacion_cliente",
    ).prefetch_related(
        "detalles__producto_version__producto__categoria",
        "detalles__producto_version__especificacion_bolsa",
        "detalles__producto_version__especificacion_bobina",
        "detalles__especificacion_producto_solicitado_version__especificacion_producto_solicitado__categoria_producto",
        "detalles__especificacion_producto_solicitado_version__especificacion_bolsa_version",
        "detalles__especificacion_producto_solicitado_version__especificacion_bobina_version",
    ).get(pk=cotizacion_version_id)

    def agregar(caracteristicas, etiqueta, valor, unidad=""):
        if valor is not None and valor != "" and valor is not False:
            caracteristicas.append(f"{etiqueta}: {valor}{unidad}")

    def caracteristicas_producto(producto_version, especificacion):
        caracteristicas = []
        if producto_version:
            agregar(caracteristicas, "Material", producto_version.material)
            agregar(caracteristicas, "Capas", producto_version.get_capas_display() if producto_version.capas else "")
            agregar(caracteristicas, "Color", producto_version.color_bolsa)
            agregar(caracteristicas, "Micraje", producto_version.micraje, " micras")
            if producto_version.impresion:
                impresion = ", ".join(producto_version.color_impresion)
                agregar(caracteristicas, "Impresión", impresion or "Sí")

            bolsa = getattr(producto_version, "especificacion_bolsa", None)
            if bolsa:
                agregar(caracteristicas, "Ancho doblado", bolsa.ancho_doblado, " cm")
                agregar(caracteristicas, "Ancho desarrollado", bolsa.ancho_desdoblado, " cm")
                agregar(caracteristicas, "Largo doblado", bolsa.largo_doblado, " cm")
                agregar(caracteristicas, "Largo desarrollado", bolsa.largo_desdoblado, " cm")
                if bolsa.fuelle:
                    for field, label in (
                        ("fuelle_izquierdo", "Fuelle izquierdo"), ("fuelle_derecho", "Fuelle derecho"),
                        ("fuelle_inferior", "Fuelle inferior"), ("fuelle_superior", "Fuelle superior"),
                    ):
                        agregar(caracteristicas, label, getattr(bolsa, field), " cm")
                agregar(caracteristicas, "Sello", bolsa.tipo_sello)
                agregar(caracteristicas, "Troquel", bolsa.tipo_troquel)

            bobina = getattr(producto_version, "especificacion_bobina", None)
            if bobina:
                agregar(caracteristicas, "Ancho", bobina.ancho, " cm")
                agregar(caracteristicas, "Película", bobina.get_configuracion_pelicula_display())
                agregar(caracteristicas, "Diámetro", bobina.diametro, " cm")
                agregar(caracteristicas, "Núcleo", bobina.tipo_nucleo)
        elif especificacion:
            agregar(caracteristicas, "Material", especificacion.material)
            agregar(caracteristicas, "Capas", especificacion.get_capas_display() if especificacion.capas else "")
            agregar(caracteristicas, "Micraje", especificacion.micraje, " micras")
            agregar(caracteristicas, "Apto para alimentos", "Sí" if especificacion.apto_alimento else "")
            if especificacion.impresion:
                impresion = ", ".join(especificacion.color_impresion)
                agregar(caracteristicas, "Impresión", impresion or "Sí")
                agregar(caracteristicas, "Tratamiento", especificacion.get_tratamiento_impresion_display() if especificacion.tratamiento_impresion else "")
            bolsa = especificacion.especificacion_bolsa_version.first()
            if bolsa:
                agregar(caracteristicas, "Ancho doblado", bolsa.ancho_doblado, " cm")
                agregar(caracteristicas, "Ancho desarrollado", bolsa.ancho_desdoblado, " cm")
                agregar(caracteristicas, "Largo doblado", bolsa.largo_doblado, " cm")
                agregar(caracteristicas, "Largo desarrollado", bolsa.largo_desdoblado, " cm")
                if bolsa.fuelle:
                    for field, label in (
                        ("fuelle_izquierdo", "Fuelle izquierdo"), ("fuelle_derecho", "Fuelle derecho"),
                        ("fuelle_inferior", "Fuelle inferior"), ("fuelle_superior", "Fuelle superior"),
                    ):
                        agregar(caracteristicas, label, getattr(bolsa, field), " cm")
                agregar(caracteristicas, "Sello", bolsa.get_tipo_sello_display() if bolsa.tipo_sello else "")
                agregar(caracteristicas, "Troquel", bolsa.get_tipo_troquel_display() if bolsa.tipo_troquel else "")
            bobina = especificacion.especificacion_bobina_version.first()
            if bobina:
                agregar(caracteristicas, "Ancho", bobina.ancho_doblado or bobina.ancho_desdoblado, " cm")
                agregar(caracteristicas, "Película", bobina.get_configuracion_pelicula_display())
                agregar(caracteristicas, "Diámetro", bobina.diametro, " cm")
                agregar(caracteristicas, "Núcleo", bobina.tipo_nucleo)
        return caracteristicas

    lineas = []
    for detalle in version.detalles.all().order_by("id"):
        producto_version = detalle.producto_version
        especificacion = detalle.especificacion_producto_solicitado_version
        if producto_version:
            nombre = producto_version.producto.nombre
            codigo = producto_version.producto.codigo
            categoria = producto_version.producto.categoria.nombre
            version_producto = producto_version.numero_version
        else:
            raiz = especificacion.especificacion_producto_solicitado
            nombre = f"Producto solicitado — {raiz.categoria_producto.nombre}"
            codigo = "Sin código definitivo"
            categoria = raiz.categoria_producto.nombre
            version_producto = None
        lineas.append({
            "detalle": detalle,
            "nombre": nombre,
            "codigo": codigo,
            "categoria": categoria,
            "version_producto": version_producto,
            "caracteristicas": caracteristicas_producto(producto_version, especificacion),
            "cantidad_formateada": _formatear_importe(detalle.cantidad),
            "unidad_comercial_etiqueta": _etiqueta_unidad(detalle.unidad_comercial, detalle.cantidad),
            "peso_total_formateado": (
                _formatear_importe(detalle.peso_kg, 3)
                if detalle.peso_kg is not None and detalle.unidad_comercial != "kg"
                else None
            ),
            "precio_unitario_formateado": _formatear_importe(detalle.precio_unitario),
            "precio_total_formateado": _formatear_importe(detalle.precio_total),
        })

    lugar_entrega = version.get_tipo_lugar_entrega_display()
    detalles_lugar = []
    if version.ubicacion_cliente:
        detalles_lugar.append(str(version.ubicacion_cliente))
    if version.get_departamento_destino_display():
        detalles_lugar.append(version.get_departamento_destino_display())
    if version.ciudad_destino:
        detalles_lugar.append(version.ciudad_destino)
    if version.sucursal_inplaz:
        detalles_lugar.append(version.sucursal_inplaz)
    if detalles_lugar:
        lugar_entrega = f"{lugar_entrega} · {' · '.join(detalles_lugar)}"

    return {"version": version, "cotizacion": version.cotizacion,
            "solicitud": version.cotizacion.solicitud_comercial,
            "cliente": version.cotizacion.solicitud_comercial.cuenta_comercial,
            "lugar_entrega": lugar_entrega,
            "moneda_etiqueta": "Bs" if version.moneda == CotizacionVersion.Moneda.BOB else "USD",
            "precio_total_formateado": _formatear_importe(version.precio_total),
            "lineas": lineas}


def generar_pdf_cotizacion(datos):
    html = render_to_string("comercial/pdf/cotizacion.html", datos)
    buffer = BytesIO()
    result = pisa.CreatePDF(html, dest=buffer, encoding="UTF-8")
    if result.err:
        raise RuntimeError("No se pudo generar el PDF de la cotización.")
    buffer.seek(0)
    return buffer
