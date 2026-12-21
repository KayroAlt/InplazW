from django.db import migrations, models
import django.core.validators
import django.db.models.deletion


def migrar_parametros_generales_a_color_uno(apps, schema_editor):
    ParametrosFlexografiaOT = apps.get_model("produccion", "ParametrosFlexografiaOT")
    ColorParametroFlexografiaOT = apps.get_model(
        "produccion", "ColorParametroFlexografiaOT"
    )
    base = schema_editor.connection.alias

    for parametros in ParametrosFlexografiaOT.objects.using(base).iterator():
        colores = (parametros.colores_impresion or [])[:6]
        tiene_cara_b = bool(parametros.arte_b_id or parametros.rodillo_cara_b_id)
        filas = []
        for cara in (["cara_a", "cara_b"] if tiene_cara_b else ["cara_a"]):
            for numero in range(1, 7):
                filas.append(ColorParametroFlexografiaOT(
                    parametros_flexografia_id=parametros.pk,
                    cara=cara,
                    numero_color=numero,
                    color=colores[numero - 1] if cara == "cara_a" and numero <= len(colores) else "",
                    # Los campos antiguos eran globales. Conservarlos una sola vez,
                    # en la primera fila de Cara A, evita inventar valores por color.
                    lpi=parametros.lpi if cara == "cara_a" and numero == 1 else None,
                    bcm=parametros.bcm if cara == "cara_a" and numero == 1 else None,
                    peso_inicial=parametros.peso_inicial if cara == "cara_a" and numero == 1 else None,
                    peso_final=parametros.peso_final if cara == "cara_a" and numero == 1 else None,
                    aplicacion=parametros.aplicacion_placa if cara == "cara_a" and numero == 1 else "",
                    viscosidad=parametros.viscosidad if cara == "cara_a" and numero == 1 else None,
                ))
        ColorParametroFlexografiaOT.objects.using(base).bulk_create(filas)


class Migration(migrations.Migration):
    dependencies = [
        ("produccion", "0025_parametrosflexografiaot_formato_impresion"),
    ]

    operations = [
        migrations.CreateModel(
            name="ColorParametroFlexografiaOT",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cara", models.CharField(choices=[("cara_a", "Cara A"), ("cara_b", "Cara B")], default="cara_a", max_length=10)),
                ("numero_color", models.PositiveSmallIntegerField()),
                ("color", models.CharField(blank=True, default="", max_length=50)),
                ("lpi", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ("bcm", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ("peso_inicial", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ("peso_final", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ("aplicacion", models.CharField(blank=True, default="", max_length=150)),
                ("viscosidad", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ("parametros_flexografia", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="detalles_color", to="produccion.parametrosflexografiaot")),
            ],
            options={
                "db_table": "color_parametro_flexografia_ot",
                "ordering": ["cara", "numero_color"],
            },
        ),
        migrations.AddConstraint(
            model_name="colorparametroflexografiaot",
            constraint=models.UniqueConstraint(fields=("parametros_flexografia", "cara", "numero_color"), name="uq_flex_color_face_num"),
        ),
        migrations.AddConstraint(
            model_name="colorparametroflexografiaot",
            constraint=models.CheckConstraint(condition=models.Q(("numero_color__gte", 1), ("numero_color__lte", 6)), name="ck_flex_color_1_6"),
        ),
        migrations.RunPython(migrar_parametros_generales_a_color_uno, migrations.RunPython.noop),
    ]
