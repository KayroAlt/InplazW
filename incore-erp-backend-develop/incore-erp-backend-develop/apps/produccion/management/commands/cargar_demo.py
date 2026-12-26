"""Crea la base de prueba: `python manage.py cargar_demo`. Con --rehacer la borra y la deja igual que al inicio.

Los productos, las materias primas y las mezclas salen de los Excel de quien lo ejecuta: no están en el
repositorio. Clientes, pedidos, máquinas y producción son inventados.
"""
from __future__ import annotations

import logging
import os
from getpass import getpass
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

PREFIJO = "incore_demo"
CARPETAS = ("Downloads", "Descargas", "Desktop", "Escritorio", "OneDrive/Desktop", "OneDrive/Escritorio", "Documents")
PATRONES = {"productos": "Productos*.xlsx", "materias": "Materias_Primas_y_Mezclas*.xlsx"}


def exigir_base_demo(nombre: str) -> None:
    """Única defensa de las demás bases: el comando borra y llena solo las que empiezan con «incore_demo»."""
    if not nombre.startswith(PREFIJO):
        raise CommandError(
            f"La base configurada es «{nombre}» y este comando solo trabaja en bases que empiezan con «{PREFIJO}». "
            f"No se tocó nada. En PowerShell: $env:DB_NAME = \"{PREFIJO}\""
        )


def buscar_excel(cual: str, indicado: str | None, carpetas: list[Path]) -> Path:
    if indicado:
        ruta = Path(indicado).expanduser()
        if not ruta.is_file():
            raise CommandError(f"No existe el archivo {ruta}.")
        return ruta
    hallados = [ruta for carpeta in carpetas if carpeta.is_dir() for ruta in carpeta.glob(PATRONES[cual])]
    if not hallados:
        raise CommandError(f"No se encontró {PATRONES[cual]} en Descargas ni en el Escritorio. Indícalo con --{cual} \"ruta del archivo\".")
    return max(hallados, key=lambda ruta: ruta.stat().st_mtime)


class Command(BaseCommand):
    help = "Crea y llena la base de prueba incore_demo. No trabaja en ninguna otra base."
    # La base puede no existir todavía.
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--productos", help="Excel de productos. Por defecto, el más reciente en Descargas o el Escritorio.")
        parser.add_argument("--materias", help="Excel de materias primas y mezclas. Por defecto, igual que el anterior.")
        parser.add_argument("--rehacer", action="store_true", help="Borra la base de prueba y la vuelve a crear.")
        parser.add_argument("--clave", help="Contraseña del usuario admin. También DEMO_CLAVE; si falta, se pregunta.")

    def handle(self, *_args, **opciones):
        nombre = connection.settings_dict["NAME"]
        exigir_base_demo(nombre)
        carpetas = [Path.home() / carpeta for carpeta in CARPETAS]
        productos = buscar_excel("productos", opciones["productos"], carpetas)
        materias = buscar_excel("materias", opciones["materias"], carpetas)
        self.stdout.write(f"Base: {nombre}\nProductos: {productos}\nMaterias primas y mezclas: {materias}")

        self._crear_base(nombre)
        if self._tiene_datos() and not opciones["rehacer"]:
            raise CommandError(f"«{nombre}» ya tiene datos. Para borrarla y dejarla como al inicio agrega --rehacer.")
        clave = opciones["clave"] or os.environ.get("DEMO_CLAVE") or getpass("Contraseña para el usuario admin: ")
        if not clave:
            raise CommandError("La contraseña no puede quedar vacía.")
        if opciones["rehacer"]:
            self._vaciar(nombre)

        self.stdout.write("Creando las tablas…")
        call_command("migrate", interactive=False, verbosity=0)
        self._cargar(productos, materias, clave)

    def _crear_base(self, nombre: str) -> None:
        with connection._nodb_cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", [nombre])
            if cursor.fetchone() is None:
                cursor.execute(f"CREATE DATABASE {connection.ops.quote_name(nombre)}")
                self.stdout.write(f"Se creó la base {nombre}.")

    def _tiene_datos(self) -> bool:
        Usuario = get_user_model()
        return Usuario._meta.db_table in connection.introspection.table_names() and Usuario.objects.exists()

    def _vaciar(self, nombre: str) -> None:
        exigir_base_demo(nombre)
        with connection.cursor() as cursor:
            cursor.execute("DROP SCHEMA public CASCADE")
            cursor.execute("CREATE SCHEMA public")
        self.stdout.write(f"Se borró el contenido de {nombre}.")

    def _cargar(self, productos: Path, materias: Path, clave: str) -> None:
        from apps.produccion.demo.escenario import cargar
        from apps.produccion.demo.planta import DemoError

        admin, _ = get_user_model().objects.get_or_create(
            username="admin", defaults={"email": "admin@example.com", "first_name": "Admin", "last_name": "Demo",
                                        "is_staff": True, "is_superuser": True},
        )
        admin.set_password(clave)
        admin.save()
        # El cálculo de pesos avisa cada producto en la consola: miles de líneas en esta carga.
        pesos = logging.getLogger("apps.comercial.services.peso_service")
        pesos.setLevel(logging.ERROR)
        try:
            resumen = cargar(admin, productos, materias, timezone.now(), avisar=self.stdout.write)
        except (DemoError, ValueError) as error:
            # Sin datos no debe quedar el usuario: así se puede repetir sin --rehacer.
            admin.delete()
            raise CommandError(f"No se cargó nada: {error}") from error
        finally:
            pesos.setLevel(logging.NOTSET)
        self.stdout.write(self.style.SUCCESS(
            "Base de prueba lista: {productos} productos, {materias} materias primas, {clientes} clientes, {pedidos} pedidos, "
            "{ordenes} ID y {maquinas} máquinas. Usuario: admin.".format(**resumen)
        ))
