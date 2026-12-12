from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from core.models import (
    Barang,
    BarangPindah,
    BarangSupplier,
    Customer,
    LokasiCustomer,
    LokasiStock,
    PenerimaanBarang,
    PurchaseOrder,
    ReferenceDocument,
    Stock,
    StockLog,
    Supplier,
    WorkOrder,
)
from core.permissions import SESSION_HRD_TOKEN, SESSION_MUST_CHANGE_PASSWORD
from core.purchasing import service
from core.sales import orders, reserve
from core.sales.stock import PostError


def qty(barang, lokasi):
    return Stock.objects.filter(barang_id=barang, lokasi_id=lokasi).values_list('qty', flat=True).first() or 0


def D(value):
    return Decimal(value)


class PurchaseFixture(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='1000001')
        self.supplier = Supplier.objects.create(id='SUP1', nama='Sumber')
        self.supplier2 = Supplier.objects.create(id='SUP2', nama='Lain')
        self.barang = Barang.objects.create(
            id='0001234', nama='Kertas', supplier_default=self.supplier, barcode='899001',
            hrg_beli_terakhir=D('45000'), hrg_beli_rata_rata=D('44500'),
        )
        self.barang2 = Barang.objects.create(
            id='0001235', nama='Pena', supplier_default=self.supplier, hrg_beli_terakhir=D('5000'),
        )
        self.gudang = LokasiStock.objects.create(id='GDG01', nama='Gudang', tipe='LANTAI')
        self.rak = LokasiStock.objects.create(id='RAK01', nama='Rak 1', tipe='RAK')

    def make_po(self, lines=None, supplier='SUP1', tanggal='2026-12-08'):
        if lines is None:
            lines = [{'barang': '0001234', 'qty': '10', 'dpp': '', 'ppn': '49500'}]
        return service.create_po({'supplier': supplier, 'tanggal': tanggal}, lines, self.user)

    def receive(self, po, lines):
        pb, _ = service.receive(po.pk, {'lines': lines}, self.user)
        return pb

    def correct(self, po, keterangan, lines, tanggal_edit=''):
        edit, _ = service.correct(
            po.pk, {'keterangan': keterangan, 'tanggal_edit': tanggal_edit, 'lines': lines}, self.user,
        )
        return edit

    def backdate_receipt(self, po, days):
        """Pretend the PB was posted ``days`` ago."""
        pb = PenerimaanBarang.objects.get(purchase_order=po)
        when = timezone.now() - timedelta(days=days)
        ReferenceDocument.objects.filter(pk=pb.pk).update(dibuat=when, update_terakhir=when)
        return timezone.localtime(when).date()


class SpecExampleTests(PurchaseFixture):
    """The worked example from the old spec (git show 07c6a30:docs/pembelian-flow.md)."""

    def test_example(self):
        po = self.make_po()
        self.assertEqual(po.dpp, D('450000.00'))
        self.assertEqual(po.ppn, D('49500.00'))
        self.assertEqual(service.po_status(po), 'OPEN')
        self.assertEqual(qty('0001234', 'GDG01'), 0)

        pb = self.receive(po, [{'barang': '0001234', 'qty': '8'}])
        detail = pb.details.get()
        self.assertEqual((detail.qty, detail.dpp, detail.ppn), (8, D('360000.00'), D('39600.00')))
        self.assertEqual((pb.dpp_final, pb.ppn_final), (D('360000.00'), D('39600.00')))
        self.assertEqual(service.po_status(po), 'RECEIVED')
        self.assertEqual(qty('0001234', 'GDG01'), 8)
        today = timezone.localdate()
        barang = Barang.objects.get(pk='0001234')
        self.assertEqual(barang.hrg_beli_terakhir, D('45000.00'))
        self.assertEqual(barang.hrg_beli_rata_rata, D('45000.00'))
        self.assertEqual(barang.tanggal_pertama_datang, today)
        self.assertEqual(barang.tanggal_terakhir_datang, today)
        self.assertEqual(barang.supplier_terakhir_id, 'SUP1')
        link = BarangSupplier.objects.get(barang=barang, supplier_id='SUP1')
        self.assertEqual((link.hrg_beli_terakhir, link.hrg_beli_rata_rata), (D('45000.00'), D('45000.00')))
        self.assertEqual(Stock.objects.get(barang=barang, lokasi_id='GDG01').update_terakhir, today)

        self.correct(po, 'BARANG_RUSAK', [
            {'barang': '0001234', 'qty_delta': '-2', 'dpp_terbaru': '270000', 'ppn_terbaru': '29700'},
        ])
        pb.refresh_from_db()
        self.assertEqual(pb.details.get().qty, 8)
        receipt = service.current_receipt(po.pk)['0001234']
        self.assertEqual((receipt['qty_now'], receipt['dpp_now'], receipt['ppn_now']), (6, D('270000.00'), D('29700.00')))
        self.assertEqual(qty('0001234', 'GDG01'), 6)
        barang.refresh_from_db()
        self.assertEqual(barang.hrg_beli_terakhir, D('45000.00'))
        self.assertEqual(barang.hrg_beli_rata_rata, D('45000.00'))
        # Receipt does not write a stock log, and neither does a correction that only draws the gudang.
        self.assertFalse(StockLog.objects.exists())

    def test_moving_average_with_stock_on_hand(self):
        Stock.objects.create(barang=self.barang, lokasi=self.gudang, qty=4)
        Barang.objects.filter(pk='0001234').update(hrg_beli_rata_rata=D('9000'))
        BarangSupplier.objects.create(
            barang=self.barang, supplier=self.supplier, hrg_beli_terakhir=D('9000'), hrg_beli_rata_rata=D('9000'),
        )
        po = self.make_po([{'barang': '0001234', 'qty': '8', 'dpp': '80000', 'ppn': '0'}])
        self.receive(po, [{'barang': '0001234', 'qty': '8'}])
        barang = Barang.objects.get(pk='0001234')
        self.assertEqual(barang.hrg_beli_rata_rata, D('9666.67'))
        self.assertEqual(qty('0001234', 'GDG01'), 12)
        # Supplier average: qty_posted was 0 so the link takes the unit price.
        self.assertEqual(BarangSupplier.objects.get(barang=barang, supplier=self.supplier).hrg_beli_rata_rata, D('10000.00'))

        po2 = self.make_po([{'barang': '0001234', 'qty': '4', 'dpp': '36000', 'ppn': '0'}])
        self.receive(po2, [{'barang': '0001234', 'qty': '4'}])
        link = BarangSupplier.objects.get(barang=barang, supplier=self.supplier)
        self.assertEqual(link.hrg_beli_rata_rata, D('9666.67'))  # (10000*8 + 36000) / 12

    def test_sold_stock_is_not_on_hand(self):
        LokasiStock.objects.create(id='OUT01', nama='Out', tipe='DELIVERY')
        Stock.objects.create(barang=self.barang, lokasi_id='OUT01', qty=50)
        po = self.make_po([{'barang': '0001234', 'qty': '10', 'dpp': '100000', 'ppn': '0'}])
        self.receive(po, [{'barang': '0001234', 'qty': '10'}])
        self.assertEqual(Barang.objects.get(pk='0001234').hrg_beli_rata_rata, D('10000.00'))


class PurchaseOrderTests(PurchaseFixture):
    def test_fill_uses_supplier_link_price(self):
        BarangSupplier.objects.create(barang=self.barang, supplier=self.supplier, hrg_beli_terakhir=D('0'))
        po = self.make_po([{'barang': '0001234', 'qty': '3'}])
        self.assertEqual(po.details.get().dpp, D('0.00'))
        po2 = self.make_po([{'barang': '0001234', 'qty': '3'}], supplier='SUP2')
        self.assertEqual(po2.details.get().dpp, D('135000.00'))

    def test_create_rejections(self):
        Supplier.objects.filter(pk='SUP2').update(aktif=False)
        Barang.objects.filter(pk='0001235').update(aktif=False)
        cases = [
            ({'supplier': 'SUP2', 'tanggal': '2026-12-08'}, [{'barang': '0001234', 'qty': '1'}], 'supplier'),
            ({'supplier': 'NOPE', 'tanggal': '2026-12-08'}, [{'barang': '0001234', 'qty': '1'}], 'supplier'),
            ({'supplier': 'SUP1', 'tanggal': ''}, [{'barang': '0001234', 'qty': '1'}], 'tanggal'),
            ({'supplier': 'SUP1', 'tanggal': '2026-12-08'}, [], 'lines'),
            ({'supplier': 'SUP1', 'tanggal': '2026-12-08'}, [{'barang': '0001235', 'qty': '1'}], 'barang'),
            ({'supplier': 'SUP1', 'tanggal': '2026-12-08'}, [{'barang': '0001234', 'qty': '0'}], 'qty'),
            ({'supplier': 'SUP1', 'tanggal': '2026-12-08'}, [{'barang': '0001234', 'qty': '1', 'dpp': '-5'}], 'dpp'),
            (
                {'supplier': 'SUP1', 'tanggal': '2026-12-08'},
                [{'barang': '0001234', 'qty': '1'}, {'barang': '0001234', 'qty': '2'}],
                'barang',
            ),
        ]
        for header, lines, field in cases:
            with self.subTest(field=field, header=header, lines=lines):
                with self.assertRaises(PostError) as ctx:
                    service.create_po(header, lines, self.user)
                self.assertIn(field, [error['field'] for error in ctx.exception.errors])
        self.assertFalse(PurchaseOrder.objects.exists())
        self.assertFalse(ReferenceDocument.objects.exists())

    def test_edit_open_order(self):
        po = self.make_po()
        created = po.dokumen.dibuat
        Barang.objects.filter(pk='0001234').update(aktif=False)
        service.edit_po(po.pk, {'tanggal': '2026-12-09'}, [
            {'barang': '0001234', 'qty': '5', 'dpp': '200000', 'ppn': '0'},
            {'barang': '0001235', 'qty': '2'},
        ], self.user)
        po.refresh_from_db()
        self.assertEqual(str(po.tanggal), '2026-12-09')
        self.assertEqual(po.details.count(), 2)
        self.assertEqual(po.dpp, D('210000.00'))
        self.assertEqual(po.dokumen.dibuat, created)

    def test_cancel(self):
        po = self.make_po()
        service.cancel_po(po.pk, self.user)
        self.assertEqual(service.po_status(PurchaseOrder.objects.get(pk=po.pk)), 'CANCELLED')
        for action in (
            lambda: service.cancel_po(po.pk, self.user),
            lambda: service.edit_po(po.pk, {'tanggal': '2026-12-08'}, [{'barang': '0001234', 'qty': '1'}], self.user),
            lambda: self.receive(po, [{'barang': '0001234', 'qty': '1'}]),
            lambda: self.correct(po, 'SALAH_KIRIM', [{'barang': '0001234', 'qty_delta': '1'}]),
        ):
            with self.assertRaises(PostError):
                action()

    def test_received_order_is_locked(self):
        po = self.make_po()
        self.receive(po, [{'barang': '0001234', 'qty': '10'}])
        with self.assertRaises(PostError):
            service.cancel_po(po.pk, self.user)
        with self.assertRaises(PostError):
            self.receive(po, [{'barang': '0001234', 'qty': '10'}])
        self.assertEqual(qty('0001234', 'GDG01'), 10)


class ReceiveTests(PurchaseFixture):
    def test_line_removed_and_over_qty(self):
        po = self.make_po([
            {'barang': '0001234', 'qty': '10', 'dpp': '450000', 'ppn': '0'},
            {'barang': '0001235', 'qty': '3', 'dpp': '15000', 'ppn': '0'},
        ])
        pb = self.receive(po, [{'barang': '0001234', 'qty': '12'}])
        self.assertEqual(pb.details.get().dpp, D('540000.00'))
        self.assertEqual(qty('0001235', 'GDG01'), 0)
        self.assertEqual(service.po_status(po), 'RECEIVED')

    def test_rejections(self):
        po = self.make_po()
        for lines, field in (
            ([{'barang': '0001235', 'qty': '1'}], 'barang'),
            ([{'barang': '0001234', 'qty': '0'}], 'qty'),
            ([], 'lines'),
        ):
            with self.subTest(lines=lines):
                with self.assertRaises(PostError) as ctx:
                    self.receive(po, lines)
                self.assertIn(field, [error['field'] for error in ctx.exception.errors])
        self.assertEqual(service.po_status(po), 'OPEN')

    def test_always_received_into_the_one_gudang(self):
        LokasiStock.objects.create(id='PCK01', nama='Packing', tipe='PACKING')
        po = self.make_po()
        # A lokasi sent by a client is ignored: there is only one gudang.
        service.receive(po.pk, {'lokasi': 'PCK01', 'lines': [{'barang': '0001234', 'qty': '3'}]}, self.user)
        self.assertEqual((qty('0001234', 'GDG01'), qty('0001234', 'PCK01')), (3, 0))

    @override_settings(GUDANG_ID='GDG09')
    def test_missing_gudang_writes_nothing(self):
        po = self.make_po()
        with self.assertRaises(PostError) as ctx:
            self.receive(po, [{'barang': '0001234', 'qty': '3'}])
        self.assertIn('gudang', [error['field'] for error in ctx.exception.errors])
        self.assertEqual(service.po_status(po), 'OPEN')
        self.assertFalse(Stock.objects.exists())

    def test_inactive_barang_and_supplier_still_received(self):
        po = self.make_po()
        Barang.objects.filter(pk='0001234').update(aktif=False)
        Supplier.objects.filter(pk='SUP1').update(aktif=False)
        self.receive(po, [{'barang': '0001234', 'qty': '10'}])
        self.assertEqual(qty('0001234', 'GDG01'), 10)


class LateCorrectionTests(PurchaseFixture):
    """Corrections posted long after the receipt."""

    def setUp(self):
        super().setUp()
        self.po = self.make_po([
            {'barang': '0001234', 'qty': '10', 'dpp': '450000', 'ppn': '49500'},
        ])
        self.receive(self.po, [{'barang': '0001234', 'qty': '10'}])
        self.pb_date = self.backdate_receipt(self.po, 35)

    def test_price_correction_a_month_later(self):
        edit = self.correct(self.po, 'SALAH_KIRIM', [
            {'barang': '0001234', 'qty_delta': '0', 'dpp_terbaru': '420000', 'ppn_terbaru': '46200'},
        ], tanggal_edit=(self.pb_date + timedelta(days=30)).isoformat())
        self.assertEqual(edit.details.get().qty_delta, 0)
        self.assertEqual(qty('0001234', 'GDG01'), 10)
        barang = Barang.objects.get(pk='0001234')
        self.assertEqual(barang.hrg_beli_terakhir, D('42000.00'))
        self.assertEqual(barang.hrg_beli_rata_rata, D('45000.00'))
        data = service.serialize_po(service.load_po(self.po.pk), detail=True)
        self.assertEqual(data['penerimaan']['dpp_now'], '420000.00')
        self.assertEqual(data['penerimaan']['dpp_final'], '450000.00')
        self.assertEqual(data['edits'][0]['dpp_selisih'], '-30000.00')
        self.assertEqual(data['edits'][0]['ppn_selisih'], '-3300.00')

    def test_tanggal_edit_window(self):
        for value in ((self.pb_date - timedelta(days=1)).isoformat(), (timezone.localdate() + timedelta(days=1)).isoformat()):
            with self.subTest(value=value), self.assertRaises(PostError):
                self.correct(self.po, 'SALAH_KIRIM', [{'barang': '0001234', 'qty_delta': '0'}], tanggal_edit=value)
        self.correct(self.po, 'SALAH_KIRIM', [{'barang': '0001234', 'qty_delta': '0'}], tanggal_edit=self.pb_date.isoformat())

    def test_negative_draws_from_rak_after_putaway(self):
        service.putaway({'rak': 'RAK01', 'barang': '0001234', 'qty': '8'}, self.user)
        self.assertEqual((qty('0001234', 'GDG01'), qty('0001234', 'RAK01')), (2, 8))
        edit = self.correct(self.po, 'BARANG_RUSAK', [{'barang': '0001234', 'qty_delta': '-5'}])
        self.assertEqual((qty('0001234', 'GDG01'), qty('0001234', 'RAK01')), (0, 5))
        log = StockLog.objects.get(reference_doc_id=edit.pk)
        self.assertEqual((log.dari_id, log.ke_id, log.qty), ('RAK01', 'GDG01', 3))
        receipt = service.current_receipt(self.po.pk)['0001234']
        self.assertEqual(receipt['qty_now'], 5)
        self.assertEqual(receipt['dpp_now'], D('225000.00'))  # suggestion scaled 450000 * 5 / 10

    def test_negative_beyond_stock_is_rejected(self):
        Stock.objects.filter(barang_id='0001234', lokasi_id='GDG01').update(qty=3)  # the rest was sold
        with self.assertRaises(PostError) as ctx:
            self.correct(self.po, 'SALAH_KIRIM', [{'barang': '0001234', 'qty_delta': '-5'}])
        self.assertEqual(ctx.exception.payload['available'], [{'lokasi': 'GDG01', 'available': 3}])
        self.assertEqual(qty('0001234', 'GDG01'), 3)
        self.assertFalse(self.po.edits.exists())

    def test_rules(self):
        cases = [
            ('BARANG_RUSAK', [{'barang': '0001234', 'qty_delta': '1'}], 'qty_delta'),
            ('BARANG_RUSAK', [{'barang': '0001235', 'qty_delta': '-1'}], 'barang'),
            ('SALAH_KIRIM', [{'barang': '0001235', 'qty_delta': '0'}], 'qty_delta'),
            ('SALAH_KIRIM', [{'barang': '0001234', 'qty_delta': '-11'}], 'qty_delta'),
            ('', [{'barang': '0001234', 'qty_delta': '0'}], 'keterangan'),
            ('SALAH_KIRIM', [], 'lines'),
        ]
        for keterangan, lines, field in cases:
            with self.subTest(keterangan=keterangan, lines=lines):
                with self.assertRaises(PostError) as ctx:
                    self.correct(self.po, keterangan, lines)
                self.assertIn(field, [error['field'] for error in ctx.exception.errors])

    def test_salah_kirim_adds_new_barang(self):
        self.correct(self.po, 'SALAH_KIRIM', [{'barang': '0001235', 'qty_delta': '4'}])
        self.assertEqual(qty('0001235', 'GDG01'), 4)
        receipt = service.current_receipt(self.po.pk)['0001235']
        self.assertEqual((receipt['pb_qty'], receipt['qty_now'], receipt['dpp_now']), (0, 4, D('20000.00')))
        barang = Barang.objects.get(pk='0001235')
        self.assertEqual(barang.supplier_terakhir_id, 'SUP1')
        self.assertEqual(barang.tanggal_terakhir_datang, timezone.localdate())
        self.assertEqual(barang.hrg_beli_rata_rata, D('5000.00'))
        # A later correction of the same barang treats it as already on the receipt.
        self.correct(self.po, 'BARANG_RUSAK', [{'barang': '0001235', 'qty_delta': '-1'}])
        self.assertEqual(service.current_receipt(self.po.pk)['0001235']['dpp_now'], D('15000.00'))

    def test_full_reversal_then_more(self):
        self.correct(self.po, 'SALAH_KIRIM', [
            {'barang': '0001234', 'qty_delta': '-10', 'dpp_terbaru': '0', 'ppn_terbaru': '0'},
        ])
        self.assertEqual(qty('0001234', 'GDG01'), 0)
        receipt = service.current_receipt(self.po.pk)['0001234']
        self.assertEqual((receipt['qty_now'], receipt['dpp_now']), (0, D('0.00')))
        # Price stays when qty is 0.
        self.assertEqual(Barang.objects.get(pk='0001234').hrg_beli_terakhir, D('45000.00'))
        self.correct(self.po, 'SALAH_KIRIM', [
            {'barang': '0001234', 'qty_delta': '2', 'dpp_terbaru': '96000', 'ppn_terbaru': '0'},
        ])
        self.assertEqual(qty('0001234', 'GDG01'), 2)
        self.assertEqual(Barang.objects.get(pk='0001234').hrg_beli_terakhir, D('48000.00'))

    def test_claimed_stock_is_not_drawn(self):
        customer = Customer.objects.create(id='CUST01', nama='Toko', alamat='Jl')
        lokasi_customer = LokasiCustomer.objects.create(
            customer=customer, alamat_toko='a', alamat_kirim='b', nama_pic='c',
        )
        order = orders.create_order(orders.KINDS['SO'], {
            'tanggal': '2026-12-08', 'customer_lokasi': str(lokasi_customer.pk),
            'jenis_alamat': 'ALAMAT_KIRIM', 'min_qty_ditunggu': '0',
        }, [{'barang': '0001234', 'qty_diminta': '8', 'min_qty_diminta': '1', 'msrp': '1', 'diskon': '0'}], self.user)
        with self.assertRaises(PostError):
            self.correct(self.po, 'BARANG_RUSAK', [{'barang': '0001234', 'qty_delta': '-3'}])
        self.correct(self.po, 'BARANG_RUSAK', [{'barang': '0001234', 'qty_delta': '-2'}])
        self.assertEqual(qty('0001234', 'GDG01'), 8)


class PendingOrderTests(PurchaseFixture):
    def test_receipt_releases_pending_order(self):
        customer = Customer.objects.create(id='CUST01', nama='Toko', alamat='Jl')
        lokasi_customer = LokasiCustomer.objects.create(
            customer=customer, alamat_toko='a', alamat_kirim='b', nama_pic='c',
        )
        order = orders.create_order(orders.KINDS['SO'], {
            'tanggal': '2026-12-08', 'customer_lokasi': str(lokasi_customer.pk),
            'jenis_alamat': 'ALAMAT_KIRIM', 'min_qty_ditunggu': '1',
        }, [{'barang': '0001234', 'qty_diminta': '10', 'min_qty_diminta': '5', 'msrp': '1', 'diskon': '0'}], self.user)
        self.assertTrue(reserve.is_pending(orders.KINDS['SO'], order))  # nothing written
        self.assertFalse(WorkOrder.objects.exists())
        po = self.make_po()
        pb, released = service.receive(po.pk, {'lines': [{'barang': '0001234', 'qty': '6'}]}, self.user)
        self.assertEqual(len(released), 1)
        self.assertEqual(WorkOrder.objects.get().details.get().qty_diminta, 6)
        line = order.details.get()
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (6, 6))
        od_line = order.dokumen.ditolak.details.get()
        self.assertEqual((od_line.qty_ditolak, od_line.alasan), (4, 'STOCK_KURANG'))


class PutawayTests(PurchaseFixture):
    def test_putaway(self):
        Stock.objects.create(barang=self.barang, lokasi=self.gudang, qty=5)
        move = service.putaway({'rak': 'RAK01', 'barang': '0001234', 'qty': '3'}, self.user)
        self.assertEqual((qty('0001234', 'GDG01'), qty('0001234', 'RAK01')), (2, 3))
        log = StockLog.objects.get()
        self.assertEqual((log.reference_doc_id, log.dari_id, log.ke_id, log.qty), (move.pk, 'GDG01', 'RAK01', 3))

    def test_rejections(self):
        Stock.objects.create(barang=self.barang, lokasi=self.gudang, qty=5)
        LokasiStock.objects.create(id='RAK02', nama='R2', tipe='RAK', aktif=False)
        LokasiStock.objects.create(id='PCK01', nama='Packing', tipe='PACKING')
        for raw in (
            {'rak': 'RAK02', 'barang': '0001234', 'qty': '1'},
            {'rak': 'PCK01', 'barang': '0001234', 'qty': '1'},
            {'rak': 'RAK01', 'barang': '0001234', 'qty': '6'},
            {'rak': 'RAK01', 'barang': '0001234', 'qty': '0'},
        ):
            with self.subTest(raw=raw), self.assertRaises(PostError):
                service.putaway(raw, self.user)
        self.assertFalse(BarangPindah.objects.exists())


class PurchasingApiTests(PurchaseFixture):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_HRD_TOKEN] = 'token'
        session[SESSION_MUST_CHANGE_PASSWORD] = False
        session.save()

    def test_full_cycle(self):
        response = self.client.post(reverse('purchasing-orders'), {
            'header': {'supplier': 'SUP1', 'tanggal': '2026-12-08'},
            'lines': [{'barang': '0001234', 'qty': '10', 'dpp': '', 'ppn': '49500'}],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        po_id = response.json()['id']
        self.assertEqual(response.json()['lines'][0]['dpp'], '450000.00')

        listing = self.client.get(reverse('purchasing-orders'), {'status': 'OPEN'}).json()
        self.assertEqual(listing['count'], 1)

        response = self.client.post(reverse('purchasing-order-receive', args=[po_id]), {
            'lines': [{'barang': '0001234', 'qty': '8'}],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['status'], 'RECEIVED')

        response = self.client.post(reverse('purchasing-order-correct', args=[po_id]), {
            'keterangan': 'BARANG_RUSAK',
            'lines': [{'barang': '0001234', 'qty_delta': '-2', 'dpp_terbaru': '270000', 'ppn_terbaru': '29700'}],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body['receipt'][0]['qty_now'], 6)
        self.assertEqual(body['edits'][0]['dpp_selisih'], '-90000.00')

        bad = self.client.post(reverse('purchasing-order-cancel', args=[po_id]))
        self.assertEqual(bad.status_code, 409)

        lookup = self.client.get(reverse('purchasing-lookup-barang'), {'q': '899001', 'supplier': 'SUP1'}).json()
        self.assertEqual(lookup[0]['last_price'], '45000.00')
        gudang = self.client.get(reverse('purchasing-lookup-gudang')).json()
        self.assertEqual((gudang['id'], gudang['ready'], [row['id'] for row in gudang['rak']]), ('GDG01', True, ['RAK01']))

        response = self.client.post(reverse('purchasing-putaway'), {
            'rak': 'RAK01', 'barang': '0001234', 'qty': '6',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        stock = self.client.get(reverse('purchasing-stock'), {'barang': '0001234'}).json()
        self.assertEqual({row['lokasi']: row['qty'] for row in stock}, {'GDG01': 0, 'RAK01': 6})
