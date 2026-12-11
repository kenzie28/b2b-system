#!/usr/bin/env python3
"""Fill the local dev database with test data for every part of the system.

    ./seed-test.py --fresh    delete backend/db.sqlite3, migrate, then seed (the usual way)
    ./seed-test.py            seed an empty database (refuses if documents already exist)
    ./dev.sh                  then start the servers and sign in as 0000003

Everything goes through the same service functions the API uses, so stock logs,
work orders and states are real. Only the local SQLite database is touched.

What you get (ids are printed at the end):
- Masters: suppliers, customers with PICs and lokasi, barang, stock lokasi, online stores.
- Pembelian: a received PO, a received PO with a Penerimaan Edit, an open PO, a cancelled PO.
- Gudang: Pindah barang to RAK01, a Cetak Barcode, stock on the rak and in the gudang.
- Penjualan, one order per state: Entered, Waiting, Blocked, Picking, Ready To Send,
  In Delivery, and Closed (exact, with an agreement Delivery Edit, with Delivery Edits
  after close, with a short checkout, cancelled before delivery).
- Konsinyasi Order delivered to KNS01, and a Konsinyasi Penjualan from it.
- Transfer and Online orders, open and closed.
- Tugas Opname for this month (Opname password: opname123).
- System Controls: three allowed employees.
"""

import argparse
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'backend'
ADMIN_ID = '0000003'
OPNAME_PASSWORD = 'opname123'


def setup_django():
    # Same as dev.sh: always the local SQLite database, never Docker's MySQL.
    for name in ('API_KEY', 'DB_ENGINE', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD'):
        os.environ.pop(name, None)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'b2b_system.settings')
    os.environ['SALES_CREATE_PURCHASE_ORDERS'] = ''
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    import django

    django.setup()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--fresh', action='store_true', help='delete the local SQLite database first')
    args = parser.parse_args()

    setup_django()
    from django.conf import settings
    from django.core.management import call_command

    db = settings.DATABASES['default']
    if db['ENGINE'] != 'django.db.backends.sqlite3':
        sys.exit('seed-test.py only seeds the local SQLite database.')
    db_path = Path(db['NAME'])
    if args.fresh and db_path.exists():
        print(f'==> Deleting {db_path}')
        db_path.unlink()

    print('==> Migrations')
    call_command('migrate', '--noinput', verbosity=0)

    from core.models import ReferenceDocument

    if ReferenceDocument.objects.exists():
        sys.exit('The database already has documents. Run ./seed-test.py --fresh to start over.')

    print('==> Masters')
    call_command('seed_test_data', stdout=io.StringIO())
    Seeder().run()


class Seeder:
    def __init__(self):
        from django.contrib.auth import get_user_model
        from django.utils import timezone

        self.today = timezone.localdate()
        self.user, _ = get_user_model().objects.get_or_create(username=ADMIN_ID, defaults={'first_name': 'Local Tester'})
        self.picker, _ = get_user_model().objects.get_or_create(username='0000011', defaults={'first_name': 'Picker Gudang'})
        self.summary = []

    def note(self, label, value):
        self.summary.append((label, value))

    def run(self):
        self.masters()
        self.pembelian()
        self.gudang()
        self.penjualan()
        self.konsinyasi_penjualan()
        self.opname()
        self.system_controls()
        self.report()

    # Masters -------------------------------------------------------------------------

    def masters(self):
        from core.models import LokasiCustomer, LokasiStock
        from core.registration.registry import SPECS
        from core.registration.services import create_record

        extra_barang = (
            {'id': '0001004', 'nama': 'Pena Biru', 'satuan': 'PCS', 'supplier_default': 'SUP1',
             'hrg_beli_terakhir': '3000', 'hrg_retail': '5000'},
            {'id': '0001005', 'nama': 'Lem Kayu', 'satuan': 'BTL', 'supplier_default': 'SUP2',
             'barcode': '8991001005005', 'hrg_beli_terakhir': '15000', 'hrg_retail': '22000'},
            {'id': '0001006', 'nama': 'Spidol Hitam', 'satuan': 'PCS', 'supplier_default': 'SUP1',
             'barcode': '8991001006002', 'hrg_beli_terakhir': '6000', 'hrg_retail': '9000'},
        )
        for raw in extra_barang:
            _, errors = create_record(SPECS['barang'], raw)
            if errors:
                raise SystemExit(f'barang {raw["id"]}: {errors}')

        # Customer lokasi ids for the CSVs, and KNS01 as the konsinyasi lokasi of Blok B.
        self.lokasi_a = LokasiCustomer.objects.get(customer_id='CUST01', nama_pic='Ani').pk
        self.lokasi_b = LokasiCustomer.objects.get(customer_id='CUST01', nama_pic='Dedi').pk
        LokasiStock.objects.filter(pk='KNS01').update(customer_lokasi_id=self.lokasi_b)
        self.note('Customer lokasi (CSV ids)', f'{self.lokasi_a} = Toko Maju Blok A, {self.lokasi_b} = Blok B (konsinyasi KNS01)')

    # Pembelian -----------------------------------------------------------------------

    def pembelian(self):
        from core.purchasing import service

        def po(supplier, lines, days_ago):
            tanggal = (self.today.toordinal() - days_ago)
            from datetime import date

            return service.create_po({'supplier': supplier, 'tanggal': date.fromordinal(tanggal).isoformat()}, lines, self.user)

        received = po('SUP1', [
            {'barang': '0001001', 'qty': '200', 'dpp': '9000000', 'ppn': '990000'},
            {'barang': '0001004', 'qty': '120', 'dpp': '360000', 'ppn': '39600'},
        ], 10)
        service.receive(received.pk, {'lines': [
            {'barang': '0001001', 'qty': '200'}, {'barang': '0001004', 'qty': '120'},
        ]}, self.user)

        corrected = po('SUP2', [{'barang': '0001002', 'qty': '50', 'dpp': '4250000', 'ppn': '467500'}], 8)
        service.receive(corrected.pk, {'lines': [{'barang': '0001002', 'qty': '50'}]}, self.user)
        edit, _ = service.correct(corrected.pk, {
            'keterangan': 'BARANG_RUSAK', 'tanggal_edit': '',
            'lines': [{'barang': '0001002', 'qty_delta': '-2'}],
        }, self.user)

        open_po = po('SUP1', [{'barang': '0001001', 'qty': '50', 'dpp': '', 'ppn': ''}], 2)
        cancelled = po('SUP2', [{'barang': '0001005', 'qty': '10', 'dpp': '', 'ppn': ''}], 3)
        service.cancel_po(cancelled.pk, self.user)

        self.note('PO received', received.pk)
        self.note('PO received + Penerimaan Edit', f'{corrected.pk} (edit {edit.pk})')
        self.note('PO open', open_po.pk)
        self.note('PO cancelled', cancelled.pk)

    # Gudang --------------------------------------------------------------------------

    def gudang(self):
        from core.gudang import service

        service.pindah([
            {'barang': '0001001', 'dari': 'GDG01', 'ke': 'RAK01', 'qty': '40'},
            {'barang': '0001004', 'dari': 'GDG01', 'ke': 'RAK01', 'qty': '30'},
        ], self.user)
        barang = service.cetak_barcode('0001004', {'otomatis': True}, self.user)
        self.note('Pindah barang', '0001001 x40 and 0001004 x30, GDG01 to RAK01')
        self.note('Cetak Barcode', f'0001004 got {barang.barcode}')

    # Penjualan -----------------------------------------------------------------------

    def import_orders(self, code, rows):
        from core.sales.csv_import import confirm_orders, order_file_spec

        columns = list(order_file_spec(code).columns)
        lines = [','.join(columns)] + [','.join(str(row.get(name, '')) for name in columns) for row in rows]
        created, failure = confirm_orders(code, '\n'.join(lines) + '\n', self.user)
        if failure:
            raise SystemExit(f'{code} CSV: {failure}')
        return created

    def customer_rows(self, grup, lokasi, items, ditunggu=0):
        return [
            {'grup': grup, 'tanggal': self.today.isoformat(), 'customer_lokasi': lokasi,
             'jenis_alamat': 'ALAMAT_KIRIM', 'min_qty_ditunggu': ditunggu,
             'barang': barang, 'qty': qty, 'min_qty': min_qty}
            for barang, qty, min_qty in items
        ]

    def check(self, order_id):
        from core.sales import reserve

        _, result = reserve.post_stock_check(order_id, self.user)
        return result['work_order']

    def claims(self, wo):
        from core.sales import fulfillment

        return fulfillment.work_order_detail(wo)['claims']

    def checkout(self, wo, short=None):
        """Pack every claim in full, or ``short`` {barang: qty found}."""
        from core.sales import fulfillment

        short = dict(short or {})
        entries = {}
        for claim in self.claims(wo):
            want = claim['qty_sisa']
            if claim['barang'] in short:
                want = min(want, short[claim['barang']])
                short[claim['barang']] -= want
            entries[claim['id']] = want
        fulfillment.post_checkout(wo, self.picker, 'PCK01', entries)

    def deliver(self, wo, agreed=None, alasan=None):
        from core.sales import fulfillment

        fulfillment.post_load(wo, self.user)
        detail = fulfillment.work_order_detail(wo)
        entries = {line['barang']: line['qty_ketemu'] for line in detail['lines'] if line['qty_ketemu'] > 0}
        entries.update(agreed or {})
        fulfillment.post_agreement(wo, self.user, entries, alasan, self.today.isoformat())

    def penjualan(self):
        from core.models import Barang
        from core.sales import fulfillment

        a, b = self.lokasi_a, self.lokasi_b
        so = self.import_orders('SO', [
            *self.customer_rows('ENTERED', a, [('0001001', 5, ''), ('0001004', 2, '')]),
            *self.customer_rows('WAITING', a, [('0001005', 10, 10)], ditunggu=1),
            *self.customer_rows('BLOCKED', a, [('0001006', 5, 5)], ditunggu=1),
            *self.customer_rows('PICKING', a, [('0001001', 8, ''), ('0001004', 4, '')]),
            *self.customer_rows('READY', a, [('0001001', 6, '')]),
            *self.customer_rows('DELIVERY', a, [('0001002', 5, '')]),
            *self.customer_rows('EXACT', a, [('0001001', 10, ''), ('0001004', 5, '')]),
            *self.customer_rows('AGREE_DE', a, [('0001001', 6, ''), ('0001004', 3, '')]),
            *self.customer_rows('LATER_DE', a, [('0001002', 8, '')]),
            *self.customer_rows('SHORT', a, [('0001004', 5, '')]),
            *self.customer_rows('CANCELLED', a, [('0001001', 2, '')]),
        ])
        so = dict(zip(['ENTERED', 'WAITING', 'BLOCKED', 'PICKING', 'READY', 'DELIVERY', 'EXACT', 'AGREE_DE',
                       'LATER_DE', 'SHORT', 'CANCELLED'], so))

        # Blocked: the barang is short and can no longer be bought.
        Barang.objects.filter(pk='0001006').update(aktif=False)

        wo = {name: self.check(so[name]) for name in ('PICKING', 'READY', 'DELIVERY', 'EXACT', 'AGREE_DE', 'LATER_DE', 'SHORT', 'CANCELLED')}
        self.checkout(wo['READY'])
        self.checkout(wo['DELIVERY'])
        fulfillment.post_load(wo['DELIVERY'], self.user)

        self.checkout(wo['EXACT'])
        self.deliver(wo['EXACT'])

        self.checkout(wo['AGREE_DE'])
        self.deliver(wo['AGREE_DE'], {'0001001': 5}, 'SALAH_KIRIM')

        self.checkout(wo['LATER_DE'])
        self.deliver(wo['LATER_DE'])
        de1 = fulfillment.post_delivery_edit(wo['LATER_DE'], self.user, {'0001002': '6'}, 'BARANG_RUSAK', self.today.isoformat())
        de2 = fulfillment.post_delivery_edit(wo['LATER_DE'], self.user, {'0001002': '7'}, 'SALAH_KIRIM', self.today.isoformat())

        self.checkout(wo['SHORT'], short={'0001004': 3})
        self.deliver(wo['SHORT'])

        fulfillment.post_cancel(wo['CANCELLED'], self.user, {claim['id']: claim['qty_sisa'] for claim in self.claims(wo['CANCELLED'])})

        labels = {
            'ENTERED': 'SO Entered', 'WAITING': 'SO Waiting', 'BLOCKED': 'SO Blocked', 'PICKING': 'SO Picking',
            'READY': 'SO Ready To Send', 'DELIVERY': 'SO In Delivery', 'EXACT': 'SO Closed, exact',
            'AGREE_DE': 'SO Closed, Delivery Edit at agreement', 'SHORT': 'SO Closed, short checkout',
            'CANCELLED': 'SO Closed, cancelled (no Delivery Edit offered)',
        }
        for name, label in labels.items():
            self.note(label, so[name] + (f' (WO {wo[name]})' if name in wo else ''))
        self.note('SO Closed, 2 Delivery Edits after close', f'{so["LATER_DE"]} (WO {wo["LATER_DE"]}; {de1["delivery_edit"]}, {de2["delivery_edit"]})')

        # Konsinyasi Order: delivered to KNS01, and one still picking.
        ko = self.import_orders('KO', [
            *self.customer_rows('DONE', b, [('0001001', 20, ''), ('0001004', 10, '')]),
            *self.customer_rows('OPEN', b, [('0001002', 3, '')]),
        ])
        ko_wo = self.check(ko[0])
        self.checkout(ko_wo)
        self.deliver(ko_wo)
        self.check(ko[1])
        self.note('KO Closed (stock now at KNS01)', ko[0])
        self.note('KO Picking', ko[1])

        # Transfer Order.
        to = self.import_orders('TO', [
            *self.customer_rows('DONE', a, [('0001001', 4, '')]),
            *self.customer_rows('OPEN', a, [('0001004', 2, '')]),
        ])
        to_wo = self.check(to[0])
        self.checkout(to_wo)
        self.deliver(to_wo)
        self.note('TO Closed', to[0])
        self.note('TO Entered', to[1])

        # Online Order.
        day = self.today.isoformat()
        oo = self.import_orders('OO', [
            {'grup': 'INV-1', 'tanggal': day, 'online_store': '01', 'barang': '0001001', 'qty': 1, 'hrg_jual': '65000', 'diskon_nominal': '5000'},
            {'grup': 'INV-1', 'tanggal': day, 'online_store': '01', 'barang': '0001004', 'qty': 2},
            {'grup': 'INV-2', 'tanggal': day, 'online_store': '02', 'barang': '0001002', 'qty': 1},
            {'grup': 'INV-3', 'tanggal': day, 'online_store': '02', 'barang': '0001001', 'qty': 3},
        ])
        oo_closed = self.check(oo[0])
        self.checkout(oo_closed)
        self.deliver(oo_closed)
        self.checkout(self.check(oo[1]))
        self.note('OO Closed', oo[0])
        self.note('OO Ready To Send', oo[1])
        self.note('OO Entered', oo[2])

    def konsinyasi_penjualan(self):
        from core.sales import konsinyasi

        first = self.today.replace(day=1)
        last_month = first.replace(year=first.year - 1, month=12) if first.month == 1 else first.replace(month=first.month - 1)
        doc = konsinyasi.create_from_form(
            {'periode': last_month.isoformat(), 'lokasi': 'KNS01'},
            [{'barang': '0001001', 'qty': '7', 'diskon_persentase': '10'}, {'barang': '0001004', 'qty': '4'}],
            self.user,
        )
        self.note('Konsinyasi Penjualan', f'{doc} (periode {last_month:%Y-%m}; this month is still open)')

    # Opname and System Controls --------------------------------------------------------

    def opname(self):
        from core.opname import service

        service.set_password(OPNAME_PASSWORD)
        periode = service.current_periode()
        service.save_tugas(periode, [
            {'lokasi': 'GDG01', 'karyawan_id': '0000011'},
            {'lokasi': 'RAK01', 'karyawan_id': '0000012'},
        ], self.user)
        self.note('Opname password', OPNAME_PASSWORD)
        self.note('Tugas Opname', f'{periode:%Y-%m}: GDG01 to 0000011, RAK01 to 0000012')

    def system_controls(self):
        from core.models import AksesB2B

        for karyawan_id, keterangan in (('0000011', 'Picker gudang'), ('0000012', 'Admin gudang'), ('0000013', 'Admin penjualan')):
            AksesB2B.objects.get_or_create(karyawan_id=karyawan_id, defaults={'keterangan': keterangan, 'ditambah_oleh': self.user})
        self.note('System Controls allowed', '0000011, 0000012, 0000013 (plus 0000003, the system admin)')

    def report(self):
        width = max(len(label) for label, _ in self.summary)
        print('==> Test data is ready')
        for label, value in self.summary:
            print(f'  {label.ljust(width)}  {value}')
        print('Start the servers with ./dev.sh and sign in as 0000003 (any password with the local stand-in).')


if __name__ == '__main__':
    main()
