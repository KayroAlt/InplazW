"""Pruebas de la ruta de producción, la ejecución por etapas y el avance de los ID."""
from datetime import timedelta
from decimal import Decimal
from importlib import import_module

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db import connection
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comercial.models import (
    Cotizacion, CotizacionVersion, CuentaComercial, Pedido, PedidoDetalle,
    PedidoVersionAceptada, SolicitudComercial,
)
from apps.inventario.models import MaterialGeneral, Mezcla, MezclaDeOrden, MovimientoMezcla, RecepcionMezcla
from apps.produccion.models import (
    EntregaProduccion, OrdenProduccion, OrdenRuta, PlanDetalle, PlanProduccion, ProduccionOperacion,
    ResultadoProduccion, RutaOperacion, RutaProduccion,
)
from apps.produccion.services.pedidos_ids_service import obtener_cartera_pedidos_ids
from apps.produccion.services.programacion_service import jornada_operativa, semana_de
from apps.productos.models import EspecificacionBolsa, Producto, ProductoCategoria, ProductoVersion
from apps.recursos.models import AreaProduccion, Equipo, Maquinaria
from apps.viabilidad.models import EvaluacionProceso, EvaluacionViabilidad, ResultadoViabilidad

API = "/api/v1/produccion/"


class EjecucionBase(TestCase):
    def setUp(self):
        User = get_user_model()
        self.jefe = User.objects.create_user(username="jefe", email="jefe@inplaz.test", password="x")
        self.jefe.groups.add(Group.objects.get_or_create(name="Jefe de Producción")[0])
        self.operador = User.objects.create_user(username="operador", email="op@inplaz.test", password="x")
        self.operador.groups.add(Group.objects.get(name="Operador de Producción"))
        self.otro = User.objects.create_user(username="otro", email="otro@inplaz.test", password="x")
        self.api = self.cliente(self.jefe)
        self.op = self.cliente(self.operador)

        self.areas = {n: AreaProduccion.objects.create(nombre=n) for n in ("Extrusión", "Confección")}
        self.ext1 = self.maquina("EXT-01", "Extrusión")
        self.ext2 = self.maquina("EXT-02", "Extrusión")
        self.ext3 = self.maquina("EXT-03", "Extrusión")
        self.conf1 = self.maquina("CONF-01", "Confección")

        ahora = timezone.now()
        producto = Producto.objects.create(
            categoria=ProductoCategoria.objects.create(nombre="Bolsas"), codigo="BLS-1", nombre="Bolsa",
            unidad_medida=Producto.UnidadMedida.UNIDAD,
            estado_homologacion=Producto.EstadoHomologacion.HOMOLOGADO,
        )
        self.version = ProductoVersion.objects.create(producto=producto, material="PEBD", numero_version=1)
        EspecificacionBolsa.objects.create(
            producto_version=self.version, ancho_doblado=40, ancho_desdoblado=40, largo_doblado=60, largo_desdoblado=60,
        )
        self.evaluacion = EvaluacionViabilidad.objects.create(
            producto_version=self.version, usuario=self.jefe, resultado="viable", fecha_inicio=ahora,
        )
        self.procesos = {}
        for proceso, equipos in (("extrusion", [(self.ext1, 70, False), (self.ext2, 90, True)]),
                                 ("confeccion", [(self.conf1, 80, True)])):
            evaluado = EvaluacionProceso.objects.create(
                evaluacion_viabilidad=self.evaluacion, usuario=self.jefe, proceso=proceso, fecha_inicio=ahora,
            )
            self.procesos[proceso] = evaluado
            for equipo, puntaje, recomendada in equipos:
                ResultadoViabilidad.objects.create(
                    evaluacion_proceso=evaluado, usuario=self.jefe, equipo=equipo, resultado="viable",
                    puntaje_viabilidad=puntaje, es_recomendada=recomendada, fecha_evaluacion=ahora,
                )
        cuenta = CuentaComercial.objects.create(
            usuario=self.jefe, razon_social="Cliente Andino", tipo_persona=CuentaComercial.TipoPersona.JURIDICA,
            codigo_cliente=880001, fecha_alta=ahora,
        )
        solicitud = SolicitudComercial.objects.create(
            cuenta_comercial=cuenta, usuario=self.jefe, fecha=ahora, descripcion="x",
            prioridad=SolicitudComercial.Prioridad.NORMAL, estado=SolicitudComercial.Estado.CONFIRMADA,
        )
        cotizacion = Cotizacion.objects.create(
            solicitud_comercial=solicitud, numero="COT-1", fecha_emision=ahora, estado=Cotizacion.Estado.ACTIVA,
        )
        cot_version = CotizacionVersion.objects.create(
            cotizacion=cotizacion, version=1, moneda="BOB", precio_total=100, estado=CotizacionVersion.Estado.ACEPTADA,
        )
        self.pedido = Pedido.objects.create(
            cotizacion_version=cot_version, cotizacion=cotizacion, cuenta_comercial=cuenta, numero="PED-1",
            fecha_pedido=ahora, estado=Pedido.Estado.CONFIRMADO, fecha_entrega_comprometida=ahora + timedelta(days=20),
            anticipo_recibido=0,
        )
        self.aceptada = PedidoVersionAceptada.objects.create(
            pedido=self.pedido, cotizacion_version=cot_version, moneda="BOB", precio_total=100,
        )
        # 10.000 bolsas que pesan 200 kg.
        self.orden = self.crear_orden("OT-1", 10000, "bolsa", 200)

    def cliente(self, usuario):
        cliente = APIClient()
        cliente.force_authenticate(usuario)
        return cliente

    def maquina(self, codigo, area):
        equipo = Equipo.objects.create(codigo=codigo, nombre=codigo, tipo_equipo="maquinaria")
        Maquinaria.objects.create(equipo=equipo, area_produccion=self.areas[area])
        return equipo

    def crear_orden(self, numero, cantidad, venta_por, peso_kg):
        ahora = timezone.now()
        detalle = PedidoDetalle.objects.create(
            pedido=self.pedido, version_aceptada=self.aceptada, producto_version=self.version,
            cantidad=cantidad, venta_por=venta_por, peso_kg=peso_kg, precio_unitario=1, precio_total=100,
            fecha_entrega_comprometida=ahora,
        )
        return OrdenProduccion.objects.create(
            numero=numero, pedido_detalle=detalle, evaluacion_viabilidad=self.evaluacion,
            cantidad_planificada=cantidad, fecha_inicio_planificada=ahora, fecha_fin_planificada=ahora,
            estado_revision_comercial="aceptada",
        )

    def programar(self, orden, equipo, estado=PlanProduccion.Estado.PUBLICADO, semanas=0):
        lunes, domingo = semana_de(jornada_operativa() + timedelta(weeks=semanas))
        plan = PlanProduccion.objects.create(
            area_produccion=equipo.maquinaria.area_produccion, fecha_inicio=lunes, fecha_fin=domingo,
            estado=estado, creado_por=self.jefe, fecha_plan=timezone.now(),
        )
        PlanDetalle.objects.create(plan_produccion=plan, orden_produccion=orden, equipo=equipo, cantidad_programada=100)

    def crear_ruta(self, orden=None, cliente=None):
        return (cliente or self.api).post(f"{API}ordenes-produccion/{(orden or self.orden).id}/crear-ruta/")

    def operaciones(self, orden=None):
        return list(ProduccionOperacion.objects.filter(
            orden_ruta__orden_produccion=orden or self.orden).order_by("numero_operacion"))

    def accion(self, operacion, nombre, datos=None, cliente=None):
        return (cliente or self.op).post(f"{API}producciones-operaciones/{operacion.id}/{nombre}/", datos or {}, format="json")

    def enviar_mezcla(self, kg, orden=None):
        orden = orden or self.orden
        general, _ = MaterialGeneral.objects.get_or_create(nombre="BD natural")
        mezcla, _ = Mezcla.objects.get_or_create(codigo="MZ-1", defaults={"general": general, "nombre": general.nombre})
        MezclaDeOrden.objects.get_or_create(orden_produccion=orden, defaults={"mezcla": mezcla})
        return MovimientoMezcla.objects.create(
            mezcla=mezcla, tipo=MovimientoMezcla.Tipo.SALIDA, referencia="SAL-1", kg=kg, orden_produccion=orden,
        )

    def dar_mezcla(self, kg=1000, orden=None):
        """Mezcla entregada y recibida: sin ella Extrusión no puede iniciar."""
        return RecepcionMezcla.objects.create(salida=self.enviar_mezcla(kg, orden), kg_recibidos=kg)

    def en_proceso(self, orden=None, mezcla=1000):
        orden = orden or self.orden
        self.dar_mezcla(mezcla, orden)
        self.assertEqual(self.crear_ruta(orden).status_code, 201)
        self.assertEqual(self.api.post(f"{API}ordenes-produccion/{orden.id}/aprobar_jefe/").status_code, 200)
        operaciones = self.operaciones(orden)
        r = self.accion(operaciones[0], "iniciar")
        self.assertEqual(r.status_code, 200, r.data)
        return operaciones

    def extruir(self, operacion, kg):
        r = self.accion(operacion, "registrar-produccion", {"cantidad": str(kg), "bobinas": [{"peso": str(kg)}]})
        self.assertEqual(r.status_code, 200, r.data)
        return r

    def finalizar(self, operacion, motivo="Se cerró con lo producido"):
        r = self.accion(operacion, "finalizar", {"motivo": motivo})
        self.assertEqual(r.status_code, 200, r.data)

    def wip(self, ruta, datos, cliente=None):
        return (cliente or self.op).post(f"{API}wip/{ruta}/", datos, format="json")

    def emitir(self, *lineas, cliente=None, **datos):
        """Nota NEPA. Cada línea: (etapa, kg, unidades, bultos) y, si sale de otra área, su id."""
        campos = ("operacion", "kg", "unidades", "bultos", "area_origen")
        return self.wip("notas", {
            "lineas": [dict(zip(campos, (l[0].id, str(l[1]), *l[2:]))) for l in lineas], "calidad_por": "Ana", **datos,
        }, cliente)

    def recibir_nota(self, nota, recibio="Nora", cliente=None):
        return self.wip(f"notas/{nota}/recibir", {"recibio": recibio}, cliente)

    def a_almacenes(self, operacion, kg, unidades, bultos=1):
        r = self.emitir((operacion, kg, unidades, bultos))
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.recibir_nota(r.data["nota"]).status_code, 200)

    def diferencia_anterior(self, nota, kg, motivo):
        """Deja una nota como las que se recibían con menos kg."""
        EntregaProduccion.objects.filter(nota=nota).update(
            estado="recibida", kg_recibidos=kg, motivo=motivo, diferencia_estado="pendiente", cerrada_por=self.operador, cerrada_en=timezone.now(),
        )
        return EntregaProduccion.objects.get(nota=nota).id

    def pasar(self, operacion, kg, recibidos=None):
        """Entrega kg a la etapa siguiente y los recibe."""
        r = self.wip("entregar", {"operacion": operacion.id, "kg": str(kg), "calidad_por": "Ana"})
        self.assertEqual(r.status_code, 201, r.data)
        r = self.wip(f"{r.data['entrega']}/recibir", {"kg": str(recibidos or kg), "motivo": "Merma en traslado" if recibidos else ""})
        self.assertEqual(r.status_code, 200, r.data)

    def fases(self, orden=None):
        orden = orden or self.orden
        for producto in obtener_cartera_pedidos_ids({})["results"][0]["productos"]:
            for id_data in producto["ids"]:
                if id_data["id"] == orden.id:
                    return id_data, producto

    def ver(self, orden=None, cliente=None):
        return (cliente or self.api).get(f"{API}ejecucion/{(orden or self.orden).id}/").data


class CrearRutaTests(EjecucionBase):
    def test_usa_la_recomendada_si_no_hay_cronograma(self):
        r = self.crear_ruta()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual([(o["equipo"], o["origen_maquina"]) for o in r.data["operaciones_creadas"]],
                         [("EXT-02", "recomendada"), ("CONF-01", "recomendada")])

    def test_usa_la_maquina_del_cronograma_publicado(self):
        self.programar(self.orden, self.ext1)
        self.assertEqual(self.crear_ruta().data["operaciones_creadas"][0]["origen_maquina"], "cronograma")
        self.assertEqual(self.operaciones()[0].equipo, self.ext1)

    def test_ignora_borradores_y_maquinas_no_viables(self):
        self.programar(self.orden, self.ext1, estado=PlanProduccion.Estado.BORRADOR)
        self.programar(self.orden, self.ext3, semanas=1)
        self.crear_ruta()
        self.assertEqual(self.operaciones()[0].equipo, self.ext2)

    def test_prefiere_la_semana_vigente_a_una_pasada(self):
        self.programar(self.orden, self.ext2, semanas=-1)
        self.programar(self.orden, self.ext1)
        self.crear_ruta()
        self.assertEqual(self.operaciones()[0].equipo, self.ext1)

    def test_respeta_la_seleccion_de_viabilidad_sin_cronograma(self):
        EvaluacionProceso.objects.filter(pk=self.procesos["extrusion"].pk).update(maquina_seleccionada=self.ext1)
        self.crear_ruta()
        self.assertEqual(self.operaciones()[0].equipo, self.ext1)

    def test_no_duplica_la_ruta(self):
        self.crear_ruta()
        self.assertEqual(self.crear_ruta().status_code, 400)
        self.assertEqual(OrdenRuta.objects.count(), 1)

    def test_sin_maquina_viable_no_deja_ruta_a_medias(self):
        ResultadoViabilidad.objects.filter(equipo=self.conf1).update(resultado="no_viable")
        r = self.crear_ruta()
        self.assertEqual(r.status_code, 400)
        self.assertIn("Confección", r.data["error"])
        self.assertFalse(OrdenRuta.objects.exists())

    def test_solo_el_jefe_crea_y_aprueba(self):
        self.assertEqual(self.crear_ruta(cliente=self.op).status_code, 403)
        self.crear_ruta()
        aprobar = f"{API}ordenes-produccion/{self.orden.id}/aprobar_jefe/"
        self.assertEqual(self.op.post(aprobar).status_code, 403)
        self.assertEqual(self.api.post(aprobar).status_code, 200)

    def test_cambia_la_maquina_mientras_la_etapa_esta_pendiente(self):
        operaciones = self.en_proceso()
        conf2 = self.maquina("CONF-02", "Confección")
        ResultadoViabilidad.objects.create(
            evaluacion_proceso=self.procesos["confeccion"], usuario=self.jefe, equipo=conf2, resultado="viable",
            puntaje_viabilidad=50, fecha_evaluacion=timezone.now(),
        )
        self.assertEqual(self.accion(operaciones[1], "modificar_maquina", {"equipo_id": conf2.id}, self.op).status_code, 403)
        self.assertEqual(self.accion(operaciones[1], "modificar_maquina", {"equipo_id": conf2.id}, self.api).status_code, 200)
        self.assertEqual(self.accion(operaciones[0], "modificar_maquina", {"equipo_id": self.ext1.id}, self.api).status_code, 400)


class EjecucionTests(EjecucionBase):
    def test_flujo_completo_hasta_completar_el_id(self):
        extrusion, confeccion = self.en_proceso()
        self.orden.refresh_from_db()
        self.assertEqual(self.orden.estado, "en_proceso")
        self.assertEqual(self.extruir(extrusion, 200).data["codigo_lote"], "OT-1-1-001")
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 400)
        self.assertEqual(self.accion(extrusion, "finalizar").status_code, 200)
        self.assertEqual(self.ver()["paso"], "calidad")
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 400)
        self.assertEqual(self.accion(extrusion, "calidad-final", {"resultado": "aprobado"}, self.api).status_code, 201)
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 400)
        self.assertEqual(self.ver()["paso"], "entregar")
        self.pasar(extrusion, 200)
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 200)
        r = self.accion(confeccion, "registrar-produccion", {"cantidad": "10000", "unidad_medida": "bolsas", "peso_kg": "196"})
        self.assertEqual(r.status_code, 200, r.data)
        self.accion(confeccion, "finalizar")
        r = self.accion(confeccion, "calidad-final", {"resultado": "aprobado"}, self.api)
        self.assertTrue(r.data["orden_completada"])
        self.orden.refresh_from_db()
        self.assertEqual(self.orden.estado, "completada")
        # Producción terminó, pero el ID se completa cuando Almacenes acepta el producto.
        self.assertEqual((self.fases()[0]["avance"], self.ver()["paso"]), (66.67, "entregar"))
        self.a_almacenes(confeccion, 196, 10000)
        id_data, producto = self.fases()
        self.assertEqual((id_data["avance"], id_data["unidades_terminadas"], producto["estado"]), (100.0, "10000", "finalizado"))
        self.assertEqual(self.ver()["paso"], "completada")
        # Con otro ID sin empezar, el pedido sigue en curso: ni pendiente ni finalizado.
        self.crear_orden("OT-2", 100, "kilo", 100)
        indicadores = obtener_cartera_pedidos_ids({})["results"][0]["indicadores"]
        self.assertEqual((indicadores["en_curso"], indicadores["finalizado"]), (True, False))

    def test_no_inicia_sin_aprobacion(self):
        self.crear_ruta()
        r = self.accion(self.operaciones()[0], "iniciar")
        self.assertEqual(r.status_code, 400)
        self.assertIn("aprobar la ruta", r.data["mensaje"])

    def test_permisos_de_ejecucion(self):
        extrusion, _ = self.en_proceso()
        ajeno = self.cliente(self.otro)
        for accion in ("iniciar", "registrar-produccion", "registrar-merma", "finalizar", "calidad-final"):
            self.assertEqual(self.accion(extrusion, accion, cliente=ajeno).status_code, 403, accion)
        self.assertEqual(self.accion(extrusion, "calidad-final", {"resultado": "aprobado"}, self.op).status_code, 403)
        # Sin atajos por el CRUD: ni el operador puede escribir cantidades directamente.
        url = f"{API}producciones-operaciones/{extrusion.id}/"
        self.assertEqual(self.op.patch(url, {"cantidad_producida": "999"}, format="json").status_code, 403)
        self.assertEqual(ajeno.get(url).status_code, 200)

    def test_datos_invalidos_responden_400(self):
        extrusion, _ = self.en_proceso()
        casos = (
            ("registrar-produccion", {"cantidad": "0", "bobinas": [{"peso": "1"}]}),
            ("registrar-produccion", {"cantidad": "10"}),
            ("registrar-produccion", {"cantidad": "10", "bobinas": [{"peso": "9"}]}),
            ("registrar-produccion", {"cantidad": "10", "unidad_medida": "unidad", "bobinas": [{"peso": "10"}]}),
            ("registrar-produccion", {"cantidad": "10", "unidad_medida": "litros"}),
            ("registrar-produccion", {"cantidad": "2", "bobinas": [{"peso": "1", "codigo": "B"}, {"peso": "1", "codigo": "B"}]}),
            ("registrar-merma", {"cantidad": "x", "clasificacion": "merma_normal"}),
            ("registrar-merma", {"cantidad": "1", "clasificacion": "otra"}),
            ("registrar-scrap", {"materia_prima_id": 999}),
            ("finalizar", {}),
        )
        for accion, datos in casos:
            with self.subTest(accion=accion, datos=datos):
                self.assertEqual(self.accion(extrusion, accion, datos).status_code, 400)
        self.assertFalse(ResultadoProduccion.objects.exists())

    def test_lote_repetido_y_numeracion(self):
        extrusion, _ = self.en_proceso()
        datos = {"cantidad": "5", "codigo_lote": "L-1", "bobinas": [{"peso": "5"}]}
        self.assertEqual(self.accion(extrusion, "registrar-produccion", datos).status_code, 200)
        r = self.accion(extrusion, "registrar-produccion", datos)
        self.assertEqual((r.status_code, r.data["mensaje"]), (400, "Ya existe un lote con el código L-1."))
        r = self.extruir(extrusion, 7)
        self.assertEqual(r.data["codigo_lote"], "OT-1-1-002")
        self.assertEqual(r.data["bobinas"][0]["codigo"], "OT-1-1-002-B01")

    def test_merma_y_lectura(self):
        extrusion, _ = self.en_proceso()
        self.extruir(extrusion, 50)
        r = self.accion(extrusion, "registrar-merma", {"cantidad": "2.5", "clasificacion": "merma_normal"})
        self.assertEqual(r.status_code, 200, r.data)
        fila = self.ver()["operaciones"][0]
        self.assertEqual((fila["kg_producidos"], fila["kg_merma"], len(fila["resultados"]), len(fila["mermas"])),
                         ("50.00", "2.50", 1, 1))
        lista = self.op.get(f"{API}ejecucion/").data
        self.assertEqual((lista["puede_gestionar"], lista["puede_ejecutar"], lista["ids"][0]["paso"]), (False, True, "producir"))

    def test_calidad_rechazada_no_habilita_la_siguiente(self):
        extrusion, confeccion = self.en_proceso()
        self.extruir(extrusion, 50)
        self.assertEqual(self.accion(extrusion, "calidad-final", {"resultado": "aprobado"}, self.api).status_code, 400)
        self.finalizar(extrusion)
        self.assertEqual(self.accion(extrusion, "calidad-final", {"resultado": "rechazado"}, self.api).status_code, 400)
        r = self.accion(extrusion, "calidad-final", {"resultado": "rechazado", "observaciones": "Micraje"}, self.api)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 400)
        self.assertEqual(self.ver()["paso"], "calidad")

    def rechazar(self, operacion, motivo="Micraje"):
        self.finalizar(operacion)
        r = self.accion(operacion, "calidad-final", {"resultado": "rechazado", "observaciones": motivo}, self.api)
        self.assertEqual(r.status_code, 201, r.data)

    def test_reabrir_etapa_rechazada_hasta_aprobarla(self):
        extrusion, confeccion = self.en_proceso()
        self.extruir(extrusion, 50)
        self.rechazar(extrusion)
        r = self.accion(extrusion, "reabrir", {"motivo": "Repetir con 40 micras"}, self.api)
        self.assertEqual((r.status_code, r.data["estado"]), (200, "en_proceso"), r.data)
        data = self.ver()
        fila = data["operaciones"][0]
        self.assertEqual((data["paso"], fila["calidad_final"], fila["finalizada_en"], fila["kg_producidos"]),
                         ("producir", None, None, "50.00"))
        self.assertEqual([(a["motivo"], a["rechazo"], a["usuario"]) for a in fila["reaperturas"]],
                         [("Repetir con 40 micras", "Micraje", "jefe")])
        self.extruir(extrusion, 30)
        self.finalizar(extrusion)
        # El rechazo atendido no vuelve a abrir la etapa ni cuenta como inspección.
        self.assertEqual((self.ver()["paso"], self.ver()["operaciones"][0]["calidad_final"]), ("calidad", None))
        self.assertEqual(self.accion(extrusion, "reabrir", {"motivo": "x"}, self.api).status_code, 400)
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 400)
        self.assertEqual(self.accion(extrusion, "calidad-final", {"resultado": "aprobado"}, self.api).status_code, 201)
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 400)
        self.assertEqual(self.ver()["paso"], "entregar")
        self.pasar(extrusion, 80)
        self.assertEqual(self.accion(confeccion, "iniciar").status_code, 200)

    def test_se_puede_reabrir_por_cada_rechazo(self):
        extrusion, _ = self.en_proceso()
        self.extruir(extrusion, 50)
        for vuelta in (1, 2):
            self.rechazar(extrusion, f"Rechazo {vuelta}")
            self.assertEqual(self.accion(extrusion, "reabrir", {"motivo": "Corregir"}, self.api).status_code, 200)
        self.assertEqual([a["rechazo"] for a in self.ver()["operaciones"][0]["reaperturas"]], ["Rechazo 2", "Rechazo 1"])

    def test_reabrir_exige_jefe_motivo_y_rechazo(self):
        extrusion, _ = self.en_proceso()
        self.extruir(extrusion, 50)
        motivo = {"motivo": "Corregir"}
        self.assertEqual(self.accion(extrusion, "reabrir", motivo, self.api).status_code, 400)
        self.finalizar(extrusion)
        self.assertEqual(self.accion(extrusion, "reabrir", motivo, self.api).status_code, 400)
        self.accion(extrusion, "calidad-final", {"resultado": "observado", "observaciones": "Color"}, self.api)
        self.assertEqual(self.accion(extrusion, "reabrir", motivo, self.api).status_code, 400)
        self.accion(extrusion, "calidad-final", {"resultado": "rechazado", "observaciones": "Micraje"}, self.api)
        self.assertEqual(self.accion(extrusion, "reabrir", motivo, self.op).status_code, 403)
        for datos in ({}, {"motivo": "   "}):
            self.assertEqual(self.accion(extrusion, "reabrir", datos, self.api).status_code, 400)
        self.assertEqual(self.accion(extrusion, "reabrir", motivo, self.api).status_code, 200)

    def test_no_reabre_una_etapa_aprobada(self):
        extrusion, _ = self.en_proceso()
        self.extruir(extrusion, 50)
        self.finalizar(extrusion)
        self.accion(extrusion, "calidad-final", {"resultado": "aprobado"}, self.api)
        r = self.accion(extrusion, "reabrir", {"motivo": "Corregir"}, self.api)
        self.assertEqual((r.status_code, r.data["mensaje"]), (400, "La etapa ya tiene la calidad final aprobada."))

    def test_no_se_aprueba_lo_que_otra_persona_rechazo(self):
        extrusion, _ = self.en_proceso()
        self.extruir(extrusion, 50)
        self.rechazar(extrusion)
        r = self.accion(extrusion, "calidad-final", {"resultado": "aprobado"}, self.api)
        self.assertEqual(r.status_code, 400)
        self.assertIn("jefe ya rechazó esta etapa", r.data["mensaje"])
        self.assertEqual(self.ver()["operaciones"][0]["calidad_final"]["resultado"], "rechazado")

    def test_no_reabre_con_la_maquina_ocupada(self):
        extrusion, _ = self.en_proceso()
        self.extruir(extrusion, 50)
        self.rechazar(extrusion)
        otra, _ = self.en_proceso(self.crear_orden("OT-2", 100, "kilo", 100))
        r = self.accion(extrusion, "reabrir", {"motivo": "Corregir"}, self.api)
        self.assertEqual(r.status_code, 400)
        self.assertIn("OT-2", r.data["mensaje"])
        self.extruir(otra, 10)
        self.finalizar(otra)
        self.assertEqual(self.accion(extrusion, "reabrir", {"motivo": "Corregir"}, self.api).status_code, 200)

    def test_avisa_que_la_maquina_esta_ocupada(self):
        self.crear_ruta()
        self.assertIsNone(self.ver()["operaciones"][0]["ocupada_por"])
        otra, _ = self.en_proceso(self.crear_orden("OT-2", 100, "kilo", 100))
        etapa = self.ver()["operaciones"][0]
        self.assertEqual(etapa["ocupada_por"], "OT-2")
        ocupadas = {a["codigo"]: a["ocupada_por"] for a in etapa["alternativas"]}
        self.assertEqual((ocupadas.pop("EXT-02"), set(ocupadas.values())), ("OT-2", {None}))
        self.extruir(otra, 10)
        self.finalizar(otra)
        self.assertIsNone(self.ver()["operaciones"][0]["ocupada_por"])

    def test_lectura_antes_de_la_ruta_y_bloqueo_comercial(self):
        OrdenProduccion.objects.filter(pk=self.orden.pk).update(estado_revision_comercial="pendiente")
        data = self.ver()
        self.assertEqual((data["paso"], data["ruta"]), ("crear_ruta", ["Extrusión", "Confección"]))
        self.assertIn("pendiente de revisión comercial", data["bloqueo"])
        lista = self.api.get(f"{API}ejecucion/").data["ids"]
        self.assertEqual(next(i for i in lista if i["orden_produccion"]["id"] == self.orden.id)["bloqueo"], data["bloqueo"])
        self.assertEqual(self.api.get(f"{API}ejecucion/999999/").status_code, 404)

    def test_revision_comercial_por_api_desbloquea_el_inicio(self):
        OrdenProduccion.objects.filter(pk=self.orden.pk).update(estado_revision_comercial="pendiente")
        self.crear_ruta()
        self.api.post(f"{API}ordenes-produccion/{self.orden.id}/aprobar_jefe/")
        operacion = self.operaciones()[0]
        self.dar_mezcla()
        self.assertEqual(self.accion(operacion, "iniciar").status_code, 400)

        url = f"{API}ordenes-produccion/{self.orden.id}/revisar-comercialmente/"
        self.assertEqual(self.op.post(url, {"decision": "aceptar"}, format="json").status_code, 403)
        self.otro.user_permissions.add(Permission.objects.get(codename="approve_pedido_comercial"))
        comercial = self.cliente(get_user_model().objects.get(pk=self.otro.pk))
        self.assertEqual(comercial.post(url, {"decision": "rechazar"}, format="json").status_code, 400)
        r = comercial.post(url, {"decision": "aceptar"}, format="json")
        self.assertEqual((r.status_code, r.data["estado_revision_comercial"]), (200, "aceptada"))
        self.assertEqual(comercial.post(url, {"decision": "aceptar"}, format="json").status_code, 400)
        self.assertEqual(self.accion(operacion, "iniciar").status_code, 200)

    def test_avisa_si_la_maquina_programada_es_otra(self):
        self.crear_ruta()
        self.programar(self.orden, self.ext1)
        fila = self.ver()["operaciones"][0]
        self.assertEqual((fila["equipo"]["codigo"], fila["maquina_programada"]["codigo"]), ("EXT-02", "EXT-01"))
        self.assertEqual({a["codigo"] for a in fila["alternativas"]}, {"EXT-01", "EXT-02"})


class MezclaRecibidaTests(EjecucionBase):
    def aprobada(self):
        self.crear_ruta()
        self.api.post(f"{API}ordenes-produccion/{self.orden.id}/aprobar_jefe/")
        return self.operaciones()[0]

    def producir(self, operacion, kg):
        return self.accion(operacion, "registrar-produccion", {"cantidad": str(kg), "bobinas": [{"peso": str(kg)}]})

    def merma(self, operacion, kg, clasificacion="merma_normal"):
        return self.accion(operacion, "registrar-merma", {"cantidad": str(kg), "clasificacion": clasificacion})

    def mezcla(self):
        return self.ver()["operaciones"][0]["mezcla"]

    def test_no_inicia_hasta_recibir_la_mezcla(self):
        extrusion = self.aprobada()
        r = self.accion(extrusion, "iniciar")
        self.assertEqual((r.status_code, r.data["mensaje"]),
                         (400, "El ID no tiene mezcla recibida: Extrusión no puede iniciar."))
        self.assertEqual(self.mezcla()["impide_iniciar"], r.data["mensaje"])
        salida = self.enviar_mezcla(100)
        r = self.accion(extrusion, "iniciar")
        self.assertEqual((r.status_code, "100 kg de mezcla en camino" in r.data["mensaje"]), (400, True))
        self.assertEqual((self.mezcla()["disponible"], self.mezcla()["en_transito"]), (None, "100.00"))
        # Recibir menos no bloquea: trabaja con lo que llegó.
        RecepcionMezcla.objects.create(salida=salida, kg_recibidos=90, motivo_diferencia="Bolsa rota")
        self.assertEqual(self.mezcla(), {"disponible": "90.00", "en_transito": "0.00", "impide_iniciar": None})
        self.assertEqual(self.accion(extrusion, "iniciar").status_code, 200)
        self.assertIsNone(self.ver()["operaciones"][1]["mezcla"])

    def test_no_registra_mas_que_lo_recibido(self):
        extrusion, _ = self.en_proceso(mezcla=90)
        self.assertEqual(self.producir(extrusion, 60).status_code, 200)
        self.assertEqual(self.merma(extrusion, 5).status_code, 200)
        # Lo no conforme ya está dentro de lo producido.
        self.assertEqual(self.merma(extrusion, 60, "producto_no_conforme").status_code, 200)
        r = self.producir(extrusion, "25.01")
        self.assertEqual((r.status_code, "Solo quedan 25,00 kg de mezcla" in r.data["mensaje"]), (400, True))
        self.assertEqual(self.merma(extrusion, "25.01").status_code, 400)
        self.assertEqual(self.producir(extrusion, 25).status_code, 200)
        self.assertEqual(self.mezcla()["disponible"], "0.00")
        self.dar_mezcla(10)
        self.assertEqual(self.producir(extrusion, 10).status_code, 200)

    def test_un_id_que_ya_estaba_en_marcha_sigue_sin_limite(self):
        extrusion = self.aprobada()
        ProduccionOperacion.objects.filter(pk=extrusion.pk).update(estado="en_proceso")
        OrdenProduccion.objects.filter(pk=self.orden.pk).update(estado="en_proceso")
        self.assertEqual(self.mezcla(), {"disponible": None, "en_transito": "0.00", "impide_iniciar": None})
        self.assertEqual(self.producir(extrusion, 60).status_code, 200)
        # Desde que recibe mezcla, vale el límite; lo producido antes no la consume.
        self.dar_mezcla(20)
        self.assertEqual(self.producir(extrusion, 21).status_code, 400)
        self.assertEqual(self.producir(extrusion, 20).status_code, 200)

    def test_una_etapa_reabierta_repone_lo_rechazado(self):
        extrusion, _ = self.en_proceso(mezcla=50)
        self.extruir(extrusion, 50)
        self.finalizar(extrusion)
        self.accion(extrusion, "calidad-final", {"resultado": "rechazado", "observaciones": "Micraje"}, self.api)
        self.assertEqual(self.accion(extrusion, "reabrir", {"motivo": "Repetir"}, self.api).status_code, 200)
        self.assertEqual(self.producir(extrusion, 30).status_code, 200)
        # Rehace hasta lo que recibió: un cero de más ya no entra.
        r = self.producir(extrusion, 300)
        self.assertEqual(r.status_code, 400)
        self.assertIn("solo quedan 20,00 kg por anotar", r.data["mensaje"])
        self.assertEqual(self.producir(extrusion, 20).status_code, 200)


class AvanceUnidadesTests(EjecucionBase):
    def test_kg_en_un_id_vendido_por_bolsas(self):
        extrusion, _ = self.en_proceso()
        self.extruir(extrusion, 100)
        fase = self.fases()[0]["fases"][0]
        self.assertEqual((fase["producido"], fase["avance"], fase["producido_kg"]), ("5000", 50.0, "100.00"))
        self.extruir(extrusion, 100)
        id_data, producto = self.fases()
        self.assertEqual((id_data["fases"][0]["avance"], id_data["avance"]), (100.0, 33.33))
        self.assertEqual(producto["fases"][0]["avance"], 100.0)
        self.assertEqual(self.ver()["fases"][0]["hecho_kg"], "200.00")

    def test_sin_peso_no_inventa_el_avance(self):
        orden = self.crear_orden("OT-2", 1000, "bolsa", None)
        extrusion, _ = self.en_proceso(orden)
        self.assertEqual(self.fases(orden)[0]["fases"][0]["avance"], 0.0)
        self.extruir(extrusion, 30)
        id_data, producto = self.fases(orden)
        self.assertEqual([(f["producido"], f["avance"]) for f in id_data["fases"]], [(None, None), ("0", 0.0), ("0", 0.0)])
        self.assertIsNone(producto["fases"][0]["avance"])
        fase = self.ver(orden)["fases"][0]
        self.assertEqual((fase["hecho_kg"], fase["avance"]), ("30.00", None))

    def test_id_por_kilo_exige_el_peso_de_las_unidades(self):
        orden = self.crear_orden("OT-3", 100, "kilo", None)
        extrusion, confeccion = self.en_proceso(orden)
        self.extruir(extrusion, 100)
        self.finalizar(extrusion)
        self.accion(extrusion, "calidad-final", {"resultado": "aprobado"}, self.api)
        self.pasar(extrusion, 100)
        self.accion(confeccion, "iniciar")
        datos = {"cantidad": "4000", "unidad_medida": "unidad"}
        self.assertEqual(self.accion(confeccion, "registrar-produccion", datos).status_code, 400)
        self.assertEqual(self.accion(confeccion, "registrar-produccion", {**datos, "peso_kg": "80"}).status_code, 200)
        self.assertEqual([f["avance"] for f in self.fases(orden)[0]["fases"]], [100.0, 80.0, 0.0])


class MigracionRutasTests(TestCase):
    def test_crea_las_cuatro_rutas_y_no_duplica(self):
        modulo = import_module("apps.produccion.migrations.0032_rutas_y_operador_produccion")
        # La 0040 suma las dos rutas de Refilado.
        self.assertEqual(RutaProduccion.objects.count(), 6)
        RutaOperacion.objects.filter(ruta_paso__ruta_produccion__codigo="RUTA-EXT").delete()
        with connection.schema_editor() as editor:
            modulo.crear_datos(django_apps, editor)
        self.assertEqual(RutaProduccion.objects.count(), 6)
        self.assertEqual(RutaOperacion.objects.count(), 13)
        self.assertEqual(RutaOperacion.objects.first().tiempo_estandar_min, Decimal("0"))
