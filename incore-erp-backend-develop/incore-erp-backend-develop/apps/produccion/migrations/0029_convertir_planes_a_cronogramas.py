"""
Convierte los planes de producción existentes al formato de cronograma semanal.

- Asigna número correlativo (desde 100) y la semana (lunes a domingo) según fecha_plan.
- Traduce los estados antiguos: planificado / en_proceso -> publicado, completado -> cerrado.
- No borra datos. Los planes antiguos quedan sin área (no aparecen en los tableros
  por área hasta que se les asigne una) y sus líneas quedan sin máquina.
"""
from datetime import timedelta

from django.db import migrations

CLAVE_SECUENCIA = "cronograma_produccion"
PRIMER_NUMERO = 100

ESTADOS = {
    "planificado": "publicado",
    "en_proceso": "publicado",
    "completado": "cerrado",
}


def convertir(apps, schema_editor):
    PlanProduccion = apps.get_model("produccion", "PlanProduccion")
    Secuencia = apps.get_model("produccion", "SecuenciaOrdenProduccion")

    secuencia, _ = Secuencia.objects.get_or_create(
        clave=CLAVE_SECUENCIA, defaults={"ultimo_numero": PRIMER_NUMERO - 1},
    )
    numero = max(secuencia.ultimo_numero, PRIMER_NUMERO - 1)

    for plan in PlanProduccion.objects.order_by("fecha_plan", "id"):
        cambios = []
        if plan.numero is None:
            numero += 1
            plan.numero = numero
            cambios.append("numero")
        if plan.fecha_inicio is None and plan.fecha_plan:
            lunes = plan.fecha_plan - timedelta(days=plan.fecha_plan.weekday())
            plan.fecha_inicio = lunes
            plan.fecha_fin = lunes + timedelta(days=6)
            cambios += ["fecha_inicio", "fecha_fin"]
        if plan.estado in ESTADOS:
            plan.estado = ESTADOS[plan.estado]
            cambios.append("estado")
        if cambios:
            plan.save(update_fields=cambios)

    secuencia.ultimo_numero = numero
    secuencia.save(update_fields=["ultimo_numero"])


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0028_programacion_cronogramas"),
    ]

    operations = [
        migrations.RunPython(convertir, migrations.RunPython.noop),
    ]
