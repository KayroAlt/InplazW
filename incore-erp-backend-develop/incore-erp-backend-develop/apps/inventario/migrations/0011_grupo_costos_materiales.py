from django.db import migrations


def crear_permiso_y_grupo(apps, schema_editor):
    """Rol para quien registra el costo de las materias primas (no es el Jefe de Producción)."""
    db = schema_editor.connection.alias
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    tipo, _ = ContentType.objects.using(db).get_or_create(app_label="inventario", model="materiaprima")
    permiso, _ = Permission.objects.using(db).get_or_create(
        content_type=tipo,
        codename="cambiar_costo_materiaprima",
        defaults={"name": "Puede cambiar el costo de las materias primas"},
    )
    grupo, _ = Group.objects.using(db).get_or_create(name="Costos de materiales")
    grupo.permissions.add(permiso)


class Migration(migrations.Migration):

    dependencies = [
        ("inventario", "0010_materiales_y_mezclas"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [migrations.RunPython(crear_permiso_y_grupo, migrations.RunPython.noop)]
