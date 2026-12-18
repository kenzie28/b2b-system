"""A reservasi is not a document; no Reservasi Batal or Reservasi Packing (owner, 2026-12-17).

A reservasi moves no stock, so it needs no ReferenceDocument. StockReservasi gets its own id and
three quantities: qty_reservasi (the old qty), qty_dipakai (what was moved to packing: the sum
of its RP) and qty_dibatal (what was not: the sum of its RB).

The move to packing is now done by the picker on the warehouse app, for the whole work order:
the work order records who picked it (picker, diterima), when it was done (selesai) and the
packing area its stock went to (packing), and the StockLog of that move references the work
order. For a work order checked out before this, those come from its RP: its first RP's user
and time, and the RP's lokasi; its StockLogs that referenced an RP now reference the work order.

The primary key of StockReservasi changes, so the claims are copied into a new table, the old
tables and their SR / RB / RP documents are dropped, and the new table takes the old name.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import ProtectedError, Sum

DOCUMENT_TYPES = [
    ('PO', 'Purchase Order'),
    ('PB', 'Penerimaan Barang'),
    ('PE', 'Penerimaan Barang Edit'),
    ('SO', 'Sales Order'),
    ('KO', 'Konsinyasi Order'),
    ('KP', 'Konsinyasi Penjualan'),
    ('TO', 'Transfer Order'),
    ('OO', 'Online Order'),
    ('WO', 'Work Order'),
    ('DE', 'Delivery Edit'),
    ('BP', 'Barang Pindah'),
    ('BR', 'Barang Rusak'),
    ('BL', 'Barang Hilang'),
    ('OD', 'Order Ditolak'),
]


def copy_claims(apps, schema_editor):
    Old = apps.get_model('core', 'StockReservasi')
    New = apps.get_model('core', 'StockReservasiBaru')
    ReservasiBatal = apps.get_model('core', 'ReservasiBatal')
    ReservasiPacking = apps.get_model('core', 'ReservasiPacking')
    StockLog = apps.get_model('core', 'StockLog')
    WorkOrder = apps.get_model('core', 'WorkOrder')

    for old in Old.objects.order_by('dokumen__dibuat', 'pk'):
        dipakai = ReservasiPacking.objects.filter(stock_reservasi=old).aggregate(total=Sum('qty'))['total'] or 0
        dibatal = ReservasiBatal.objects.filter(stock_reservasi=old).aggregate(total=Sum('qty'))['total'] or 0
        New.objects.create(
            order_id=old.order_id,
            barang_id=old.barang_id,
            work_order_detail_id=old.work_order_detail_id,
            lokasi_id=old.lokasi_id,
            qty_reservasi=old.qty,
            qty_dipakai=dipakai,
            qty_dibatal=dibatal,
        )

    packed = {}
    for rp in ReservasiPacking.objects.select_related(
        'dokumen', 'stock_reservasi__work_order_detail',
    ).order_by('dokumen__dibuat', 'pk'):
        detail = rp.stock_reservasi.work_order_detail
        if detail is None:
            continue
        StockLog.objects.filter(reference_doc_id=rp.pk).update(reference_doc_id=detail.work_order_id)
        packed.setdefault(detail.work_order_id, []).append(rp)
    for wo_id, rps in packed.items():
        first = rps[0]
        found = [rp for rp in rps if rp.qty > 0]
        WorkOrder.objects.filter(pk=wo_id).update(
            picker_id=first.dokumen.user_id,
            diterima=first.dokumen.dibuat,
            selesai=first.dokumen.dibuat,
            packing_id=found[0].lokasi_id if found else None,
        )


def drop_documents(apps, schema_editor):
    """The SR, RB and RP documents, now that their tables are gone. One still referenced is kept."""
    ReferenceDocument = apps.get_model('core', 'ReferenceDocument')
    docs = ReferenceDocument.objects.filter(document_type__in=['SR', 'RB', 'RP'])
    try:
        docs.delete()
    except ProtectedError:
        for doc in docs:
            try:
                doc.delete()
            except ProtectedError:
                pass


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0009_denah_blok'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='StockReservasiBaru',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('order', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='core.referencedocument')),
                ('barang', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='core.barang')),
                ('work_order_detail', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='core.workorderdetail')),
                ('lokasi', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='core.lokasistock')),
                ('qty_reservasi', models.IntegerField()),
                ('qty_dipakai', models.IntegerField(default=0)),
                ('qty_dibatal', models.IntegerField(default=0)),
            ],
        ),
        migrations.AddField(
            model_name='workorder',
            name='picker',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='work_orders_dipick', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='workorder',
            name='diterima',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='workorder',
            name='selesai',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='workorder',
            name='packing',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='work_orders_packed', to='core.lokasistock'),
        ),
        migrations.RunPython(copy_claims),
        migrations.DeleteModel(name='ReservasiPacking'),
        migrations.DeleteModel(name='ReservasiBatal'),
        migrations.DeleteModel(name='StockReservasi'),
        migrations.RunPython(drop_documents),
        migrations.RenameModel(old_name='StockReservasiBaru', new_name='StockReservasi'),
        migrations.AlterField(
            model_name='stockreservasi',
            name='order',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='order_claims', to='core.referencedocument'),
        ),
        migrations.AlterField(
            model_name='stockreservasi',
            name='barang',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='claims', to='core.barang'),
        ),
        migrations.AlterField(
            model_name='stockreservasi',
            name='work_order_detail',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='claims', to='core.workorderdetail'),
        ),
        migrations.AlterField(
            model_name='stockreservasi',
            name='lokasi',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='claims', to='core.lokasistock'),
        ),
        migrations.AlterModelOptions(
            name='stockreservasi',
            options={'verbose_name': 'stock reservasi', 'verbose_name_plural': 'stock reservasi'},
        ),
        migrations.AddConstraint(
            model_name='stockreservasi',
            constraint=models.UniqueConstraint(fields=('order', 'barang', 'lokasi'), name='stock_reservasi_order_barang_lokasi_unique'),
        ),
        migrations.AddConstraint(
            model_name='stockreservasi',
            constraint=models.CheckConstraint(condition=models.Q(('qty_reservasi__gt', 0)), name='stock_reservasi_qty_reservasi_positive'),
        ),
        migrations.AddConstraint(
            model_name='stockreservasi',
            constraint=models.CheckConstraint(condition=models.Q(('qty_dipakai__gte', 0)), name='stock_reservasi_qty_dipakai_nonnegative'),
        ),
        migrations.AddConstraint(
            model_name='stockreservasi',
            constraint=models.CheckConstraint(condition=models.Q(('qty_dibatal__gte', 0)), name='stock_reservasi_qty_dibatal_nonnegative'),
        ),
        migrations.AddConstraint(
            model_name='stockreservasi',
            constraint=models.CheckConstraint(
                condition=models.Q(('qty_reservasi__gte', models.F('qty_dipakai') + models.F('qty_dibatal'))),
                name='stock_reservasi_closed_within_reservasi',
            ),
        ),
        migrations.AddConstraint(
            model_name='workorder',
            constraint=models.CheckConstraint(
                condition=models.Q(('diterima__isnull', True), ('picker__isnull', True))
                | models.Q(('diterima__isnull', False), ('picker__isnull', False)),
                name='work_order_picker_with_diterima',
            ),
        ),
        migrations.AddConstraint(
            model_name='workorder',
            constraint=models.CheckConstraint(
                condition=models.Q(('selesai__isnull', True)) | models.Q(('picker__isnull', False)),
                name='work_order_selesai_needs_picker',
            ),
        ),
        migrations.AddConstraint(
            model_name='workorder',
            constraint=models.CheckConstraint(
                condition=models.Q(('packing__isnull', True)) | models.Q(('selesai__isnull', False)),
                name='work_order_packing_only_when_selesai',
            ),
        ),
        migrations.AlterField(
            model_name='referencedocument',
            name='document_type',
            field=models.CharField(choices=DOCUMENT_TYPES, max_length=2),
        ),
    ]
