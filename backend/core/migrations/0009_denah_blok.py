"""Denah Gudang in several blok (owner, 2026-12-16: two floors with different shapes).

DenahGudang becomes DenahBlok with a nama and a tab order; DenahRak.denah becomes DenahRak.blok.
A plan saved before this becomes the first blok, "Blok 1".
"""

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def name_existing(apps, schema_editor):
    DenahBlok = apps.get_model('core', 'DenahBlok')
    for index, blok in enumerate(DenahBlok.objects.order_by('id'), start=1):
        blok.nama = f'Blok {index}'
        blok.urutan = index
        blok.save(update_fields=['nama', 'urutan'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0008_denah_gudang'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameModel('DenahGudang', 'DenahBlok'),
        migrations.RenameField('denahrak', 'denah', 'blok'),
        migrations.AddField(
            model_name='denahblok',
            name='nama',
            field=models.CharField(max_length=40, null=True),
        ),
        migrations.AddField(
            model_name='denahblok',
            name='urutan',
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.RunPython(name_existing, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='denahblok',
            name='nama',
            field=models.CharField(max_length=40, unique=True),
        ),
        migrations.AlterField(
            model_name='denahblok',
            name='diubah_oleh',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='denah_blok_diubah',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterModelOptions(
            name='denahblok',
            options={'ordering': ['urutan', 'id'], 'verbose_name': 'denah blok', 'verbose_name_plural': 'denah blok'},
        ),
        migrations.AlterModelOptions(
            name='denahrak',
            options={'ordering': ['blok_id', 'urutan', 'id'], 'verbose_name': 'denah rak', 'verbose_name_plural': 'denah rak'},
        ),
    ]
