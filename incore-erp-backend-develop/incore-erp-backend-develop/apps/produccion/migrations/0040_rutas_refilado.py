"""Datos base para Refilado: sus dos rutas y el área, si todavía no existen. No crea máquinas."""
import unicodedata

from django.db import migrations

RUTAS = (
    ("RUTA-EXT-REF", ["Extrusión", "Refilado"]),
    ("RUTA-EXT-FLEX-REF", ["Extrusión", "Flexografía", "Refilado"]),
)


def _clave(texto):
    texto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").strip().lower()


def crear_datos(apps, schema_editor):
    db = schema_editor.connection.alias
    Ruta = apps.get_model("produccion", "RutaProduccion").objects.using(db)
    Paso = apps.get_model("produccion", "PasoRuta").objects.using(db)
    Operacion = apps.get_model("produccion", "RutaOperacion").objects.using(db)
    Area = apps.get_model("recursos", "AreaProduccion").objects.using(db)

    if not Area.filter(nombre__icontains="refilado").exists():
        Area.create(nombre="Refilado", descripcion="Corte de bobinas a medida")

    existentes = {}
    for ruta in Ruta.filter(estado="activa").order_by("id"):
        pasos = list(Paso.filter(ruta_produccion=ruta, estado="activo").order_by("orden_ejecucion"))
        existentes.setdefault(tuple(_clave(p.nombre) for p in pasos), pasos)

    for codigo, procesos in RUTAS:
        pasos = existentes.get(tuple(_clave(p) for p in procesos))
        if pasos is None:
            libre, intento = codigo, 2
            while Ruta.filter(codigo=libre).exists():
                libre, intento = f"{codigo}-{intento}", intento + 1
            ruta = Ruta.create(codigo=libre, nombre=" → ".join(procesos))
            pasos = [
                Paso.create(ruta_produccion=ruta, numero=n, nombre=nombre, orden_ejecucion=n)
                for n, nombre in enumerate(procesos, start=1)
            ]
        for paso in pasos:
            if not Operacion.filter(ruta_paso=paso, estado="activa").exists():
                # Tiempo estándar sin definir: solo afecta a la fecha de fin planificada.
                Operacion.create(ruta_paso=paso, tiempo_estandar_min=0, orden_ejecucion=1)


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0039_refilado"),
        ("recursos", "0008_rodilloextrusion"),
    ]

    operations = [migrations.RunPython(crear_datos, migrations.RunPython.noop)]
