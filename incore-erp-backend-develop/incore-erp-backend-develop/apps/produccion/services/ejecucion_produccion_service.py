"""
Servicio para la ejecución de operaciones de producción.

Responsabilidades:
- Iniciar una operación.
- Registrar producción mediante lotes y bobinas.
- Registrar scrap mediante ConsumoProduccion.
- Finalizar una operación.

La transferencia entre operaciones se gestiona
en service.py.
"""

from django.db import transaction
from django.utils import timezone
from decimal import ROUND_DOWN, Decimal, InvalidOperation

from apps.produccion.models import (
    OrdenProduccion,
    ProduccionOperacion,
    LoteProduccion,
    BobinaProduccion,
    ConsumoProduccion,
    ResultadoProduccion,
    ReaperturaOperacion,
)
from apps.inventario.services import mezclado_service as mezclado
from apps.produccion.services import programacion_service as prog
from apps.produccion.services import wip_service as wip
from apps.produccion.services.formato import cantidad_texto
from apps.produccion.services.pedidos_ids_service import _fase_key, es_unidad_kg
from apps.recursos.models import Equipo
from apps.calidad.models import ControlCalidad
from apps.productos.models import ProductoVersion
from apps.productos.services.homologacion_service import (
    mensaje_bloqueo_homologacion,
    producto_version_de_pedido_detalle,
)
from apps.produccion.models import (
    ProduccionOperacion,
    MermaProduccion,
)


def _es_extrusion(operacion):
    return _fase_key(operacion.ruta_operacion.ruta_paso.nombre) == "extrusion"


def _exceso_de_mezcla(operacion, kg):
    """Mensaje si Extrusión registraría más kg que la mezcla recibida; None si alcanza.

    Una etapa reabierta por Calidad puede rehacer hasta lo que recibió: su cola ya se cumplió y
    Materiales no puede entregarle más mezcla para reponer lo rechazado.
    """
    if not _es_extrusion(operacion):
        return None
    reaperturas = operacion.reaperturas.count()
    disponible = mezclado.mezcla_disponible(operacion.orden_ruta.orden_produccion_id, reaperturas)
    if disponible is None or kg <= disponible:
        return None
    quedan = cantidad_texto(max(disponible, Decimal("0")), redondeo=ROUND_DOWN)
    if reaperturas:
        return f"La etapa se reabrió para rehacer hasta los kg de mezcla que recibió: solo quedan {quedan} kg por anotar. Revisa el peso."
    return f"Solo quedan {quedan} kg de mezcla recibida sin usar. Recibe otra entrega de mezcla para registrar más."


@transaction.atomic
def iniciar_operacion(
    produccion_operacion_id,
    usuario,
    observaciones="",
):
    """
    Inicia una operación de producción.

    Validaciones:
    - La operación debe estar pendiente.
    - El equipo debe estar operativo.
    - El equipo no debe estar ocupado.
    - Si existe una operación anterior, debe haber recibido al menos una entrega de ella.
    - Extrusión, como primera etapa, debe tener mezcla recibida.

    pendiente → en_proceso
    """

        # 1. Obtener la OT asociada a la operación.
    # Esta primera consulta solo identifica qué orden debemos bloquear.
    orden_produccion_id = (
        ProduccionOperacion.objects
        .filter(id=produccion_operacion_id)
        .values_list(
            "orden_ruta__orden_produccion_id",
            flat=True,
        )
        .get()
    )

    # 2. Bloquear primero la OT.
    # Mantiene el mismo orden de bloqueo que actualizar_parametros_ot().
    orden_produccion = (
        OrdenProduccion.objects
        .select_for_update()
        .get(pk=orden_produccion_id)
    )

    # 3. Bloquear después la operación.
    operacion = (
        ProduccionOperacion.objects
        .select_for_update()
        .select_related(
            "orden_ruta",
            "ruta_operacion__ruta_paso",
        )
        .get(id=produccion_operacion_id)
    )

    # Verificar que la operación siga asociada a la OT bloqueada.
    if operacion.orden_ruta.orden_produccion_id != orden_produccion.id:
        return {
            "exito": False,
            "mensaje": "La operación cambió de orden de producción. Intente nuevamente.",
            "operacion": operacion.id,
        }

    # --------------------------------------------------
    # 1. VALIDAR ESTADO DE LA OPERACIÓN
    # --------------------------------------------------

    if operacion.estado != ProduccionOperacion.Estado.PENDIENTE:
        return {
            "exito": False,
            "mensaje": (
                "La operación debe estar en estado "
                "'pendiente' para poder iniciarse."
            ),
            "operacion": operacion.id,
        }

    if (
        orden_produccion.pedido_detalle_id
        and orden_produccion.estado_revision_comercial
        != orden_produccion.EstadoRevisionComercial.ACEPTADA
    ):
        return {
            "exito": False,
            "mensaje": "La orden de trabajo debe estar aceptada por Comercial antes de iniciar producción.",
            "operacion": operacion.id,
            "orden_produccion": orden_produccion.id,
        }

    pedido_detalle = orden_produccion.pedido_detalle
    producto_version = producto_version_de_pedido_detalle(
        pedido_detalle,
        orden_produccion.evaluacion_viabilidad,
    )
    mensaje_homologacion = mensaje_bloqueo_homologacion(producto_version)
    if mensaje_homologacion:
        return {
            "exito": False,
            "mensaje": mensaje_homologacion,
            "operacion": operacion.id,
            "orden_produccion": orden_produccion.id,
            "pedido_detalle": pedido_detalle.id if pedido_detalle else None,
        }

    if orden_produccion.estado not in (
        OrdenProduccion.Estado.APROBADA_JEFE,
        OrdenProduccion.Estado.EN_PROCESO,
    ):
        return {
            "exito": False,
            "mensaje": "El Jefe de Producción debe aprobar la ruta antes de iniciar.",
            "operacion": operacion.id,
            "orden_produccion": orden_produccion.id,
        }

    # Bloquear el equipo durante la transaccion
    equipo = (
        Equipo.objects
        .select_for_update()
        .get(pk=operacion.equipo_id)
    )
    if equipo.estado != Equipo.Estado.OPERATIVO:
        return{
            "exito":False,
            "mensaje": f"El equipo '{equipo.nombre}' no está operativo.",
            "operacion": equipo.nombre,
        }
    equipo_ocupado = (
        ProduccionOperacion.objects
        .filter(
            equipo_id=equipo.id,
            estado=ProduccionOperacion.Estado.EN_PROCESO,
        )
        .exclude(id=operacion.id)
        .values_list("orden_ruta__orden_produccion__numero", flat=True)
        .first()
    )
    if equipo_ocupado:
        return{
            "exito": False,
            "mensaje": f"{equipo.codigo} está haciendo {equipo_ocupado}. Espera a que termine o usa otra máquina.",
            "operacion": operacion.id,
            "equipo": equipo.nombre,
        }

    # --------------------------------------------------
    # 2. VALIDAR EQUIPO
    # --------------------------------------------------

    if not operacion.equipo:
        return {
            "exito": False,
            "mensaje": (
                "La operación no tiene un equipo asignado."
            ),
            "operacion": operacion.id,
        }

    if operacion.equipo.estado != Equipo.Estado.OPERATIVO:
        return {
            "exito": False,
            "mensaje": (
                f"El equipo '{operacion.equipo.nombre}' "
                "no está operativo."
            ),
            "operacion": operacion.id,
            "equipo": operacion.equipo.nombre,
            "estado_equipo": operacion.equipo.estado,
        }

    # --------------------------------------------------
    # 3. VALIDAR QUE EL EQUIPO NO ESTÉ OCUPADO
    # --------------------------------------------------

    equipo_ocupado = (
        ProduccionOperacion.objects
        .filter(
            equipo=operacion.equipo,
            estado=ProduccionOperacion.Estado.EN_PROCESO,
        )
        .exclude(id=operacion.id)
        .exists()
    )

    if equipo_ocupado:
        return {
            "exito": False,
            "mensaje": (
                f"El equipo '{operacion.equipo.nombre}' "
                "está siendo utilizado por otra operación."
            ),
            "operacion": operacion.id,
            "equipo": operacion.equipo.nombre,
        }

    # --------------------------------------------------
    # 4. BUSCAR OPERACIÓN ANTERIOR
    # --------------------------------------------------

    operacion_anterior = None

    if operacion.numero_operacion > 1:
        operacion_anterior = (
            ProduccionOperacion.objects
            .select_for_update()
            .filter(
                orden_ruta=operacion.orden_ruta,
                numero_operacion=operacion.numero_operacion - 1,
            )
            .first()
        )

        if not operacion_anterior:
            return {
                "exito": False,
                "mensaje": (
                    "No se encontró la operación anterior "
                    "necesaria para iniciar esta operación."
                ),
                "operacion": operacion.id,
            }

        # --------------------------------------------------
        # 5. VALIDAR MATERIAL RECIBIDO
        # --------------------------------------------------
        # No hace falta que la anterior termine: basta una entrega confirmada.

        if not wip.tiene_material(operacion):
            return {
                "exito": False,
                "mensaje": (
                    "Esta etapa todavía no recibió material. "
                    "Confirme una entrega en WIP antes de iniciar."
                ),
                "operacion": operacion.id,
                "operacion_anterior": operacion_anterior.id,
            }

    elif _es_extrusion(operacion):
        flujo = mezclado.flujo_por_id({orden_produccion.id}, {}).get(orden_produccion.id)
        sin_mezcla = mezclado.mezcla_para_iniciar(flujo)
        if sin_mezcla:
            return {"exito": False, "mensaje": sin_mezcla, "operacion": operacion.id}

    # --------------------------------------------------
    # 6. INICIAR OPERACIÓN
    # --------------------------------------------------

    operacion.estado = ProduccionOperacion.Estado.EN_PROCESO
    operacion.fecha_inicio_real = timezone.now()

    if observaciones:
        operacion.observaciones += (
            f"\n[Inicio operación]: {observaciones}"
        )

    operacion.save(
        update_fields=[
            "estado",
            "fecha_inicio_real",
            "observaciones",
            "updated_at",
        ]
    )

    if orden_produccion.estado == OrdenProduccion.Estado.APROBADA_JEFE:
        orden_produccion.estado = OrdenProduccion.Estado.EN_PROCESO
        orden_produccion.save(update_fields=["estado", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Operación iniciada correctamente.",
        "operacion": operacion.id,
        "proceso": operacion.ruta_operacion.ruta_paso.nombre,
        "equipo": operacion.equipo.nombre,
        "estado": operacion.estado,
        "fecha_inicio": operacion.fecha_inicio_real,
    }


def _siguiente_codigo_lote(operacion):
    """Código de lote correlativo por operación: OT-00012-1-001."""
    base = f"{operacion.orden_ruta.orden_produccion.numero}-{operacion.numero_operacion}"
    numero = operacion.lotes_produccion.count() + 1
    while LoteProduccion.objects.filter(codigo=f"{base}-{numero:03d}").exists():
        numero += 1
    return f"{base}-{numero:03d}"


def _requiere_peso(orden_produccion):
    """Un ID vendido por kilo necesita los kg aunque la etapa se cuente en unidades."""
    detalle = orden_produccion.pedido_detalle
    return detalle is not None and (detalle.venta_por or "").lower() == "kilo"


@transaction.atomic
def registrar_produccion(
    produccion_operacion_id,
    usuario,
    cantidad,
    unidad_medida,
    codigo_lote,
    bobinas,
    producto_version=None,
    observaciones="",
    datos_resultado=None,
):
    """
    Registra la producción obtenida en una operación.

    Extrusión:
    - Crea un LoteProduccion.
    - Crea una o varias BobinaProduccion.

    Flexografía / Confección:
    - Crea un LoteProduccion.
    - Crea un ResultadoProduccion.
    """

    operacion = ProduccionOperacion.objects.select_for_update().get(
        id=produccion_operacion_id
    )

    try:
        cantidad = Decimal(str(cantidad))
    except (InvalidOperation, TypeError, ValueError):
        return {
            "exito": False,
            "mensaje": "La cantidad producida debe ser un número decimal válido.",
            "operacion": operacion.id,
        }
    if not cantidad.is_finite():
        return {
            "exito": False,
            "mensaje": "La cantidad producida debe ser un número decimal válido.",
            "operacion": operacion.id,
        }

    es_extrusion = _es_extrusion(operacion)

    # La versión de producto es opcional para pedidos que conservan sólo la
    # especificación solicitada. Cuando el pedido sí eligió ProductoVersion,
    # esa referencia es la fuente de verdad para todos los procesos.
    orden_produccion = operacion.orden_ruta.orden_produccion
    pedido_detalle = orden_produccion.pedido_detalle

    producto_version_pedido = (
        pedido_detalle.producto_version
        if pedido_detalle is not None
        else None
    )

    if producto_version is not None:
        producto_version_id = getattr(producto_version, "pk", producto_version)
        try:
            producto_version = ProductoVersion.objects.get(pk=producto_version_id)
        except (ProductoVersion.DoesNotExist, TypeError, ValueError):
            return {
                "exito": False,
                "mensaje": "La versión de producto indicada no existe.",
                "operacion": operacion.id,
            }
        if producto_version_pedido is None or producto_version.pk != producto_version_pedido.pk:
            return {
                "exito": False,
                "mensaje": "La versión de producto debe coincidir con la asociada al detalle del pedido.",
                "operacion": operacion.id,
            }
    else:
        producto_version = producto_version_pedido

    if operacion.estado != ProduccionOperacion.Estado.EN_PROCESO:
        return {
            "exito": False,
            "mensaje": (
                "Solo se puede registrar producción "
                "en una operación en proceso."
            ),
            "operacion": operacion.id,
        }

    if cantidad <= 0:
        return {
            "exito": False,
            "mensaje": "La cantidad producida debe ser mayor que cero.",
            "operacion": operacion.id,
        }

    datos_resultado = datos_resultado or {}
    if (
        not es_unidad_kg(unidad_medida)
        and datos_resultado.get("peso_obtenido") is None
        and _requiere_peso(orden_produccion)
    ):
        return {
            "exito": False,
            "mensaje": "El ID se vende por kilo: indique también el peso en kg.",
            "operacion": operacion.id,
        }

    # Las bobinas solamente son obligatorias para Extrusión
    if es_extrusion:

        if not es_unidad_kg(unidad_medida):
            return {
                "exito": False,
                "mensaje": "La producción de Extrusión se registra en kg.",
                "operacion": operacion.id,
            }

        if not bobinas:
            return {
                "exito": False,
                "mensaje": "Debe registrarse al menos una bobina.",
                "operacion": operacion.id,
            }

        peso_bobinas = sum(
            Decimal(str(bobina["peso"]))
            for bobina in bobinas
        )

        if round(peso_bobinas, 2) != round(
            Decimal(str(cantidad)),
            2,
        ):
            return {
                "exito": False,
                "mensaje": (
                    "La cantidad total de las bobinas "
                    "no coincide con la cantidad producida."
                ),
                "cantidad_producida": cantidad,
                "cantidad_bobinas": peso_bobinas,
            }

        exceso = _exceso_de_mezcla(operacion, cantidad)
        if exceso:
            return {"exito": False, "mensaje": exceso, "operacion": operacion.id}

    codigo_lote = (codigo_lote or "").strip() or _siguiente_codigo_lote(operacion)
    if LoteProduccion.objects.filter(codigo=codigo_lote).exists():
        return {
            "exito": False,
            "mensaje": f"Ya existe un lote con el código {codigo_lote}.",
            "operacion": operacion.id,
        }
    if es_extrusion:
        bobinas = [
            {**bobina, "codigo": (bobina.get("codigo") or "").strip() or f"{codigo_lote}-B{n:02d}"}
            for n, bobina in enumerate(bobinas, start=1)
        ]
        codigos = [bobina["codigo"] for bobina in bobinas]
        repetidos = {c for c in codigos if codigos.count(c) > 1} | set(
            BobinaProduccion.objects.filter(codigo__in=codigos).values_list("codigo", flat=True)
        )
        if repetidos:
            return {
                "exito": False,
                "mensaje": f"Código de bobina repetido: {', '.join(sorted(repetidos))}.",
                "operacion": operacion.id,
            }

    lote = LoteProduccion.objects.create(
        produccion_operacion=operacion,
        producto_version=producto_version,
        codigo=codigo_lote,
        cantidad_total=cantidad,
        unidad_medida=unidad_medida,
        observaciones=observaciones,
    )

    resultado_produccion = ResultadoProduccion.objects.create(
        produccion_operacion=operacion,
        lote=lote,
        codigo=f"RES-{codigo_lote}",
        cantidad=cantidad,
        unidad_medida=unidad_medida,

        # Extrusión
        ancho_obtenido=datos_resultado.get("ancho_obtenido"),
        micraje_obtenido=datos_resultado.get("micraje_obtenido"),
        material_obtenido=datos_resultado.get("material_obtenido", ""),
        color_obtenido=datos_resultado.get("color_obtenido", ""),
        olor=datos_resultado.get("olor", ""),
        peso_obtenido=datos_resultado.get("peso_obtenido"),

        # Flexografía
        impresion=datos_resultado.get("impresion", False),
        colores_obtenidos=datos_resultado.get("colores_obtenidos", []),
        calidad_color=datos_resultado.get("calidad_color", ""),
        tonalidad=datos_resultado.get("tonalidad", ""),
        diseno=datos_resultado.get("diseno", ""),
        posicion_impresion=datos_resultado.get("posicion_impresion", ""),
        distancia_arriba=datos_resultado.get("distancia_arriba"),
        distancia_abajo=datos_resultado.get("distancia_abajo"),
        distancia_izquierda=datos_resultado.get("distancia_izquierda"),
        distancia_derecha=datos_resultado.get("distancia_derecha"),
        pz=datos_resultado.get("pz"),
        lpi=datos_resultado.get("lpi"),
        bcm=datos_resultado.get("bcm"),
        aplicacion_placa=datos_resultado.get("aplicacion_placa", ""),
        viscosidad=datos_resultado.get("viscosidad"),


        # Confección
        largo_obtenido=datos_resultado.get("largo_obtenido"),
        tipo_sello=datos_resultado.get("tipo_sello", ""),
        tipo_troquel=datos_resultado.get("tipo_troquel", ""),

        observaciones=datos_resultado.get(
            "observaciones",
            observaciones,
        ),
    )

    bobinas_creadas = []

    # Las bobinas solamente se crean en Extrusión
    if es_extrusion:

        for datos in bobinas:

            bobina = BobinaProduccion.objects.create(
                produccion_operacion=operacion,
                lote=lote,
                codigo=datos["codigo"],
                peso=datos["peso"],
                ancho=datos.get("ancho"),
                diametro=datos.get("diametro"),
                diametro_nucleo=datos.get("diametro_nucleo"),
                longitud=datos.get("longitud"),
                estado=BobinaProduccion.Estado.TERMINADA,
                calidad=BobinaProduccion.Calidad.PENDIENTE,
                observaciones=datos.get("observaciones", ""),
            )

            bobinas_creadas.append({
                "id": bobina.id,
                "codigo": bobina.codigo,
                "peso": bobina.peso,
            })

    # Se actualiza para Extrusión, Flexografía y Confección
    operacion.cantidad_producida += Decimal(str(cantidad))
    operacion.save(
        update_fields=[
            "cantidad_producida",
            "updated_at",
        ]
    )

    return {
        "exito": True,
        "mensaje": "Producción registrada correctamente.",
        "operacion": operacion.id,
        "lote": lote.id,
        "codigo_lote": lote.codigo,
        "cantidad_total": lote.cantidad_total,
        "bobinas": bobinas_creadas,
        "resultado_produccion": {
            "id": resultado_produccion.id,
            "codigo": resultado_produccion.codigo,
            "cantidad": resultado_produccion.cantidad,
            "unidad_medida": resultado_produccion.unidad_medida,
        },
    }


@transaction.atomic
def registrar_scrap(
    produccion_operacion_id,
    usuario,
    materia_prima_id,
    cantidad_entregada,
    cantidad_utilizada,
    cantidad_scrap,
    unidad_medida,
    observaciones="",
):
    """
    Registra el consumo y scrap de materia prima.

    El scrap se almacena en ConsumoProduccion.cantidad_scrap.
    """

    operacion = ProduccionOperacion.objects.get(
        id=produccion_operacion_id
    )

    if cantidad_scrap < 0:
        return {
            "exito": False,
            "mensaje": "La cantidad de scrap no puede ser negativa.",
        }

    consumo = ConsumoProduccion.objects.create(
        produccion_operacion=operacion,
        materia_prima_id=materia_prima_id,
        cantidad_entregada=cantidad_entregada,
        cantidad_utilizada=cantidad_utilizada,
        cantidad_scrap=cantidad_scrap,
        unidad_medida=unidad_medida,
        observaciones=observaciones,
    )

    return {
        "exito": True,
        "mensaje": "Consumo y scrap registrados correctamente.",
        "consumo": consumo.id,
        "cantidad_scrap": consumo.cantidad_scrap,
    }
def _exceso_de_merma(operacion, cantidad, unidad_medida, no_conforme):
    """Mensaje si la merma es más de lo que pudo haber en la etapa; None si es posible.

    Pasarse por poco de lo recibido solo avisa en pantalla: aquí se rechaza lo que no puede ser.
    """
    ctx = prog.indice_cartera().get(operacion.orden_ruta.orden_produccion_id)
    ratio = ctx.ratio_kg if ctx else None
    kg = wip.kg_de(MermaProduccion(cantidad=cantidad, unidad_medida=unidad_medida), ratio)
    if kg is None:
        return None
    es_primera = wip._anterior(operacion) is None
    saldo = wip.saldo_etapa(operacion, es_primera, ratio)
    if no_conforme:
        if saldo.por_entregar is None or kg <= saldo.por_entregar:
            return None
        return (
            f"Solo hay {cantidad_texto(saldo.por_entregar)} kg producidos y sin defecto en la etapa. "
            "Lo que ya marcaste «Con defecto» no se anota otra vez."
        )
    if es_primera:
        return _exceso_de_mezcla(operacion, kg)
    if saldo.merma is None or saldo.merma + kg <= saldo.material:
        return None
    ya = f" y ya hay {cantidad_texto(saldo.merma)} kg de desperdicio" if saldo.merma else ""
    return (
        f"{wip.nombre_etapa(operacion)} recibió {cantidad_texto(saldo.material)} kg{ya}: "
        f"no puede haber {cantidad_texto(kg)} kg más. Revisa la cantidad."
    )


def _exceso_de_sobrante(operacion, cantidad, unidad_medida):
    """Al terminar, el desperdicio solo puede ser del material que sobró en el área. None si alcanza."""
    if wip._anterior(operacion) is None:
        return "La etapa ya terminó. La mezcla que sobró se devuelve desde Materiales y mezclas."
    ctx = prog.indice_cartera().get(operacion.orden_ruta.orden_produccion_id)
    ratio = ctx.ratio_kg if ctx else None
    kg = wip.kg_de(MermaProduccion(cantidad=cantidad, unidad_medida=unidad_medida), ratio)
    sobra = wip.saldo_etapa(operacion, False, ratio).por_procesar
    if sobra is None or kg is None:
        return "La etapa ya terminó y tiene registros sin peso: no se sabe cuánto sobró."
    if kg <= sobra:
        return None
    return f"La etapa ya terminó y en {wip.nombre_etapa(operacion)} sobran {cantidad_texto(max(sobra, Decimal('0')))} kg: no se puede anotar más."


@transaction.atomic
def registrar_merma(
    produccion_operacion_id,
    usuario,
    cantidad,
    unidad_medida,
    clasificacion,
    observaciones="",
):
    """
    Registra una merma o desviación de producción.
    """

    # Dos mermas a la vez no pueden pasar juntas del tope.
    wip._bloquear_orden(rutas__operaciones=produccion_operacion_id)
    operacion = ProduccionOperacion.objects.select_for_update().get(
        id=produccion_operacion_id
    )

    no_conforme = clasificacion == MermaProduccion.Clasificacion.PRODUCTO_NO_CONFORME
    terminada = operacion.estado == ProduccionOperacion.Estado.COMPLETADA
    if operacion.estado != ProduccionOperacion.Estado.EN_PROCESO and not (terminada and not no_conforme):
        return {
            "exito": False,
            "mensaje": "La operación debe estar en proceso para registrar una merma.",
        }

    if cantidad <= 0:
        return {
            "exito": False,
            "mensaje": "La cantidad de merma debe ser mayor que 0.",
        }
    
    if clasificacion not in dict(MermaProduccion.Clasificacion.choices):
        return {
            "exito": False,
            "mensaje": "La clasificación de la merma no es válida.",
        }

    # El producto no conforme ya se contó como producido.
    exceso = (
        _exceso_de_sobrante(operacion, cantidad, unidad_medida) if terminada
        else _exceso_de_merma(operacion, cantidad, unidad_medida, no_conforme)
    )
    if exceso:
        return {"exito": False, "mensaje": exceso}

    merma = MermaProduccion.objects.create(
        produccion_operacion=operacion,
        cantidad=cantidad,
        unidad_medida=unidad_medida,
        clasificacion=clasificacion,
        usuario=usuario,
        observaciones=observaciones,
        fecha_merma=timezone.now(),
    )

    return {
        "exito": True,
        "mensaje": "Merma registrada correctamente.",
        "merma": merma.id,
        "cantidad": merma.cantidad,
        "clasificacion": merma.clasificacion,
    }

@transaction.atomic
def finalizar_operacion(
    produccion_operacion_id,
    usuario,
    observaciones="",
):
    """
    Finaliza una operación de produccion.
    Validaciones:
     - La operación debe estar en proceso.
     - La etapa anterior debe haber terminado con la calidad final aprobada, sin entregas en tránsito.
     - Con menos kg que el objetivo hace falta un motivo (observaciones).
     - La máquina no puede tener una parada abierta.

     Flujo:
     en_proceso -> completada
     La finalizacion de la Orden de Producción
     se gestion mediante completar_orden_produccion()
    """

    # Mismo orden de bloqueo que las entregas: primero la OT.
    OrdenProduccion.objects.select_for_update(of=("self",)).get(rutas__operaciones=produccion_operacion_id)
    operacion = ProduccionOperacion.objects.select_for_update().get(
        id=produccion_operacion_id
    )

    if operacion.estado != ProduccionOperacion.Estado.EN_PROCESO:
        return {
            "exito": False,
            "mensaje": (
                "La operación debe estar en estado "
                "'en_proceso' para finalizarse."
            ),
            "operacion": operacion.id,
        }
        
    if operacion.cantidad_producida <= 0:
        return {
            "exito": False,
            "mensaje": (
                "No se puede finalizar la operación porque "
                "no se ha registrado producción."
            ),
            "operacion": operacion.id,
        }
    impedimento = wip.impedimento_para_finalizar(operacion)
    if not impedimento and operacion.paradas.filter(fin__isnull=True).exists():
        impedimento = "La máquina figura detenida: reanúdela antes de finalizar."
    if not impedimento and not observaciones.strip() and wip.falta_para_objetivo(operacion):
        impedimento = "La etapa no llegó al objetivo: indique el motivo para finalizarla."
    if impedimento:
        return {"exito": False, "mensaje": impedimento, "operacion": operacion.id}

    operacion.estado = ProduccionOperacion.Estado.COMPLETADA
    operacion.fecha_fin_real = timezone.now()

    if observaciones:
        operacion.observaciones += (
            f"\n[Finalización operación]: {observaciones}"
        )

    operacion.save(
        update_fields=[
            "estado",
            "fecha_fin_real",
            "observaciones",
            "updated_at",
        ]
    )

    return {
        "exito": True,
        "mensaje": "Operación finalizada correctamente.",
        "operacion": operacion.id,
        "proceso": operacion.ruta_operacion.ruta_paso.nombre,
        "equipo": operacion.equipo.nombre,
        "estado": operacion.estado,
        "fecha_fin": operacion.fecha_fin_real,
        "cantidad_producida": operacion.cantidad_producida,
    }


@transaction.atomic
def reabrir_operacion(produccion_operacion_id, usuario, motivo):
    """
    Devuelve a producción una etapa terminada que Calidad rechazó.

    completada → en_proceso

    También la última etapa de un ID terminado mientras le quede producto por entregar: porque
    Almacenes rechazó su NEPA o porque lo que hay no coincide con lo anotado. El ID vuelve a estar en
    proceso y ese motivo queda anotado como la calidad final que originó la reapertura.

    Conserva lo ya registrado. Al finalizarla de nuevo necesita otra calidad final.
    """
    operacion = ProduccionOperacion.objects.select_related("orden_ruta").get(id=produccion_operacion_id)

    def rechazo(mensaje):
        return {"exito": False, "mensaje": mensaje, "operacion": operacion.id}

    # Mismo orden de bloqueo que iniciar_operacion: OT, operación y equipo.
    orden = OrdenProduccion.objects.select_for_update().get(pk=operacion.orden_ruta.orden_produccion_id)
    operacion = (
        ProduccionOperacion.objects.select_for_update(of=("self",))
        .select_related("orden_ruta", "ruta_operacion__ruta_paso")
        .get(id=produccion_operacion_id)
    )
    equipo = Equipo.objects.select_for_update().get(pk=operacion.equipo_id)

    devuelta, corregir = None, False
    if orden.estado == OrdenProduccion.Estado.COMPLETADA and wip.destino_de(operacion) is None:
        ctx = prog.indice_cartera().get(orden.id)
        saldo = wip.saldo_etapa(operacion, wip._anterior(operacion) is None, ctx.ratio_kg if ctx else None)
        devuelta = wip.rechazo_de_almacenes(
            orden, operacion.entregas_emitidas.all(), wip.control_final(operacion), saldo,
        )
        corregir = devuelta is not None or wip.puede_corregir(orden, saldo)
    if orden.estado != OrdenProduccion.Estado.EN_PROCESO and not corregir:
        return rechazo("La orden de trabajo no está en proceso.")
    if operacion.estado != ProduccionOperacion.Estado.COMPLETADA:
        return rechazo("Solo se puede reabrir una etapa terminada.")

    finales = operacion.controles_calidad.filter(momento_control=ControlCalidad.MomentoControl.FINAL)
    ultimo = finales.order_by("-fecha_control", "-id").first()
    if not corregir:
        if ultimo and ReaperturaOperacion.objects.filter(control_calidad=ultimo).exists():
            return rechazo("La etapa ya se reabrió por ese rechazo: registre la nueva calidad final.")
        if wip.calidad_aprobada(operacion):
            return rechazo("La etapa ya tiene la calidad final aprobada.")
        if ultimo is None or ultimo.resultado != ControlCalidad.Resultado.RECHAZADO:
            return rechazo("Solo se puede reabrir una etapa rechazada por Calidad.")

    if equipo.estado != Equipo.Estado.OPERATIVO:
        return rechazo(f"El equipo '{equipo.nombre}' no está operativo.")
    ocupante = (
        ProduccionOperacion.objects
        .filter(equipo=equipo, estado=ProduccionOperacion.Estado.EN_PROCESO)
        .select_related("orden_ruta__orden_produccion")
        .first()
    )
    if ocupante:
        return rechazo(
            f"El equipo '{equipo.nombre}' está ocupado con {ocupante.orden_ruta.orden_produccion.numero}. "
            "Finalice esa etapa antes de reabrir."
        )

    if corregir:
        ultimo = ControlCalidad.objects.create(
            produccion_operacion=operacion, usuario=(devuelta and devuelta.cerrada_por) or usuario, fecha_control=timezone.now(),
            momento_control=ControlCalidad.MomentoControl.FINAL, resultado=ControlCalidad.Resultado.RECHAZADO,
            observaciones=(
                f"Almacenes rechazó {devuelta.numero}: {devuelta.motivo}" if devuelta
                else "Lo que hay para entregar no coincide con lo anotado"
            ),
        )
        orden.estado = OrdenProduccion.Estado.EN_PROCESO
        orden.save(update_fields=["estado", "updated_at"])
    ReaperturaOperacion.objects.create(
        produccion_operacion=operacion, control_calidad=ultimo, usuario=usuario, motivo=motivo,
    )
    operacion.estado = ProduccionOperacion.Estado.EN_PROCESO
    operacion.fecha_fin_real = None
    operacion.save(update_fields=["estado", "fecha_fin_real", "updated_at"])

    return {
        "exito": True,
        "mensaje": "Etapa reabierta. Al terminar la corrección necesita una nueva calidad final.",
        "operacion": operacion.id,
        "proceso": operacion.ruta_operacion.ruta_paso.nombre,
        "equipo": equipo.nombre,
        "estado": operacion.estado,
    }
