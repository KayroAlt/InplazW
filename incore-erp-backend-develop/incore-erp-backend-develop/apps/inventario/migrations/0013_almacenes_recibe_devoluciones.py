from django.db import migrations


def crear_permiso(apps, schema_editor):
    """El grupo Almacenes recibe las devoluciones de mezcla de Extrusión."""
    db = schema_editor.connection.alias
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    tipo, _ = ContentType.objects.using(db).get_or_create(app_label="inventario", model="devolucionmezcla")
    permiso, _ = Permission.objects.using(db).get_or_create(
        content_type=tipo,
        codename="recibir_devolucion_mezcla",
        defaults={"name": "Puede recibir devoluciones de mezcla en Almacenes"},
    )
    grupo, _ = Group.objects.using(db).get_or_create(name="Almacenes")
    grupo.permissions.add(permiso)


class Migration(migrations.Migration):

    dependencies = [
        ("inventario", "0012_distribucion_y_devoluciones"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [migrations.RunPython(crear_permiso, migrations.RunPython.noop)]
