import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0035_contactocomercial"),
    ]

    operations = [
        migrations.AddField(
            model_name="cuentacomercial",
            name="nombre_comercial",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="cuentacomercial",
            name="alias",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="cuentacomercial",
            name="etapa_crm",
            field=models.CharField(
                blank=True,
                choices=[
                    ("contacto", "Contacto"),
                    ("lead", "Lead"),
                    ("oportunidad", "Oportunidad"),
                    ("cliente", "Cliente"),
                ],
                default="",
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name="UbicacionCuentaComercial",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("alias", models.CharField(max_length=120)),
                ("departamento", models.CharField(choices=[
                    ("LP", "La Paz"), ("CB", "Cochabamba"), ("SC", "Santa Cruz"),
                    ("OR", "Oruro"), ("PT", "Potosí"), ("CH", "Chuquisaca"),
                    ("TJ", "Tarija"), ("BN", "Beni"), ("PD", "Pando"),
                ], max_length=2)),
                ("ciudad", models.CharField(blank=True, default="", max_length=120)),
                ("direccion", models.CharField(blank=True, default="", max_length=300)),
                ("latitud", models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ("longitud", models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ("principal", models.BooleanField(default=False)),
                ("activo", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("cuenta_comercial", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="ubicaciones",
                    to="comercial.cuentacomercial",
                )),
            ],
            options={
                "db_table": "ubicacion_cuenta_comercial",
                "verbose_name": "Ubicación de cuenta comercial",
                "verbose_name_plural": "Ubicaciones de cuentas comerciales",
            },
        ),
        migrations.AddConstraint(
            model_name="ubicacioncuentacomercial",
            constraint=models.UniqueConstraint(
                condition=models.Q(principal=True, activo=True),
                fields=("cuenta_comercial",),
                name="uq_ubicacion_principal_activa_cuenta",
            ),
        ),
        migrations.AddConstraint(
            model_name="ubicacioncuentacomercial",
            constraint=models.CheckConstraint(
                condition=models.Q(latitud__isnull=True)
                | (models.Q(latitud__gte=-90) & models.Q(latitud__lte=90)),
                name="ck_ubicacion_latitud_rango",
            ),
        ),
        migrations.AddConstraint(
            model_name="ubicacioncuentacomercial",
            constraint=models.CheckConstraint(
                condition=models.Q(longitud__isnull=True)
                | (models.Q(longitud__gte=-180) & models.Q(longitud__lte=180)),
                name="ck_ubicacion_longitud_rango",
            ),
        ),
    ]
