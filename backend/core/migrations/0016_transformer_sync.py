"""Transformer sync: Barang.blokir, LokasiCustomer code ids, source numbers, Migrasi Stock.

LokasiCustomer.id changes from an auto number to a 6-char code. Existing rows keep their
number, zero-padded (7 -> 000007), and every order and konsinyasi lokasi pointing at them
is moved to the new id. Their nama is their customer's nama.
"""

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


LOKASI_REFERRERS = (
    ('SalesOrder', 'customer_lokasi'),
    ('KonsinyasiOrder', 'customer_lokasi'),
    ('TransferOrder', 'customer_lokasi'),
    ('KonsinyasiLokasi', 'customer_lokasi'),
)


def pad_lokasi_customer_ids(apps, schema_editor):
    LokasiCustomer = apps.get_model('core', 'LokasiCustomer')
    for lokasi in list(LokasiCustomer.objects.select_related('customer').order_by('pk')):
        old_id = str(lokasi.pk)
        new_id = f'{int(old_id):06d}' if old_id.isdigit() else old_id.upper()
        nama = lokasi.nama or lokasi.customer.nama[:200]
        if new_id == old_id:
            if nama != lokasi.nama:
                LokasiCustomer.objects.filter(pk=old_id).update(nama=nama)
            continue
        if len(new_id) != 6 or LokasiCustomer.objects.filter(pk=new_id).exists():
            raise RuntimeError(f'LokasiCustomer {old_id} cannot become {new_id}.')
        lokasi.pk = new_id
        lokasi.nama = nama
        lokasi.save(force_insert=True)
        for model_name, field in LOKASI_REFERRERS:
            apps.get_model('core', model_name).objects.filter(**{f'{field}_id': old_id}).update(
                **{f'{field}_id': new_id},
            )
        LokasiCustomer.objects.filter(pk=old_id).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0015_akses_gudang_modul'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='MigrasiStock',
            fields=[
                ('dokumen', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='migrasi_stock', serialize=False, to='core.referencedocument')),
                ('keterangan', models.CharField(blank=True, max_length=200)),
            ],
            options={
                'verbose_name': 'migrasi stock',
                'verbose_name_plural': 'migrasi stock',
            },
        ),
        migrations.CreateModel(
            name='MigrasiStockDetail',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('qty_sebelum', models.IntegerField()),
                ('qty_sesudah', models.IntegerField()),
            ],
        ),
        migrations.AddField(
            model_name='barang',
            name='blokir',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='lokasicustomer',
            name='nama',
            field=models.CharField(default='', max_length=200),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='referencedocument',
            name='no_sumber',
            field=models.CharField(blank=True, max_length=40, null=True),
        ),
        migrations.AddField(
            model_name='referencedocument',
            name='status_sumber',
            field=models.CharField(blank=True, max_length=20),
        ),
        migrations.AlterField(
            model_name='lokasicustomer',
            name='id',
            field=models.CharField(max_length=6, primary_key=True, serialize=False, validators=[django.core.validators.RegexValidator('^[A-Z0-9]{6}$', 'Harus tepat 6 karakter huruf besar atau angka.', code='invalid_alnum_id')]),
        ),
        migrations.RunPython(pad_lokasi_customer_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='referencedocument',
            name='document_type',
            field=models.CharField(choices=[('PO', 'Purchase Order'), ('PB', 'Penerimaan Barang'), ('PE', 'Penerimaan Barang Edit'), ('SO', 'Sales Order'), ('KO', 'Konsinyasi Order'), ('KP', 'Konsinyasi Penjualan'), ('TO', 'Transfer Order'), ('OO', 'Online Order'), ('WO', 'Work Order'), ('DE', 'Delivery Edit'), ('SJ', 'Surat Jalan'), ('BP', 'Barang Pindah'), ('BR', 'Barang Rusak'), ('BH', 'Barang Hilang'), ('BK', 'Barang Ketemu'), ('OD', 'Order Ditolak'), ('MS', 'Migrasi Stock')], max_length=2),
        ),
        migrations.AddConstraint(
            model_name='referencedocument',
            constraint=models.UniqueConstraint(fields=('document_type', 'no_sumber'), name='reference_document_no_sumber_unique'),
        ),
        migrations.AddField(
            model_name='migrasistockdetail',
            name='barang',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='migrasi_stock_lines', to='core.barang'),
        ),
        migrations.AddField(
            model_name='migrasistockdetail',
            name='konsinyasi_lokasi',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='migrasi_stock_lines', to='core.konsinyasilokasi'),
        ),
        migrations.AddField(
            model_name='migrasistockdetail',
            name='lokasi',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='migrasi_stock_lines', to='core.lokasistock'),
        ),
        migrations.AddField(
            model_name='migrasistockdetail',
            name='migrasi',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='details', to='core.migrasistock'),
        ),
        migrations.AddConstraint(
            model_name='migrasistockdetail',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('konsinyasi_lokasi__isnull', True), ('lokasi__isnull', False)), models.Q(('konsinyasi_lokasi__isnull', False), ('lokasi__isnull', True)), _connector='OR'), name='migrasi_stock_detail_one_lokasi'),
        ),
        migrations.AddConstraint(
            model_name='migrasistockdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_sesudah__gte', 0)), name='migrasi_stock_detail_qty_sesudah_nonnegative'),
        ),
    ]
