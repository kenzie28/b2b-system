"""Retur (owner, 2026-12-18): SR / OR / KR / TR customer returns, PR purchase return, and the
warehouse app's Retur tick on AksesGudang. Map: map/objects/retur/.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0016_transformer_sync'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='aksesgudang',
            name='retur',
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name='referencedocument',
            name='document_type',
            field=models.CharField(choices=[('PO', 'Purchase Order'), ('PB', 'Penerimaan Barang'), ('PE', 'Penerimaan Barang Edit'), ('SO', 'Sales Order'), ('KO', 'Konsinyasi Order'), ('KP', 'Konsinyasi Penjualan'), ('TO', 'Transfer Order'), ('OO', 'Online Order'), ('WO', 'Work Order'), ('DE', 'Delivery Edit'), ('SJ', 'Surat Jalan'), ('BP', 'Barang Pindah'), ('BR', 'Barang Rusak'), ('BH', 'Barang Hilang'), ('BK', 'Barang Ketemu'), ('OD', 'Order Ditolak'), ('SR', 'Sales Retur'), ('OR', 'Online Retur'), ('KR', 'Konsinyasi Retur'), ('TR', 'Transfer Retur'), ('PR', 'Purchase Retur'), ('MS', 'Migrasi Stock')], max_length=2),
        ),
        migrations.CreateModel(
            name='KonsinyasiRetur',
            fields=[
                ('tanggal', models.DateField()),
                ('alasan', models.CharField(choices=[('SALAH_KIRIM', 'Salah Kirim'), ('TIDAK_LAKU', 'Tidak Laku'), ('LAINNYA', 'Lainnya')], max_length=12)),
                ('keterangan', models.CharField(blank=True, max_length=200)),
                ('batal', models.BooleanField(default=False)),
                ('diterima', models.DateTimeField(blank=True, null=True)),
                ('dihitung', models.DateTimeField(blank=True, null=True)),
                ('dokumen', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='konsinyasi_retur', serialize=False, to='core.referencedocument')),
                ('lokasi', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='retur', to='core.konsinyasilokasi')),
                ('penghitung', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_dihitung', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'konsinyasi retur',
                'verbose_name_plural': 'konsinyasi retur',
            },
        ),
        migrations.CreateModel(
            name='KonsinyasiReturDetail',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('qty_diajukan', models.IntegerField()),
                ('qty_diterima', models.IntegerField(blank=True, null=True)),
                ('barang', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_lines', to='core.barang')),
                ('retur', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='details', to='core.konsinyasiretur')),
            ],
        ),
        migrations.CreateModel(
            name='OnlineRetur',
            fields=[
                ('tanggal', models.DateField()),
                ('alasan', models.CharField(choices=[('SALAH_KIRIM', 'Salah Kirim'), ('TIDAK_LAKU', 'Tidak Laku'), ('LAINNYA', 'Lainnya')], max_length=12)),
                ('keterangan', models.CharField(blank=True, max_length=200)),
                ('batal', models.BooleanField(default=False)),
                ('diterima', models.DateTimeField(blank=True, null=True)),
                ('dihitung', models.DateTimeField(blank=True, null=True)),
                ('dokumen', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='online_retur', serialize=False, to='core.referencedocument')),
                ('online_order', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='retur', to='core.onlineorder')),
                ('penghitung', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_dihitung', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'online retur',
                'verbose_name_plural': 'online retur',
            },
        ),
        migrations.CreateModel(
            name='OnlineReturDetail',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('qty_diajukan', models.IntegerField()),
                ('qty_diterima', models.IntegerField(blank=True, null=True)),
                ('barang', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_lines', to='core.barang')),
                ('retur', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='details', to='core.onlineretur')),
            ],
        ),
        migrations.CreateModel(
            name='PurchaseRetur',
            fields=[
                ('dokumen', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='purchase_retur', serialize=False, to='core.referencedocument')),
                ('tanggal', models.DateField()),
                ('alasan', models.CharField(choices=[('SALAH_KIRIM', 'Salah Kirim'), ('TIDAK_LAKU', 'Tidak Laku'), ('LAINNYA', 'Lainnya')], max_length=12)),
                ('keterangan', models.CharField(blank=True, max_length=200)),
                ('supplier', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='purchase_retur', to='core.supplier')),
            ],
            options={
                'verbose_name': 'purchase retur',
                'verbose_name_plural': 'purchase retur',
            },
        ),
        migrations.CreateModel(
            name='PurchaseReturDetail',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('qty', models.IntegerField()),
                ('dpp', models.DecimalField(decimal_places=2, default=0, max_digits=15)),
                ('ppn', models.DecimalField(decimal_places=2, default=0, max_digits=15)),
                ('barang', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='purchase_retur_lines', to='core.barang')),
                ('retur', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='details', to='core.purchaseretur')),
            ],
        ),
        migrations.CreateModel(
            name='SalesRetur',
            fields=[
                ('tanggal', models.DateField()),
                ('alasan', models.CharField(choices=[('SALAH_KIRIM', 'Salah Kirim'), ('TIDAK_LAKU', 'Tidak Laku'), ('LAINNYA', 'Lainnya')], max_length=12)),
                ('keterangan', models.CharField(blank=True, max_length=200)),
                ('batal', models.BooleanField(default=False)),
                ('diterima', models.DateTimeField(blank=True, null=True)),
                ('dihitung', models.DateTimeField(blank=True, null=True)),
                ('dokumen', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='sales_retur', serialize=False, to='core.referencedocument')),
                ('penghitung', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_dihitung', to=settings.AUTH_USER_MODEL)),
                ('sales_order', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='retur', to='core.salesorder')),
            ],
            options={
                'verbose_name': 'sales retur',
                'verbose_name_plural': 'sales retur',
            },
        ),
        migrations.CreateModel(
            name='SalesReturDetail',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('qty_diajukan', models.IntegerField()),
                ('qty_diterima', models.IntegerField(blank=True, null=True)),
                ('barang', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_lines', to='core.barang')),
                ('retur', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='details', to='core.salesretur')),
            ],
        ),
        migrations.CreateModel(
            name='TransferRetur',
            fields=[
                ('tanggal', models.DateField()),
                ('alasan', models.CharField(choices=[('SALAH_KIRIM', 'Salah Kirim'), ('TIDAK_LAKU', 'Tidak Laku'), ('LAINNYA', 'Lainnya')], max_length=12)),
                ('keterangan', models.CharField(blank=True, max_length=200)),
                ('batal', models.BooleanField(default=False)),
                ('diterima', models.DateTimeField(blank=True, null=True)),
                ('dihitung', models.DateTimeField(blank=True, null=True)),
                ('dokumen', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='transfer_retur', serialize=False, to='core.referencedocument')),
                ('customer_lokasi', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='transfer_retur', to='core.lokasicustomer')),
                ('penghitung', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_dihitung', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'transfer retur',
                'verbose_name_plural': 'transfer retur',
            },
        ),
        migrations.CreateModel(
            name='TransferReturDetail',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('qty_diajukan', models.IntegerField()),
                ('qty_diterima', models.IntegerField(blank=True, null=True)),
                ('barang', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='%(class)s_lines', to='core.barang')),
                ('retur', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='details', to='core.transferretur')),
            ],
        ),
        migrations.AddConstraint(
            model_name='konsinyasiretur',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('diterima__isnull', True), ('penghitung__isnull', True)), models.Q(('diterima__isnull', False), ('penghitung__isnull', False)), _connector='OR'), name='konsinyasi_retur_penghitung_with_diterima'),
        ),
        migrations.AddConstraint(
            model_name='konsinyasiretur',
            constraint=models.CheckConstraint(condition=models.Q(('dihitung__isnull', True), ('penghitung__isnull', False), _connector='OR'), name='konsinyasi_retur_dihitung_needs_penghitung'),
        ),
        migrations.AddConstraint(
            model_name='konsinyasiretur',
            constraint=models.CheckConstraint(condition=models.Q(('batal', False), ('dihitung__isnull', True), _connector='OR'), name='konsinyasi_retur_batal_not_dihitung'),
        ),
        migrations.AddConstraint(
            model_name='konsinyasireturdetail',
            constraint=models.UniqueConstraint(fields=('retur', 'barang'), name='konsinyasi_retur_detail_barang_unique'),
        ),
        migrations.AddConstraint(
            model_name='konsinyasireturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diajukan__gt', 0)), name='konsinyasi_retur_detail_qty_diajukan_positive'),
        ),
        migrations.AddConstraint(
            model_name='konsinyasireturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diterima__isnull', True), models.Q(('qty_diterima__gte', 0), ('qty_diterima__lte', models.F('qty_diajukan'))), _connector='OR'), name='konsinyasi_retur_detail_qty_diterima_range'),
        ),
        migrations.AddConstraint(
            model_name='onlineretur',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('diterima__isnull', True), ('penghitung__isnull', True)), models.Q(('diterima__isnull', False), ('penghitung__isnull', False)), _connector='OR'), name='online_retur_penghitung_with_diterima'),
        ),
        migrations.AddConstraint(
            model_name='onlineretur',
            constraint=models.CheckConstraint(condition=models.Q(('dihitung__isnull', True), ('penghitung__isnull', False), _connector='OR'), name='online_retur_dihitung_needs_penghitung'),
        ),
        migrations.AddConstraint(
            model_name='onlineretur',
            constraint=models.CheckConstraint(condition=models.Q(('batal', False), ('dihitung__isnull', True), _connector='OR'), name='online_retur_batal_not_dihitung'),
        ),
        migrations.AddConstraint(
            model_name='onlinereturdetail',
            constraint=models.UniqueConstraint(fields=('retur', 'barang'), name='online_retur_detail_barang_unique'),
        ),
        migrations.AddConstraint(
            model_name='onlinereturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diajukan__gt', 0)), name='online_retur_detail_qty_diajukan_positive'),
        ),
        migrations.AddConstraint(
            model_name='onlinereturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diterima__isnull', True), models.Q(('qty_diterima__gte', 0), ('qty_diterima__lte', models.F('qty_diajukan'))), _connector='OR'), name='online_retur_detail_qty_diterima_range'),
        ),
        migrations.AddConstraint(
            model_name='purchasereturdetail',
            constraint=models.UniqueConstraint(fields=('retur', 'barang'), name='purchase_retur_detail_barang_unique'),
        ),
        migrations.AddConstraint(
            model_name='purchasereturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty__gt', 0)), name='purchase_retur_detail_qty_positive'),
        ),
        migrations.AddConstraint(
            model_name='salesretur',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('diterima__isnull', True), ('penghitung__isnull', True)), models.Q(('diterima__isnull', False), ('penghitung__isnull', False)), _connector='OR'), name='sales_retur_penghitung_with_diterima'),
        ),
        migrations.AddConstraint(
            model_name='salesretur',
            constraint=models.CheckConstraint(condition=models.Q(('dihitung__isnull', True), ('penghitung__isnull', False), _connector='OR'), name='sales_retur_dihitung_needs_penghitung'),
        ),
        migrations.AddConstraint(
            model_name='salesretur',
            constraint=models.CheckConstraint(condition=models.Q(('batal', False), ('dihitung__isnull', True), _connector='OR'), name='sales_retur_batal_not_dihitung'),
        ),
        migrations.AddConstraint(
            model_name='salesreturdetail',
            constraint=models.UniqueConstraint(fields=('retur', 'barang'), name='sales_retur_detail_barang_unique'),
        ),
        migrations.AddConstraint(
            model_name='salesreturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diajukan__gt', 0)), name='sales_retur_detail_qty_diajukan_positive'),
        ),
        migrations.AddConstraint(
            model_name='salesreturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diterima__isnull', True), models.Q(('qty_diterima__gte', 0), ('qty_diterima__lte', models.F('qty_diajukan'))), _connector='OR'), name='sales_retur_detail_qty_diterima_range'),
        ),
        migrations.AddConstraint(
            model_name='transferretur',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('diterima__isnull', True), ('penghitung__isnull', True)), models.Q(('diterima__isnull', False), ('penghitung__isnull', False)), _connector='OR'), name='transfer_retur_penghitung_with_diterima'),
        ),
        migrations.AddConstraint(
            model_name='transferretur',
            constraint=models.CheckConstraint(condition=models.Q(('dihitung__isnull', True), ('penghitung__isnull', False), _connector='OR'), name='transfer_retur_dihitung_needs_penghitung'),
        ),
        migrations.AddConstraint(
            model_name='transferretur',
            constraint=models.CheckConstraint(condition=models.Q(('batal', False), ('dihitung__isnull', True), _connector='OR'), name='transfer_retur_batal_not_dihitung'),
        ),
        migrations.AddConstraint(
            model_name='transferreturdetail',
            constraint=models.UniqueConstraint(fields=('retur', 'barang'), name='transfer_retur_detail_barang_unique'),
        ),
        migrations.AddConstraint(
            model_name='transferreturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diajukan__gt', 0)), name='transfer_retur_detail_qty_diajukan_positive'),
        ),
        migrations.AddConstraint(
            model_name='transferreturdetail',
            constraint=models.CheckConstraint(condition=models.Q(('qty_diterima__isnull', True), models.Q(('qty_diterima__gte', 0), ('qty_diterima__lte', models.F('qty_diajukan'))), _connector='OR'), name='transfer_retur_detail_qty_diterima_range'),
        ),
    ]
