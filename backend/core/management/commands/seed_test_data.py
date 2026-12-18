from django.core.management.base import BaseCommand, CommandError
from django.db.models.deletion import ProtectedError

from core.models import (
    Barang,
    Customer,
    CustomerPIC,
    KonsinyasiLokasi,
    LokasiCustomer,
    LokasiStock,
    OnlineStore,
    Stock,
    Supplier,
    SupplierPIC,
)
from core.registration.registry import SPECS
from core.registration.records import create_record, save_rows

SUPPLIERS = (
    {
        'id': 'SUP1',
        'nama': 'PT Sumber Jaya',
        'npwp': '01.234.567.8-901.000',
        'alamat': 'Jl. Industri 10',
        'kota': 'Jakarta',
        'no_telp': '0215550101',
        'email': 'beli@sumberjaya.example',
        'termin_hari': '14',
        'keterangan': 'Supplier utama kertas',
        'pics': [
            {'nama': 'Budi Purchasing', 'jabatan': 'Purchasing', 'no_hp': '0811111111'},
            {'nama': 'Sari Finance', 'jabatan': 'Finance', 'no_hp': '0812222222', 'email': 'sari@sumberjaya.example'},
        ],
    },
    {
        'id': 'SUP2',
        'nama': 'CV Mitra Baja',
        'kota': 'Surabaya',
        'no_telp': '0315550202',
        'termin_hari': '30',
        'pics': [
            {'nama': 'Andi Gudang', 'jabatan': 'Gudang', 'no_hp': '0813333333'},
        ],
    },
    {
        'id': 'OFF1',
        'nama': 'PT Lama',
        'kota': 'Bandung',
        'aktif': '0',
        'keterangan': 'Tidak dipakai lagi',
        'pics': [
            {'nama': 'Hendra Lama', 'jabatan': 'Admin', 'no_hp': '0813999999'},
        ],
    },
)

CUSTOMERS = (
    {
        'id': 'CUST01',
        'nama': 'Toko Maju',
        'alamat': 'Jl. Pasar 1',
        'kota': 'Jakarta',
        'no_telp': '0215551001',
        'email': 'admin@tokomaju.example',
        'termin_hari': '7',
        'limit_kredit': '5000000',
        'pics': [
            {'nama': 'Rina Toko', 'jabatan': 'Owner', 'no_hp': '0814444444'},
        ],
        'lokasi': [
            {
                'id': 'CUST11',
                'nama': 'Toko Maju Blok A',
                'alamat_toko': 'Ruko Maju Blok A',
                'alamat_kirim': 'Gudang belakang Ruko Maju',
                'nama_pic': 'Ani',
                'jabatan_pic': 'Kasir',
                'no_hp': '0815555555',
            },
            {
                'id': 'CUST12',
                'nama': 'Toko Maju Blok B',
                'alamat_toko': 'Ruko Maju Blok B',
                'alamat_kirim': 'Ruko Maju Blok B',
                'nama_pic': 'Dedi',
                'no_hp': '0816666666',
            },
        ],
    },
    {
        'id': 'CUST02',
        'nama': 'CV Senja',
        'kota': 'Depok',
        'aktif': '0',
        'limit_kredit': '0',
        'pics': [
            {'nama': 'Tono Senja', 'jabatan': 'Owner', 'no_hp': '0814999999'},
        ],
    },
)

BARANG = (
    {
        'id': '0001001',
        'barcode': '8991001001001',
        'nama': 'Kertas A4',
        'satuan': 'PCS',
        'supplier_default': 'SUP1',
        'hrg_beli_terakhir': '45000',
        'hrg_beli_rata_rata': '43000',
        'hrg_retail': '62000',
        # Packaging tiers: isi counts PCS (a pack of 10 PCS, a box of 5 packs, a karton of 4 boxes).
        'kemasan': [
            {'satuan': 'PACK', 'isi': '10'},
            {'satuan': 'BOX', 'isi': '50'},
            {'satuan': 'KARTON', 'isi': '200'},
        ],
    },
    {
        'id': '0001002',
        'nama': 'Baja Ringan',
        'satuan': 'BTG',
        'is_import': '1',
        'supplier_default': 'SUP2',
        'tanggal_pertama_datang': '2026-01-15',
        'tanggal_terakhir_datang': '2026-03-01',
        'hrg_beli_terakhir': '85000.50',
        'hrg_retail': '110000',
    },
    {
        'id': '0001003',
        'nama': 'Cat Tembok',
        'supplier_default': 'SUP1',
        'aktif': '0',
    },
)

LOKASI = (
    # The one gudang: its floor (LANTAI, settings.GUDANG_ID) and its rak.
    {'id': 'GDG01', 'nama': 'Lantai gudang', 'tipe': 'LANTAI'},
    {'id': 'RAK01', 'nama': 'Rak A1', 'tipe': 'RAK'},
    {'id': 'RAK02', 'nama': 'Rak B2', 'tipe': 'RAK'},
    {'id': 'PCK01', 'nama': 'Area packing', 'tipe': 'PACKING'},
    {'id': 'DLV01', 'nama': 'Dalam pengiriman', 'tipe': 'DELIVERY'},
    {'id': 'OUT01', 'nama': 'Sudah diserahkan', 'tipe': 'DELIVERY'},
)

SAMPLE_STOCK = (
    ('0001001', 'GDG01', 20),
    ('0001001', 'RAK01', 5),
    ('0001002', 'RAK02', 8),
)

STORES = (
    {'id': '01', 'name': 'Shopee Official', 'platform': 'SHOPEE'},
    {'id': '02', 'name': 'TikTok Shop', 'platform': 'TIKTOK'},
)


class Command(BaseCommand):
    help = 'Insert sample supplier, customer, barang, stock lokasi, konsinyasi lokasi, and online store rows.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--stock',
            action='store_true',
            help='Also set sample Stock rows for the sample barang (written directly, no stock log).',
        )
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete the sample ids first, then insert them again.',
        )

    def handle(self, *args, **options):
        if options['reset']:
            self.reset()
        for raw in SUPPLIERS:
            self.ensure_supplier(raw)
        for raw in CUSTOMERS:
            self.ensure_customer(raw)
        for raw in BARANG:
            self.ensure_simple(SPECS['barang'], raw)
        for raw in LOKASI:
            self.ensure_simple(SPECS['lokasi_stock'], raw)
        self.ensure_konsinyasi()
        for raw in STORES:
            self.ensure_simple(SPECS['online_store'], raw)
        if options.get('stock'):
            self.ensure_stock()
        self.stdout.write(self.style.SUCCESS('Test data is ready.'))

    def ensure_supplier(self, raw):
        pics = raw.get('pics', [])
        pk = raw['id'].upper()
        if Supplier.objects.filter(pk=pk).exists():
            self.stdout.write(f'kept supplier {pk}')
        else:
            self.insert(SPECS['supplier'], raw)
        missing = []
        for pic in pics:
            no_hp = pic.get('no_hp', '')
            if SupplierPIC.objects.filter(supplier_id=pk, nama=pic['nama'], no_hp=no_hp).exists():
                continue
            missing.append({**pic, 'supplier': pk})
        if missing:
            self.insert_rows(SPECS['supplier_pic'], missing)

    def ensure_customer(self, raw):
        pics = raw.get('pics', [])
        lokasi = raw.get('lokasi', [])
        pk = raw['id'].upper()
        if Customer.objects.filter(pk=pk).exists():
            self.stdout.write(f'kept customer {pk}')
        else:
            self.insert(SPECS['customer'], raw)
        missing_pics = []
        for pic in pics:
            no_hp = pic.get('no_hp', '')
            if CustomerPIC.objects.filter(customer_id=pk, nama=pic['nama'], no_hp=no_hp).exists():
                continue
            missing_pics.append({**pic, 'customer': pk})
        if missing_pics:
            self.insert_rows(SPECS['customer_pic'], missing_pics)
        missing_lokasi = []
        for row in lokasi:
            if LokasiCustomer.objects.filter(
                customer_id=pk,
                alamat_toko=row['alamat_toko'],
                alamat_kirim=row['alamat_kirim'],
                nama_pic=row['nama_pic'],
            ).exists():
                continue
            missing_lokasi.append({**row, 'customer': pk})
        if missing_lokasi:
            self.insert_rows(SPECS['customer_lokasi'], missing_lokasi)

    def ensure_konsinyasi(self):
        # KNS01 is the konsinyasi store at Toko Maju Blok B (lokasi customer of PIC Dedi).
        if KonsinyasiLokasi.objects.filter(pk='KNS01').exists():
            self.stdout.write('kept Konsinyasi Lokasi KNS01')
            return
        lokasi = LokasiCustomer.objects.filter(customer_id='CUST01', nama_pic='Dedi').first()
        if lokasi is None:
            raise CommandError('Lokasi customer Dedi for CUST01 was not created.')
        self.insert(
            SPECS['konsinyasi_lokasi'],
            {'id': 'KNS01', 'nama': 'Konsinyasi Maju Blok B', 'customer_lokasi': str(lokasi.pk)},
        )

    def ensure_stock(self):
        for barang_id, lokasi_id, qty in SAMPLE_STOCK:
            row, created = Stock.objects.get_or_create(
                barang_id=barang_id, lokasi_id=lokasi_id, defaults={'qty': qty}
            )
            label = 'created' if created else 'kept'
            self.stdout.write(f'{label} stock {barang_id} @ {lokasi_id} = {row.qty}')

    def ensure_simple(self, spec, raw):
        pk = raw['id'].upper() if spec.columns[0].kind == 'alnum_id' else raw['id']
        if spec.model.objects.filter(pk=pk).exists():
            self.stdout.write(f'kept {spec.label} {pk}')
            return
        self.insert(spec, raw)

    def insert(self, spec, raw):
        pk, errors = create_record(spec, raw)
        if errors:
            self.fail(spec.label, errors)
        self.stdout.write(self.style.SUCCESS(f'created {spec.label} {pk}'))

    def insert_rows(self, spec, rows):
        created, errors = save_rows(spec, rows)
        if errors:
            self.fail(spec.label, errors)
        self.stdout.write(self.style.SUCCESS(f'created {created} {spec.label}'))

    def fail(self, label, errors):
        lines = [f'Could not create {label}.']
        for error in errors:
            where = error.get('field') or ''
            prefix = f'{where}: ' if where else ''
            lines.append(f'{prefix}{error["message"]}')
        raise CommandError('\n'.join(lines))

    def reset(self):
        Customer.objects.filter(pk__in=[row['id'] for row in CUSTOMERS]).update(default_pic=None)
        Supplier.objects.filter(pk__in=[row['id'] for row in SUPPLIERS]).update(default_pic=None)
        sample_barang = [row['id'] for row in BARANG]
        steps = (
            ('stock', Stock.objects.filter(barang_id__in=sample_barang)),
            ('barang', Barang.objects.filter(pk__in=[row['id'] for row in BARANG])),
            ('stock lokasi', LokasiStock.objects.filter(pk__in=[row['id'] for row in LOKASI])),
            ('konsinyasi lokasi', KonsinyasiLokasi.objects.filter(pk='KNS01')),
            ('lokasi customer', LokasiCustomer.objects.filter(customer_id__in=[row['id'] for row in CUSTOMERS])),
            ('customer PIC', CustomerPIC.objects.filter(customer_id__in=[row['id'] for row in CUSTOMERS])),
            ('customer', Customer.objects.filter(pk__in=[row['id'] for row in CUSTOMERS])),
            ('supplier PIC', SupplierPIC.objects.filter(supplier_id__in=[row['id'] for row in SUPPLIERS])),
            ('supplier', Supplier.objects.filter(pk__in=[row['id'] for row in SUPPLIERS])),
            ('online store', OnlineStore.objects.filter(pk__in=[row['id'] for row in STORES])),
        )
        for label, queryset in steps:
            try:
                queryset.delete()
            except ProtectedError as exc:
                raise CommandError(
                    f'Could not reset {label} because another row still points at it.'
                ) from exc
        self.stdout.write('Removed previous sample rows.')
