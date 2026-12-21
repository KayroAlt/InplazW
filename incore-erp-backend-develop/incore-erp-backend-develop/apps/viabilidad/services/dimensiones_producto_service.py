def obtener_ancho_bobina_intermedia(especificacion_bolsa):
    """
    Determina le ancho de la bobina intermedia que será utilizada por 
    los procesos posteriores a la extrusion.
    Para capacidad de maquinaria se prioriza el ancho doblado disponible;
    si falta, se utiliza el ancho desdoblado.
    """
    if especificacion_bolsa is None:
        return None
    
    from apps.productos.services.bolsa_dimensions import dimension_para_maquinaria
    return dimension_para_maquinaria(especificacion_bolsa, "ancho_doblado", "ancho_desdoblado")
