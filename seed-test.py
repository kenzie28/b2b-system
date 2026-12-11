#!/usr/bin/env python3
"""Fill the local dev database with test data for every part of the system.

    ./seed-test.py    delete backend/db.sqlite3, migrate, then seed. It always starts over.
    ./dev.sh          then start the servers and sign in as 0000003

Everything goes through the same service functions the API uses, so stock logs,
work orders and states are real. Only the local SQLite database is touched.

What you get (ids are printed at the end):
- Masters: suppliers, customers with PICs and lokasi, barang, stock lokasi, online stores.
- Pembelian: a received PO, a received PO with a Penerimaan Edit, an open PO, a cancelled PO.
- Gudang: Pindah barang to RAK01, a Cetak Barcode, stock on the rak and on the lantai (GDG01),
  Barang Rusak marked and partly back on the rak, and Barang Lost from a short checkout.
- Entered orders for SO, KO and TO in every stock case: stock covers qty, stock between
  min_qty and qty, stock below min_qty, each with min_qty_ditunggu 0 and 1 (except 1 + below
  min_qty, which is Waiting by definition).
- Penjualan, one order per state: Entered, Waiting, Blocked, Picking, Ready To Send,
  In Delivery, and Closed (exact, with an agreement Delivery Edit, with Delivery Edits
  after close, with a short checkout, cancelled before delivery).
- Konsinyasi and Transfer Orders in every state; Online Orders in every state they can reach
  (Entered, Picking, Ready To Send, In Delivery, Closed: online orders never wait for stock).
- A Konsinyasi Penjualan from the KO delivered to KNS01.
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
    parser.parse_args()

    setup_django()
    from django.conf import settings
    from django.core.management import call_command

    db = settings.DATABASES['default']
    if db['ENGINE'] != 'django.db.backends.sqlite3':
        sys.exit('seed-test.py only seeds the local SQLite database.')
    db_path = Path(db['NAME'])
    # Always start over: the seed needs an empty database, and test data is never kept.
    if db_path.exists():
        print(f'==> Deleting {db_path}')
        db_path.unlink()

    print('==> Migrations')
    call_command('migrate', '--noinput', verbosity=0)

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
            # Only the Entered stock cases use it, so its computer stock stays exactly ENTERED_STOCK.
            {'id': '0001007', 'nama': 'Buku Tulis', 'satuan': 'PCS', 'supplier_default': 'SUP1',
             'barcode': '8991001007009', 'hrg_beli_terakhir': '4000', 'hrg_retail': '7000'},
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
            {'barang': '0001007', 'qty': str(self.ENTERED_STOCK), 'dpp': '40000', 'ppn': '4400'},
        ], 10)
        service.receive(received.pk, {'lines': [
            {'barang': '0001001', 'qty': '200'}, {'barang': '0001004', 'qty': '120'},
            {'barang': '0001007', 'qty': str(self.ENTERED_STOCK)},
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

        from core.gudang import writeoff

        rusak = writeoff.catat('RUSAK', [
            {'barang': '0001001', 'lokasi': 'RAK01', 'qty': '3', 'keterangan': 'Kemasan sobek'},
        ], self.user)
        writeoff.kembali('RUSAK', [
            {'barang': '0001001', 'lokasi': 'RAK01', 'qty': '1', 'keterangan': 'Sudah diperbaiki'},
        ], self.user)
        self.note('Barang Rusak', f'{rusak[0].pk}: 0001001 x3 from RAK01, 1 back on RAK01 (2 open)')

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

        # KO, TO and OO in every state they can reach (imported before 0001006 is retired).
        others = self.import_other_types()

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

        self.advance_other_types(others)
        self.entered_stock_cases()

    # Every state for KO, TO and OO. OO has no Waiting or Blocked: only customer orders wait for stock.
    STATE_ITEMS = {
        'ENTERED': ([('0001001', 3, '')], 0),
        'WAITING': ([('0001005', 4, 4)], 1),
        'BLOCKED': ([('0001006', 2, 2)], 1),
        'PICKING': ([('0001001', 2, ''), ('0001004', 1, '')], 0),
        'READY': ([('0001001', 2, '')], 0),
        'IN_DELIVERY': ([('0001004', 2, '')], 0),
        'CLOSED': ([('0001001', 5, ''), ('0001004', 3, '')], 0),
    }
    LABELS = {
        'ENTERED': 'Entered', 'WAITING': 'Waiting', 'BLOCKED': 'Blocked', 'PICKING': 'Picking',
        'READY': 'Ready To Send', 'IN_DELIVERY': 'In Delivery', 'CLOSED': 'Closed',
    }

    # Entered orders against 0001007 (computer stock ENTERED_STOCK = 10), for SO, KO and TO.
    # min_qty_ditunggu = 1 with stock below min_qty is not Entered but Waiting (seeded above).
    ENTERED_STOCK = 10
    ENTERED_CASES = (
        # (grup, min_qty_ditunggu, qty, min_qty, label)
        ('E-FULL-0', 0, 8, 5, 'stock covers qty, does not wait'),
        ('E-PART-0', 0, 15, 6, 'stock below qty but at least min_qty, does not wait'),
        ('E-LOW-0', 0, 20, 12, 'stock below min_qty, does not wait'),
        ('E-FULL-1', 1, 8, 5, 'stock covers qty, waits'),
        ('E-PART-1', 1, 15, 6, 'stock below qty but at least min_qty, waits'),
    )

    def entered_stock_cases(self):
        for code, lokasi in (('SO', self.lokasi_a), ('KO', self.lokasi_b), ('TO', self.lokasi_a)):
            rows = []
            for grup, ditunggu, qty, min_qty, _ in self.ENTERED_CASES:
                rows += [{**row, 'grup': grup} for row in self.customer_rows(grup, lokasi, [('0001007', qty, min_qty)], ditunggu)]
            created = self.import_orders(code, rows)
            for (grup, ditunggu, qty, min_qty, label), order_id in zip(self.ENTERED_CASES, created):
                self.note(f'{code} Entered, {label}', f'{order_id} (qty {qty}, min {min_qty}, stock {self.ENTERED_STOCK})')

    def import_other_types(self):
        """{(code, state): order id} for KO, TO and OO."""
        result = {}
        for code, lokasi in (('KO', self.lokasi_b), ('TO', self.lokasi_a)):
            rows = []
            for state, (items, ditunggu) in self.STATE_ITEMS.items():
                rows += self.customer_rows(state, lokasi, items, ditunggu)
            result.update({(code, state): pk for state, pk in zip(self.STATE_ITEMS, self.import_orders(code, rows))})
        day = self.today.isoformat()
        oo_states = [state for state in self.STATE_ITEMS if state not in ('WAITING', 'BLOCKED')]
        rows = []
        for number, state in enumerate(oo_states, start=1):
            store = '01' if number % 2 else '02'
            for index, (barang, qty, _) in enumerate(self.STATE_ITEMS[state][0]):
                row = {'grup': f'INV-{number}', 'tanggal': day, 'online_store': store, 'barang': barang, 'qty': qty}
                if index == 0:
                    row.update({'hrg_jual': '65000', 'diskon_nominal': '5000'})
                rows.append(row)
        result.update({('OO', state): pk for state, pk in zip(oo_states, self.import_orders('OO', rows))})
        return result

    def advance(self, order_id, state):
        """Post the steps that put a fresh order in ``state``. Returns the work order id, if any."""
        from core.sales import fulfillment

        if state in ('ENTERED', 'WAITING', 'BLOCKED'):
            return None
        wo = self.check(order_id)
        if state == 'PICKING':
            return wo
        self.checkout(wo)
        if state == 'IN_DELIVERY':
            fulfillment.post_load(wo, self.user)
        elif state == 'CLOSED':
            self.deliver(wo)
        return wo

    def advance_other_types(self, orders):
        for (code, state), order_id in orders.items():
            wo = self.advance(order_id, state)
            extra = ' (stock now at KNS01)' if (code, state) == ('KO', 'CLOSED') else ''
            self.note(f'{code} {self.LABELS[state]}{extra}', order_id + (f' (WO {wo})' if wo else ''))

    def konsinyasi_penjualan(self):
        from core.sales import konsinyasi

        first = self.today.replace(day=1)
        last_month = first.replace(year=first.year - 1, month=12) if first.month == 1 else first.replace(month=first.month - 1)
        doc = konsinyasi.create_from_form(
            {'periode': last_month.isoformat(), 'lokasi': 'KNS01'},
            [{'barang': '0001001', 'qty': '3', 'diskon_persentase': '10'}, {'barang': '0001004', 'qty': '1'}],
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
