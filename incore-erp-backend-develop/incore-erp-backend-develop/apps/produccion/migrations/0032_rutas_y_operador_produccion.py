"""Datos base para Ejecución: las cuatro rutas de fabricación y el grupo de operadores.

No modifica rutas existentes: solo crea la que falte y, si una ruta ya configurada
tiene un paso sin operación activa, le agrega esa operación.
"""
import unicodedata

from django.db import migrations

NOMBRES = {"extrusion": "Extrusión", "flexografia": "Flexografía", "confeccion": "Confección"}
RUTAS = (
    ("RUTA-EXT", ["extrusion"]),
    ("RUTA-EXT-FLEX", ["extrusion", "flexografia"]),
    ("RUTA-EXT-CONF", ["extrusion", "confeccion"]),
    ("RUTA-EXT-FLEX-CONF", ["extrusion", "flexografia", "confeccion"]),
)


def _clave(texto):
    texto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").strip().lower()


def crear_datos(apps, schema_editor):
    db = schema_editor.connection.alias
    Ruta = apps.get_model("produccion", "RutaProduccion").objects.using(db)
    Paso = apps.get_model("produccion", "PasoRuta").objects.using(db)
    Operacion = apps.get_model("produccion", "RutaOperacion").objects.using(db)
    apps.get_model("auth", "Group").objects.using(db).get_or_create(name="Operador de Producción")

    existentes = {}
    for ruta in Ruta.filter(estado="activa").order_by("id"):
        pasos = list(Paso.filter(ruta_produccion=ruta, estado="activo").order_by("orden_ejecucion"))
        existentes.setdefault(tuple(_clave(p.nombre) for p in pasos), pasos)

    for codigo, procesos in RUTAS:
        pasos = existentes.get(tuple(procesos))
        if pasos is None:
            libre, intento = codigo, 2
            while Ruta.filter(codigo=libre).exists():
                libre, intento = f"{codigo}-{intento}", intento + 1
            ruta = Ruta.create(codigo=libre, nombre=" → ".join(NOMBRES[p] for p in procesos))
            pasos = [
                Paso.create(ruta_produccion=ruta, numero=n, nombre=NOMBRES[p], orden_ejecucion=n)
                for n, p in enumerate(procesos, start=1)
            ]
        for paso in pasos:
            if not Operacion.filter(ruta_paso=paso, estado="activa").exists():
                # Tiempo estándar sin definir: solo afecta a la fecha de fin planificada.
                Operacion.create(ruta_paso=paso, tiempo_estandar_min=0, orden_ejecucion=1)


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0031_orden_cola_trabajo"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(crear_datos, migrations.RunPython.noop)]
