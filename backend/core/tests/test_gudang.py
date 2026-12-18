from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from core.errors import PostError
from core.gudang import barcode, denah, service, writeoff
from core.models import (
    Barang,
    BarangHilang,
    BarangPindah,
    BarangRusak,
    BarcodeHistori,
    Customer,
    DenahRak,
    LokasiCustomer,
    LokasiStock,
    Stock,
    StockLog,
    Supplier,
    TugasOpname,
    WorkOrder,
)
from core.opname import service as opname
from core.permissions import SESSION_HRD_TOKEN, SESSION_MUST_CHANGE_PASSWORD
from core.sales import orders, picking, reserve
from core.stock import computer_stock, write_off_balance
from core.tests.factories import create_order


def qty(barang, lokasi):
    return Stock.objects.filter(barang_id=barang, lokasi_id=lokasi).values_list('qty', flat=True).first() or 0


def put(barang, lokasi, amount):
    row, _ = Stock.objects.get_or_create(barang_id=barang, lokasi_id=lokasi, defaults={'qty': 0})
    row.qty = amount
    row.save()
    return row


class GudangFixture(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='1000001', first_name='Admin')
        self.supplier = Supplier.objects.create(id='SUP1', nama='Sumber')
        self.barang = Barang.objects.create(
            id='0001234', nama='Kertas', supplier_default=self.supplier, barcode='899001',
            hrg_beli_terakhir=Decimal('45000'), hrg_retail=Decimal('60000'),
        )
        self.barang2 = Barang.objects.create(id='0001235', nama='Pena', supplier_default=self.supplier)
        self.gudang = LokasiStock.objects.create(id='GDG01', nama='Gudang', tipe='LANTAI')
        for pk in ('RAK01', 'RAK02', 'RAK03'):
            LokasiStock.objects.create(id=pk, nama=pk, tipe='RAK')
        LokasiStock.objects.create(id='RAK09', nama='Lama', tipe='RAK', aktif=False)
        for pk, tipe in (
            ('DLV01', 'DELIVERY'), ('OUT01', 'DELIVERY'), ('PCK01', 'PACKING'),
        ):
            LokasiStock.objects.create(id=pk, nama=pk, tipe=tipe)

    def move(self, *lines):
        raw = [{'barang': b, 'dari': d, 'ke': k, 'qty': str(q)} for b, d, k, q in lines]
        return service.pindah(raw, self.user)


class MasukSejakTests(GudangFixture):
    def test_set_when_row_fills_kept_on_top_up_cleared_at_zero(self):
        row = put('0001234', 'GDG01', 10)
        first = row.masuk_sejak
        self.assertIsNotNone(first)
        row.qty = 15
        row.save()
        row.refresh_from_db()
        self.assertEqual(row.masuk_sejak, first)
        row.qty = 0
        row.save()
        row.refresh_from_db()
        self.assertIsNone(row.masuk_sejak)
        row.qty = 3
        row.save()
        row.refresh_from_db()
        self.assertGreaterEqual(row.masuk_sejak, first)

    def test_post_log_keeps_it(self):
        put('0001234', 'GDG01', 10)
        self.move(('0001234', 'GDG01', 'RAK01', 10))
        self.assertIsNone(Stock.objects.get(barang_id='0001234', lokasi_id='GDG01').masuk_sejak)
        self.assertIsNotNone(Stock.objects.get(barang_id='0001234', lokasi_id='RAK01').masuk_sejak)


class PindahTests(GudangFixture):
    def test_putaway_rak_to_rak_and_back_to_floor(self):
        put('0001234', 'GDG01', 12)
        moves, work_orders = self.move(
            ('0001234', 'GDG01', 'RAK01', 8),
            ('0001234', 'GDG01', 'RAK02', 4),
        )
        self.assertEqual(len(moves), 2)
        self.assertEqual(work_orders, [])
        self.assertEqual((qty('0001234', 'GDG01'), qty('0001234', 'RAK01'), qty('0001234', 'RAK02')), (0, 8, 4))
        self.move(('0001234', 'RAK01', 'RAK03', 3), ('0001234', 'RAK02', 'GDG01', 4))
        self.assertEqual((qty('0001234', 'RAK01'), qty('0001234', 'RAK03'), qty('0001234', 'GDG01')), (5, 3, 4))
        self.assertEqual(BarangPindah.objects.count(), 4)
        for move in BarangPindah.objects.all():
            log = StockLog.objects.get(reference_doc_id=move.pk)
            self.assertEqual((log.barang_id, log.dari_id, log.ke_id, log.qty), (move.barang_id, move.dari_id, move.ke_id, move.qty))
            self.assertEqual(move.dokumen.document_type, 'BP')

    def test_lines_on_same_row_share_the_available_qty(self):
        put('0001234', 'GDG01', 5)
        with self.assertRaises(PostError) as caught:
            self.move(('0001234', 'GDG01', 'RAK01', 3), ('0001234', 'GDG01', 'RAK02', 3))
        self.assertEqual(caught.exception.errors[0]['index'], 1)
        self.assertEqual(qty('0001234', 'GDG01'), 5)
        self.assertFalse(BarangPindah.objects.exists())

    def test_forbidden_ends(self):
        put('0001234', 'GDG01', 5)
        put('0001234', 'RAK09', 2)
        bad = [
            ('0001234', 'GDG01', 'RAK09', 1),  # into an inactive rak
            ('0001234', 'GDG01', 'PCK01', 1),  # into packing
            ('0001234', 'GDG01', 'DLV01', 1),  # onto the truck
            ('0001234', 'GDG01', 'OUT01', 1),  # out of the warehouse
            ('0001234', 'DLV01', 'RAK01', 1),  # off the truck
            ('0001234', 'RAK01', 'RAK01', 1),  # same lokasi
            ('0001234', 'GDG01', 'GDG01', 1),  # gudang to gudang is not a move
        ]
        for line in bad:
            with self.subTest(line=line), self.assertRaises(PostError):
                self.move(line)
        with self.assertRaises(PostError):
            service.pindah([{'barang': '0001234', 'dari': 'GDG01', 'ke': 'RAK01', 'qty': '0'}], self.user)
        with self.assertRaises(PostError):
            service.pindah([], self.user)

    def test_claimed_qty_does_not_move(self):
        customer = Customer.objects.create(id='CUST01', nama='Toko', alamat='Jl')
        lokasi = LokasiCustomer.objects.create(id='LOK001', nama='Toko', customer=customer, alamat_toko='a', alamat_kirim='b', nama_pic='c')
        put('0001234', 'GDG01', 6)
        create_order(orders.KINDS['SO'], {
            'tanggal': '2026-12-08', 'customer_lokasi': str(lokasi.pk), 'jenis_alamat': 'ALAMAT_KIRIM',
            'min_qty_ditunggu': '0',
        }, [{'barang': '0001234', 'qty_diminta': '4', 'min_qty_diminta': '0'}], self.user)
        with self.assertRaises(PostError):
            self.move(('0001234', 'GDG01', 'RAK01', 3))
        self.move(('0001234', 'GDG01', 'RAK01', 2))
        self.assertEqual(qty('0001234', 'GDG01'), 4)

    def test_rusak_leaves_computer_stock_and_coming_back_releases_pending(self):
        customer = Customer.objects.create(id='CUST01', nama='Toko', alamat='Jl')
        lokasi = LokasiCustomer.objects.create(id='LOK001', nama='Toko', customer=customer, alamat_toko='a', alamat_kirim='b', nama_pic='c')
        put('0001234', 'RAK01', 5)
        rows = writeoff.catat('RUSAK', [{'barang': '0001234', 'lokasi': 'RAK01', 'qty': '5'}], self.user)
        self.assertEqual((rows[0].dokumen.document_type, rows[0].qty), ('BR', 5))
        self.assertEqual(qty('0001234', 'RAK01'), 0)
        self.assertEqual(computer_stock(['0001234'])['0001234'], 0)
        self.assertFalse(StockLog.objects.exists())  # rusak is not a lokasi: no move is logged
        order = create_order(orders.KINDS['SO'], {
            'tanggal': '2026-12-08', 'customer_lokasi': str(lokasi.pk), 'jenis_alamat': 'ALAMAT_KIRIM',
            'min_qty_ditunggu': '1',
        }, [{'barang': '0001234', 'qty_diminta': '4', 'min_qty_diminta': '4'}], self.user)
        self.assertTrue(reserve.is_pending(orders.KINDS['SO'], order))  # PENDING writes nothing
        self.assertFalse(WorkOrder.objects.exists())
        with self.assertRaises(PostError):  # more than is rusak
            writeoff.kembali('RUSAK', [{'barang': '0001234', 'lokasi': 'RAK02', 'qty': '6'}], self.user)
        with self.assertRaises(PostError):  # back onto packing is not allowed
            writeoff.kembali('RUSAK', [{'barang': '0001234', 'lokasi': 'PCK01', 'qty': '1'}], self.user)
        _, work_orders = writeoff.kembali('RUSAK', [{'barang': '0001234', 'lokasi': 'RAK02', 'qty': '5'}], self.user)
        self.assertEqual(len(work_orders), 1)
        self.assertEqual(computer_stock(['0001234'])['0001234'], 1)
        self.assertEqual(write_off_balance(BarangRusak), {})

    def test_pindah_into_available_stock_releases_pending(self):
        customer = Customer.objects.create(id='CUST01', nama='Toko', alamat='Jl')
        lokasi = LokasiCustomer.objects.create(id='LOK001', nama='Toko', customer=customer, alamat_toko='a', alamat_kirim='b', nama_pic='c')
        put('0001234', 'PCK01', 3)  # packing is not available stock
        order = create_order(orders.KINDS['SO'], {
            'tanggal': '2026-12-08', 'customer_lokasi': str(lokasi.pk), 'jenis_alamat': 'ALAMAT_KIRIM',
            'min_qty_ditunggu': '1',
        }, [{'barang': '0001234', 'qty_diminta': '3', 'min_qty_diminta': '3'}], self.user)
        self.assertTrue(reserve.is_pending(orders.KINDS['SO'], order))
        _, work_orders = self.move(('0001234', 'PCK01', 'GDG01', 3))
        self.assertEqual(len(work_orders), 1)
        self.assertEqual(order.details.get().qty_alokasi, 3)

    def test_mark_lost_checks_available_and_lokasi(self):
        put('0001234', 'GDG01', 3)
        put('0001234', 'DLV01', 3)
        bad = [
            [{'barang': '0001234', 'lokasi': 'GDG01', 'qty': '4'}],  # more than available
            [{'barang': '0001234', 'lokasi': 'DLV01', 'qty': '1'}],  # not a warehouse lokasi
            [{'barang': '0001234', 'lokasi': 'GDG01', 'qty': '0'}],
        ]
        for lines in bad:
            with self.subTest(lines=lines), self.assertRaises(PostError):
                writeoff.catat('HILANG', lines, self.user)
        self.assertFalse(BarangHilang.objects.exists())
        writeoff.catat('HILANG', [{'barang': '0001234', 'lokasi': 'GDG01', 'qty': '2'}], self.user)
        self.assertEqual((qty('0001234', 'GDG01'), write_off_balance(BarangHilang)), (1, {'0001234': 2}))
        self.assertEqual(writeoff.saldo('HILANG'), [{'barang': '0001234', 'nama': 'Kertas', 'qty': 2}])

    def test_empty_inactive_rak_and_packing_leftover(self):
        put('0001234', 'RAK09', 2)
        put('0001234', 'PCK01', 3)
        self.assertEqual(computer_stock(['0001234'])['0001234'], 0)
        self.move(('0001234', 'RAK09', 'RAK01', 2), ('0001234', 'PCK01', 'GDG01', 3))
        self.assertEqual(computer_stock(['0001234'])['0001234'], 5)

    def test_packing_leftover_excludes_qty_waiting_for_load(self):
        customer = Customer.objects.create(id='CUST01', nama='Toko', alamat='Jl')
        lokasi = LokasiCustomer.objects.create(id='LOK001', nama='Toko', customer=customer, alamat_toko='a', alamat_kirim='b', nama_pic='c')
        put('0001234', 'GDG01', 4)
        order = create_order(orders.KINDS['SO'], {
            'tanggal': '2026-12-08', 'customer_lokasi': str(lokasi.pk), 'jenis_alamat': 'ALAMAT_KIRIM',
            'min_qty_ditunggu': '0',
        }, [{'barang': '0001234', 'qty_diminta': '4', 'min_qty_diminta': '0'}], self.user)
        work_order = WorkOrder.objects.get(order_id=order.pk)
        claim = work_order.details.get().claims.get()
        WorkOrder.objects.filter(pk=work_order.pk).update(picker=self.user, diterima=timezone.now())
        picking.selesai(self.user, work_order.pk, 'PCK01', [{'id': claim.pk, 'qty': 4}])  # waits for the checker
        put('0001234', 'PCK01', 6)  # 2 units left behind from somewhere else
        row = next(r for r in service.stock_per_lokasi(barang_id='0001234') if r['lokasi'] == 'PCK01')
        self.assertEqual((row['qty'], row['sisa_packing'], row['tersedia']), (6, 2, 2))
        with self.assertRaises(PostError):
            self.move(('0001234', 'PCK01', 'RAK01', 3))  # 4 of the 6 wait for the load
        self.move(('0001234', 'PCK01', 'RAK01', 2))
        self.assertEqual(qty('0001234', 'PCK01'), 4)


class BelumDiRakTests(GudangFixture):
    def test_red_after_24_hours(self):
        old = put('0001234', 'GDG01', 12)
        Stock.objects.filter(pk=old.pk).update(masuk_sejak=timezone.now() - timedelta(hours=25))
        put('0001235', 'GDG01', 3)
        put('0001235', 'RAK01', 3)
        rows = service.belum_di_rak()
        self.assertEqual([r['barang'] for r in rows], ['0001234', '0001235'])
        self.assertTrue(rows[0]['merah'])
        self.assertEqual(rows[0]['umur_jam'], 25)
        self.assertFalse(rows[1]['merah'])
        self.assertEqual(service.jumlah_merah(), 1)

    def test_suggests_last_rak(self):
        put('0001234', 'GDG01', 5)
        self.move(('0001234', 'GDG01', 'RAK02', 2))
        self.assertEqual(service.belum_di_rak()[0]['saran_rak'], 'RAK02')


class BarcodeTests(GudangFixture):
    def test_manual_change_writes_history(self):
        barcode.cetak_barcode('0001234', {'barcode': 'ABC-123'}, self.user)
        self.barang.refresh_from_db()
        self.assertEqual(self.barang.barcode, 'ABC-123')
        row = BarcodeHistori.objects.get()
        self.assertEqual((row.barcode_lama, row.barcode_baru, row.sumber), ('899001', 'ABC-123', 'MANUAL'))

    def test_refuses_a_code_another_barang_has(self):
        with self.assertRaises(PostError) as caught:
            barcode.cetak_barcode('0001235', {'barcode': '899001'}, self.user)
        self.assertEqual(caught.exception.payload['holders'][0]['id'], '0001234')
        self.assertIsNone(Barang.objects.get(pk='0001235').barcode)
        self.assertFalse(BarcodeHistori.objects.exists())

    def test_shape_and_same_code(self):
        for code in ('', 'has space', 'x' * 51, '2000012340001'):
            with self.subTest(code=code), self.assertRaises(PostError):
                barcode.cetak_barcode('0001235', {'barcode': code}, self.user)
        with self.assertRaises(PostError):
            barcode.cetak_barcode('0001234', {'barcode': '899001'}, self.user)

    def test_otomatis_is_ean13_and_skips_taken_codes(self):
        self.assertEqual(barcode.generate_barcode('0001234'), '2000012340000')
        Barang.objects.filter(pk='0001235').update(barcode='2000012340000')  # typed by hand earlier
        barang = barcode.cetak_barcode('0001234', {'otomatis': True}, self.user)
        self.assertEqual(barang.barcode, '2000012340017')
        self.assertIsNone(barcode.barcode_problem(barang.barcode))
        self.assertEqual(BarcodeHistori.objects.get().sumber, 'OTOMATIS')

    def test_duplicates_are_listed(self):
        Barang.objects.filter(pk='0001235').update(barcode='899001')  # e.g. a legacy import
        Barang.objects.create(id='0001236', nama='Lain', supplier_default=self.supplier, barcode='', aktif=False)
        Barang.objects.create(id='0001237', nama='Lain', supplier_default=self.supplier, barcode='')
        put('0001234', 'RAK01', 4)
        groups = barcode.barcode_ganda()
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]['barcode'], '899001')
        self.assertEqual([(b['id'], b['stock']) for b in groups[0]['barang']], [('0001234', 4), ('0001235', 0)])
        barcode.cetak_barcode('0001235', {'otomatis': True}, self.user)
        self.assertEqual(barcode.barcode_ganda(), [])


class RakDeactivationTests(GudangFixture):
    def test_rak_with_stock_cannot_be_retired(self):
        from core.registration.registry import SPECS
        from core.registration.records import update_record

        put('0001234', 'RAK01', 1)
        rak = LokasiStock.objects.get(pk='RAK01')
        _, errors = update_record(SPECS['lokasi_stock'], rak, {'aktif': '0'})
        self.assertEqual(errors[0]['field'], 'aktif')
        self.move(('0001234', 'RAK01', 'RAK02', 1))
        _, errors = update_record(SPECS['lokasi_stock'], LokasiStock.objects.get(pk='RAK01'), {'aktif': '0'})
        self.assertIsNone(errors)


RUANG = [[0, 0], [3000, 0], [3000, 2000], [0, 2000]]


def rak(lokasi=None, x=500, y=500, **extra):
    return {'label': '', 'x': x, 'y': y, 'panjang': 200, 'lebar': 60, 'rotasi': 0, 'lokasi': lokasi, **extra}


class DenahTests(GudangFixture):
    def setUp(self):
        super().setUp()
        self.blok = self.new_blok('Lantai 1')

    def new_blok(self, nama):
        return denah.buat_blok({'nama': nama})['blok']['id']

    def save(self, rak_rows, versi=None, outline=RUANG, blok=None):
        blok = blok or self.blok
        if versi is None:
            versi = denah.get_blok(blok).versi
        return denah.simpan(blok, {'versi': versi, 'outline': outline, 'rak': rak_rows}, self.user)['blok']

    def errors_of(self, rak_rows, outline=RUANG, blok=None):
        with self.assertRaises(PostError) as caught:
            self.save(rak_rows, outline=outline, blok=blok)
        return caught.exception

    def test_a_new_blok_is_empty_and_every_rak_lokasi_is_listed(self):
        put('0001234', 'RAK01', 4)
        put('0001235', 'RAK01', 2)
        data = denah.payload()
        [blok] = data['blok']
        self.assertEqual((blok['nama'], blok['versi'], blok['outline'], blok['rak']), ('Lantai 1', 0, [], []))
        lokasi = {row['id']: row for row in data['lokasi']}
        self.assertEqual(sorted(lokasi), ['RAK01', 'RAK02', 'RAK03', 'RAK09'])
        self.assertEqual((lokasi['RAK01']['qty'], lokasi['RAK01']['barang']), (6, 2))
        self.assertFalse(lokasi['RAK09']['aktif'])

    def test_save_replaces_the_whole_blok_and_counts_versi(self):
        data = self.save([
            rak('RAK01', x=250.4, rotasi=450, label=' A1 '),
            rak(None, x=900),
            rak('rak09'),
        ])
        self.assertEqual(data['versi'], 1)
        self.assertEqual(data['diubah_oleh'], {'id': '1000001', 'nama': 'Admin'})
        self.assertEqual(data['outline'], RUANG)
        self.assertEqual(
            [(row['lokasi'], row['x'], row['rotasi'], row['label']) for row in data['rak']],
            [('RAK01', 250, 90, 'A1'), (None, 900, 0, ''), ('RAK09', 500, 0, '')],
        )
        data = self.save([rak('RAK02')])
        self.assertEqual(data['versi'], 2)
        self.assertEqual(list(DenahRak.objects.values_list('lokasi_id', flat=True)), ['RAK02'])

    def test_each_blok_saves_on_its_own(self):
        atas = self.new_blok('Lantai 2')
        self.save([rak('RAK01')])
        lantai2 = self.save([rak('RAK02'), rak(None)], blok=atas, outline=[[0, 0], [2000, 0], [2000, 1500], [0, 1500]])
        self.assertEqual(lantai2['versi'], 1)
        self.save([rak('RAK03')])
        bloks = {row['nama']: row for row in denah.payload()['blok']}
        self.assertEqual(list(bloks), ['Lantai 1', 'Lantai 2'])
        self.assertEqual((bloks['Lantai 1']['versi'], bloks['Lantai 2']['versi']), (2, 1))
        self.assertEqual([row['lokasi'] for row in bloks['Lantai 2']['rak']], ['RAK02', None])
        self.assertEqual(bloks['Lantai 2']['outline'][2], [2000, 1500])

    def test_a_lokasi_stands_on_one_blok_only(self):
        atas = self.new_blok('Lantai 2')
        self.save([rak('RAK01')])
        exc = self.errors_of([rak('RAK01')], blok=atas)
        self.assertIn('sudah ada di blok Lantai 1', exc.errors[0]['message'])
        # Freed and saved on Lantai 1, it may move to Lantai 2.
        self.save([])
        self.assertEqual(self.save([rak('RAK01')], blok=atas)['rak'][0]['lokasi'], 'RAK01')

    def test_blok_names_rename_and_delete(self):
        for bad, text in (('', 'wajib'), ('x' * 41, 'paling panjang'), (' lantai  1 ', 'sudah dipakai')):
            with self.subTest(bad):
                with self.assertRaises(PostError) as caught:
                    denah.buat_blok({'nama': bad})
                self.assertIn(text, caught.exception.message)
        atas = self.new_blok('  Lantai   2 ')
        self.assertEqual(denah.get_blok(atas).nama, 'Lantai 2')
        self.assertEqual([row['urutan'] for row in denah.payload()['blok']], [1, 2])
        self.save([rak('RAK01')], blok=atas)
        renamed = denah.ubah_nama(atas, {'nama': 'Mezanin'})['blok']
        self.assertEqual((renamed['nama'], renamed['versi']), ('Mezanin', 1))
        with self.assertRaises(PostError):
            denah.ubah_nama(atas, {'nama': 'LANTAI 1'})
        denah.hapus_blok(atas)
        self.assertFalse(DenahRak.objects.exists())
        self.assertEqual(self.save([rak('RAK01')])['rak'][0]['lokasi'], 'RAK01')
        with self.assertRaises(PostError) as caught:
            denah.hapus_blok(atas)
        self.assertEqual(caught.exception.status, 404)

    def test_a_save_from_an_older_versi_is_refused(self):
        self.save([rak('RAK01')], versi=0)
        with self.assertRaises(PostError) as caught:
            self.save([], versi=0)
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(caught.exception.body()['versi'], 1)
        self.assertEqual(DenahRak.objects.count(), 1)

    def test_bad_outline(self):
        cases = {
            'paling sedikit 3': [[0, 0], [100, 0]],
            'berpotongan': [[0, 0], [2000, 2000], [2000, 0], [0, 2000]],
            'titik ganda': [[0, 0], [3000, 0], [3000, 0], [0, 2000]],
            'terlalu kecil': [[0, 0], [50, 0], [50, 50], [0, 50]],
            'tidak valid': [[0, 0], [3000, 'x'], [0, 2000]],
        }
        for text, outline in cases.items():
            with self.subTest(text):
                exc = self.errors_of([], outline=outline)
                self.assertEqual(exc.errors[0]['field'], 'outline')
                self.assertIn(text, exc.errors[0]['message'])
        concave = [[0, 0], [3000, 0], [3000, 1000], [1500, 1000], [1500, 2000], [0, 2000]]
        self.assertEqual(self.save([], outline=concave)['outline'], concave)

    def test_bad_rak_are_named_by_index_and_nothing_is_saved(self):
        exc = self.errors_of([
            rak('GDG01'),
            rak('NOPE1'),
            rak('RAK01'),
            rak('RAK01'),
            rak(None, panjang=5, x='kiri', rotasi=None),
        ], outline=[[0, 0], [1, 0]])
        found = {(error['index'], error['field']) for error in exc.errors}
        self.assertEqual(found, {
            (None, 'outline'), (0, 'lokasi'), (1, 'lokasi'), (3, 'lokasi'),
            (4, 'panjang'), (4, 'x'), (4, 'rotasi'),
        })
        self.assertIn('bukan tipe RAK', exc.errors[1]['message'])
        self.assertEqual(denah.get_blok(self.blok).versi, 0)

    def test_a_placed_rak_keeps_its_tipe(self):
        from core.registration.registry import SPECS
        from core.registration.records import update_record

        self.save([rak('RAK01')])
        _, errors = update_record(SPECS['lokasi_stock'], LokasiStock.objects.get(pk='RAK01'), {'tipe': 'PACKING'})
        self.assertEqual(errors[0]['field'], 'tipe')
        _, errors = update_record(SPECS['lokasi_stock'], LokasiStock.objects.get(pk='RAK01'), {'nama': 'Rak A'})
        self.assertIsNone(errors)
        self.save([])
        _, errors = update_record(SPECS['lokasi_stock'], LokasiStock.objects.get(pk='RAK01'), {'tipe': 'PACKING'})
        self.assertIsNone(errors)


class TugasOpnameTests(GudangFixture):
    def setUp(self):
        super().setUp()
        self.periode = opname.current_periode()

    def test_assign_clear_and_list(self):
        data = opname.save_tugas(self.periode, [
            {'lokasi': 'RAK01', 'karyawan_id': '1000001'},
            {'lokasi': 'RAK03', 'karyawan_id': '2000002'},
        ], self.user)
        rows = {r['lokasi']: r for r in data['rows']}
        self.assertEqual(list(rows), ['RAK01', 'RAK02', 'RAK03'])
        self.assertEqual((rows['RAK01']['karyawan_id'], rows['RAK01']['karyawan_nama']), ('1000001', 'Admin'))
        self.assertEqual(rows['RAK02']['karyawan_id'], '')
        # 2000002 has never signed in here, so its name is unknown.
        self.assertEqual(rows['RAK03']['karyawan_nama'], '?')
        opname.save_tugas(self.periode, [{'lokasi': 'RAK01', 'karyawan_id': ''}], self.user)
        self.assertEqual(TugasOpname.objects.count(), 1)

    def test_bad_rows(self):
        cases = [
            [{'lokasi': 'RAK09', 'karyawan_id': '1'}],  # inactive rak
            [{'lokasi': 'PCK01', 'karyawan_id': '1'}],  # not a rak
            [{'lokasi': 'GDG01', 'karyawan_id': '1'}],  # the floor: rak only (owner, 2026-12-17)
            [{'lokasi': 'RAK01', 'karyawan_id': '12345678'}],  # 8 digits
            [{'lokasi': 'RAK01', 'karyawan_id': 'abc'}],
            [{'lokasi': 'RAK01', 'karyawan_id': '1'}, {'lokasi': 'RAK01', 'karyawan_id': '2'}],
        ]
        for rows in cases:
            with self.subTest(rows=rows), self.assertRaises(PostError):
                opname.save_tugas(self.periode, rows, self.user)

    def test_past_month_is_read_only(self):
        past = opname.previous_periode(self.periode)
        with self.assertRaises(PostError):
            opname.save_tugas(past, [{'lokasi': 'RAK01', 'karyawan_id': '1'}], self.user)
        self.assertFalse(opname.tugas_list(past)['editable'])

    def test_copy_previous_fills_only_empty_rows(self):
        past = opname.previous_periode(self.periode)
        TugasOpname.objects.create(periode=past, lokasi_id='RAK01', karyawan_id='111', diubah_oleh=self.user)
        TugasOpname.objects.create(periode=past, lokasi_id='RAK02', karyawan_id='222', diubah_oleh=self.user)
        TugasOpname.objects.create(periode=past, lokasi_id='RAK09', karyawan_id='999', diubah_oleh=self.user)
        opname.save_tugas(self.periode, [{'lokasi': 'RAK02', 'karyawan_id': '333'}], self.user)
        _, copied = opname.copy_previous(self.periode, self.user)
        self.assertEqual(copied, 1)
        now = dict(TugasOpname.objects.filter(periode=self.periode).values_list('lokasi_id', 'karyawan_id'))
        self.assertEqual(now, {'RAK01': '111', 'RAK02': '333'})

    def test_csv_preview_and_confirm(self):
        text = 'lokasi,karyawan_id\nRAK01,0001234\nRAK02,0001234\nRAK03,0004567\n'
        preview, _ = opname.inspect_csv(self.periode, text)
        self.assertTrue(preview['can_confirm'], preview)
        created, failure = opname.confirm_csv(self.periode, text, self.user)
        self.assertIsNone(failure)
        self.assertEqual(created, ['RAK01', 'RAK02', 'RAK03'])
        bad, _ = opname.inspect_csv(self.periode, 'lokasi,karyawan_id\nRAK01,1\nRAK01,2\n')
        self.assertFalse(bad['can_confirm'])
        self.assertEqual(bad['errors'][0]['row'], 2)
        wrong, _ = opname.inspect_csv(self.periode, 'karyawan_id,lokasi\n1,RAK01\n')
        self.assertFalse(wrong['can_confirm'])

    def test_periode_parsing(self):
        self.assertEqual(opname.parse_periode('2027-01'), date(2027, 1, 1))
        self.assertEqual(opname.parse_periode('2027-01-01'), date(2027, 1, 1))
        for text in ('2027-13', '2027-01-15', ''):
            with self.subTest(text=text), self.assertRaises(PostError):
                opname.parse_periode(text)


class ApiTests(GudangFixture):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = APIClient()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_HRD_TOKEN] = 'token'
        session[SESSION_MUST_CHANGE_PASSWORD] = False
        session.save()

    def test_gudang_endpoints(self):
        put('0001234', 'GDG01', 5)
        response = self.client.post(reverse('gudang-pindah'), {
            'lines': [{'barang': '0001234', 'dari': 'GDG01', 'ke': 'RAK01', 'qty': '2'}],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['moves'][0]['ke'], 'RAK01')
        history = self.client.get(reverse('gudang-pindah'), {'lokasi': 'RAK01'}).json()
        self.assertEqual(history['count'], 1)
        self.assertEqual(self.client.get(reverse('gudang-belum-di-rak')).json()[0]['tersedia'], 3)
        available = self.client.get(reverse('gudang-available'), {'barang': '0001234'}).json()
        self.assertEqual(available['saran_rak'], 'RAK01')
        self.assertEqual(self.client.get(reverse('gudang-ringkasan')).json(), {'belum_di_rak_merah': 0, 'barcode_ganda': 0})
        lokasi = {row['id']: row['peran'] for row in self.client.get(reverse('gudang-lokasi')).json()}
        self.assertEqual(lokasi['RAK09'], 'RAK_NONAKTIF')
        self.assertEqual((lokasi['GDG01'], lokasi['PCK01']), ('LANTAI', 'PACKING'))
        self.assertNotIn('DLV01', lokasi)

        marked = self.client.post(reverse('gudang-write-off', args=['rusak']), {
            'lines': [{'barang': '0001234', 'lokasi': 'RAK01', 'qty': '1', 'keterangan': 'Sobek'}],
        }, format='json')
        self.assertEqual(marked.status_code, 201, marked.content)
        self.assertTrue(marked.json()['rows'][0]['id'].startswith('A80BR'))
        listed = self.client.get(reverse('gudang-write-off', args=['rusak'])).json()
        self.assertEqual((listed['count'], listed['saldo']), (1, [{'barang': '0001234', 'nama': 'Kertas', 'qty': 1}]))
        back = self.client.post(reverse('gudang-write-off-kembali', args=['rusak']), {
            'lines': [{'barang': '0001234', 'lokasi': 'GDG01', 'qty': '1'}],
        }, format='json')
        self.assertEqual(back.status_code, 201, back.content)
        self.assertEqual(self.client.get(reverse('gudang-write-off', args=['hilang'])).json()['saldo'], [])
        self.assertEqual(self.client.get('/api/gudang/lost/').status_code, 404)  # renamed hilang (2026-12-17)

        cek = self.client.get(reverse('gudang-barcode-cek'), {'barcode': '899001', 'barang': '0001235'}).json()
        self.assertEqual(cek['dipakai'][0]['id'], '0001234')
        saran = self.client.get(reverse('gudang-barcode-saran', args=['0001235'])).json()
        response = self.client.post(reverse('gudang-barcode-cetak', args=['0001235']), {'barcode': saran['barcode']}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['histori'][0]['barcode_baru'], saran['barcode'])
        clash = self.client.post(reverse('gudang-barcode-cetak', args=['0001235']), {'barcode': '899001'}, format='json')
        self.assertEqual(clash.status_code, 400)

    def test_denah_endpoints(self):
        url = reverse('gudang-denah')
        self.assertEqual(self.client.get(url).json()['blok'], [])
        created = self.client.post(url, {'nama': 'Lantai 1'}, format='json')
        self.assertEqual(created.status_code, 201, created.content)
        blok_url = reverse('gudang-denah-blok', args=[created.json()['blok']['id']])
        self.assertEqual(self.client.post(url, {'nama': 'lantai 1'}, format='json').status_code, 400)
        body = {'versi': 0, 'outline': RUANG, 'rak': [rak('RAK01')]}
        response = self.client.put(blok_url, body, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['blok']['rak'][0]['lokasi'], 'RAK01')
        self.assertIn('RAK01', {row['id'] for row in response.json()['lokasi']})
        self.assertEqual(self.client.get(blok_url).json()['blok']['versi'], 1)
        stale = self.client.put(blok_url, body, format='json')
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()['diubah_oleh']['id'], '1000001')
        bad = self.client.put(blok_url, {**body, 'versi': 1, 'rak': [rak('PCK01')]}, format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()['errors'][0]['index'], 0)
        renamed = self.client.patch(blok_url, {'nama': 'Lantai bawah'}, format='json')
        self.assertEqual(renamed.json()['blok']['nama'], 'Lantai bawah')
        self.assertEqual(self.client.delete(blok_url).status_code, 204)
        self.assertEqual(self.client.get(blok_url).status_code, 404)

    def test_opname_needs_password(self):
        url = reverse('opname-tugas')
        self.assertEqual(self.client.get(url, {'periode': '2027-01'}).status_code, 403)
        self.assertEqual(self.client.post(reverse('opname-unlock'), {'password': 'x'}, format='json').status_code, 409)
        opname.set_password('rahasia')
        self.assertEqual(self.client.get(reverse('opname-akses')).json(), {'unlocked': False, 'password_set': True})
        self.assertEqual(self.client.post(reverse('opname-unlock'), {'password': 'salah'}, format='json').status_code, 403)
        self.assertEqual(self.client.post(reverse('opname-unlock'), {'password': 'rahasia'}, format='json').status_code, 200)
        periode = opname.current_periode().strftime('%Y-%m')
        response = self.client.put(f'{url}?periode={periode}', {'rows': [{'lokasi': 'RAK01', 'karyawan_id': '7'}]}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.client.post(reverse('opname-lock'))
        self.assertEqual(self.client.get(url, {'periode': periode}).status_code, 403)

    def test_lockout_after_five_wrong_tries(self):
        opname.set_password('rahasia')
        for _ in range(5):
            self.client.post(reverse('opname-unlock'), {'password': 'salah'}, format='json')
        response = self.client.post(reverse('opname-unlock'), {'password': 'rahasia'}, format='json')
        self.assertEqual(response.status_code, 429)

    def test_csv_upload(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        opname.set_password('rahasia')
        self.client.post(reverse('opname-unlock'), {'password': 'rahasia'}, format='json')
        periode = opname.current_periode().strftime('%Y-%m')
        upload = SimpleUploadedFile('t.csv', b'lokasi,karyawan_id\nRAK01,1\nRAK02,2\n', content_type='text/csv')
        preview = self.client.post(f"{reverse('opname-tugas-import')}?periode={periode}", {'file': upload})
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertTrue(preview.json()['can_confirm'])
        done = self.client.post(f"{reverse('opname-tugas-import-confirm')}?periode={periode}", {}, format='json')
        self.assertEqual(done.status_code, 201, done.content)
        self.assertEqual(TugasOpname.objects.count(), 2)
        download = self.client.get(reverse('opname-tugas-download'), {'periode': periode})
        self.assertIn(b'RAK02,2', download.content)
