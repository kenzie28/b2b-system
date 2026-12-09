"""One warehouse: drop LokasiStock.gudang, add tipe HILANG, create settings.GUDANG_ID.

The guard aborts instead of guessing when a database already holds another
GUDANG row. Decide which row is the warehouse (set GUDANG_ID to it, or merge
the rows), then migrate again.
"""

from django.conf import settings
from django.db import migrations, models


def guard(apps, schema_editor):
    LokasiStock = apps.get_model('core', 'LokasiStock')
    others = list(
        LokasiStock.objects.filter(tipe='GUDANG')
        .exclude(pk=settings.GUDANG_ID)
        .values_list('pk', flat=True)
    )
    if others:
        raise RuntimeError(
            f'Only one gudang is allowed ({settings.GUDANG_ID}). '
            f'Other GUDANG rows: {", ".join(others)}. '
            'Set GUDANG_ID to the real warehouse or merge the rows, then migrate again.'
        )
    wrong = LokasiStock.objects.filter(pk=settings.GUDANG_ID).exclude(tipe='GUDANG').first()
    if wrong is not None:
        raise RuntimeError(
            f'{settings.GUDANG_ID} exists with tipe {wrong.tipe}, not GUDANG. '
            'Set GUDANG_ID to another id or fix that row, then migrate again.'
        )


def create_gudang(apps, schema_editor):
    LokasiStock = apps.get_model('core', 'LokasiStock')
    gudang, _ = LokasiStock.objects.get_or_create(
        pk=settings.GUDANG_ID,
        defaults={'nama': 'Gudang', 'tipe': 'GUDANG', 'aktif': True},
    )
    if not gudang.aktif:
        gudang.aktif = True
        gudang.save(update_fields=['aktif'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0003_barangsupplier_hrg_beli_rata_rata'),
    ]

    operations = [
        migrations.RunPython(guard, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name='lokasistock',
            name='lokasi_stock_gudang_only_for_rak',
        ),
        migrations.RemoveField(
            model_name='lokasistock',
            name='gudang',
        ),
        migrations.AlterField(
            model_name='lokasistock',
            name='tipe',
            field=models.CharField(
                choices=[
                    ('GUDANG', 'Gudang'),
                    ('RAK', 'Rak'),
                    ('TOKO', 'Toko'),
                    ('KONSINYASI', 'Konsinyasi'),
                    ('DELIVERY', 'Delivery'),
                    ('HILANG', 'Hilang'),
                ],
                default='RAK',
                max_length=10,
            ),
        ),
        migrations.RunPython(create_gudang, migrations.RunPython.noop),
    ]
