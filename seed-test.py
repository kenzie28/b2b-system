#!/usr/bin/env python3
"""Fill the local dev database with test data for every part of the system.

    ./seed-test.py                   delete backend/db.sqlite3, migrate, then seed. It always starts over.
    ./seed-test.py --csv-rows 50     ... and make each sample order CSV 50 rows (default 20; 0 = none)
    ./seed-test.py --lines-per-order 4   ... with up to 4 barang lines per order (default 3)
    ./dev.sh                         then start the servers and sign in as 0000003

Everything goes through the same service functions the API uses, so stock logs,
work orders and states are real. Only the local SQLite database is touched.

What you get (ids are printed at the end):
- Masters: suppliers, customers with PICs and lokasi, barang, stock lokasi, konsinyasi lokasi KNS01, online stores.
- Pembelian: a received PO, a received PO with a Penerimaan Edit, an open PO, a cancelled PO.
- Gudang: Pindah barang to RAK01, a Cetak Barcode, stock on the rak and on the lantai (GDG01),
  Barang Rusak marked and partly back on the rak, and Barang Hilang from a short checkout.
- Denah Gudang: two blok, Lantai 1 (L-shaped, RAK01-RAK03 placed, five rak drawn but not linked yet)
  and Lantai 2 (another shape, RAK04 and two unlinked rak); RAK05 is not on the plan.
- Allocation cases for SO, KO and TO, each with an Order Ditolak: a line below min_qty_diminta
  (DI_BAWAH_MIN_QTY), stock short of qty_diminta (STOCK_KURANG), no stock at all so every line is
  rejected and the order is Closed with no work order (STOCK_KOSONG), min_qty_ditunggu met, and
  min_qty_ditunggu not met (PENDING).
- Penjualan, one order per state: Pending, Batal, Proses Gudang, Ready To Send, In Delivery,
  and Closed (exact, with an agreement Delivery Edit, with Delivery Edits after close, with a
  short checkout, nothing found at checkout), and a Pending order that holds stock (Reserve
  stock: no work order until it is allocated).
- Konsinyasi and Transfer Orders in every state; Online Orders in every state they can reach
  (Proses Gudang, Ready To Send, In Delivery, Closed: online orders never wait for stock).
- An open PO for 0001005: receive it to release the PENDING orders.
- Saran Purchase Order: one per Order Ditolak line; the SO ones on 0001007 fulfilled (a received restock
  PO), the KO ones on 0001007 dalam proses on an open PO, one dismissed, the rest pending. The seed user is on the System Controls dismiss list.
- A Konsinyasi Penjualan from the KO delivered to KNS01.
- Retur: Sales Retur in every state (Diajukan, Sedang Dihitung by 0000011, Selesai with a short count,
  Batal), an Online Retur and a Transfer Retur Selesai (Nota Retur on the SR / OR), a Konsinyasi
  Retur Diajukan from KNS01 (count it on the warehouse app, Retur), and a Retur Pembelian to SUP2.
- Tugas Opname for this month (Opname password: opname123).
- System Controls: three allowed employees.
- Sample upload files in the repo root, made against this data and checked with the upload preview:
  sample-so.csv, sample-ko.csv, sample-to.csv, sample-oo.csv (Penjualan → New … → Upload CSV). The
  summary says which customer lokasi and jenis alamat to pick in the upload window for each.
  Each mixes orders that allocate in full, orders with a rejected line (Order Ditolak), and, except
  OO, Pending orders. Their stock is budgeted together, so they also work uploaded one after another
  in that order.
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
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    import django

    django.setup()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--csv-rows', type=int, default=20, metavar='N',
                        help='data rows in each sample order CSV (default 20; 0 = do not write them)')
    parser.add_argument('--lines-per-order', type=int, default=3, metavar='N',
                        help='barang lines per order in the sample CSVs, at most (default 3)')
    args = parser.parse_args()
    if args.csv_rows < 0 or args.lines_per_order < 1:
        parser.error('--csv-rows must be 0 or more and --lines-per-order 1 or more.')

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
    seeder = Seeder()
    seeder.run()
    if args.csv_rows:
        OrderCsvWriter(seeder, args.csv_rows, args.lines_per_order).write()
    seeder.report()


class Seeder:
    def __init__(self):
        from django.contrib.auth import get_user_model
        from django.utils import timezone

        self.today = timezone.localdate()
        self.user, _ = get_user_model().objects.get_or_create(username=ADMIN_ID, defaults={'first_name': 'Local Tester'})
        self.picker, _ = get_user_model().objects.get_or_create(username='0000011', defaults={'first_name': 'Picker Gudang'})
        self.picker_2, _ = get_user_model().objects.get_or_create(username='0000012', defaults={'first_name': 'Admin Gudang'})
        self.summary = []

    def note(self, label, value):
        self.summary.append((label, value))

    def run(self):
        self.masters()
        self.pembelian()
        self.gudang()
        self.penjualan()
        self.konsinyasi_penjualan()
        self.retur()
        self.opname()
        self.system_controls()

    # Masters -------------------------------------------------------------------------

    def masters(self):
        from core.models import LokasiCustomer
        from core.registration.registry import SPECS
        from core.registration.records import create_record

        extra_barang = (
            {'id': '0001004', 'nama': 'Pena Biru', 'satuan': 'PCS', 'supplier_default': 'SUP1',
             'hrg_beli_terakhir': '3000', 'hrg_retail': '5000'},
            {'id': '0001005', 'nama': 'Lem Kayu', 'satuan': 'BTL', 'supplier_default': 'SUP2',
             'barcode': '8991001005005', 'hrg_beli_terakhir': '15000', 'hrg_retail': '22000'},
            {'id': '0001006', 'nama': 'Spidol Hitam', 'satuan': 'PCS', 'supplier_default': 'SUP1',
             'barcode': '8991001006002', 'hrg_beli_terakhir': '6000', 'hrg_retail': '9000'},
            # Only the allocation cases use it: each order type starts them with ALLOC_STOCK on hand.
            {'id': '0001007', 'nama': 'Buku Tulis', 'satuan': 'PCS', 'supplier_default': 'SUP1',
             'barcode': '8991001007009', 'hrg_beli_terakhir': '4000', 'hrg_retail': '7000'},
        )
        for raw in extra_barang:
            _, errors = create_record(SPECS['barang'], raw)
            if errors:
                raise SystemExit(f'barang {raw["id"]}: {errors}')

        # Customer lokasi ids for the CSVs. The seed command made KNS01 the konsinyasi lokasi of Blok B.
        self.lokasi_a = LokasiCustomer.objects.get(customer_id='CUST01', nama_pic='Ani').pk
        self.lokasi_b = LokasiCustomer.objects.get(customer_id='CUST01', nama_pic='Dedi').pk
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
            {'barang': '0001007', 'qty': str(self.ALLOC_STOCK), 'dpp': '40000', 'ppn': '4400'},
        ], 10)
        service.receive(received.pk, {'lines': [
            {'barang': '0001001', 'qty': '200'}, {'barang': '0001004', 'qty': '120'},
            {'barang': '0001007', 'qty': str(self.ALLOC_STOCK)},
        ]}, self.user)

        corrected = po('SUP2', [{'barang': '0001002', 'qty': '50', 'dpp': '4250000', 'ppn': '467500'}], 8)
        service.receive(corrected.pk, {'lines': [{'barang': '0001002', 'qty': '50'}]}, self.user)
        edit, _ = service.correct(corrected.pk, {
            'keterangan': 'BARANG_RUSAK', 'tanggal_edit': '',
            'lines': [{'barang': '0001002', 'qty_delta': '-2'}],
        }, self.user)

        open_po = po('SUP1', [{'barang': '0001001', 'qty': '50', 'dpp': '', 'ppn': ''}], 2)
        self.release_po = po('SUP2', [{'barang': '0001005', 'qty': '20', 'dpp': '', 'ppn': ''}], 1)
        cancelled = po('SUP2', [{'barang': '0001005', 'qty': '10', 'dpp': '', 'ppn': ''}], 3)
        service.cancel_po(cancelled.pk, self.user)

        self.note('PO received', received.pk)
        self.note('PO received + Penerimaan Edit', f'{corrected.pk} (edit {edit.pk})')
        self.note('PO open', open_po.pk)
        self.note('PO open, 0001005 x20', f'{self.release_po.pk} (receive it to release the PENDING orders)')
        self.note('PO cancelled', cancelled.pk)

    # Gudang --------------------------------------------------------------------------

    def gudang(self):
        from core.gudang import barcode, service

        service.pindah([
            {'barang': '0001001', 'dari': 'GDG01', 'ke': 'RAK01', 'qty': '40'},
            {'barang': '0001004', 'dari': 'GDG01', 'ke': 'RAK01', 'qty': '30'},
        ], self.user)
        barang = barcode.cetak_barcode('0001004', {'otomatis': True}, self.user)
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
        self.denah()

    def denah(self):
        from core.gudang import denah
        from core.registration.registry import SPECS
        from core.registration.records import create_record

        for pk, nama in (('RAK03', 'Rak A3'), ('RAK04', 'Rak B1'), ('RAK05', 'Rak C1')):
            _, errors = create_record(SPECS['lokasi_stock'], {'id': pk, 'nama': nama, 'tipe': 'RAK'})
            if errors:
                raise SystemExit(f'lokasi {pk}: {errors}')

        def rak(x, y, lokasi=None, label='', panjang=200, lebar=60, rotasi=0):
            return {'x': x, 'y': y, 'lokasi': lokasi, 'label': label, 'panjang': panjang, 'lebar': lebar, 'rotasi': rotasi}

        # Two blok (floors) with different shapes, in centimetres seen from above. Row A faces down
        # onto the aisle, row B (turned 180) faces up.
        lantai1 = denah.buat_blok({'nama': 'Lantai 1'})['blok']['id']
        denah.simpan(lantai1, {
            'versi': 0,
            'outline': [[0, 0], [3000, 0], [3000, 1200], [2000, 1200], [2000, 2000], [0, 2000]],
            'rak': [
                rak(300, 130, 'RAK01'), rak(500, 130, 'RAK02'), rak(700, 130, 'RAK03'), rak(900, 130, label='A4'),
                rak(300, 470, label='B1', rotasi=180), rak(500, 470, label='B2', rotasi=180),
                rak(700, 470, label='B3', rotasi=180),
                rak(2860, 600, label='C1', panjang=400, lebar=80, rotasi=90),
            ],
        }, self.user)
        lantai2 = denah.buat_blok({'nama': 'Lantai 2'})['blok']['id']
        denah.simpan(lantai2, {
            'versi': 0,
            'outline': [[0, 0], [3000, 0], [3000, 1600], [1200, 1600], [1200, 1300], [0, 1300]],
            'rak': [rak(300, 130, 'RAK04'), rak(500, 130, label='D2'), rak(700, 130, label='D3')],
        }, self.user)
        self.note('Denah Gudang', 'Lantai 1 (L-shaped, RAK01-RAK03 + 5 rak not tied) and Lantai 2 (RAK04 + 2 not tied); RAK05 not on the plan')

    # Penjualan -----------------------------------------------------------------------

    def import_orders(self, code, rows):
        from core.sales.csv_import import confirm_orders, order_file_spec

        # customer_lokasi and jenis_alamat are picked once per upload, not in the file: one upload per run
        # of rows that share them, in order.
        columns = list(order_file_spec(code).columns)
        created, runs = [], []
        for row in rows:
            pick = {name: str(row.get(name, '')) for name in ('customer_lokasi', 'jenis_alamat')}
            if runs and runs[-1][0] == pick:
                runs[-1][1].append(row)
            else:
                runs.append((pick, [row]))
        for pick, members in runs:
            lines = [','.join(columns)] + [','.join(str(row.get(name, '')) for name in columns) for row in members]
            result, failure = confirm_orders(code, '\n'.join(lines) + '\n', self.user, pick)
            if failure:
                raise SystemExit(f'{code} CSV: {failure}')
            created += result['created']
        return created

    def customer_rows(self, grup, lokasi, items, ditunggu=0):
        return [
            {'grup': grup, 'tanggal': self.today.isoformat(), 'customer_lokasi': lokasi,
             'jenis_alamat': 'ALAMAT_KIRIM', 'min_qty_ditunggu': ditunggu,
             'barang': barang, 'qty_diminta': qty, 'min_qty_diminta': min_qty}
            for barang, qty, min_qty in items
        ]

    def work_order(self, order_id):
        """The work order the allocation wrote at import, or None."""
        from core.sales.orders import work_order_for

        work_order = work_order_for(order_id)
        return work_order.pk if work_order else None

    def take(self, wo, picker):
        """``picker`` takes this work order, as if it were the oldest one when they pressed Terima."""
        from django.utils import timezone

        from core.models import WorkOrder

        WorkOrder.objects.filter(pk=wo, picker__isnull=True).update(picker=picker, diterima=timezone.now())

    def checkout(self, wo, short=None, cek=True):
        """The picker takes the work order and finishes it: every item in full, or ``short`` {barang: qty found}.
        Then (``cek``) a checker counts it."""
        from core.sales import picking

        self.take(wo, self.picker)
        short = dict(short or {})
        items = []
        for item in picking.current(self.picker)['work_order']['items']:
            want = item['qty']
            if item['barang'] in short:
                want = min(want, short[item['barang']])
                short[item['barang']] -= want
            items.append({'id': item['id'], 'qty': want})
        picking.selesai(self.picker, wo, 'PCK01', items)
        if cek:
            self.check(wo)

    def check(self, wo):
        """0000012 takes the picked work order (as if it were the oldest at Check Work Order) and counts
        exactly what the picker brought, accepting any shortfall (Barang Tidak Ketemu). Makes the Surat Jalan."""
        from django.utils import timezone

        from core.models import WorkOrder, WorkOrderDetail
        from core.sales import checking

        lines = WorkOrderDetail.objects.filter(work_order_id=wo)
        if not lines.filter(qty_dipick__gt=0).exists():
            return  # nothing was picked: closed, nothing to check
        WorkOrder.objects.filter(pk=wo, checker__isnull=True).update(checker=self.picker_2, checker_diterima=timezone.now())
        counts = [{'barang': barang, 'qty': qty} for barang, qty in lines.values_list('barang_id', 'qty_dipick')]
        checking.selesai(self.picker_2, wo, counts, terima_selisih=True)

    def deliver(self, wo, agreed=None, alasan=None):
        from core.sales import fulfillment

        fulfillment.post_load(wo, self.user)
        detail = fulfillment.work_order_detail(wo)
        entries = {line['barang']: line['qty_ketemu'] for line in detail['lines'] if line['qty_ketemu'] > 0}
        entries.update(agreed or {})
        fulfillment.post_agreement(wo, self.user, entries, alasan, self.today.isoformat())

    def penjualan(self):
        from core.sales import fulfillment, reserve

        a = self.lokasi_a
        names = ['PROSES_GUDANG', 'READY', 'DELIVERY', 'EXACT', 'AGREE_DE', 'LATER_DE', 'SHORT', 'NOTHING',
                 'CHECKER', 'PENDING', 'BATAL', 'HELD']
        so = self.import_orders('SO', [
            *self.customer_rows('PROSES_GUDANG', a, [('0001001', 8, ''), ('0001004', 4, '')]),
            *self.customer_rows('READY', a, [('0001001', 6, '')]),
            *self.customer_rows('DELIVERY', a, [('0001002', 5, '')]),
            *self.customer_rows('EXACT', a, [('0001001', 10, ''), ('0001004', 5, '')]),
            *self.customer_rows('AGREE_DE', a, [('0001001', 6, ''), ('0001004', 3, '')]),
            *self.customer_rows('LATER_DE', a, [('0001002', 8, '')]),
            *self.customer_rows('SHORT', a, [('0001004', 5, '')]),
            *self.customer_rows('NOTHING', a, [('0001001', 2, '')]),
            *self.customer_rows('CHECKER', a, [('0001002', 2, '')]),
            # 0001005 has no stock: these wait for the open PO.
            *self.customer_rows('PENDING', a, [('0001005', 10, 10)], ditunggu=1),
            *self.customer_rows('BATAL', a, [('0001005', 3, 3)], ditunggu=1),
            # Far more than there is: it waits, and at the end holds what is left (Reserve stock).
            *self.customer_rows('HELD', a, [('0001001', 200, 200), ('0001005', 5, 5)], ditunggu=1),
        ])
        so = dict(zip(names, so))
        self.so = so
        reserve.cancel_order(so['BATAL'], self.user)

        # KO, TO and OO in every state they can reach.
        others = self.import_other_types()
        self.others = others

        wo = {name: self.work_order(so[name]) for name in names[:9]}
        # Being picked on the warehouse app by 0000012; the other Proses Gudang work orders wait
        # for Terima Work Order.
        self.take(wo['PROSES_GUDANG'], self.picker_2)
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

        self.checkout(wo['NOTHING'], short={'0001001': 0})

        # Picked by 0000011 and waiting on the checker area for Check Work Order.
        self.checkout(wo['CHECKER'], cek=False)

        labels = {
            'PENDING': 'SO Pending', 'BATAL': 'SO Batal', 'PROSES_GUDANG': 'SO Proses Gudang, being picked by 0000012',
            'READY': 'SO Ready To Send', 'DELIVERY': 'SO In Delivery', 'EXACT': 'SO Closed, exact',
            'AGREE_DE': 'SO Closed, Delivery Edit at agreement', 'SHORT': 'SO Closed, picker found less',
            'NOTHING': 'SO Closed, picker found nothing (no Delivery Edit offered)',
            'CHECKER': 'SO Proses Checker, picked by 0000011, waiting for Check Work Order',
        }
        for name, label in labels.items():
            self.note(label, so[name] + (f' (WO {wo[name]})' if wo.get(name) else ''))
        self.note('SO Closed, 2 Delivery Edits after close', f'{so["LATER_DE"]} (WO {wo["LATER_DE"]}; {de1["delivery_edit"]}, {de2["delivery_edit"]})')

        self.advance_other_types(others)
        self.allocation_cases()

        # Last, so it holds only what nothing else needs: 0001001 left on the gudang. 0001005 has none.
        held = reserve.post_reserve([so['HELD']], self.user)['orders'][0]
        self.note('SO Pending, holds stock', f'{so["HELD"]} ({held["reserved"]} held, no work order yet)')

    # Every state for KO, TO and OO. OO has no Pending or Batal: only customer orders wait for stock.
    STATE_ITEMS = {
        'PENDING': ([('0001005', 4, 4)], 1),
        'BATAL': ([('0001005', 2, 2)], 1),
        'PROSES_GUDANG': ([('0001001', 2, ''), ('0001004', 1, '')], 0),
        'READY': ([('0001001', 2, '')], 0),
        'IN_DELIVERY': ([('0001004', 2, '')], 0),
        'CLOSED': ([('0001001', 5, ''), ('0001004', 3, '')], 0),
    }
    LABELS = {
        'PENDING': 'Pending', 'BATAL': 'Batal', 'PROSES_GUDANG': 'Proses Gudang',
        'READY': 'Ready To Send', 'IN_DELIVERY': 'In Delivery', 'CLOSED': 'Closed',
    }

    # Allocation cases against 0001007, which has ALLOC_STOCK on hand when each type's file is confirmed.
    # The orders in one file draw it down in file order.
    ALLOC_STOCK = 10
    ALLOC_CASES = (
        # (grup, min_qty_ditunggu, [(barang, qty_diminta, min_qty_diminta)], label)
        ('A-DI-BAWAH-MIN', 0, [('0001007', 20, 12), ('0001001', 2, '')],
         'Order Ditolak DI_BAWAH_MIN_QTY (stock 10 < min 12), other line allocated'),
        ('A-KURANG', 0, [('0001007', 15, 6)], 'Order Ditolak STOCK_KURANG (10 of 15 allocated)'),
        ('A-KOSONG', 0, [('0001007', 3, '')], 'Order Ditolak STOCK_KOSONG, every line rejected: Closed, no WO'),
        ('A-DITUNGGU', 1, [('0001001', 4, 2)], 'min_qty_ditunggu, every min met: allocated'),
        ('A-PENDING', 1, [('0001006', 5, 5)], 'min_qty_ditunggu, below min: Pending'),
    )

    def restock_alloc(self, code):
        """Receive ALLOC_STOCK more of 0001007, which the previous type's cases used up. The first restock
        is made from the SO cases' Saran Purchase Order, so receiving it makes them Fulfilled."""
        from core.models import SaranPurchaseOrder
        from core.purchasing import service

        saran_ids = list(SaranPurchaseOrder.objects.filter(
            barang_id='0001007', status='PENDING', order_ditolak_detail__order_ditolak__order__document_type='SO',
        ).values_list('pk', flat=True)) if code == 'KO' else []
        po = service.create_po({'supplier': 'SUP1', 'tanggal': self.today.isoformat(), 'saran': saran_ids}, [
            {'barang': '0001007', 'qty': str(self.ALLOC_STOCK), 'dpp': '40000', 'ppn': '4400'},
        ], self.user)
        service.receive(po.pk, {'lines': [{'barang': '0001007', 'qty': str(self.ALLOC_STOCK)}]}, self.user)

    def allocation_cases(self):
        from core.sales.ditolak import for_order

        for index, (code, lokasi) in enumerate((('SO', self.lokasi_a), ('KO', self.lokasi_b), ('TO', self.lokasi_a))):
            if index:
                self.restock_alloc(code)
            rows = []
            for grup, ditunggu, items, _ in self.ALLOC_CASES:
                rows += self.customer_rows(grup, lokasi, items, ditunggu)
            created = self.import_orders(code, rows)
            for (grup, _, _, label), order_id in zip(self.ALLOC_CASES, created):
                od = for_order(order_id)
                self.note(f'{code} {label}', order_id + (f' ({od})' if od else ''))
        self.po_from_saran()

    def po_from_saran(self):
        """Every Order Ditolak line wrote a Saran Purchase Order. The SO ones on 0001007 were Fulfilled by a restock;
        turn the KO ones on 0001007 into an open PO (Dalam Proses); dismiss one; the rest stay Pending."""
        from core.models import SaranPurchaseOrder
        from core.purchasing import service

        used = list(SaranPurchaseOrder.objects.filter(
            barang_id='0001007', status='PENDING', order_ditolak_detail__order_ditolak__order__document_type='KO',
        ).order_by('pk'))
        po = service.create_po(
            {'supplier': 'SUP1', 'tanggal': self.today.isoformat(), 'saran': [row.pk for row in used]},
            [{'barang': '0001007', 'qty': str(sum(row.qty for row in used)), 'dpp': '', 'ppn': ''}],
            self.user,
        )
        # Dismissing is limited to the System Controls list: put the seed user on it, dismiss one.
        from core.models import SaranDismissAkses
        from core.purchasing import saran

        SaranDismissAkses.objects.get_or_create(
            karyawan_id=self.user.username, defaults={'keterangan': 'Purchasing (seed)', 'ditambah_oleh': self.user},
        )
        dismissed = SaranPurchaseOrder.objects.filter(status='PENDING').order_by('pk').first()
        saran.dismiss([dismissed.pk], 'Barang tidak dijual lagi (seed)', self.user)
        counts = saran.counts()
        self.note(
            'Saran Purchase Order',
            f"{counts['FULFILLED']} fulfilled (0001007 SO cases, restock received), {counts['DALAM_PROSES']} dalam proses "
            f"on {po.pk} (0001007 KO cases), {counts['DISMISSED']} dismissed, "
            f"{counts['PENDING']} pending; {self.user.username} may dismiss",
        )

    def import_other_types(self):
        """{(code, state): order id} for KO, TO and OO."""
        from core.sales import reserve

        result = {}
        for code, lokasi in (('KO', self.lokasi_b), ('TO', self.lokasi_a)):
            rows = []
            for state, (items, ditunggu) in self.STATE_ITEMS.items():
                rows += self.customer_rows(state, lokasi, items, ditunggu)
            result.update({(code, state): pk for state, pk in zip(self.STATE_ITEMS, self.import_orders(code, rows))})
            reserve.cancel_order(result[(code, 'BATAL')], self.user)
        day = self.today.isoformat()
        oo_states = [state for state in self.STATE_ITEMS if state not in ('PENDING', 'BATAL')]
        rows = []
        for number, state in enumerate(oo_states, start=1):
            store = '01' if number % 2 else '02'
            for index, (barang, qty, _) in enumerate(self.STATE_ITEMS[state][0]):
                row = {'grup': f'INV-{number}', 'tanggal': day, 'online_store': store, 'barang': barang, 'qty_diminta': qty}
                if index == 0:
                    row.update({'hrg_jual': '65000', 'diskon_nominal': '5000'})
                rows.append(row)
        result.update({('OO', state): pk for state, pk in zip(oo_states, self.import_orders('OO', rows))})
        return result

    def advance(self, order_id, state):
        """Post the steps that put a freshly allocated order in ``state``. Returns the work order id, if any."""
        from core.sales import fulfillment

        wo = self.work_order(order_id)
        if state in ('PENDING', 'BATAL', 'PROSES_GUDANG'):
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
            extra = ' (stock now in KonsinyasiStock of KNS01)' if (code, state) == ('KO', 'CLOSED') else ''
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

    # Retur ---------------------------------------------------------------------------------

    def retur(self):
        """Each customer retur type and the Retur Pembelian. Counts go through the warehouse count service."""
        from core.retur import counting, customer, pembelian

        day = self.today.isoformat()

        def enter(code, sumber, lines, alasan='SALAH_KIRIM'):
            header = {'sumber': str(sumber), 'tanggal': day, 'alasan': alasan, 'keterangan': 'Seed'}
            return customer.create(code, header, [{'barang': b, 'qty': str(q)} for b, q in lines], self.user)

        def count(doc, worker, counts, terima_selisih=False):
            counting.terima(worker, doc)
            counting.selesai(worker, doc, [{'barang': b, 'qty': q} for b, q in counts], terima_selisih)

        so = self.so
        selesai = enter('SR', so['EXACT'], [('0001001', 2), ('0001004', 3)])
        count(selesai, self.picker_2, [('0001001', 2), ('0001004', 2)], terima_selisih=True)
        self.note('SR Selesai, counted 1 short (Nota Retur)', f'{selesai} (on {so["EXACT"]})')

        diajukan = enter('SR', so['LATER_DE'], [('0001002', 2)], 'TIDAK_LAKU')
        self.note('SR Diajukan, waiting for the warehouse app', f'{diajukan} (on {so["LATER_DE"]}; Delivery Edit min 2)')

        dihitung = enter('SR', so['SHORT'], [('0001004', 1)])
        counting.terima(self.picker, dihitung)
        self.note('SR Sedang Dihitung by 0000011', f'{dihitung} (on {so["SHORT"]})')

        batal = enter('SR', so['AGREE_DE'], [('0001004', 1)])
        customer.cancel(batal, self.user)
        self.note('SR Batal', f'{batal} (on {so["AGREE_DE"]})')

        online = self.others[('OO', 'CLOSED')]
        retur = enter('OR', online, [('0001001', 1)])
        count(retur, self.picker_2, [('0001001', 1)])
        self.note('OR Selesai (Nota Retur with the diskon share)', f'{retur} (on {online})')

        transfer = enter('TR', self.lokasi_a, [('0001001', 1)], 'LAINNYA')
        count(transfer, self.picker_2, [('0001001', 1)])
        self.note('TR Selesai', f'{transfer} (lokasi customer {self.lokasi_a})')

        konsinyasi = enter('KR', 'KNS01', [('0001004', 1)], 'TIDAK_LAKU')
        self.note('KR Diajukan, waiting for the warehouse app', f'{konsinyasi} (KNS01)')

        pr = pembelian.create(
            {'supplier': 'SUP2', 'tanggal': day, 'alasan': 'TIDAK_LAKU', 'keterangan': 'Seed'},
            [{'barang': '0001002', 'qty': '3', 'dpp': '', 'ppn': ''}],
            self.user,
        )
        self.note('Retur Pembelian to SUP2', f'{pr} (3 x 0001002 left the gudang)')

    # Opname and System Controls --------------------------------------------------------

    def opname(self):
        from core.opname import service

        service.set_password(OPNAME_PASSWORD)
        periode = service.current_periode()
        service.save_tugas(periode, [
            {'lokasi': 'RAK01', 'karyawan_id': '0000012'},
            {'lokasi': 'RAK02', 'karyawan_id': '0000011'},
        ], self.user)
        self.note('Opname password', OPNAME_PASSWORD)
        self.note('Tugas Opname', f'{periode:%Y-%m}: RAK01 to 0000012, RAK02 to 0000011 (count on the warehouse app, Opname)')

    def system_controls(self):
        from core.models import AksesB2B, AksesGudang

        for karyawan_id, keterangan in (('0000011', 'Picker gudang'), ('0000012', 'Admin gudang'), ('0000013', 'Admin penjualan')):
            AksesB2B.objects.get_or_create(karyawan_id=karyawan_id, defaults={'keterangan': keterangan, 'ditambah_oleh': self.user})
        self.note('System Controls allowed', '0000011, 0000012, 0000013 (plus 0000003, the system admin)')
        for karyawan_id, keterangan, checker in (('0000011', 'Picker dan retur', False), ('0000012', 'Picker, checker, retur', True)):
            AksesGudang.objects.get_or_create(karyawan_id=karyawan_id, defaults={
                'keterangan': keterangan, 'picker': True, 'checker': checker, 'retur': True, 'ditambah_oleh': self.user,
            })
        self.note('Warehouse app allowed', '0000011 (Picker, Retur), 0000012 (Picker, Checker, Retur), plus 0000003 (all); '
                  'sign in at the warehouse app, Picker → Terima Work Order')

    def report(self):
        width = max(len(label) for label, _ in self.summary)
        print('==> Test data is ready')
        for label, value in self.summary:
            print(f'  {label.ljust(width)}  {value}')
        print('Start the servers with ./dev.sh and sign in as 0000003 (any password with the local stand-in).')


class OrderCsvWriter:
    """Sample SO, KO, TO and OO upload files in the repo root, made from the seeded data.

    Orders cycle through four kinds: two that allocate in full, one with a line of a barang that has
    no stock (rejected: Order Ditolak, Saran Purchase Order), and one Pending (min_qty_ditunggu = 1 and
    a line whose min is above its stock). Online orders never wait, so OO uses a rejected line instead.
    One stock budget covers all four files in upload order, so they also work one after another.
    Each file is then run through the upload preview; a file that would not confirm stops the seed.
    """

    ORDER = ('SO', 'KO', 'TO', 'OO')

    def __init__(self, seeder, rows, lines_per_order, out_dir=ROOT):
        self.seeder = seeder
        self.out_dir = Path(out_dir)
        self.rows = rows
        self.lines_per_order = lines_per_order

    def write(self):
        from core.models import Barang, OnlineStore
        from core.stock import computer_stock

        barang = list(Barang.objects.filter(aktif=True).order_by('pk').values_list('pk', flat=True))
        stock = computer_stock(barang)
        self.budget = dict(stock)
        self.in_stock = [pk for pk in barang if stock[pk] > 0]
        self.empty = [pk for pk in barang if stock[pk] <= 0]
        if not self.in_stock or not self.empty:
            raise SystemExit('Sample CSVs need barang with stock and barang without; the seed changed.')
        self.lines = min(self.lines_per_order, len(barang))
        self.stores = list(OnlineStore.objects.order_by('pk').values_list('pk', flat=True))
        self.turn = 0
        for code in self.ORDER:
            path = self.out_dir / f'sample-{code.lower()}.csv'
            path.write_text(self.csv(code), encoding='utf-8')
            self.check(code, path)

    def _pick(self, pool, count, skip=()):
        """``count`` different barang from ``pool``, rotating so every barang gets used."""
        picked = []
        if count <= 0:
            return picked
        for step in range(len(pool)):
            pk = pool[(self.turn + step) % len(pool)]
            if pk not in skip and pk not in picked:
                picked.append(pk)
            if len(picked) == count:
                break
        self.turn += 1
        return picked

    def _take(self, pk, qty):
        """Qty to ask for: from what is left of the budget, so the line allocates."""
        qty = max(1, min(qty, self.budget[pk]))
        self.budget[pk] -= qty
        return qty

    def orders(self, code):
        """[(kind, [(barang, qty_diminta, min_qty_diminta)])] adding up to self.rows lines."""
        result, left, number = [], self.rows, 0
        while left > 0:
            size = min(self.lines, left)
            kind = ('FULL', 'FULL', 'DITOLAK', 'PENDING')[number % 4]
            if kind == 'PENDING' and code == 'OO':
                kind = 'DITOLAK'
            if size == 1 and kind == 'DITOLAK':
                kind = 'FULL'  # one line: keep it simple, allocate it
            lines = []
            if kind == 'PENDING':
                # Waits for barang it cannot get yet; holds nothing, so the budget is untouched.
                waiting = self._pick(self.empty, 1)
                lines.append((waiting[0], 3, 3))
                for pk in self._pick(self.in_stock, size - 1, waiting):
                    lines.append((pk, 1, ''))
            else:
                rejected = self._pick(self.empty, 1) if kind == 'DITOLAK' else []
                available = [pk for pk in self.in_stock if self.budget[pk] > 0] or self.in_stock
                for pk in self._pick(available, size - len(rejected), rejected):
                    lines.append((pk, self._take(pk, 1 + number % 3), ''))
                lines += [(pk, 2, '') for pk in rejected]
            result.append((kind, lines))
            left -= len(lines)
            number += 1
        return result

    def csv(self, code):
        import csv as csv_module

        seeder = self.seeder
        day = seeder.today.isoformat()
        buffer = io.StringIO()
        writer = csv_module.writer(buffer, lineterminator='\n')
        if code == 'OO':
            writer.writerow(['grup', 'tanggal', 'online_store', 'barang', 'qty_diminta', 'hrg_jual', 'diskon_nominal'])
        else:
            header = ['grup', 'tanggal', 'min_qty_ditunggu', 'barang', 'qty_diminta', 'min_qty_diminta']
            writer.writerow(header + (['msrp', 'diskon'] if code == 'SO' else []))
        for number, (kind, lines) in enumerate(self.orders(code), start=1):
            grup = f'INV-{code}-{number:04d}' if code == 'OO' else f'{code}{number:03d}'
            for index, (pk, qty, minimum) in enumerate(lines):
                if code == 'OO':
                    store = self.stores[number % len(self.stores)]
                    priced = index == 0 and number % 2 == 0
                    writer.writerow([grup, day, store, pk, qty, '15000' if priced else '', '1000' if priced else ''])
                    continue
                ditunggu = '1' if kind == 'PENDING' else '0'
                row = [grup, day, ditunggu, pk, qty, minimum]
                if code == 'SO':
                    row += ['25000', '10'] if index == 0 and number % 3 == 0 else ['', '']
                writer.writerow(row)
        return buffer.getvalue()

    def pick(self, code):
        """What to choose in the upload window: KO needs the lokasi with konsinyasi lokasi KNS01 (Blok B)."""
        if code == 'OO':
            return None
        lokasi = self.seeder.lokasi_b if code == 'KO' else self.seeder.lokasi_a
        jenis = {'SO': 'ALAMAT_KIRIM', 'KO': 'ALAMAT_TOKO', 'TO': 'ALAMAT_PT'}[code]
        return {'customer_lokasi': str(lokasi), 'jenis_alamat': jenis}

    def check(self, code, path):
        from core.sales.csv_import import inspect_orders

        pick = self.pick(code)
        result = inspect_orders(code, path.read_text(encoding='utf-8'), pick)
        result = result[0] if isinstance(result, tuple) else result
        if not result['can_confirm']:
            raise SystemExit(f'{path.name} would not upload: {result["errors"][:5]}')
        kinds = [order['result'] for order in result.get('allocation') or []]
        rejected = sum(
            1 for order in result.get('allocation') or [] if any(line['qty_ditolak'] for line in order['lines'])
        )
        self.seeder.note(
            f'Sample {code} CSV',
            f'{path.name}: {result["data_rows"]} rows, {len(kinds)} orders '
            f'({kinds.count("ALLOCATE")} allocate, {rejected} with a rejected line, {kinds.count("PENDING")} pending)'
            + (f'; pick lokasi {pick["customer_lokasi"]}, {pick["jenis_alamat"]}' if pick else ''),
        )


if __name__ == '__main__':
    main()
