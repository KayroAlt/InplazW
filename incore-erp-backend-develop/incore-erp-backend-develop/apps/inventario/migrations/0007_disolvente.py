# Generated manually for Disolvente model

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventario', '0006_movimientoinventario_lote_produccion'),
    ]

    operations = [
        migrations.CreateModel(
            name='Disolvente',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('codigo', models.CharField(max_length=50, unique=True)),
                ('nombre', models.CharField(max_length=150)),
                ('tipo', models.CharField(blank=True, max_length=100)),
                ('unidad_medida', models.CharField(max_length=30)),
                ('proveedor', models.CharField(blank=True, max_length=150)),
                ('descripcion', models.TextField(blank=True)),
                ('activo', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'db_table': 'disolvente',
                'verbose_name': 'Disolvente',
                'verbose_name_plural': 'Disolventes',
            },
        ),
    ]
