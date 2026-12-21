# Generated manually for dosification restructure

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('comercial', '0022_especificacionproductosolicitado_producto_version_creado_and_more'),
        ('inventario', '0002_initial'),
        ('produccion', '0011_ordenproduccion_fecha_aprobacion_jefe_and_more'),
        ('productos', '0002_especificacionbobina_longitud'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # Eliminar el modelo Dosificacion existente (no se usa actualmente)
        migrations.RemoveField(
            model_name='dosificacion',
            name='activo',
        ),
        migrations.RemoveField(
            model_name='dosificacion',
            name='cantidad',
        ),
        migrations.RemoveField(
            model_name='dosificacion',
            name='materia_prima',
        ),
        migrations.RemoveField(
            model_name='dosificacion',
            name='observaciones',
        ),
        migrations.RemoveField(
            model_name='dosificacion',
            name='porcentaje',
        ),
        migrations.RemoveField(
            model_name='dosificacion',
            name='producto_version',
        ),
        migrations.RemoveField(
            model_name='dosificacion',
            name='unidad_medida',
        ),
        migrations.DeleteModel(
            name='Dosificacion',
        ),
        
        # Crear el nuevo modelo Dosificacion
        migrations.CreateModel(
            name='Dosificacion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('estado', models.CharField(choices=[('pendiente', 'Pendiente'), ('preparada', 'Preparada'), ('entregada', 'Entregada')], default='pendiente', help_text='Estado de la dosificación', max_length=30)),
                ('observaciones', models.TextField(blank=True)),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('orden_produccion', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='dosificaciones', to='produccion.ordenproduccion')),
            ],
            options={
                'db_table': 'dosificacion',
                'verbose_name': 'Dosificación',
                'verbose_name_plural': 'Dosificaciones',
                'ordering': ['-fecha_creacion'],
            },
        ),
        
        # Crear DosificacionProducto
        migrations.CreateModel(
            name='DosificacionProducto',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('dosificacion', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='productos', to='produccion.dosificacion')),
                ('orden_produccion_detalle', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='dosificaciones', to='produccion.ordenproducciondetalle')),
            ],
            options={
                'db_table': 'dosificacion_producto',
                'verbose_name': 'Producto de dosificación',
                'verbose_name_plural': 'Productos de dosificación',
                'unique_together': {('dosificacion', 'orden_produccion_detalle')},
            },
        ),
        
        # Crear DosificacionDetalle (sin disolvente por ahora, necesita migración propia)
        migrations.CreateModel(
            name='DosificacionDetalle',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('cantidad', models.DecimalField(decimal_places=2, help_text='Cantidad de material asignada por el Jefe de Producción', max_digits=12)),
                ('unidad_medida', models.CharField(help_text='Unidad de medida (kg, litros, etc)', max_length=30)),
                ('porcentaje', models.DecimalField(blank=True, decimal_places=2, help_text='Porcentaje de participación en la mezcla (0-100)', max_digits=5, null=True)),
                ('observaciones', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('dosificacion', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='detalles', to='produccion.dosificacion')),
                ('materia_prima', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='dosificaciones_detalles', to='inventario.materiaprima')),
                ('pintura', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='dosificaciones_detalles', to='inventario.pintura')),
            ],
            options={
                'db_table': 'dosificacion_detalle',
                'verbose_name': 'Detalle de dosificación',
                'verbose_name_plural': 'Detalles de dosificación',
            },
        ),
        
        # Agregar campo dosificacion_detalle a ConsumoProduccion
        migrations.AddField(
            model_name='consumoproduccion',
            name='dosificacion_detalle',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='consumos', to='produccion.dosificaciondetalle'),
        ),
    ]
