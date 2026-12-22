from django.db import migrations


def crear_permiso_y_grupo(apps, schema_editor):
    """Da el permiso de homologar al grupo Almacenes, que ya recibe el aviso de cada OT aceptada."""
    db = schema_editor.connection.alias
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    tipo, _ = ContentType.objects.using(db).get_or_create(app_label="productos", model="producto")
    permiso, _ = Permission.objects.using(db).get_or_create(
        content_type=tipo,
        codename="homologar_producto",
        defaults={"name": "Puede homologar productos"},
    )
    grupo, _ = Group.objects.using(db).get_or_create(name="Almacenes")
    grupo.permissions.add(permiso)


class Migration(migrations.Migration):

    dependencies = [
        ("productos", "0020_productoversion_material_cotizador"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="producto",
            options={
                "ordering": ["codigo"],
                "permissions": [("homologar_producto", "Puede homologar productos")],
                "verbose_name": "Producto",
                "verbose_name_plural": "Productos",
            },
        ),
        migrations.RunPython(crear_permiso_y_grupo, migrations.RunPython.noop),
    ]
