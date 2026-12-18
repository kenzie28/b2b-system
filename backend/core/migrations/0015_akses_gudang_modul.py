# Picker and Checker access on the warehouse app list (owner, 2026-12-18).
# Rows that exist already keep using both modules; a new row starts with both off.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0014_opname_counting'),
    ]

    operations = [
        migrations.AddField(
            model_name='aksesgudang',
            name='picker',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='aksesgudang',
            name='checker',
            field=models.BooleanField(default=True),
        ),
        migrations.AlterField(
            model_name='aksesgudang',
            name='picker',
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name='aksesgudang',
            name='checker',
            field=models.BooleanField(default=False),
        ),
    ]
