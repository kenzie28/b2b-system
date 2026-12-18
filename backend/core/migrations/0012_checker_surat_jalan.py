"""The checker and the Surat Jalan (owner, 2026-12-17).

After the picker, a checker counts each work order blind; the accepted count is the work
order's final qty (qty_ketemu) and its Surat Jalan (SJ document). qty_dipick keeps what the
picker brought. A work order picked before this already had its final qty from the old
checkout: it counts as checked by its picker at that time, and gets its Surat Jalan here.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.utils import timezone


def backfill(apps, schema_editor):
    WorkOrder = apps.get_model('core', 'WorkOrder')
    WorkOrderDetail = apps.get_model('core', 'WorkOrderDetail')
    ReferenceDocument = apps.get_model('core', 'ReferenceDocument')
    SuratJalan = apps.get_model('core', 'SuratJalan')
    SuratJalanDetail = apps.get_model('core', 'SuratJalanDetail')
    for work_order in WorkOrder.objects.filter(selesai__isnull=False).order_by('selesai', 'pk'):
        lines = list(WorkOrderDetail.objects.filter(work_order=work_order).order_by('barang_id'))
        for line in lines:
            line.qty_dipick = line.qty_ketemu
            line.save(update_fields=['qty_dipick'])
        found = [line for line in lines if line.qty_ketemu > 0]
        if not found:
            continue
        work_order.checker_id = work_order.picker_id
        work_order.checker_diterima = work_order.selesai
        work_order.checker_selesai = work_order.selesai
        work_order.save(update_fields=['checker', 'checker_diterima', 'checker_selesai'])
        # Same id rule as ReferenceDocument.buat: A80 + SJ + yymmdd + user id(7) + serial(5).
        prefix = f'A80SJ{timezone.localtime(work_order.selesai):%y%m%d}{work_order.picker_id:07d}'
        serial = ReferenceDocument.objects.filter(id__startswith=prefix).count() + 1
        doc = ReferenceDocument.objects.create(
            id=f'{prefix}{serial:05d}', document_type='SJ', user_id=work_order.picker_id,
            dibuat=work_order.selesai, update_terakhir=work_order.selesai,
        )
        surat_jalan = SuratJalan.objects.create(
            dokumen=doc, work_order=work_order, tanggal=timezone.localtime(work_order.selesai).date(),
        )
        SuratJalanDetail.objects.bulk_create([
            SuratJalanDetail(surat_jalan=surat_jalan, barang_id=line.barang_id, qty=line.qty_ketemu)
            for line in found
        ])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0011_akses_gudang'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SuratJalan',
            fields=[
                ('dokumen', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='surat_jalan', serialize=False, to='core.referencedocument')),
                ('tanggal', models.DateField()),
            ],
            options={
                'verbose_name': 'surat jalan',
                'verbose_name_plural': 'surat jalan',
            },
        ),
        migrations.CreateModel(
            name='SuratJalanDetail',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('qty', models.IntegerField()),
            ],
        ),
        migrations.AddField(
            model_name='workorder',
            name='checker',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='work_orders_dicek', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='workorder',
            name='checker_diterima',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='workorder',
            name='checker_selesai',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='workorderdetail',
            name='qty_dipick',
            field=models.IntegerField(default=0),
        ),
        migrations.AlterField(
            model_name='referencedocument',
            name='document_type',
            field=models.CharField(choices=[('PO', 'Purchase Order'), ('PB', 'Penerimaan Barang'), ('PE', 'Penerimaan Barang Edit'), ('SO', 'Sales Order'), ('KO', 'Konsinyasi Order'), ('KP', 'Konsinyasi Penjualan'), ('TO', 'Transfer Order'), ('OO', 'Online Order'), ('WO', 'Work Order'), ('DE', 'Delivery Edit'), ('SJ', 'Surat Jalan'), ('BP', 'Barang Pindah'), ('BR', 'Barang Rusak'), ('BL', 'Barang Hilang'), ('OD', 'Order Ditolak')], max_length=2),
        ),
        migrations.AddConstraint(
            model_name='workorder',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('checker__isnull', True), ('checker_diterima__isnull', True)), models.Q(('checker__isnull', False), ('checker_diterima__isnull', False), ('selesai__isnull', False)), _connector='OR'), name='work_order_checker_after_picking'),
        ),
        migrations.AddConstraint(
            model_name='workorder',
            constraint=models.CheckConstraint(condition=models.Q(('checker_selesai__isnull', True), ('checker__isnull', False), _connector='OR'), name='work_order_checker_selesai_needs_checker'),
        ),
        migrations.AddConstraint(
            model_name='workorderdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_dipick__gte', 0)), name='work_order_detail_qty_dipick_nonnegative'),
        ),
        migrations.AddField(
            model_name='suratjalan',
            name='work_order',
            field=models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='surat_jalan', to='core.workorder'),
        ),
        migrations.AddField(
            model_name='suratjalandetail',
            name='barang',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='surat_jalan_lines', to='core.barang'),
        ),
        migrations.AddField(
            model_name='suratjalandetail',
            name='surat_jalan',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='details', to='core.suratjalan'),
        ),
        migrations.AddConstraint(
            model_name='suratjalandetail',
            constraint=models.UniqueConstraint(fields=('surat_jalan', 'barang'), name='surat_jalan_detail_barang_unique'),
        ),
        migrations.AddConstraint(
            model_name='suratjalandetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty__gt', 0)), name='surat_jalan_detail_qty_positive'),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
