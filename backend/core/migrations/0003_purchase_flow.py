import django.db.models.deletion
from django.db import migrations, models


def require_no_unplaced_receipts(apps, schema_editor):
    PenerimaanBarang = apps.get_model('core', 'PenerimaanBarang')
    if PenerimaanBarang.objects.filter(lokasi__isnull=True).exists():
        raise RuntimeError(
            'Existing PenerimaanBarang rows have no receiving gudang. '
            'Set core_penerimaanbarang.lokasi_id on them, then run this migration again.'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_customer_default_pic_supplier_default_pic'),
    ]

    operations = [
        migrations.AddField(
            model_name='barangsupplier',
            name='hrg_beli_rata_rata',
            field=models.DecimalField(decimal_places=2, default=0, max_digits=15),
        ),
        migrations.RemoveConstraint(
            model_name='penerimaanbarangeditdetail',
            name='penerimaan_barang_edit_detail_qty_delta_nonzero',
        ),
        migrations.AddField(
            model_name='penerimaanbarang',
            name='lokasi',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='penerimaan',
                to='core.lokasistock',
            ),
        ),
        migrations.RunPython(require_no_unplaced_receipts, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='penerimaanbarang',
            name='lokasi',
            field=models.ForeignKey(
                help_text='Receiving gudang. Every PE on this order uses it too.',
                on_delete=django.db.models.deletion.PROTECT,
                related_name='penerimaan',
                to='core.lokasistock',
            ),
        ),
    ]
