"""Llena una base vacía: productos y materias primas de los Excel, y todo lo demás inventado.

La semana anterior ocurre en sus fechas reales. La semana en curso se reparte entre el lunes 07:00 y el
momento de la carga, para que el mismo escenario quede completo cualquier día que se ejecute.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from functools import partial
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from PIL import Image, ImageDraw

from apps.comercial.models import (
    ActividadComercial,
    Comunicacion,
    ContactoComercial,
    CotizacionVersion,
    CuentaComercial,
    CuentaComercialProducto,
    Pedido,
    PedidoDetalle,
    SolicitudComercial,
    UbicacionCuentaComercial,
)
from apps.comercial.services import cotizacion_service as cotizaciones
from apps.comercial.services.pedido_service import confirmar_pedido
from apps.comercial.services.revision_tecnica_service import crear_revision_tecnica
from apps.cotizador.models import TarifaImpresion
from apps.inventario.models import Disolvente, MateriaPrima, Pintura
from apps.inventario.services import mezclado_service as mezclado
from apps.inventario.services import tintas_service as tintas
from apps.inventario.services.importar_materias_service import importar as importar_materias
from apps.produccion.demo import datos
from apps.produccion.demo.planta import AREA, CONF, EXT, FLEX, REF, DemoError, Planta, Trabajo, dec, exigir, peso_unitario
from apps.produccion.demo.reloj import Reloj
from apps.produccion.models import OrdenProduccion, PlanProduccion, SecuenciaOrdenProduccion
from apps.produccion.permisos import GRUPO_JEFE
from apps.produccion.services import programacion_service as prog
from apps.produccion.services.registro_service import detener
from apps.productos.models import (
    EspecificacionBobina,
    EspecificacionBolsa,
    Producto,
    ProductoCategoria,
    ProductoVersion,
)
from apps.productos.services.diseno_service import cambiar_diseno
from apps.productos.services.importar_productos_service import importar as importar_productos
from apps.productos.services.precio_service import Precios
from apps.recursos.models import (
    AreaProduccion,
    CapacidadConfeccion,
    CapacidadExtrusion,
    CapacidadFlexografia,
    CapacidadRefilado,
    Equipo,
    Maquinaria,
    Rodillo,
)
from apps.viabilidad.services.produccion_service import crear_orden_produccion_desde_pedido
from apps.viabilidad.services.revision_comercial_service import revisar_orden_produccion_comercial
from apps.viabilidad.services.viabilidad_service import evaluar_viabilidad_producto

MATERIALES = ["PEBD", "PEAD", "PP"]
CATEGORIA_TINTAS = "tintas y diluyentes"
PRECIO_SUPUESTO = Decimal("38.00")


def _archivo(ruta) -> SimpleUploadedFile:
    with open(ruta, "rb") as origen:
        return SimpleUploadedFile("datos.xlsx", origen.read())


@transaction.atomic
def cargar(admin, ruta_productos, ruta_materias, ahora: datetime, avisar=lambda texto: None) -> dict:
    """Todo o nada: si un paso falla, la base queda como estaba."""
    with Reloj(ahora) as reloj:
        return _Carga(admin, reloj, avisar).cargar(ruta_productos, ruta_materias)


class _Carga:
    def __init__(self, admin, reloj: Reloj, avisar):
        self.admin, self.reloj, self.avisar = admin, reloj, avisar
        self.ahora = reloj.tope
        self.lunes, _ = prog.semana_de(prog.jornada_operativa(self.ahora))
        self.inicio, _ = prog.ventana_semana(self.lunes)
        self.trabajos: dict[str, Trabajo] = {}
        self.cuentas: dict[str, CuentaComercial] = {}
        self.detalles: dict[str, PedidoDetalle] = {}
        self.versiones: dict[str, ProductoVersion] = {}
        self.usados: set[int] = set()
        self.entregas: dict[str, object] = {}

    # ── Fechas ───────────────────────────────────────────────────────────────

    def antes(self, dia: float, hora: float = 9) -> datetime:
        """Día 0 es el lunes de la semana anterior; los negativos son previos."""
        return self.inicio - timedelta(days=7) + timedelta(days=dia, hours=hora - 7)

    def avance(self, parte: float) -> datetime:
        """0 es el lunes 07:00 de esta semana y 1 el momento de la carga."""
        return self.inicio + (self.ahora - self.inicio) * parte

    # ── Orden general ────────────────────────────────────────────────────────

    def cargar(self, ruta_productos, ruta_materias) -> dict:
        self.reloj.en(self.antes(-30), lambda: self._catalogos(ruta_productos, ruta_materias))
        self.reloj.correr()
        self._ofertas_y_pedidos()
        self._semana_anterior()
        self._semana_actual()
        self.avisar("Simulando las dos semanas de producción…")
        self.reloj.correr()
        return {
            "productos": Producto.objects.count(), "materias": MateriaPrima.objects.count(),
            "clientes": len(self.cuentas), "pedidos": Pedido.objects.count(),
            "ordenes": OrdenProduccion.objects.count(), "maquinas": Equipo.objects.count(),
        }

    # ── Catálogos ────────────────────────────────────────────────────────────

    def _catalogos(self, ruta_productos, ruta_materias) -> None:
        # Una base nueva no trae la numeración de las OT ni la escala de colores de las tarifas.
        SecuenciaOrdenProduccion.objects.get_or_create(clave="orden_produccion", defaults={"ultimo_numero": 0})
        escala = {"1 a 2 colores": "1", "3 colores": "3", "4 colores": "4", "Full color": "FULL"}
        for tarifa in TarifaImpresion.objects.filter(categoria_colores__isnull=True):
            if clave := escala.get(tarifa.nombre):
                TarifaImpresion.objects.filter(pk=tarifa.pk).update(categoria_colores=clave)

        # Órdenes de trabajo y Revisión técnica se muestran por grupo, no por ser administrador.
        self.admin.groups.add(Group.objects.get_or_create(name=GRUPO_JEFE)[0])

        self.avisar("Leyendo el Excel de materias primas y mezclas…")
        materias = importar_materias(_archivo(ruta_materias), self.admin, con_costos=True, simular=False)
        self._informar("Materias primas y mezclas", materias["errores"])
        self._tintas()
        self.avisar("Leyendo el Excel de productos…")
        productos = importar_productos(_archivo(ruta_productos), False, self.admin)
        self._informar("Productos", [
            f"{fila['codigo']}: {' '.join(fila['mensajes'])}" for fila in productos["detalle"] if fila["estado"] == "error"
        ])
        self._productos_propios()
        self.precios = Precios()
        self.planta = Planta(self.admin, self.reloj, *self._maquinas())
        self._clientes()

    def _informar(self, origen: str, errores: list[str]) -> None:
        if errores:
            self.avisar(f"{origen}: {len(errores)} filas no entraron. " + " | ".join(errores[:5]))

    def _tintas(self) -> None:
        """Flexografía usa su propio catálogo: se llena con la categoría de tintas del mismo Excel."""
        saldos = mezclado.saldos_materias()
        for materia in MateriaPrima.objects.filter(activo=True).order_by("codigo"):
            if prog.normalizar(materia.categoria) != CATEGORIA_TINTAS:
                continue
            comunes = {"codigo": materia.codigo, "nombre": materia.nombre, "proveedor": materia.proveedor,
                       "saldo": dec(saldos.get(materia.id, 0))}
            if "diluyente" in prog.normalizar(materia.nombre):
                tintas.guardar_articulo(self.admin, {**comunes, "tipo": "solvente", "clase": "solvente"})
            else:
                tintas.guardar_articulo(self.admin, {
                    **comunes, "tipo": "tinta", "color": materia.color or "Sin color", "clase": materia.subcategoria or "Flexográfica",
                })

    def _productos_propios(self) -> None:
        for codigo, (nombre, tipo, material, color, micras, ancho, largo, colores) in datos.PRODUCTOS_PROPIOS.items():
            categoria, _ = ProductoCategoria.objects.get_or_create(nombre=f"{tipo.capitalize()}s", defaults={"activo": True})
            numero = datos.HOMOLOGADOS_PROPIOS.get(codigo)
            producto = Producto.objects.create(
                categoria=categoria, codigo=codigo, nombre=nombre, unidad_medida="rollos" if tipo == "bobina" else "unidad",
                **({"estado_homologacion": "homologado", "numero_homologacion": numero, "homologado_por": self.admin,
                    "fecha_homologacion": self.reloj.ahora()} if numero else {}),
            )
            impresion = {
                "impresion": True, "cara_impresion": "una_cara", "colores_cara_a": len(colores), "color_impresion": colores,
                "tipo_impresion": "dimensionada", "denominacion_arte_cara_a": "ARTE DEMO",
            } if colores else {}
            version = ProductoVersion.objects.create(
                producto=producto, numero_version=1, estado="activa", material=material, capas="monocapa", micraje=micras, color_bolsa=color,
                metros=largo if tipo == "bobina" else None, **impresion,
            )
            if tipo == "bobina":
                EspecificacionBobina.objects.create(producto_version=version, ancho=ancho, longitud=largo, configuracion_pelicula="tubular")
            else:
                EspecificacionBolsa.objects.create(
                    producto_version=version, ancho_desdoblado=ancho, largo_desdoblado=largo, tipo_troquel="plana",
                    tipo_sello="fondo", pestana="sin_pestana",
                )
            self.versiones[codigo] = version

    def _maquinas(self) -> tuple[dict, dict]:
        areas = {nombre: AreaProduccion.objects.get_or_create(nombre=nombre)[0] for nombre in datos.AREAS}
        equipos: dict[str, Equipo] = {}

        def maquina(codigo: str, nombre: str, area: str) -> Maquinaria:
            equipos[codigo] = Equipo.objects.create(
                codigo=codigo, nombre=nombre, tipo_equipo="maquinaria", marca="Demo", modelo="D-1", estado=Equipo.Estado.OPERATIVO,
            )
            return Maquinaria.objects.create(equipo=equipos[codigo], area_produccion=areas[area])

        for codigo, (nombre, kg_h) in datos.EXTRUSORAS.items():
            extrusora = maquina(codigo, nombre, "Extrusión")
            CapacidadExtrusion.objects.bulk_create(CapacidadExtrusion(
                maquinaria=extrusora, material=material, ancho_min=5, ancho_max=200, micronaje_min=8, micronaje_max=300, kg_h=kg_h, capas=3,
                fuelle_minimo=0, fuelle_maximo=100,
            ) for material in MATERIALES)
        for codigo, (nombre, colores, velocidad) in datos.IMPRESORAS.items():
            capacidad = CapacidadFlexografia.objects.create(
                maquinaria=maquina(codigo, nombre, "Flexografía"), ancho_min=5, ancho_max=160, colores_min=1, colores_max=colores,
                puede_anverso=True, puede_reverso=True, puede_ambas_caras=True, puede_degradado=True, puede_trameado=True,
                velocidad_m_min=velocidad,
            )
            Rodillo.objects.create(capacidad_flexografia=capacidad, codigo=f"ROD-{codigo[-2:]}", identificacion=f"Rodillo de {nombre.lower()}")
        for codigo, (nombre, velocidad) in datos.REFILADORAS.items():
            CapacidadRefilado.objects.create(
                maquinaria=maquina(codigo, nombre, "Refilado"), ancho_entrada_min=5, ancho_entrada_max=200,
                ancho_salida_min=2, ancho_salida_max=150, velocidad_m_min=velocidad,
            )
        for codigo, (nombre, velocidad) in datos.CONFECCIONADORAS.items():
            CapacidadConfeccion.objects.create(
                maquinaria=maquina(codigo, nombre, "Confección"), materiales=MATERIALES, tipo_sello=["lateral", "fondo"],
                tipo_troquel=["plana", "camiseta", "boutique", "boutique_reforzada", "rinonera", "asa", "solapa", "sobre", "manga"],
                bobina_ancho_min=5, bobina_ancho_max=200, largo_min=5, largo_max=250, fuelle_min=0, fuelle_max=100, velocidad_unidad_min=velocidad,
            )
        return areas, equipos

    def _clientes(self) -> None:
        Usuario = get_user_model()
        grupo, _ = Group.objects.get_or_create(name="Ejecutivo Comercial")
        ejecutivos = []
        for nombre, apellido, usuario in datos.EJECUTIVOS:
            ejecutivo = Usuario(username=usuario, email=f"{usuario}@example.com", first_name=nombre, last_name=apellido)
            ejecutivo.set_unusable_password()
            ejecutivo.save()
            ejecutivo.groups.add(grupo)
            ejecutivos.append(ejecutivo)
        for n, (clave, (razon, comercial, departamento, ciudad, etapa, contacto, cargo)) in enumerate(datos.CLIENTES.items(), start=1):
            nombres, apellido = contacto.split(" ", 1)
            cuenta = CuentaComercial.objects.create(
                tipo_persona="juridica", razon_social=razon, nombre_comercial=comercial, codigo_cliente=n,
                documento_identidad="nit", numero_documento=f"99900{n:04d}", telefono=f"7000{n:04d}", correo=f"{clave}@example.com",
                direccion=f"Calle Demo {n * 10}", estado="cliente" if etapa == "cliente" else "prospecto", tipo_relacion="cliente",
                etapa_crm=etapa, ejecutivo_asignado=ejecutivos[n % 2], usuario=self.admin, fecha_alta=self.reloj.ahora(),
            )
            ContactoComercial.objects.create(
                cuenta_comercial=cuenta, nombres=nombres, apellido_paterno=apellido, cargo=cargo, area=cargo,
                telefono=f"7100{n:04d}", correo=f"contacto.{clave}@example.com", es_principal=True,
            )
            UbicacionCuentaComercial.objects.create(
                cuenta_comercial=cuenta, alias="Principal", departamento=departamento, ciudad=ciudad,
                direccion=f"Calle Demo {n * 10}", principal=True,
            )
            self.cuentas[clave] = cuenta

    # ── Productos del Excel ──────────────────────────────────────────────────

    def producto(self, clave: str, tipo: str, impreso: bool, propio: str = "") -> ProductoVersion:
        """Elige del Excel uno que las máquinas puedan hacer, sin repetir. Siempre los mismos con el mismo Excel."""
        if clave in self.versiones:
            return self.versiones[clave]
        relacion = f"especificacion_{tipo}"
        candidatas = (
            ProductoVersion.objects.filter(
                estado="activa", producto__estado=True, producto__estado_homologacion="homologado", impresion=impreso,
                material__in=["PEBD", "PEAD"], **{f"{relacion}__isnull": False},
            )
            .exclude(producto_id__in=self.usados).exclude(producto__codigo__startswith="DEMO")
            .exclude(producto__unidad_medida__in=["kg"] if tipo == "bobina" else ["kg", "rollos"])
            .select_related("producto", relacion).order_by("producto__codigo")
        )
        if impreso:
            candidatas = candidatas.filter(cara_impresion="una_cara", colores_cara_a__gte=2 if tipo == "bolsa" else 1)
        for version in candidatas:
            peso = peso_unitario(version)
            if not peso or peso < (Decimal("0.004") if tipo == "bolsa" else 5) or not version.capas:
                continue
            if tipo == "bolsa" and not (version.especificacion_bolsa.tipo_sello and version.especificacion_bolsa.tipo_troquel):
                continue
            if evaluar_viabilidad_producto(version, self.admin).get("viable_global"):
                self.usados.add(version.producto_id)
                self.versiones[clave] = version
                return version
        if propio:
            return self.versiones[propio]
        raise DemoError(f"El Excel de productos no trae otro {tipo} {'con' if impreso else 'sin'} impresión que las máquinas puedan hacer.")

    def _version(self, codigo: str) -> ProductoVersion:
        version = self.versiones[codigo]
        if not version.evaluaciones_viabilidad.exists():
            evaluar_viabilidad_producto(version, self.admin)
        return version

    # ── Comercial ────────────────────────────────────────────────────────────

    def _solicitud(self, cliente: str, descripcion: str, kg, prioridad: str = "normal", dias: int = 12) -> SolicitudComercial:
        cuenta = self.cuentas[cliente]
        return SolicitudComercial.objects.create(
            cuenta_comercial=cuenta, contacto=cuenta.contactos.first(), usuario=cuenta.ejecutivo_asignado, fecha=self.reloj.ahora(),
            descripcion=descripcion, cantidad_kg=dec(kg), fecha_entrega=(self.reloj.ahora() + timedelta(days=dias)).date(),
            prioridad=prioridad, estado=SolicitudComercial.Estado.RECIBIDA,
        )

    def _cotizar(self, solicitud: SolicitudComercial, lineas: list[tuple[ProductoVersion, float]], plazo: int = 12) -> CotizacionVersion:
        cotizacion = exigir(cotizaciones.crear_cotizacion(solicitud.id, self.admin, producto_version_id=lineas[0][0].id), "Cotización")["cotizacion"]
        version = exigir(cotizaciones.crear_version_cotizacion(cotizacion, self.admin, moneda="BOB"), "Versión de la cotización")["cotizacion_version"]
        for producto, kg in lineas:
            CuentaComercialProducto.objects.get_or_create(cuenta_comercial=solicitud.cuenta_comercial, producto=producto.producto)
            es_bobina = hasattr(producto, "especificacion_bobina")
            multiplo = 1 if es_bobina else 100
            cantidad = max(round(Decimal(kg) / peso_unitario(producto) / multiplo), 1) * multiplo
            precios = self.precios.calcular(producto)["precios"]
            precio = Decimal(precios[1]["por_kg"]) if precios else PRECIO_SUPUESTO
            exigir(cotizaciones.agregar_detalle_cotizacion(
                version, self.admin, producto_version_id=producto.id, cantidad=Decimal(cantidad),
                costo_estimado=(precio * Decimal("0.80")).quantize(Decimal("0.01")), precio_lista=precio,
                unidad_comercial="Unidades", venta_por="bobina" if es_bobina else "bolsa",
            ), f"Detalle de {producto.producto.codigo}")
        fila = CotizacionVersion.objects.get(pk=version)
        cotizaciones.guardar_condiciones_version(fila, {
            "forma_pago": "50 % de anticipo y saldo contra entrega", "validez_dias": 15, "plazo_entrega_dias": plazo,
        })
        return fila

    def _comunicar(self, solicitud, version, evento: str, texto: str, direccion: str = "saliente") -> None:
        Comunicacion.objects.create(
            solicitud_comercial=solicitud, cotizacion_version=version, evento_oferta=evento, usuario=self.admin,
            tipo="mensaje", medio="whatsapp", direccion=direccion, asunto=texto[:80], contenido=texto,
        )

    def _enviar(self, solicitud, version) -> None:
        exigir(cotizaciones.enviar_cotizacion(version.id, self.admin), "Envío de la oferta")
        self._comunicar(solicitud, version, "envio", "Se envió la oferta al cliente.")

    def _pedido(self, cliente: str, lineas: list[tuple], momento: datetime, entrega: datetime, corte: dict | None = None,
                hasta: str = "aceptada", prioridad: str = "normal") -> None:
        """Oferta que el cliente acepta. `hasta`: borrador, confirmado, ot, aceptada o rechazada.

        `lineas`: (clave del ID, función que da el producto, kg, máquinas).
        """
        def vender() -> None:
            productos = [producto() for _, producto, _, _ in lineas]
            solicitud = self._solicitud(cliente, "Pedido de demostración", sum(l[2] for l in lineas), prioridad)
            self.reloj.pasar(60)
            version = self._cotizar(solicitud, [(p, l[2]) for p, l in zip(productos, lineas)])
            self.reloj.pasar(30)
            self._enviar(solicitud, version)
            self.reloj.pasar(240)
            self._comunicar(solicitud, version, "aceptacion", "El cliente aceptó la oferta.", "entrante")
            pedido = Pedido.objects.get(pk=exigir(cotizaciones.aceptar_cotizacion(version.id, self.admin, ""), "Aceptación")["pedido"])
            pedido.fecha_entrega_comprometida = entrega
            pedido.save(update_fields=["fecha_entrega_comprometida", "updated_at"])
            detalles = list(pedido.detalles.order_by("id"))
            for (clave, _, _, _), detalle in zip(lineas, detalles):
                detalle.fecha_entrega_comprometida = entrega
                detalle.ancho_corte = (corte or {}).get(clave)
                detalle.save()
            if hasta == "borrador":
                return
            self.reloj.pasar(30)
            exigir(confirmar_pedido(pedido.id, self.admin, ""), "Confirmación del pedido")
            if hasta == "confirmado":
                return
            for (clave, _, kg, maquinas), detalle in zip(lineas, detalles):
                self._orden(clave, detalle, maquinas, hasta)

        self.reloj.en(momento, vender)

    def _orden(self, clave: str, detalle: PedidoDetalle, maquinas: dict, hasta: str) -> None:
        orden_id = exigir(crear_orden_produccion_desde_pedido(detalle.id, self.admin), f"{clave}, OT")["orden_produccion_id"]
        if hasta != "ot":
            decision, nota = ("rechazar", "El cliente pidió corregir la cantidad por paquete.") if hasta == "rechazada" else ("aceptar", "")
            exigir(revisar_orden_produccion_comercial(orden_id, self.admin, decision, nota), f"{clave}, revisión de la OT")
        version = detalle.producto_version
        peso = peso_unitario(version)
        self.trabajos[clave] = Trabajo(
            clave=clave, orden=OrdenProduccion.objects.get(pk=orden_id), version=version, kg=dec(detalle.cantidad * peso), peso=peso, maquinas=maquinas,
        )

    def _ofertas_y_pedidos(self) -> None:
        bolsa = lambda clave, impresa=False: (lambda: self.producto(clave, "bolsa", impresa))
        bobina = lambda clave: (lambda: self.producto(clave, "bobina", False))
        propio = lambda codigo: (lambda: self._version(codigo))
        antes, vence = self.antes, lambda dias: self.ahora + timedelta(days=dias)

        # Semana anterior
        self._pedido("andina", [("A1", bolsa("lisa 1"), 480, {EXT: "EXT-01", CONF: "CONF-01"})], antes(-6), antes(5, 18))
        self._pedido("trigal", [("A2", bolsa("impresa 1", True), 600, {EXT: "EXT-02", FLEX: "FLEX-01", CONF: "CONF-02"})], antes(-6, 11), antes(6, 18))
        self._pedido("valle", [
            ("A3", propio("DEMO-01"), 500, {EXT: "EXT-03", FLEX: "FLEX-02", REF: "REF-01"}),
            ("A5", bobina("bobina 1"), 400, {EXT: "EXT-04"}),
        ], antes(-5), vence(3), corte={"A3": Decimal("30")})
        self._pedido("frontera", [("A4", bolsa("lisa 2"), 900, {EXT: "EXT-01", CONF: "CONF-01"})], antes(-4), vence(-1), prioridad="alta")

        # Semana en curso
        self._pedido("trigal", [("A6", bolsa("impresa 2", True), 700, {EXT: "EXT-02", FLEX: "FLEX-01", CONF: "CONF-03"})], antes(2), vence(2))
        self._pedido("farma", [
            ("A7", bolsa("impresa 3", True), 550, {EXT: "EXT-03", FLEX: "FLEX-02", CONF: "CONF-04"}),
            ("A8", bolsa("lisa 3"), 600, {EXT: "EXT-04", CONF: "CONF-05"}),
        ], antes(2, 11), vence(4))
        self._pedido("lacteos", [("A9", bolsa("lisa 4"), 420, {EXT: "EXT-05", CONF: "CONF-02"})], antes(3), vence(1), prioridad="urgente")
        self._pedido("andina", [("A10", bolsa("impresa 4", True), 800, {EXT: "EXT-06", FLEX: "FLEX-01", CONF: "CONF-06"})], antes(3, 11), vence(7))
        self._pedido("valle", [("A11", lambda: self.producto("bobina impresa", "bobina", True, propio="DEMO-01"), 350,
                                {EXT: "EXT-05", FLEX: "FLEX-02", REF: "REF-01"})], antes(3, 14), vence(5), corte={"A11": Decimal("7")})
        self.reloj.en(antes(1), self._cambiar_diseno)
        self._pedido("textil", [("A12", bolsa("impresa 5", True), 450, {EXT: "EXT-03", FLEX: "FLEX-02", CONF: "CONF-07"})], antes(4), vence(8))

        # Antes de producción: cada uno detenido en un paso distinto
        self._pedido("frontera", [("A13", bolsa("lisa 5"), 300, {})], self.avance(0.50), vence(12), hasta="ot")
        self._pedido("farma", [("A14", propio("DEMO-02"), 350, {})], self.avance(0.45), vence(14))
        self._pedido("textil", [("A15", propio("DEMO-03"), 260, {})], self.avance(0.40), vence(15), hasta="rechazada")
        self._pedido("lacteos", [("A16", bolsa("lisa 6"), 380, {})], self.avance(0.55), vence(13))
        self._pedido("andina", [("A17", bobina("bobina 2"), 640, {})], self.avance(0.70), vence(16), hasta="confirmado")
        self._pedido("trigal", [("A18", bolsa("impresa 6", True), 310, {})], self.avance(0.80), vence(18), hasta="borrador")
        self._ofertas_abiertas(bolsa, bobina)

    def _cambiar_diseno(self) -> None:
        """Un producto impreso pasa de 1.0 a 1.1; los pedidos posteriores llevan el diseño nuevo."""
        actual = self.producto("impresa 5", "bolsa", True)
        imagen = Image.new("RGB", (400, 300), "white")
        lienzo = ImageDraw.Draw(imagen)
        lienzo.rectangle((30, 30, 370, 270), outline="green", width=8)
        lienzo.text((120, 140), "ARTE DEMO 1.1", fill="green")
        contenido = BytesIO()
        imagen.save(contenido, "PNG")
        diseno = cambiar_diseno(actual.producto_id, SimpleUploadedFile("arte.png", contenido.getvalue()), "Logotipo más grande", self.admin)
        evaluar_viabilidad_producto(diseno.desde, self.admin)
        self.versiones["impresa 5"] = diseno.desde

    def _ofertas_abiertas(self, bolsa, bobina) -> None:
        def recibida() -> None:
            solicitud = self._solicitud("dulces", "Consulta por bolsas para confites", 150)
            ActividadComercial.objects.create(
                cuenta_comercial=solicitud.cuenta_comercial, solicitud_comercial=solicitud, usuario=solicitud.usuario, tipo="llamada",
                descripcion="Llamar para confirmar medidas", fecha_programada=self.ahora + timedelta(days=1), estado="pendiente",
            )

        def en_negociacion() -> None:
            solicitud = self._solicitud("agro", "Bobinas para empaque de semillas", 900, "alta")
            version = self._cotizar(solicitud, [(bobina("bobina 1")(), 900)])
            self._comunicar(solicitud, version, "negociacion", "El cliente pide mejorar el plazo.", "entrante")
            solicitud.estado = SolicitudComercial.Estado.EN_NEGOCIACION
            solicitud.save(update_fields=["estado", "updated_at"])

        def esperando() -> None:
            solicitud = self._solicitud("ferre", "Bolsas para herramientas", 220)
            self._enviar(solicitud, self._cotizar(solicitud, [(bolsa("lisa 1")(), 220)]))

        def rechazada() -> None:
            solicitud = self._solicitud("agro", "Bolsas para fertilizante", 500)
            version = self._cotizar(solicitud, [(bolsa("lisa 2")(), 500)])
            self._enviar(solicitud, version)
            self.reloj.pasar(300)
            exigir(cotizaciones.rechazar_cotizacion(version.id, self.admin, "Encontró un precio menor.", "precio"), "Rechazo de la oferta")

        def sin_respuesta() -> None:
            solicitud = self._solicitud("dulces", "Bolsas para temporada", 180)
            version = self._cotizar(solicitud, [(bolsa("lisa 1")(), 180)])
            self._enviar(solicitud, version)
            self.reloj.pasar(4 * 24 * 60)
            exigir(cotizaciones.cerrar_cotizacion(version.cotizacion_id, self.admin, "Sin respuesta del cliente."), "Cierre de la oferta")

        def revision_tecnica() -> None:
            """Ninguna máquina llega a ese ancho: lo decide el Jefe de Producción."""
            solicitud = self._solicitud("ferre", "Bolsa gigante para colchones", 200)
            version = self._cotizar(solicitud, [(self._version("DEMO-04"), 200)])
            if crear_revision_tecnica(version) is None:
                raise DemoError("no se creó la revisión técnica")

        # Ninguna alimenta a producción: si el módulo comercial cambia, el resto de la base se carga igual.
        for momento, nombre, accion in (
            (self.antes(-3), "oferta sin respuesta", sin_respuesta), (self.antes(-2), "oferta rechazada", rechazada),
            (self.avance(0.60), "oferta en negociación", en_negociacion), (self.avance(0.65), "revisión técnica", revision_tecnica),
            (self.avance(0.90), "oferta enviada", esperando), (self.avance(0.92), "solicitud recibida", recibida),
            (self.avance(0.97), "agenda comercial", self._completar_agenda),
        ):
            self.reloj.en(momento, partial(self._opcional, nombre, accion))

    def _opcional(self, nombre: str, accion) -> None:
        try:
            with transaction.atomic():
                accion()
        except Exception as error:  # noqa: BLE001 - se informa y se sigue: es un ejemplo suelto
            self.avisar(f"No se creó el ejemplo «{nombre}»: {error}")

    # ── Producción ───────────────────────────────────────────────────────────

    def _publicar(self, lunes, programa: dict[str, list[tuple[str, int]]]) -> None:
        """`programa`: por proceso, (ID, día de la semana). Suma los saldos que ya trae el borrador."""
        # Los kg y el peso por unidad con que cada pantalla mide el ID.
        indice = prog.indice_cartera()
        for clave in {clave for filas in programa.values() for clave, _ in filas}:
            trabajo = self.trabajos[clave]
            contexto = indice[trabajo.orden.id]
            trabajo.kg, trabajo.peso = contexto.kg_objetivo.quantize(Decimal("0.01"), ROUND_DOWN), contexto.ratio_kg
        for proceso, filas in programa.items():
            area = self.planta.areas[AREA[proceso]]
            borrador = PlanProduccion.objects.filter(
                area_produccion=area, fecha_inicio=lunes, estado=PlanProduccion.Estado.BORRADOR,
            ).first()
            arrastre = [
                {"orden_produccion": d.orden_produccion_id, "equipo": d.equipo_id, "cantidad_programada": d.cantidad_programada,
                 "fecha_programada": d.fecha_programada or lunes, "posicion": d.posicion}
                for d in borrador.detalles.all()
            ] if borrador else []
            presentes = {l["orden_produccion"] for l in arrastre}
            nuevas = [
                self.planta.linea(self.trabajos[clave], proceso, self.trabajos[clave].kg, lunes + timedelta(days=dia), len(arrastre) + n)
                for n, (clave, dia) in enumerate(filas, start=1) if self.trabajos[clave].orden.id not in presentes
            ]
            if borrador:
                plan = prog.actualizar_borrador(borrador, self.admin, arrastre + nuevas)
            else:
                plan = prog.crear_borrador(self.admin, area.id, lunes, nuevas)
            self.planta.planes[proceso] = prog.publicar(plan, self.admin)

    def _repartir(self, clave: str, proceso: str, total: float, piezas: int, desde: datetime, hasta: datetime, scrap: float = 0) -> None:
        """Programa el registro de `total` kg en varias piezas parecidas entre dos momentos."""
        base = total / piezas
        kilos = [round(base * (1 + (0.04 if i % 2 else -0.04)), 2) for i in range(piezas)]
        kilos[-1] = round(total - sum(kilos[:-1]), 2)
        paso = (hasta - desde) / piezas
        minutos = max(int(paso.total_seconds() // 60) - 5, 0)
        for i, kg in enumerate(kilos):
            merma = round(scrap / 2, 2) if i in (0, piezas - 1) else 0
            self.reloj.en(desde + paso * (i + 1), lambda kg=kg, merma=merma: self.planta.pieza(
                self.trabajos[clave], proceso, kg, merma, minutos=min(minutos, 600)))

    def _terminar(self, clave: str, proceso: str, momento: datetime, entregar: bool = True, **opciones) -> None:
        def accion() -> None:
            trabajo = self.trabajos[clave]
            self.planta.finalizar(trabajo, proceso)
            self.reloj.pasar(10)
            self.planta.calidad(trabajo, proceso)
            if entregar:
                self.reloj.pasar(10)
                self.planta.entregar(trabajo, proceso, **opciones)
        self.reloj.en(momento, accion)

    def _empezar(self, clave: str, proceso: str, momento: datetime, kg: float) -> None:
        def accion() -> None:
            trabajo = self.trabajos[clave]
            if proceso == EXT:
                self.planta.abastecer(trabajo, kg)
            else:
                self.planta.habilitar(trabajo, proceso, kg)
            self.reloj.pasar(5)
            self.planta.iniciar(trabajo, proceso)
        self.reloj.en(momento, accion)

    def _color(self, *palabras: str) -> list[Pintura]:
        """Una tinta con existencias por color; si el Excel no la trae, la de mayor código disponible."""
        saldos = tintas.existencias()
        elegidas: list[Pintura] = []
        for palabra in palabras:
            libres = [p for p in Pintura.objects.filter(activo=True).order_by("codigo")
                      if p not in elegidas and (i := saldos.get(f"tinta-{p.id}")) and i.cantidad >= 40]
            if not libres:
                raise DemoError("El Excel de materias primas no trae tintas con existencias suficientes.")
            elegidas.append(next((p for p in libres if palabra in prog.normalizar(f"{p.nombre} {p.color}")), libres[-1]))
        return elegidas

    def _pedir_tintas(self, clave: str, momento: datetime, kg: float, hasta: str = "recibido", devolver: float = 0, recibir: bool = True) -> None:
        def accion() -> None:
            colores = self._color("azul", "rojo")
            self.planta.pedir_tintas(self.trabajos[clave], colores, Disolvente.objects.filter(activo=True).order_by("codigo").first(), kg, hasta)
            self.entregas[f"{clave} tinta"] = colores[0]
        self.reloj.en(momento, accion)
        if devolver:
            self.reloj.en(momento + (self.ahora - momento) * 0.5 if not recibir else momento + timedelta(hours=20), lambda: self.planta.devolver_tinta(
                self.trabajos[clave], self.entregas[f"{clave} tinta"], devolver, "Sobrante de la impresión", recibir))

    def _semana_anterior(self) -> None:
        t, planta, antes = self.trabajos, self.planta, self.antes
        lunes = self.lunes - timedelta(days=7)

        def programar() -> None:
            self._publicar(lunes, {
                EXT: [("A1", 0), ("A2", 0), ("A3", 0), ("A5", 0), ("A4", 3)],
                FLEX: [("A2", 2), ("A3", 2)], REF: [("A3", 3)], CONF: [("A1", 1), ("A2", 3)],
            })
            for clave in ("A1", "A2", "A3", "A4", "A5"):
                planta.abrir_ruta(t[clave])

        def ingresos() -> None:
            for materia in MateriaPrima.objects.filter(activo=True, costo_kg__isnull=False, categoria__icontains="materia prima").order_by("codigo")[:3]:
                mezclado.ingresar_materia(self.admin, materia, Decimal(1000), dec(materia.costo_kg * Decimal("1.03")), "Compra de demostración")

        self.reloj.en(antes(0, 7.2), programar)
        self.reloj.en(antes(0, 7.6), ingresos)

        # A1: sin scrap y completo hasta Almacenes, para que el pedido llegue a Finalizado.
        kg = lambda clave: float(t[clave].kg)
        def lanzar() -> None:
            self._empezar("A1", EXT, antes(0, 8), kg("A1"))
            self._repartir("A1", EXT, kg("A1"), 6, antes(0, 8.5), antes(0, 19))
            self._terminar("A1", EXT, antes(0, 19.5))
            self._empezar("A1", CONF, antes(1, 8), kg("A1"))
            self._repartir("A1", CONF, kg("A1"), 6, antes(1, 8.5), antes(1, 17))
            self._terminar("A1", CONF, antes(1, 18))

            # A2: impreso; sale una NEPA parcial con el ID abierto y el resto al terminar.
            salida = kg("A2") - 12
            self._empezar("A2", EXT, antes(0, 8.2), kg("A2"))
            self._repartir("A2", EXT, salida, 8, antes(0, 9), antes(1, 16), scrap=12)
            self._terminar("A2", EXT, antes(1, 17))
            self._empezar("A2", FLEX, antes(2, 8), salida)
            self._pedir_tintas("A2", antes(2, 7.6), 14, devolver=3.5)
            self._repartir("A2", FLEX, salida - 10, 6, antes(2, 9), antes(2, 21), scrap=10)
            self._terminar("A2", FLEX, antes(2, 22))
            self._empezar("A2", CONF, antes(3, 8), salida - 10)
            self._repartir("A2", CONF, salida - 18, 8, antes(3, 9), antes(4, 15), scrap=8)
            self.reloj.en(antes(4, 15.5), lambda: planta.entregar(t["A2"], CONF, kg=300, calidad_por="Control de Calidad"))
            self._terminar("A2", CONF, antes(4, 16), entregar=False)
            self.reloj.en(antes(5, 10), lambda: planta.entregar(t["A2"], CONF))

            # A3: bobina impresa con corte a medida; devuelve la mezcla que sobró.
            salida = kg("A3") - 25
            self._empezar("A3", EXT, antes(0, 8.4), kg("A3"))
            self._repartir("A3", EXT, salida, 6, antes(0, 9), antes(1, 14), scrap=9)
            self._terminar("A3", EXT, antes(1, 15))
            self.reloj.en(antes(1, 16), lambda: planta.devolver_mezcla(t["A3"], 15, "Sobró al terminar el ID"))
            self._pedir_tintas("A3", antes(2, 7.8), 10)
            self._empezar("A3", FLEX, antes(2, 8.5), salida)
            self._repartir("A3", FLEX, salida - 9, 5, antes(2, 9), antes(2, 20), scrap=9)
            self._terminar("A3", FLEX, antes(2, 21))
            self._empezar("A3", REF, antes(3, 8), salida - 9)
            self._repartir("A3", REF, salida - 21, 4, antes(3, 9), antes(3, 18), scrap=12)
            self._terminar("A3", REF, antes(3, 19))

            # A4: la semana termina a medias y el saldo pasa a la siguiente.
            self._empezar("A4", EXT, antes(3, 8), 640)
            self._repartir("A4", EXT, 620, 8, antes(3, 9), antes(5, 20), scrap=14)

            # A5: Calidad rechaza, se reabre, se corrige y se aprueba.
            salida = kg("A5") - 30
            self._empezar("A5", EXT, antes(0, 8.6), kg("A5"))
            self._repartir("A5", EXT, salida, 5, antes(0, 10), antes(1, 18), scrap=8)
            self.reloj.en(antes(1, 19), lambda: planta.finalizar(t["A5"], EXT))
            self.reloj.en(antes(2, 9), lambda: planta.calidad(t["A5"], EXT, False, "Espesor fuera de tolerancia en dos bobinas."))
            self.reloj.en(antes(2, 11), lambda: planta.reabrir(t["A5"], EXT, "Se reemplaza el tramo fuera de espesor."))
            self._repartir("A5", EXT, 20, 1, antes(2, 12), antes(2, 15))
            self._terminar("A5", EXT, antes(2, 17))

        # Los kg de cada ID se conocen recién cuando existe su orden.
        self.reloj.en(antes(0, 7.3), lanzar)

    def _semana_actual(self) -> None:
        t, planta, f = self.trabajos, self.planta, self.avance
        kg = lambda clave: float(t[clave].kg)

        def programar() -> None:
            prog.cerrar_vencidos()
            for plan in planta.planes.values():
                plan.refresh_from_db()
                prog.siguiente_ciclo(plan, self.admin)
            self._publicar(self.lunes, {
                EXT: [("A6", 0), ("A7", 0), ("A9", 0), ("A10", 1), ("A11", 1), ("A8", 2), ("A12", 4)],
                FLEX: [("A6", 1), ("A7", 1), ("A11", 3), ("A10", 4)], REF: [("A11", 4)],
                CONF: [("A4", 1), ("A9", 2), ("A6", 4)],
            })
            for clave in ("A6", "A7", "A8", "A9", "A10", "A11", "A12"):
                planta.abrir_ruta(t[clave])

        def reprogramar() -> None:
            """Refilado adelanta su trabajo: el cronograma queda en su segunda versión."""
            planta.planes[REF] = prog.reprogramar(planta.planes[REF], self.admin, "El cliente adelantó la entrega",
                                                  [planta.linea(t["A11"], REF, t["A11"].kg, self.lunes + timedelta(days=3), 1)])

        def lanzar() -> None:
            # A4: termina el saldo; una NEPA vuelve de Almacenes y sale de nuevo.
            saldo = kg("A4") - 640
            self._empezar("A4", EXT, f(0.03), saldo)
            self._repartir("A4", EXT, saldo - 6, 3, f(0.04), f(0.20), scrap=6)
            self._terminar("A4", EXT, f(0.22))
            total = kg("A4") - 20 - 6
            self._empezar("A4", CONF, f(0.30), total)
            self._repartir("A4", CONF, total - 12, 8, f(0.32), f(0.66), scrap=12)
            self.reloj.en(f(0.67), lambda: planta.entregar(t["A4"], CONF, kg=500, calidad_por="Control de Calidad"))
            self._terminar("A4", CONF, f(0.68), entregar=False)
            self.reloj.en(f(0.76), lambda: self.entregas.update(nepa=planta.entregar(t["A4"], CONF, recibir=False)))
            self.reloj.en(f(0.80), lambda: planta.rechazar_nepa(t["A4"], CONF, self.entregas["nepa"], "Paquetes sin etiqueta"))
            self.reloj.en(f(0.88), lambda: planta.entregar(t["A4"], CONF, recibir=False))

            # A6: una bobina no conforme; Flexografía a medias.
            self._empezar("A6", EXT, f(0.02), kg("A6"))
            self._repartir("A6", EXT, kg("A6") - 50, 8, f(0.03), f(0.22), scrap=12)
            self.reloj.en(f(0.225), lambda: planta.pieza(t["A6"], EXT, 25, conforme=False, defecto="Arrugas en el borde", minutos=0))
            self._terminar("A6", EXT, f(0.24))
            self._pedir_tintas("A6", f(0.27), 16)
            self._empezar("A6", FLEX, f(0.30), kg("A6") - 50)
            self._repartir("A6", FLEX, kg("A6") * 0.55, 5, f(0.32), f(0.94), scrap=9)

            # A7: Calidad rechaza la impresión y falta corregirla.
            salida = kg("A7") - 35
            self._empezar("A7", EXT, f(0.025), kg("A7"))
            self._repartir("A7", EXT, salida, 6, f(0.04), f(0.18), scrap=10)
            self._terminar("A7", EXT, f(0.20))
            self.reloj.en(f(0.21), lambda: planta.devolver_mezcla(t["A7"], 18, "Sobró al terminar el ID", recibir=False))
            self._pedir_tintas("A7", f(0.23), 12, devolver=2.5, recibir=False)
            self._empezar("A7", FLEX, f(0.25), salida)
            self._repartir("A7", FLEX, salida - 8, 5, f(0.27), f(0.48), scrap=8)
            self.reloj.en(f(0.50), lambda: planta.finalizar(t["A7"], FLEX))
            self.reloj.en(f(0.53), lambda: planta.calidad(t["A7"], FLEX, False, "Registro corrido entre el azul y el rojo."))

            # A8: en marcha con la máquina detenida.
            self._empezar("A8", EXT, f(0.45), kg("A8"))
            self._repartir("A8", EXT, kg("A8") * 0.5, 4, f(0.47), f(0.84), scrap=7)
            self.reloj.en(f(0.90), lambda: detener(
                t["A8"].etapas[EXT], self.admin, "Cambio de filtro de la extrusora"))

            # A9: Confección recibió menos de lo que Extrusión entregó.
            salida = kg("A9") - 9
            self._empezar("A9", EXT, f(0.03), kg("A9"))
            self._repartir("A9", EXT, salida, 5, f(0.04), f(0.17), scrap=9)
            self._terminar("A9", EXT, f(0.18), entregar=False)
            self.reloj.en(f(0.19), lambda: planta.entregar(t["A9"], EXT, recibidos=t["A9"].listo[EXT] - 7, diferencia="Una bobina llegó con menos peso"))
            self._empezar("A9", CONF, f(0.35), salida - 7)
            self._repartir("A9", CONF, kg("A9") * 0.7, 6, f(0.37), f(0.93), scrap=6)
            self.reloj.en(f(0.95), lambda: planta.entregar(t["A9"], CONF, kg=120, recibir=False, calidad_por="Control de Calidad"))

            # A10: entrega parcial en camino a Flexografía y material enviado fuera de su ruta.
            self._empezar("A10", EXT, f(0.10), kg("A10"))
            self._repartir("A10", EXT, kg("A10") * 0.7, 8, f(0.12), f(0.85), scrap=10)
            self.reloj.en(f(0.72), lambda: planta.entregar(
                t["A10"], EXT, kg=35, destino=planta.areas["Confección"].id, motivo="Prueba de sellado antes de imprimir"))
            self.reloj.en(f(0.86), lambda: planta.entregar(t["A10"], EXT, kg=250, recibir=False, calidad_por="Control de Calidad"))
            self._pedir_tintas("A10", f(0.91), 18, hasta="pedido")

            # A11: llegó a Refilado y está en marcha.
            salida = kg("A11") - 8
            self._empezar("A11", EXT, f(0.24), kg("A11"))
            self._repartir("A11", EXT, salida, 4, f(0.25), f(0.42), scrap=8)
            self._terminar("A11", EXT, f(0.44))
            self._pedir_tintas("A11", f(0.55), 9)
            self._empezar("A11", FLEX, f(0.57), salida)
            self._repartir("A11", FLEX, salida - 7, 4, f(0.58), f(0.72), scrap=7)
            self._terminar("A11", FLEX, f(0.74))
            self._empezar("A11", REF, f(0.78), salida - 7)
            self._repartir("A11", REF, (salida - 7) * 0.5, 2, f(0.80), f(0.96), scrap=5)

            # A12: programado, con parte de la mezcla en camino y otra preparada por terminar.
            def preparar() -> None:
                planta.habilitar(t["A12"], EXT, kg("A12"))
                planta.programar_mezcla(t["A12"], 250)
                planta.entregar_mezcla(t["A12"], 200, recibir=False)
                planta.programar_mezcla(t["A12"], 200, finalizar=False)
            self.reloj.en(f(0.93), preparar)

        self.reloj.en(f(0.005), programar)
        self.reloj.en(f(0.010), reprogramar)
        self.reloj.en(f(0.012), lanzar)

    def _completar_agenda(self) -> None:
        """Seguimientos hechos y por hacer, para la agenda comercial."""
        for n, (clave, tipo, texto) in enumerate((
            ("andina", "visita", "Visita para revisar la próxima compra"), ("farma", "correo", "Enviar el estado del pedido"),
            ("lacteos", "whatsapp", "Avisar de la entrega parcial"), ("textil", "reunion", "Revisar el diseño nuevo"),
        )):
            cuenta, hecha = self.cuentas[clave], n % 2 == 0
            ActividadComercial.objects.create(
                cuenta_comercial=cuenta, usuario=cuenta.ejecutivo_asignado, tipo=tipo, descripcion=texto,
                fecha_programada=self.ahora + timedelta(days=-1 if hecha else n), estado="completada" if hecha else "pendiente",
                fecha_completada=self.reloj.ahora() if hecha else None, resultado="Conforme" if hecha else None,
            )

