from apps.produccion.models import SecuenciaOrdenProduccion


def obtener_siguiente_numero_ot():
    """
    Incrementa de forma segura el correlativo global de órdenes de producción.
    Debe invocarse dentro de una transacción atómica.
    """
    secuencia = (
        SecuenciaOrdenProduccion.objects
        .select_for_update()
        .get(clave="orden_produccion")
    )
    secuencia.ultimo_numero += 1
    secuencia.save(update_fields=["ultimo_numero"])
    return f"OT-{secuencia.ultimo_numero:05d}"
