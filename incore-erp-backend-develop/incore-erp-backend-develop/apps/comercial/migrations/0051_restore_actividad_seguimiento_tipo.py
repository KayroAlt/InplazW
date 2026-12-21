from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("comercial", "0050_alter_actividadcomercial_tipo"),
    ]

    operations = [
        migrations.AlterField(
            model_name="actividadcomercial",
            name="tipo",
            field=models.CharField(
                choices=[
                    ("llamada", "Llamada"),
                    ("whatsapp", "WhatsApp"),
                    ("correo", "Correo"),
                    ("reunion", "Reunión"),
                    ("visita", "Visita"),
                    ("seguimiento", "Seguimiento"),
                ],
                max_length=30,
            ),
        ),
    ]
