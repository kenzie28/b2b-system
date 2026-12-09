from django.db import migrations


class Migration(migrations.Migration):
    """A PE line may have qty_delta 0: a price-only correction."""

    dependencies = [
        ('core', '0003_barangsupplier_hrg_beli_rata_rata'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='penerimaanbarangeditdetail',
            name='penerimaan_barang_edit_detail_qty_delta_nonzero',
        ),
    ]
