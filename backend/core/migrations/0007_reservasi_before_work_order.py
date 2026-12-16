"""A claim knows its order and barang; a PENDING order's claims have no work order yet.

Owner, 2026-12-13: the work order is created only when its order is allocated, so its number
and date mark when the work really started (used later for employee performance). Reserve
stock used to make the work order early (DITAHAN); those work orders are removed here and
their claims kept, held on the order.
"""

import django.db.models.deletion
from django.db import migrations, models

ORDER_LINES = (
    ('SalesOrderDetail', 'sales_order_id'),
    ('KonsinyasiOrderDetail', 'konsinyasi_order_id'),
    ('TransferOrderDetail', 'transfer_order_id'),
    ('OnlineOrderDetail', 'online_order_id'),
)


def backfill(apps, schema_editor):
    StockReservasi = apps.get_model('core', 'StockReservasi')
    WorkOrder = apps.get_model('core', 'WorkOrder')
    ReferenceDocument = apps.get_model('core', 'ReferenceDocument')
    for claim in StockReservasi.objects.select_related('work_order_detail__work_order'):
        claim.order_id = claim.work_order_detail.work_order.order_id
        claim.barang_id = claim.work_order_detail.barang_id
        claim.save(update_fields=['order', 'barang'])

    def not_allocated(order_id):
        for model, fk in ORDER_LINES:
            if apps.get_model('core', model).objects.filter(**{fk: order_id, 'qty_alokasi__isnull': True}).exists():
                return True
        return False

    for work_order in list(WorkOrder.objects.all()):
        if not not_allocated(work_order.order_id):
            continue
        StockReservasi.objects.filter(work_order_detail__work_order=work_order).update(work_order_detail=None)
        work_order.details.all().delete()
        doc_id = work_order.pk
        work_order.delete()
        try:
            ReferenceDocument.objects.filter(pk=doc_id).delete()
        except models.ProtectedError:
            pass


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0006_saran_purchase_order'),
    ]

    operations = [
        migrations.AddField(
            model_name='stockreservasi',
            name='order',
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.PROTECT, related_name='order_claims',
                to='core.referencedocument',
            ),
        ),
        migrations.AddField(
            model_name='stockreservasi',
            name='barang',
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.PROTECT, related_name='claims', to='core.barang',
            ),
        ),
        migrations.AlterField(
            model_name='stockreservasi',
            name='work_order_detail',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='claims',
                to='core.workorderdetail',
            ),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='stockreservasi',
            name='order',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name='order_claims', to='core.referencedocument',
            ),
        ),
        migrations.AlterField(
            model_name='stockreservasi',
            name='barang',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name='claims', to='core.barang',
            ),
        ),
        migrations.RemoveConstraint(
            model_name='stockreservasi',
            name='stock_reservasi_line_lokasi_unique',
        ),
        migrations.AddConstraint(
            model_name='stockreservasi',
            constraint=models.UniqueConstraint(
                fields=('order', 'barang', 'lokasi'), name='stock_reservasi_order_barang_lokasi_unique',
            ),
        ),
    ]
