"""
Servicio para búsqueda de productos del catálogo y productos similares.

Flujo:
1. Buscar productos existentes mediante filtros.
2. Comparar una especificación solicitada contra productos existentes.
3. Filtrar candidatos por rangos configurables.
4. Determinar porcentaje de similitud y diferencias.

Reglas de similitud:
- Los campos sin información en la solicitud no se comparan.
- Los campos sin información en el producto no penalizan.
- Los campos numéricos utilizan similitud gradual.
- Los campos booleanos/texto utilizan coincidencia exacta.
- Para bolsas se utiliza ancho_desdoblado y largo_desdoblado.
"""

from decimal import Decimal, InvalidOperation

from django.db.models import Q, OuterRef, Subquery

from apps.comercial.models import (
    EspecificacionProductoSolicitado,
    EspecificacionProductoSolicitadoVersion,
    EspecificacionBolsaSolicitada,
    EspecificacionBolsaSolicitadaVersion,
    EspecificacionBobinaSolicitada,
    EspecificacionBobinaSolicitadaVersion,
)

from apps.productos.models import (
    ProductoVersion,
    Producto,
    EspecificacionBolsa,
    EspecificacionBobina,
)

# ============================================================
# CONFIGURACIÓN DE RANGOS DE SIMILITUD
# ============================================================

"""
Estos valores representan la tolerancia absoluta utilizada
para determinar qué productos son candidatos.

Ejemplo:

Solicitud:
    ancho_desdoblado = 35

Tolerancia:
    5

Rango permitido:
    30 <= ancho_desdoblado <= 40

Los valores pueden modificarse posteriormente sin cambiar
la lógica principal del servicio.
"""

RANGOS_SIMILITUD = {

    # --------------------------------------------------------
    # BOLSAS
    # --------------------------------------------------------

    "ancho_desdoblado_bolsa": Decimal("5"),
    "largo_desdoblado_bolsa": Decimal("5"),

    # --------------------------------------------------------
    # BOBINAS
    # --------------------------------------------------------

    "ancho_bobina": Decimal("5"),
    "largo_desdoblado_bobina": Decimal("5"),
    "diametro_bobina": Decimal("10"),
    "diametro_nucleo_bobina": Decimal("5"),
    "peso_bobina": Decimal("10"),
    "longitud_bobina": Decimal("10"),

    # --------------------------------------------------------
    # CARACTERÍSTICAS GENERALES
    # --------------------------------------------------------

    "micraje": Decimal("10"),
}

# ============================================================
# BÚSQUEDA DE CATÁLOGO CON PAGINACIÓN
# ============================================================

def buscar_productos_catalogo(
    categoria=None,
    texto=None,
    material=None,
    micraje=None,
    impresion=None,
    capas=None,
    subcategoria=None,
    pagina=1,
    por_pagina=12,

    # Filtros dimensionales de bolsas
    ancho_bolsa_min=None,
    ancho_bolsa_max=None,
    largo_bolsa_min=None,
    largo_bolsa_max=None,

    # Filtros específicos de bolsas
    tipo_troquel=None,
    tipo_sello=None,
    fuelle=None,
    pestana=None,

    # Filtros dimensionales de bobinas
    ancho_bobina_min=None,
    ancho_bobina_max=None,
    largo_bobina_min=None,
    largo_bobina_max=None,

    # Filtros específicos de bobinas
    diametro_min=None,
    diametro_max=None,
    diametro_nucleo_min=None,
    diametro_nucleo_max=None,
    tipo_nucleo=None,
    configuracion_pelicula=None,
    peso_min=None,
    peso_max=None,
    longitud_min=None,
    longitud_max=None,
):
    """
    Busca productos existentes en el catálogo aplicando
    filtros generales y características específicas de
    bolsas y bobinas.

    Los filtros se aplican antes del conteo y la paginación.

    Las dimensiones comerciales de bolsas utilizan:
        - ancho_desdoblado
        - largo_desdoblado

    Las dimensiones de bobinas utilizan:
        - ancho
        - largo_desdoblado
    """

    # --------------------------------------------------------
    # Validar paginación
    # --------------------------------------------------------

    try:
        pagina = max(1, int(pagina))
    except (TypeError, ValueError):
        pagina = 1

    try:
        por_pagina = int(por_pagina)
    except (TypeError, ValueError):
        por_pagina = 12

    por_pagina = max(1, min(por_pagina, 100))

    # --------------------------------------------------------
    # Helper para filtros numéricos
    # --------------------------------------------------------

    def aplicar_rango(queryset, campo, minimo=None, maximo=None):
        """
        Aplica un rango numérico cuando los valores recibidos
        son válidos.

        Si el mínimo es mayor que el máximo, no devuelve
        resultados.
        """

        valor_minimo = None
        valor_maximo = None

        if minimo not in (None, ""):
            try:
                valor_minimo = Decimal(str(minimo))

                if not valor_minimo.is_finite():
                    return queryset.none()

            except (InvalidOperation, TypeError, ValueError):
                return queryset.none()

        if maximo not in (None, ""):
            try:
                valor_maximo = Decimal(str(maximo))

                if not valor_maximo.is_finite():
                    return queryset.none()

            except (InvalidOperation, TypeError, ValueError):
                return queryset.none()

        if (
            valor_minimo is not None
            and valor_maximo is not None
            and valor_minimo > valor_maximo
        ):
            return queryset.none()

        if valor_minimo is not None:
            queryset = queryset.filter(
                **{f"{campo}__gte": valor_minimo}
            )

        if valor_maximo is not None:
            queryset = queryset.filter(
                **{f"{campo}__lte": valor_maximo}
            )

        return queryset

    # --------------------------------------------------------
    # Última versión activa de cada producto
    # --------------------------------------------------------

    version_mas_reciente = (
        ProductoVersion.objects
        .filter(
            producto=OuterRef("producto"),
            estado=ProductoVersion.Estado.ACTIVA,
        )
        .order_by("-numero_version")
        .values("numero_version")[:1]
    )

    queryset = (
        ProductoVersion.objects
        .filter(
            estado=ProductoVersion.Estado.ACTIVA,
            numero_version=Subquery(version_mas_reciente),
            producto__estado=True,
        )
        .select_related(
            "producto",
            "producto__categoria",
            "producto__subcategoria",
            "especificacion_bolsa",
            "especificacion_bobina",
        )
    )

    # --------------------------------------------------------
    # Categoría
    # --------------------------------------------------------

    if categoria:
        queryset = queryset.filter(
            producto__categoria__nombre__iexact=categoria
        )

    # --------------------------------------------------------
    # Subcategoría
    # --------------------------------------------------------

    if subcategoria:
        queryset = queryset.filter(
            producto__subcategoria_id=subcategoria
        )

    # --------------------------------------------------------
    # Texto libre
    # --------------------------------------------------------

    if texto:
        queryset = queryset.filter(
            Q(producto__codigo__icontains=texto)
            | Q(producto__nombre__icontains=texto)
            | Q(producto__descripcion__icontains=texto)
        )

    # --------------------------------------------------------
    # Características generales
    # --------------------------------------------------------

    if material:
        queryset = queryset.filter(
            material__iexact=material
        )

    if capas:
        queryset = queryset.filter(
            capas=capas
        )

    if impresion is not None:
        queryset = queryset.filter(
            impresion=impresion
        )

    if micraje not in (None, ""):
        try:
            valor_micraje = Decimal(str(micraje))

            if not valor_micraje.is_finite():
                return {
                    "exito": True,
                    "productos": [],
                    "cantidad": 0,
                    "pagina": pagina,
                    "por_pagina": por_pagina,
                    "total_paginas": 0,
                }

            queryset = queryset.filter(
                micraje=valor_micraje
            )

        except (InvalidOperation, TypeError, ValueError):
            return {
                "exito": True,
                "productos": [],
                "cantidad": 0,
                "pagina": pagina,
                "por_pagina": por_pagina,
                "total_paginas": 0,
            }

    # ========================================================
    # FILTROS ESPECÍFICOS DE BOLSAS
    # ========================================================

    queryset = aplicar_rango(
        queryset,
        "especificacion_bolsa__ancho_desdoblado",
        ancho_bolsa_min,
        ancho_bolsa_max,
    )

    queryset = aplicar_rango(
        queryset,
        "especificacion_bolsa__largo_desdoblado",
        largo_bolsa_min,
        largo_bolsa_max,
    )

    if tipo_troquel:
        queryset = queryset.filter(
            especificacion_bolsa__tipo_troquel__iexact=tipo_troquel
        )

    if tipo_sello:
        queryset = queryset.filter(
            especificacion_bolsa__tipo_sello__iexact=tipo_sello
        )

    if fuelle is not None:
        queryset = queryset.filter(
            especificacion_bolsa__fuelle=fuelle
        )

    if pestana:
        queryset = queryset.filter(
            especificacion_bolsa__pestana__iexact=pestana
        )

    # ========================================================
    # FILTROS ESPECÍFICOS DE BOBINAS
    # ========================================================

    queryset = aplicar_rango(
        queryset,
        "especificacion_bobina__ancho",
        ancho_bobina_min,
        ancho_bobina_max,
    )

    queryset = aplicar_rango(
        queryset,
        "especificacion_bobina__largo_desdoblado",
        largo_bobina_min,
        largo_bobina_max,
    )

    queryset = aplicar_rango(
        queryset,
        "especificacion_bobina__diametro",
        diametro_min,
        diametro_max,
    )

    queryset = aplicar_rango(
        queryset,
        "especificacion_bobina__diametro_nucleo",
        diametro_nucleo_min,
        diametro_nucleo_max,
    )

    queryset = aplicar_rango(
        queryset,
        "especificacion_bobina__peso",
        peso_min,
        peso_max,
    )

    queryset = aplicar_rango(
        queryset,
        "especificacion_bobina__longitud",
        longitud_min,
        longitud_max,
    )

    if tipo_nucleo:
        queryset = queryset.filter(
            especificacion_bobina__tipo_nucleo__iexact=tipo_nucleo
        )

    if configuracion_pelicula:
        queryset = queryset.filter(
            especificacion_bobina__configuracion_pelicula__iexact=(
                configuracion_pelicula
            )
        )

    # --------------------------------------------------------
    # Orden estable
    # --------------------------------------------------------

    queryset = queryset.order_by(
        "producto__codigo",
        "-numero_version",
        "-id",
    )

    # --------------------------------------------------------
    # Conteo y paginación
    # --------------------------------------------------------

    cantidad = queryset.count()

    total_paginas = (
        (cantidad + por_pagina - 1) // por_pagina
    )

    if pagina > total_paginas:
        versiones_pagina = []
    else:
        inicio = (pagina - 1) * por_pagina
        fin = inicio + por_pagina

        versiones_pagina = queryset[inicio:fin]

    # --------------------------------------------------------
    # Serialización
    # --------------------------------------------------------

    resultados = [
        _serializar_producto_catalogo(version)
        for version in versiones_pagina
    ]

    return {
        "exito": True,
        "productos": resultados,
        "cantidad": cantidad,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "total_paginas": total_paginas,
    }

def _serializar_producto_catalogo(version):
    """
    Construye la respuesta del producto para el frontend.
    """

    producto = version.producto

    resultado = {
        "producto_id": producto.id,
        "producto_codigo": producto.codigo,
        "producto_nombre": producto.nombre,
        "producto_descripcion": producto.descripcion,
        "unidad_medida": producto.unidad_medida,
        "categoria": (
            producto.categoria.nombre
            if producto.categoria
            else None
        ),
        "version_id": version.id,
        "version_numero": version.numero_version,
        "material": version.material,
        "material_cotizador": version.material_cotizador_id,
        "capas": version.capas,
        "micraje": version.micraje,
        "impresion": version.impresion,
        "cara_impresion": version.cara_impresion,
        "colores_cara_a": version.colores_cara_a,
        "colores_cara_b": version.colores_cara_b,
        "color_bolsa": version.color_bolsa,
        "tipo_impresion": version.tipo_impresion,
        "subcategoria_id":(producto.subcategoria_id),
        "subcategoria": (
            producto.subcategoria.nombre
            if producto.subcategoria
            else None
        ),
        "imagen":(
            producto.imagen.url
            if producto.imagen
            else None
        )
    }

    # --------------------------------------------------------
    # Especificación de bolsa
    # --------------------------------------------------------

    especificacion_bolsa = getattr(version,"especificacion_bolsa",None,)

    if especificacion_bolsa:

        resultado["especificacion_bolsa"] = {
            "id": especificacion_bolsa.id,
            "ancho_doblado": (
                especificacion_bolsa.ancho_doblado
            ),
            "ancho_desdoblado": (
                especificacion_bolsa.ancho_desdoblado
            ),
            "largo_doblado": (
                especificacion_bolsa.largo_doblado
            ),
            "largo_desdoblado": (
                especificacion_bolsa.largo_desdoblado
            ),
            "fuelle": especificacion_bolsa.fuelle,
            "fuelle_izquierdo": (
                especificacion_bolsa.fuelle_izquierdo
            ),
            "fuelle_derecho": (
                especificacion_bolsa.fuelle_derecho
            ),
            "fuelle_inferior": (
                especificacion_bolsa.fuelle_inferior
            ),
            "fuelle_superior": (
                especificacion_bolsa.fuelle_superior
            ),
            "tipo_troquel": (
                especificacion_bolsa.tipo_troquel
            ),
            "tipo_sello": (
                especificacion_bolsa.tipo_sello
            ),
            "pestana": especificacion_bolsa.pestana,
            "acabado_especial": (
                especificacion_bolsa.acabado_especial
            ),
        }

    # --------------------------------------------------------
    # Especificación de bobina
    # --------------------------------------------------------

    especificacion_bobina = getattr(
        version,
        "especificacion_bobina",
        None,
    )

    if especificacion_bobina:

        resultado["especificacion_bobina"] = {
            "id": especificacion_bobina.id,
            "ancho": especificacion_bobina.ancho,
            "ancho_doblado": especificacion_bobina.ancho_doblado,
            "largo_desdoblado": especificacion_bobina.largo_desdoblado,
            "largo_doblado": especificacion_bobina.largo_doblado,
            "fuelle_izquierdo": especificacion_bobina.fuelle_izquierdo,
            "fuelle_derecho": especificacion_bobina.fuelle_derecho,
            "fuelle_superior": especificacion_bobina.fuelle_superior,
            "fuelle_inferior": especificacion_bobina.fuelle_inferior,
            "configuracion_pelicula": especificacion_bobina.configuracion_pelicula,
            "diametro": especificacion_bobina.diametro,
            "diametro_nucleo": (
                especificacion_bobina.diametro_nucleo
            ),
            "tipo_nucleo": (
                especificacion_bobina.tipo_nucleo
            ),
            "peso": especificacion_bobina.peso,
            "longitud": especificacion_bobina.longitud,
        }
    
    return resultado

def obtener_productos_asociados_cliente(cuenta_comercial_id):
    """
    Obtiene los productos activos asociados a una cuenta comercial.

    Para cada producto se utiliza la versión activa con mayor
    número de versión.
    """

    from apps.comercial.models import CuentaComercialProducto

    relaciones = (
        CuentaComercialProducto.objects
        .filter(
            cuenta_comercial_id=cuenta_comercial_id,
            activo=True,
        )
        .select_related(
            "producto",
            "producto__categoria",
        )
    )

    resultados = []

    for relacion in relaciones:
        version = (
            ProductoVersion.objects
            .filter(
                producto=relacion.producto,
                estado=ProductoVersion.Estado.ACTIVA,
            )
            .select_related(
                "producto",
                "producto__categoria",
            )
            .order_by("-numero_version")
            .first()
        )

        if version:
            resultados.append(
                _serializar_producto_catalogo(version)
            )

    return {
        "exito": True,
        "productos": resultados,
        "cantidad": len(resultados),
    }


# ============================================================
# BÚSQUEDA DE PRODUCTOS SIMILARES
# ============================================================

def buscar_producto_similar(
    especificacion_producto_solicitado_id=None,
    especificacion_producto_solicitado_version_id=None,
):
    """
    Busca productos existentes similares a una especificación
    solicitada.

    La comparación se realiza únicamente contra productos
    de la misma categoría.

    Primero se aplican los filtros de rango dimensional.
    Después se calcula el porcentaje de similitud.
    """

    # --------------------------------------------------------
    # Obtener especificación
    # --------------------------------------------------------

    if especificacion_producto_solicitado_version_id:

        try:
            especificacion = (
                EspecificacionProductoSolicitadoVersion.objects
                .select_related("categoria_producto")
                .get(
                    id=especificacion_producto_solicitado_version_id
                )
            )

        except (
            EspecificacionProductoSolicitadoVersion.DoesNotExist
        ):

            return {
                "exito": False,
                "mensaje": "La versión de especificación no existe.",
            }

        especificacion_bolsa = (
            EspecificacionBolsaSolicitadaVersion.objects
            .filter(
                especificacion_producto_version=especificacion
            )
            .first()
        )

        especificacion_bobina = (
            EspecificacionBobinaSolicitadaVersion.objects
            .filter(
                especificacion_producto_version=especificacion
            )
            .first()
        )

    elif especificacion_producto_solicitado_id:

        try:
            especificacion = (
                EspecificacionProductoSolicitado.objects
                .select_related("categoria_producto")
                .get(
                    id=especificacion_producto_solicitado_id
                )
            )

        except EspecificacionProductoSolicitado.DoesNotExist:

            return {
                "exito": False,
                "mensaje": "La especificación solicitada no existe.",
            }

        especificacion_bolsa = (
            EspecificacionBolsaSolicitada.objects
            .filter(
                especificacion_producto_solicitado=especificacion
            )
            .first()
        )

        especificacion_bobina = (
            EspecificacionBobinaSolicitada.objects
            .filter(
                especificacion_producto_solicitado=especificacion
            )
            .first()
        )

    else:

        return {
            "exito": False,
            "mensaje": (
                "Debe proporcionar "
                "especificacion_producto_solicitado_id "
                "o especificacion_producto_solicitado_version_id."
            ),
        }

    # --------------------------------------------------------
    # Buscar solamente versiones activas
    # y de la misma categoría
    # --------------------------------------------------------

    versiones = (
        ProductoVersion.objects
        .filter(
            estado=ProductoVersion.Estado.ACTIVA,
            producto__categoria=especificacion.categoria_producto,
        )
        .select_related(
            "producto",
            "producto__categoria",
        )
    )

    productos_similares = []

    for version in versiones:

        especificacion_bolsa_producto = getattr(
            version,
            "especificacion_bolsa",
            None,
        )

        especificacion_bobina_producto = getattr(
            version,
            "especificacion_bobina",
            None,
        )

        # --------------------------------------------------------
        # FILTRO POR RANGO
        # --------------------------------------------------------

        # Solicitud de BOLSA
        if especificacion_bolsa:

            # Si la solicitud es una bolsa pero el producto
            # no tiene especificación de bolsa, no puede
            # comprobarse dimensionalmente.
            if not especificacion_bolsa_producto:
                continue

            if not esta_dentro_rango_bolsa(
                especificacion_bolsa,
                especificacion_bolsa_producto,
            ):
                continue


        # Solicitud de BOBINA
        elif especificacion_bobina:

            # Si la solicitud es una bobina pero el producto
            # no tiene especificación de bobina, no puede
            # comprobarse dimensionalmente.
            if not especificacion_bobina_producto:
                continue

            if not esta_dentro_rango_bobina(
                especificacion_bobina,
                especificacion_bobina_producto,
            ):
                continue

        # ----------------------------------------------------
        # CALCULAR SIMILITUD
        # ----------------------------------------------------

        coincidencia = calcular_coincidencia(
            especificacion,
            version,
            especificacion_bolsa,
            especificacion_bolsa_producto,
            especificacion_bobina,
            especificacion_bobina_producto,
        )

        if coincidencia["porcentaje"] > 0:

            productos_similares.append({
                "producto_id": version.producto.id,
                "producto_codigo": version.producto.codigo,
                "producto_nombre": version.producto.nombre,
                "version_id": version.id,
                "version_numero": version.numero_version,
                "porcentaje_coincidencia": (
                    coincidencia["porcentaje"]
                ),
                "diferencias": (
                    coincidencia["diferencias"]
                ),
            })

    # --------------------------------------------------------
    # Mayor similitud primero
    # --------------------------------------------------------

    productos_similares.sort(
        key=lambda x: x["porcentaje_coincidencia"],
        reverse=True,
    )

    return {
        "exito": True,
        "productos_similares": productos_similares,
        "cantidad": len(productos_similares),
    }


# ============================================================
# FILTRO DE RANGO - BOLSAS
# ============================================================

def esta_dentro_rango_bolsa(
    solicitada,
    existente,
):
    """
    Determina si una bolsa existente se encuentra dentro
    del rango dimensional permitido.

    Para las dimensiones de la bolsa se utilizan:

    - ancho_desdoblado
    - largo_desdoblado

    NO se utilizan:

    - ancho_doblado
    - largo_doblado
    """

    # --------------------------------------------------------
    # ANCHO DESDOBLADO
    # --------------------------------------------------------

    ancho_solicitado = getattr(
        solicitada,
        "ancho_desdoblado",
        None,
    )

    ancho_existente = getattr(
        existente,
        "ancho_desdoblado",
        None,
    )

    if (
        ancho_solicitado is not None
        and ancho_existente is not None
    ):

        tolerancia = RANGOS_SIMILITUD[
            "ancho_desdoblado_bolsa"
        ]

        minimo = (
            Decimal(str(ancho_solicitado))
            - tolerancia
        )

        maximo = (
            Decimal(str(ancho_solicitado))
            + tolerancia
        )

        ancho_existente = Decimal(
            str(ancho_existente)
        )

        if not (
            minimo
            <= ancho_existente
            <= maximo
        ):
            return False

    # --------------------------------------------------------
    # LARGO DESDOBLADO
    # --------------------------------------------------------

    largo_solicitado = getattr(
        solicitada,
        "largo_desdoblado",
        None,
    )

    largo_existente = getattr(
        existente,
        "largo_desdoblado",
        None,
    )

    if (
        largo_solicitado is not None
        and largo_existente is not None
    ):

        tolerancia = RANGOS_SIMILITUD[
            "largo_desdoblado_bolsa"
        ]

        minimo = (
            Decimal(str(largo_solicitado))
            - tolerancia
        )

        maximo = (
            Decimal(str(largo_solicitado))
            + tolerancia
        )

        largo_existente = Decimal(
            str(largo_existente)
        )

        if not (
            minimo
            <= largo_existente
            <= maximo
        ):
            return False

    return True


# ============================================================
# FILTRO DE RANGO - BOBINAS
# ============================================================

def esta_dentro_rango_bobina(
    solicitada,
    existente,
):
    """
    Determina si una bobina existente se encuentra dentro
    de los rangos dimensionales permitidos.
    """

    ancho_solicitado = getattr(solicitada, "ancho_desdoblado", None) or getattr(solicitada, "ancho", None)
    ancho_existente = getattr(existente, "ancho_desdoblado", None) or getattr(existente, "ancho", None)
    campos = {
        "ancho": "ancho_bobina",
        "diametro": "diametro_bobina",
        "diametro_nucleo": (
            "diametro_nucleo_bobina"
        ),
        "peso": "peso_bobina",
        "longitud": "longitud_bobina",
    }

    for campo, configuracion in campos.items():

        valor_solicitado = ancho_solicitado if campo == "ancho" else getattr(solicitada, campo, None)

        valor_existente = ancho_existente if campo == "ancho" else getattr(existente, campo, None)

        # Si alguno no tiene información,
        # no utilizamos este campo como filtro.
        if (
            valor_solicitado is None
            or valor_existente is None
        ):
            continue

        tolerancia = RANGOS_SIMILITUD[
            configuracion
        ]

        minimo = (
            Decimal(str(valor_solicitado))
            - tolerancia
        )

        maximo = (
            Decimal(str(valor_solicitado))
            + tolerancia
        )

        valor_existente = Decimal(
            str(valor_existente)
        )

        if not (
            minimo
            <= valor_existente
            <= maximo
        ):
            return False

    return True


# ============================================================
# CÁLCULO DE SIMILITUD
# ============================================================

def calcular_coincidencia(
    especificacion,
    version,
    especificacion_bolsa=None,
    especificacion_bolsa_producto=None,
    especificacion_bobina=None,
    especificacion_bobina_producto=None,
):
    """
    Calcula el porcentaje de similitud entre la solicitud
    y una ProductoVersion.

    El porcentaje se calcula únicamente sobre los campos
    que tienen información tanto en la solicitud como en
    el producto existente.
    """

    puntos_generales = 0
    puntos_generales_maximos = 0

    diferencias = []

    # --------------------------------------------------------
    # Características generales
    # --------------------------------------------------------

    campos_generales = {
        "material": (10, None),
        "capas": (8, None),
        "micraje": (
            10,
            RANGOS_SIMILITUD["micraje"],
        ),
        "impresion": (8, None),
        "apto_alimento": (4, None),
        "color_bolsa": (3, None),
        "tipo_impresion": (3, None),
        "cara_impresion": (2, None),
        "tratamiento_impresion": (2, None),
    }

    for campo, (
        peso,
        tolerancia,
    ) in campos_generales.items():

        valor_solicitado = getattr(
            especificacion,
            campo,
            None,
        )

        valor_producto = getattr(
            version,
            campo,
            None,
        )

        # ----------------------------------------------------
        # La solicitud no tiene información
        # ----------------------------------------------------

        if valor_solicitado in [None, ""]:
            continue

        # ----------------------------------------------------
        # El producto no tiene información
        #
        # No penaliza y no entra en el denominador.
        # ----------------------------------------------------

        if valor_producto in [None, ""]:
            continue

        puntos_generales_maximos += peso

        similitud = comparar_valores(
            valor_solicitado,
            valor_producto,
            tolerancia=tolerancia,
        )

        puntos_generales += (
            peso * similitud
        )

        if similitud < 1:

            diferencias.append({
                "campo": campo,
                "especificacion": (
                    valor_solicitado
                ),
                "version": valor_producto,
            })

    # --------------------------------------------------------
    # Características específicas
    # --------------------------------------------------------

    puntos_especificos = 0
    puntos_especificos_maximos = 0

    if (
        especificacion_bolsa
        and especificacion_bolsa_producto
    ):

        (
            puntos_especificos,
            puntos_especificos_maximos,
            diferencias_bolsa,
        ) = comparar_bolsas(
            especificacion_bolsa,
            especificacion_bolsa_producto,
        )

        diferencias.extend(
            diferencias_bolsa
        )

    elif (
        especificacion_bobina
        and especificacion_bobina_producto
    ):

        (
            puntos_especificos,
            puntos_especificos_maximos,
            diferencias_bobina,
        ) = comparar_bobinas(
            especificacion_bobina,
            especificacion_bobina_producto,
        )

        diferencias.extend(
            diferencias_bobina
        )

    # --------------------------------------------------------
    # Calcular porcentaje
    # --------------------------------------------------------

    total_puntos = (
        puntos_generales
        + puntos_especificos
    )

    total_maximo = (
        puntos_generales_maximos
        + puntos_especificos_maximos
    )

    porcentaje = (
        (total_puntos / total_maximo) * 100
        if total_maximo > 0
        else 0
    )

    return {
        "porcentaje": round(
            porcentaje,
            2,
        ),
        "diferencias": diferencias,
    }


# ============================================================
# COMPARACIÓN DE BOLSAS
# ============================================================

def comparar_bolsas(
    solicitada,
    existente,
):
    """
    Compara las características específicas de una bolsa.

    Las dimensiones utilizadas son:

    - ancho_desdoblado
    - largo_desdoblado
    """

    campos = {
        "ancho_desdoblado": (
            10,
            RANGOS_SIMILITUD[
                "ancho_desdoblado_bolsa"
            ],
        ),
        "largo_desdoblado": (
            10,
            RANGOS_SIMILITUD[
                "largo_desdoblado_bolsa"
            ],
        ),
        "fuelle": (5, None),
        "fuelle_izquierdo": (3, None),
        "fuelle_derecho": (3, None),
        "fuelle_inferior": (2, None),
        "fuelle_superior": (2, None),
        "tipo_troquel": (5, None),
        "tipo_sello": (5, None),
        "pestana": (3, None),
        "acabado_especial": (2, None),
    }

    puntos = 0
    maximos = 0
    diferencias = []

    for campo, (
        peso,
        tolerancia,
    ) in campos.items():

        valor_solicitado = getattr(
            solicitada,
            campo,
            None,
        )

        valor_existente = getattr(
            existente,
            campo,
            None,
        )

        # ----------------------------------------------------
        # Solicitud sin información
        # ----------------------------------------------------

        if valor_solicitado in [None, ""]:
            continue

        # ----------------------------------------------------
        # Producto sin información
        #
        # No penaliza.
        # ----------------------------------------------------

        if valor_existente in [None, ""]:
            continue

        maximos += peso

        similitud = comparar_valores(
            valor_solicitado,
            valor_existente,
            tolerancia=tolerancia,
        )

        puntos += peso * similitud

        if similitud < 1:

            diferencias.append({
                "campo": campo,
                "especificacion": (
                    valor_solicitado
                ),
                "version": valor_existente,
            })

    return (
        puntos,
        maximos,
        diferencias,
    )


# ============================================================
# COMPARACIÓN DE BOBINAS
# ============================================================

def comparar_bobinas(
    solicitada,
    existente,
):
    """
    Compara las características específicas de una bobina.
    """

    ancho_solicitado = getattr(solicitada, "ancho_desdoblado", None) or getattr(solicitada, "ancho", None)
    ancho_existente = getattr(existente, "ancho_desdoblado", None) or getattr(existente, "ancho", None)

    campos = {
        "ancho": (
            15,
            RANGOS_SIMILITUD[
                "ancho_bobina"
            ],
        ),
        "diametro": (
            8,
            RANGOS_SIMILITUD[
                "diametro_bobina"
            ],
        ),
        "diametro_nucleo": (
            8,
            RANGOS_SIMILITUD[
                "diametro_nucleo_bobina"
            ],
        ),
        "tipo_nucleo": (5, None),
        "peso": (
            7,
            RANGOS_SIMILITUD[
                "peso_bobina"
            ],
        ),
        "longitud": (
            7,
            RANGOS_SIMILITUD[
                "longitud_bobina"
            ],
        ),
        "largo_desdoblado": (5, RANGOS_SIMILITUD["largo_desdoblado_bobina"]),
        "fuelle_izquierdo": (2, None),
        "fuelle_derecho": (2, None),
        "fuelle_superior": (2, None),
        "fuelle_inferior": (2, None),
    }

    puntos = 0
    maximos = 0
    diferencias = []

    for campo, (
        peso,
        tolerancia,
    ) in campos.items():

        valor_solicitado = ancho_solicitado if campo == "ancho" else getattr(solicitada, campo, None)

        valor_existente = ancho_existente if campo == "ancho" else getattr(existente, campo, None)

        # ----------------------------------------------------
        # Solicitud sin información
        # ----------------------------------------------------

        if valor_solicitado in [None, ""]:
            continue

        # ----------------------------------------------------
        # Producto sin información
        # ----------------------------------------------------

        if valor_existente in [None, ""]:
            continue

        maximos += peso

        similitud = comparar_valores(
            valor_solicitado,
            valor_existente,
            tolerancia=tolerancia,
        )

        puntos += peso * similitud

        if similitud < 1:

            diferencias.append({
                "campo": campo,
                "especificacion": (
                    valor_solicitado
                ),
                "version": valor_existente,
            })

    return (
        puntos,
        maximos,
        diferencias,
    )


# ============================================================
# COMPARACIÓN DE VALORES
# ============================================================

def comparar_valores(
    valor_solicitado,
    valor_existente,
    tolerancia=None,
):
    """
    Compara dos valores.

    Reglas:

    - Booleanos:
        coincidencia exacta.

    - Texto / choices:
        coincidencia exacta normalizada.

    - Números:
        similitud gradual utilizando una tolerancia
        absoluta configurable.

    Ejemplo:

        solicitado = 35
        existente = 35
        tolerancia = 5

        resultado = 1.0

        solicitado = 35
        existente = 34
        tolerancia = 5

        diferencia = 1

        similitud =
            1 - (1 / 5)
            = 0.80
    """

    if valor_solicitado is None:
        return 0.0

    if valor_existente is None:
        return 0.0

    # --------------------------------------------------------
    # Booleanos
    # --------------------------------------------------------

    if isinstance(
        valor_solicitado,
        bool,
    ):

        return (
            1.0
            if valor_solicitado
            == valor_existente
            else 0.0
        )

    # --------------------------------------------------------
    # Números
    # --------------------------------------------------------

    if isinstance(
        valor_solicitado,
        (int, float, Decimal),
    ):

        try:

            solicitado = Decimal(
                str(valor_solicitado)
            )

            existente = Decimal(
                str(valor_existente)
            )

            # Coincidencia exacta
            if solicitado == existente:
                return 1.0

            # Si no hay tolerancia definida,
            # no podemos calcular similitud gradual.
            if tolerancia is None:
                return 0.0

            tolerancia = Decimal(
                str(tolerancia)
            )

            if tolerancia <= 0:
                return 0.0

            diferencia = abs(
                solicitado - existente
            )

            # Fuera de la tolerancia
            if diferencia >= tolerancia:
                return 0.0

            # Similitud gradual
            return float(
                Decimal("1")
                - (
                    diferencia
                    / tolerancia
                )
            )

        except (
            InvalidOperation,
            TypeError,
            ValueError,
        ):

            return 0.0

    # --------------------------------------------------------
    # Texto / choices
    # --------------------------------------------------------

    return (
        1.0
        if str(valor_solicitado)
        .strip()
        .lower()
        ==
        str(valor_existente)
        .strip()
        .lower()
        else 0.0
    )


# ============================================================
# COMPATIBILIDAD CON FUNCIÓN ANTERIOR
# ============================================================

def obtener_diferencias(
    especificacion,
    version,
    especificacion_bolsa=None,
    especificacion_bolsa_producto=None,
    especificacion_bobina=None,
    especificacion_bobina_producto=None,
):
    """
    Mantiene una función pública para obtener únicamente
    las diferencias.
    """

    resultado = calcular_coincidencia(
        especificacion,
        version,
        especificacion_bolsa,
        especificacion_bolsa_producto,
        especificacion_bobina,
        especificacion_bobina_producto,
    )

    return resultado["diferencias"]


def buscar_producto_version_equivalente(especificacion_version):
    """
    Busca un ProductoVersion con 100% de coincidencia en todas las características.

    Solo retorna coincidencias exactas (sin tolerancia).
    Compara todos los campos técnicos de la especificación solicitada.

    Args:
        especificacion_version: EspecificacionProductoSolicitadoVersion

    Returns:
        ProductoVersion or None
    """
    from django.db.models import Exists, Q, OuterRef

    # Obtener datos de la especificación solicitada
    categoria = especificacion_version.categoria_producto
    especificacion_bolsa = especificacion_version.especificacion_bolsa_version.first()
    especificacion_bobina = especificacion_version.especificacion_bobina_version.first()

    # Construir queryset base
    
    queryset = ProductoVersion.objects.filter(
        estado=ProductoVersion.Estado.ACTIVA,
        producto__estado=True,
        producto__categoria=categoria,
        material=especificacion_version.material,
        capas=especificacion_version.capas,
        micraje=especificacion_version.micraje,
        impresion=especificacion_version.impresion,
        apto_alimento=especificacion_version.apto_alimento,
        color_bolsa=especificacion_version.color_bolsa,

        # Campo general del catálogo: corresponde a cara A
        tipo_impresion=(
            especificacion_version.tipo_impresion_cara_a or ""
        ),

        cara_impresion=especificacion_version.cara_impresion,
        tratamiento_impresion=especificacion_version.tratamiento_impresion,
        diseno=especificacion_version.diseno,

        # Comparación de las características por cada cara
        tipo_impresion_cara_a=(
            especificacion_version.tipo_impresion_cara_a or ""
        ),
        tipo_impresion_cara_b=(
            especificacion_version.tipo_impresion_cara_b or ""
        ),
    )


    # Filtro especial para ArrayField (color_impresion)
    # PostgreSQL permite comparación de arrays bidireccional
    queryset = queryset.filter(
        color_impresion__contains=especificacion_version.color_impresion
    )
    queryset = queryset.filter(
        color_impresion__contained_by=especificacion_version.color_impresion
    )

    # Filtros según tipo (bolsa o bobina)
    if especificacion_bolsa:
        queryset = queryset.annotate(
            tiene_bolsa=Exists(
                EspecificacionBolsa.objects.filter(
                    producto_version=OuterRef('pk')
                )
            )
        ).filter(tiene_bolsa=True)

        # Join con especificación de bolsa
        queryset = queryset.select_related('especificacion_bolsa')

        # Filtros exactos de bolsa
        q_bolsa = Q(
            especificacion_bolsa__ancho_doblado=especificacion_bolsa.ancho_doblado,
            especificacion_bolsa__largo_doblado=especificacion_bolsa.largo_doblado,
            especificacion_bolsa__fuelle=especificacion_bolsa.fuelle,
            especificacion_bolsa__tipo_troquel=especificacion_bolsa.tipo_troquel,
            especificacion_bolsa__tipo_sello=especificacion_bolsa.tipo_sello,
            especificacion_bolsa__pestana=especificacion_bolsa.pestana,
        )

        # Filtros condicionales para campos nullable
        if especificacion_bolsa.ancho_desdoblado is not None:
            q_bolsa &= Q(especificacion_bolsa__ancho_desdoblado=especificacion_bolsa.ancho_desdoblado)
        if especificacion_bolsa.largo_desdoblado is not None:
            q_bolsa &= Q(especificacion_bolsa__largo_desdoblado=especificacion_bolsa.largo_desdoblado)

        # Filtros condicionales de fuelle
        if especificacion_bolsa.fuelle:
            q_bolsa &= Q(
                especificacion_bolsa__fuelle_izquierdo=especificacion_bolsa.fuelle_izquierdo,
                especificacion_bolsa__fuelle_derecho=especificacion_bolsa.fuelle_derecho,
                especificacion_bolsa__fuelle_inferior=especificacion_bolsa.fuelle_inferior,
                especificacion_bolsa__fuelle_superior=especificacion_bolsa.fuelle_superior,
            )

        queryset = queryset.filter(q_bolsa)

    elif especificacion_bobina:
        queryset = queryset.annotate(
            tiene_bobina=Exists(
                EspecificacionBobina.objects.filter(
                    producto_version=OuterRef('pk')
                )
            )
        ).filter(tiene_bobina=True)

        # Join con especificación de bobina
        queryset = queryset.select_related('especificacion_bobina')

        # Filtros exactos de bobina (condicionales para campos nullable)
        ancho_bobina = (
            getattr(especificacion_bobina, "ancho_desdoblado", None)
            or getattr(especificacion_bobina, "ancho", None)
        )
        q_bobina = Q(especificacion_bobina__ancho=ancho_bobina)

        if especificacion_bobina.fuelle_izquierdo is not None:
            q_bobina &= Q(especificacion_bobina__fuelle_izquierdo=especificacion_bobina.fuelle_izquierdo)
        if especificacion_bobina.fuelle_derecho is not None:
            q_bobina &= Q(especificacion_bobina__fuelle_derecho=especificacion_bobina.fuelle_derecho)
        if especificacion_bobina.largo_desdoblado is not None:
            q_bobina &= Q(especificacion_bobina__largo_desdoblado=especificacion_bobina.largo_desdoblado)
        if especificacion_bobina.fuelle_superior is not None:
            q_bobina &= Q(especificacion_bobina__fuelle_superior=especificacion_bobina.fuelle_superior)
        if especificacion_bobina.fuelle_inferior is not None:
            q_bobina &= Q(especificacion_bobina__fuelle_inferior=especificacion_bobina.fuelle_inferior)

        if especificacion_bobina.diametro is not None:
            q_bobina &= Q(especificacion_bobina__diametro=especificacion_bobina.diametro)
        if especificacion_bobina.diametro_nucleo is not None:
            q_bobina &= Q(especificacion_bobina__diametro_nucleo=especificacion_bobina.diametro_nucleo)
        if especificacion_bobina.tipo_nucleo:
            q_bobina &= Q(especificacion_bobina__tipo_nucleo=especificacion_bobina.tipo_nucleo)
        if especificacion_bobina.peso is not None:
            q_bobina &= Q(especificacion_bobina__peso=especificacion_bobina.peso)
        if especificacion_bobina.longitud is not None:
            q_bobina &= Q(especificacion_bobina__longitud=especificacion_bobina.longitud)

        queryset = queryset.filter(q_bobina)

    # Seleccionar el más reciente
    resultado = queryset.order_by('-numero_version', '-id').first()

    return resultado
