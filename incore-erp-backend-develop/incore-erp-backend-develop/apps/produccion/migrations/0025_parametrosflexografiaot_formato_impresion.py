import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0024_normalizar_formato_lote_ot"),
    ]

    operations = [
        migrations.AddField(
            model_name="parametrosflexografiaot",
            name="metros_min",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=10,
                null=True,
                validators=[django.core.validators.MinValueValidator(0)],
            ),
        ),
        migrations.AddField(
            model_name="parametrosflexografiaot",
            name="tipo_tratado",
            field=models.CharField(
                blank=True,
                choices=[("interno", "Interno"), ("externo", "Externo"), ("ambas", "Ambas")],
                default="",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="parametrosflexografiaot",
            name="tipo_trabajo",
            field=models.CharField(
                blank=True,
                choices=[("nuevo", "Nuevo"), ("repeticion", "Repetición"), ("con_cambios", "Con cambios")],
                default="",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="parametrosflexografiaot",
            name="modalidad_impresion",
            field=models.CharField(
                blank=True,
                choices=[("superficie", "Superficie"), ("laminacion", "Laminación")],
                default="",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="parametrosflexografiaot",
            name="peso_inicial",
            field=models.DecimalField(
                blank=True,
                decimal_places=3,
                max_digits=12,
                null=True,
                validators=[django.core.validators.MinValueValidator(0)],
            ),
        ),
        migrations.AddField(
            model_name="parametrosflexografiaot",
            name="peso_final",
            field=models.DecimalField(
                blank=True,
                decimal_places=3,
                max_digits=12,
                null=True,
                validators=[django.core.validators.MinValueValidator(0)],
            ),
        ),
    ]
