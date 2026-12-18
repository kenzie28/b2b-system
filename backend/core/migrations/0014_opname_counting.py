"""Opname counting on the warehouse app (owner, 2026-12-17). Map: map/processes/opname.md.

- BarangLost becomes BarangHilang, and its document code BL becomes BH. The code is part of
  every document id (characters 4-5, checked by the database), so each existing BL document
  gets a new id with BH, and every row that points at it follows.
- BarangKetemu (BK): stock an opname count found beyond what the computer had.
- StockOpname.dokumen_selisih: the BH or BK a count caused.
- OpnamePercobaan: each try at counting a barang (three at most).
- Saran Purchase Order: a saran added when its Order Ditolak line grows has ``asal`` and no PE.
"""

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def _recode(apps, old, new):
    ReferenceDocument = apps.get_model('core', 'ReferenceDocument')
    BarangHilang = apps.get_model('core', 'BarangHilang')
    BarangRusak = apps.get_model('core', 'BarangRusak')
    StockLog = apps.get_model('core', 'StockLog')
    for doc in list(ReferenceDocument.objects.filter(document_type=old).order_by('pk')):
        new_id = doc.pk[:3] + new + doc.pk[5:]
        ReferenceDocument.objects.create(
            id=new_id, document_type=new, user_id=doc.user_id, dibuat=doc.dibuat, update_terakhir=doc.update_terakhir,
        )
        BarangHilang.objects.filter(dokumen_id=doc.pk).update(dokumen_id=new_id)
        for model in (BarangHilang, BarangRusak):
            model.objects.filter(sumber_id=doc.pk).update(sumber_id=new_id)
        StockLog.objects.filter(reference_doc_id=doc.pk).update(reference_doc_id=new_id)
        doc.delete()


def bl_to_bh(apps, schema_editor):
    _recode(apps, 'BL', 'BH')


def bh_to_bl(apps, schema_editor):
    _recode(apps, 'BH', 'BL')


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0013_barang_kemasan'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # BarangLost -> BarangHilang, BL -> BH.
        migrations.RemoveConstraint(model_name='baranglost', name='barang_lost_qty_nonzero'),
        migrations.RenameModel(old_name='BarangLost', new_name='BarangHilang'),
        migrations.AlterField(
            model_name='baranghilang',
            name='dokumen',
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='barang_hilang',
                serialize=False, to='core.referencedocument',
            ),
        ),
        migrations.AddConstraint(
            model_name='baranghilang',
            constraint=models.CheckConstraint(
                condition=models.Q(('qty__gt', 0), ('qty__lt', 0), _connector='OR'), name='barang_hilang_qty_nonzero',
            ),
        ),
        migrations.AlterField(
            model_name='referencedocument',
            name='document_type',
            field=models.CharField(
                choices=[
                    ('PO', 'Purchase Order'), ('PB', 'Penerimaan Barang'), ('PE', 'Penerimaan Barang Edit'),
                    ('SO', 'Sales Order'), ('KO', 'Konsinyasi Order'), ('KP', 'Konsinyasi Penjualan'),
                    ('TO', 'Transfer Order'), ('OO', 'Online Order'), ('WO', 'Work Order'), ('DE', 'Delivery Edit'),
                    ('SJ', 'Surat Jalan'), ('BP', 'Barang Pindah'), ('BR', 'Barang Rusak'), ('BH', 'Barang Hilang'),
                    ('BK', 'Barang Ketemu'), ('OD', 'Order Ditolak'),
                ],
                max_length=2,
            ),
        ),
        migrations.RunPython(bl_to_bh, bh_to_bl),
        # Barang Ketemu.
        migrations.CreateModel(
            name='BarangKetemu',
            fields=[
                ('dokumen', models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='barang_ketemu',
                    serialize=False, to='core.referencedocument',
                )),
                ('qty', models.IntegerField()),
                ('keterangan', models.CharField(blank=True, max_length=200)),
                ('barang', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='barang_ketemu_rows', to='core.barang',
                )),
                ('lokasi', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='barang_ketemu_rows', to='core.lokasistock',
                )),
                ('sumber', models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    related_name='barang_ketemu_caused', to='core.referencedocument',
                )),
            ],
            options={
                'verbose_name': 'barang ketemu',
                'verbose_name_plural': 'barang ketemu',
                'constraints': [
                    models.CheckConstraint(condition=models.Q(('qty__gt', 0)), name='barang_ketemu_qty_positive'),
                ],
            },
        ),
        migrations.AddField(
            model_name='stockopname',
            name='dokumen_selisih',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='opname_selisih',
                to='core.referencedocument',
            ),
        ),
        # Tries at counting.
        migrations.CreateModel(
            name='OpnamePercobaan',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('ke', models.PositiveSmallIntegerField()),
                ('qty', models.PositiveIntegerField()),
                ('qty_komputer', models.IntegerField()),
                ('sesuai', models.BooleanField()),
                ('waktu', models.DateTimeField(default=django.utils.timezone.now)),
                ('barang', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='opname_percobaan', to='core.barang',
                )),
                ('opname', models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='percobaan',
                    to='core.stockopname',
                )),
                ('tugas', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='percobaan', to='core.tugasopname',
                )),
                ('user', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='opname_percobaan',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'verbose_name': 'opname percobaan',
                'verbose_name_plural': 'opname percobaan',
                'ordering': ['tugas_id', 'barang_id', 'ke'],
                'constraints': [
                    models.UniqueConstraint(fields=('tugas', 'barang', 'ke'), name='opname_percobaan_tugas_barang_ke_unique'),
                    models.CheckConstraint(
                        condition=models.Q(('ke__gte', 1), ('ke__lte', 3)), name='opname_percobaan_ke_1_to_3',
                    ),
                ],
            },
        ),
        # Saran added when an OD line grows: asal without a PE.
        migrations.RemoveConstraint(model_name='saranpurchaseorder', name='saran_purchase_order_remade_has_pe'),
        migrations.AddConstraint(
            model_name='saranpurchaseorder',
            constraint=models.CheckConstraint(
                condition=models.Q(('penerimaan_barang_edit__isnull', True), ('asal__isnull', False), _connector='OR'),
                name='saran_purchase_order_pe_has_asal',
            ),
        ),
    ]
