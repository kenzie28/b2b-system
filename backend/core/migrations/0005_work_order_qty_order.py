from django.db import migrations, models


DETAIL_MODELS = (
    ('SalesOrderDetail', 'sales_order'),
    ('KonsinyasiOrderDetail', 'konsinyasi_order'),
    ('TransferOrderDetail', 'transfer_order'),
    ('OnlineOrderDetail', 'online_order'),
)


def qty_order_from_alokasi(apps, schema_editor):
    """qty_order = the order line's qty_alokasi (docs/design/pending-reserve.md, Proposal 1).

    This undoes any earlier manual Batal Reservasi that lowered the old qty_diminta. Lines of an
    order that is not allocated yet keep their qty.
    """
    WorkOrderDetail = apps.get_model('core', 'WorkOrderDetail')
    alokasi = {}
    for model_name, fk in DETAIL_MODELS:
        model = apps.get_model('core', model_name)
        for order_id, barang_id, qty in model.objects.filter(qty_alokasi__isnull=False).values_list(
            f'{fk}_id', 'barang_id', 'qty_alokasi'
        ):
            alokasi[(order_id, barang_id)] = qty
    for line in WorkOrderDetail.objects.select_related('work_order'):
        qty = alokasi.get((line.work_order.order_id, line.barang_id))
        if qty is not None and qty != line.qty_order:
            line.qty_order = qty
            line.save(update_fields=['qty_order'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_barang_hilang_name'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='workorderdetail',
            name='work_order_detail_qty_diminta_nonnegative',
        ),
        migrations.RenameField(
            model_name='workorderdetail',
            old_name='qty_diminta',
            new_name='qty_order',
        ),
        migrations.AddConstraint(
            model_name='workorderdetail',
            constraint=models.CheckConstraint(
                condition=models.Q(qty_order__gte=0), name='work_order_detail_qty_order_nonnegative'
            ),
        ),
        migrations.RunPython(qty_order_from_alokasi, migrations.RunPython.noop),
    ]
