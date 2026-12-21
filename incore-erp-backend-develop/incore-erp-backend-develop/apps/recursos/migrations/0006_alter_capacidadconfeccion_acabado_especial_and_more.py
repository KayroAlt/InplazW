
import django.contrib.postgres.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    # Evita ejecutar todos los cambios dentro de una sola transacción.
    atomic = False

    dependencies = [
        (
            "recursos",
            "0005_rename_ancho_max_capacidadconfeccion_bobina_ancho_max_and_more",
        ),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="""
                        ALTER TABLE capacidad_confeccion
                        ALTER COLUMN acabado_especial
                        TYPE varchar(100)[]
                        USING CASE
                            WHEN acabado_especial IS NULL
                                 OR acabado_especial = ''
                            THEN ARRAY[]::varchar(100)[]
                            ELSE ARRAY[acabado_especial]::varchar(100)[]
                        END;
                    """,
                    reverse_sql="""
                        ALTER TABLE capacidad_confeccion
                        ALTER COLUMN acabado_especial
                        TYPE varchar(100)
                        USING array_to_string(acabado_especial, ',');
                    """,
                ),
                migrations.RunSQL(
                    sql="""
                        ALTER TABLE capacidad_confeccion
                        ALTER COLUMN tipo_sello
                        TYPE varchar(100)[]
                        USING CASE
                            WHEN tipo_sello IS NULL OR tipo_sello = ''
                            THEN ARRAY[]::varchar(100)[]
                            ELSE ARRAY[tipo_sello]::varchar(100)[]
                        END;
                    """,
                    reverse_sql="""
                        ALTER TABLE capacidad_confeccion
                        ALTER COLUMN tipo_sello
                        TYPE varchar(100)
                        USING array_to_string(tipo_sello, ',');
                    """,
                ),
                migrations.RunSQL(
                    sql="""
                        ALTER TABLE capacidad_confeccion
                        ALTER COLUMN tipo_troquel
                        TYPE varchar(100)[]
                        USING CASE
                            WHEN tipo_troquel IS NULL OR tipo_troquel = ''
                            THEN ARRAY[]::varchar(100)[]
                            ELSE ARRAY[tipo_troquel]::varchar(100)[]
                        END;
                    """,
                    reverse_sql="""
                        ALTER TABLE capacidad_confeccion
                        ALTER COLUMN tipo_troquel
                        TYPE varchar(100)
                        USING array_to_string(tipo_troquel, ',');
                    """,
                ),
            ],
            state_operations=[
                migrations.AlterField(
                    model_name="capacidadconfeccion",
                    name="acabado_especial",
                    field=django.contrib.postgres.fields.ArrayField(
                        base_field=models.CharField(max_length=100),
                        blank=True,
                        default=list,
                    ),
                ),
                migrations.AlterField(
                    model_name="capacidadconfeccion",
                    name="tipo_sello",
                    field=django.contrib.postgres.fields.ArrayField(
                        base_field=models.CharField(max_length=100),
                        blank=True,
                        default=list,
                    ),
                ),
                migrations.AlterField(
                    model_name="capacidadconfeccion",
                    name="tipo_troquel",
                    field=django.contrib.postgres.fields.ArrayField(
                        base_field=models.CharField(max_length=100),
                        blank=True,
                        default=list,
                    ),
                ),
            ],
        ),
    ]
