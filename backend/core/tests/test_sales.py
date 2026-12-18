from decimal import Decimal

from django.utils import timezone
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from core.errors import PostError
from core.models import (
    Barang,
    BarangHilang,
    BarangRusak,
    Customer,
    DeliveryEdit,
    KonsinyasiLokasi,
    KonsinyasiPenjualan,
    KonsinyasiStock,
    KonsinyasiStockLog,
    LokasiCustomer,
    LokasiStock,
    OnlineStore,
    OrderDitolak,
    ReferenceDocument,
    SalesOrder,
    SalesOrderDetail,
    Stock,
    StockLog,
    StockOpname,
    StockReservasi,
    Supplier,
    WorkOrder,
)
from core.permissions import SESSION_HRD_TOKEN, SESSION_MUST_CHANGE_PASSWORD
from core.sales import checking, fulfillment, konsinyasi, orders, picking, reserve
from core.stock import computer_stock, write_off_balance
from core.tests.factories import create_order


def qty(barang, lokasi):
    return Stock.objects.filter(barang_id=barang, lokasi_id=lokasi).values_list('qty', flat=True).first() or 0


def pick(wo_id, user, packing, found, cek=True):
    """``user`` takes this work order on the warehouse app and finishes it: {claim id: qty found}.

    Then (``cek``) ``user`` also checks it, counting exactly what was picked and accepting any
    shortfall, which sets qty_ketemu and makes the Surat Jalan.
    """
    WorkOrder.objects.filter(pk=wo_id, picker__isnull=True).update(picker=user, diterima=timezone.now())
    result = picking.selesai(user, wo_id, packing, [{'id': claim_id, 'qty': qty} for claim_id, qty in found.items()])
    if cek and any(found.values()):
        WorkOrder.objects.filter(pk=wo_id).update(checker=user, checker_diterima=timezone.now())
        counts = [
            {'barang': barang, 'qty': qty}
            for barang, qty in WorkOrder.objects.get(pk=wo_id).details.values_list('barang_id', 'qty_dipick')
        ]
        checking.selesai(user, wo_id, counts, terima_selisih=True)
    return result


def kqty(barang, lokasi):
    return KonsinyasiStock.objects.filter(barang_id=barang, lokasi_id=lokasi).values_list('qty', flat=True).first() or 0


class SalesFixture(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='1000001')
        self.supplier = Supplier.objects.create(id='SUP1', nama='Sumber')
        self.barang = Barang.objects.create(
            id='0001234', nama='Kertas', supplier_default=self.supplier,
            hrg_beli_terakhir=Decimal('45000'), hrg_retail=Decimal('60000'),
        )
        self.barang2 = Barang.objects.create(
            id='0001235', nama='Pena', supplier_default=self.supplier,
            hrg_beli_terakhir=Decimal('5000'), hrg_retail=Decimal('10000'),
        )
        self.customer = Customer.objects.create(id='CUST01', nama='Toko Maju', alamat='Jl PT')
        self.lokasi_customer = LokasiCustomer.objects.create(
            id='CUST11', nama='Toko Ani', customer=self.customer, alamat_toko='Jl Toko', alamat_kirim='Jl Kirim',
            nama_pic='Ani', no_hp='0812',
        )
        for pk, tipe in (
            ('GDG01', 'LANTAI'), ('DLV01', 'DELIVERY'), ('OUT01', 'DELIVERY'),
            ('PCK01', 'PACKING'),
        ):
            LokasiStock.objects.create(id=pk, nama=pk, tipe=tipe)
        self.konsinyasi = KonsinyasiLokasi.objects.create(
            id='KNS01', nama='Konsinyasi', customer_lokasi=self.lokasi_customer,
        )
        Stock.objects.create(barang=self.barang, lokasi_id='GDG01', qty=6)

    def make_order(self, code='SO', lines=None, **header):
        kind = orders.KINDS[code]
        if kind.customer:
            raw_header = {
                'tanggal': '2026-12-08',
                'customer_lokasi': str(self.lokasi_customer.pk),
                'jenis_alamat': 'ALAMAT_KIRIM',
                'min_qty_ditunggu': '0',
            }
        else:
            raw_header = {'tanggal': '2026-12-08', 'online_store': '01'}
        raw_header.update(header)
        if lines is None:
            lines = [{'barang': '0001234', 'qty_diminta': '10', 'min_qty_diminta': '4', 'msrp': '52000.00', 'diskon': '5'}]
        return create_order(kind, raw_header, lines, self.user)

    def state(self, order):
        kind, order = orders.load_order(order.pk)
        return reserve.order_overview(kind, order, orders.details_of(kind, order))[0]

    def line(self, order, barang='0001234'):
        return order.details.get(barang_id=barang)


class WorkedExampleTests(SalesFixture):
    def test_spec_worked_example(self):
        order = self.make_order()
        line = self.line(order)
        # Asked 10, min 4, stock 6: allocated 6 at once, 4 rejected as STOCK_KURANG.
        self.assertEqual((line.qty_diminta, line.qty_komputer, line.qty_alokasi), (10, 6, 6))
        od = OrderDitolak.objects.get(order_id=order.pk)
        od_line = od.details.get()
        self.assertEqual((od_line.qty_ditolak, od_line.alasan), (4, 'STOCK_KURANG'))
        self.assertEqual(self.state(order), 'PROSES_GUDANG')
        work_order = WorkOrder.objects.get(order_id=order.pk)
        detail = work_order.details.get()
        self.assertEqual(detail.qty_order, 6)
        claim = StockReservasi.objects.get(work_order_detail=detail)
        self.assertEqual((claim.lokasi_id, claim.qty_reservasi, claim.qty_sisa), ('GDG01', 6, 6))
        self.assertEqual(qty('0001234', 'GDG01'), 6)
        self.assertEqual(computer_stock(['0001234'])['0001234'], 0)
        self.assertFalse(StockLog.objects.exists())

        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 5})
        claim.refresh_from_db()
        self.assertEqual((claim.qty_dipakai, claim.qty_dibatal), (5, 1))
        work_order.refresh_from_db()
        self.assertEqual((work_order.picker, work_order.packing_id), (self.user, 'PCK01'))
        self.assertIsNotNone(work_order.selesai)
        # The move to packing is logged under the work order: no Reservasi Packing document.
        move = StockLog.objects.get(ke_id='PCK01')
        self.assertEqual((move.reference_doc_id, move.dari_id, move.qty), (work_order.pk, 'GDG01', 5))
        opname = StockOpname.objects.get()
        self.assertEqual((opname.qty_komputer, opname.qty_fisik), (1, 0))
        self.assertEqual(qty('0001234', 'GDG01'), 0)
        self.assertEqual(qty('0001234', 'PCK01'), 5)
        lost = BarangHilang.objects.get()
        self.assertEqual((lost.lokasi_id, lost.qty, lost.sumber_id), ('GDG01', 1, work_order.pk))
        self.assertEqual(write_off_balance(BarangHilang), {'0001234': 1})
        detail.refresh_from_db()
        self.assertEqual((detail.qty_ketemu, detail.qty_order), (5, 6))
        self.assertEqual((claim.qty_reservasi, claim.qty_sisa), (6, 0))
        self.assertEqual(fulfillment.work_order_detail(work_order.pk)['lines'][0]['qty_hilang'], 1)
        self.assertEqual(fulfillment.work_order_detail(work_order.pk)['state'], 'READY')

        printed = fulfillment.print_data(work_order.pk)
        self.assertEqual(printed['lines'][0]['qty'], 5)
        self.assertEqual(printed['alamat'], 'Jl Kirim')

        fulfillment.post_load(work_order.pk, self.user)
        self.assertEqual(qty('0001234', 'PCK01'), 0)
        self.assertEqual(qty('0001234', 'DLV01'), 5)
        with self.assertRaises(PostError):
            fulfillment.post_load(work_order.pk, self.user)

        result = fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4}, 'SALAH_KIRIM', '2026-12-10')
        edit = DeliveryEdit.objects.get(pk=result['delivery_edit'])
        line = edit.details.get()
        self.assertEqual((line.qty_asli, line.qty_selisih), (5, -1))
        # The short unit goes back to the gudang it was picked from (decided 2026-12-09).
        self.assertEqual(qty('0001234', 'PCK01'), 0)
        self.assertEqual(qty('0001234', 'GDG01'), 1)
        self.assertEqual(qty('0001234', 'DLV01'), 0)
        self.assertEqual(qty('0001234', 'OUT01'), 4)
        back = StockLog.objects.get(reference_doc=edit.dokumen, qty__lt=0)
        self.assertEqual((back.dari_id, back.ke_id, back.qty), ('GDG01', 'DLV01', -1))
        self.assertEqual(fulfillment.work_order_detail(work_order.pk)['state'], 'CLOSED')

        filename, text = fulfillment.faktur_csv(work_order.pk)
        self.assertEqual(filename, f'faktur-{order.pk}.csv')
        header, row = [line.split(',') for line in text.strip().split('\n')]
        values = dict(zip(header, row))
        self.assertEqual(values['qty'], '4')
        self.assertEqual(values['nilai'], '197600.00')
        self.assertEqual(values['tanggal'], '2026-12-10')



class AllocationTests(SalesFixture):
    """Owner decisions 2026-12-12 (docs/design/order-ditolak.md): every order is decided when it is created."""

    def test_full_allocation(self):
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '5', 'min_qty_diminta': '2'}])
        line = self.line(order)
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (6, 5))
        self.assertFalse(OrderDitolak.objects.exists())
        self.assertEqual(WorkOrder.objects.get(order_id=order.pk).details.get().qty_order, 5)
        self.assertEqual(StockReservasi.objects.get().qty_reservasi, 5)  # equals qty_alokasi

    def test_below_min_without_ditunggu_is_rejected(self):
        order = self.make_order(lines=[
            {'barang': '0001234', 'qty_diminta': '3', 'min_qty_diminta': '1'},
            {'barang': '0001235', 'qty_diminta': '2', 'min_qty_diminta': '2'},
        ])
        Stock.objects.create(barang=self.barang2, lokasi_id='GDG01', qty=0)
        self.assertEqual(order.details.count(), 2)
        self.assertEqual(self.line(order, '0001235').qty_alokasi, 0)
        work_order = WorkOrder.objects.get(order_id=order.pk)
        self.assertEqual(list(work_order.details.values_list('barang_id', flat=True)), ['0001234'])
        od_line = OrderDitolak.objects.get(order_id=order.pk).details.get()
        self.assertEqual((od_line.barang_id, od_line.alasan, od_line.qty_ditolak), ('0001235', 'STOCK_KOSONG', 2))

        Stock.objects.create(barang=self.barang2, lokasi_id='PCK01', qty=50)  # packing is not available stock
        rak = LokasiStock.objects.create(id='RAK01', nama='Rak', tipe='RAK')
        Stock.objects.create(barang=self.barang2, lokasi=rak, qty=1)
        order = self.make_order(lines=[{'barang': '0001235', 'qty_diminta': '4', 'min_qty_diminta': '2'}])
        line = self.line(order, '0001235')
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (1, 0))
        od_line = OrderDitolak.objects.get(order_id=order.pk).details.get()
        self.assertEqual((od_line.alasan, od_line.min_qty_diminta, od_line.qty_ditolak), ('DI_BAWAH_MIN_QTY', 2, 4))

    def test_every_line_rejected_closes_without_work_order(self):
        order = self.make_order(lines=[{'barang': '0001235', 'qty_diminta': '2', 'min_qty_diminta': '0'}])
        self.assertEqual(self.line(order, '0001235').qty_alokasi, 0)
        self.assertFalse(WorkOrder.objects.filter(order_id=order.pk).exists())
        self.assertEqual(OrderDitolak.objects.get(order_id=order.pk).details.get().alasan, 'STOCK_KOSONG')
        self.assertEqual(self.state(order), 'CLOSED')

    def test_ditunggu_below_min_is_pending(self):
        order = self.make_order(min_qty_ditunggu='1', lines=[
            {'barang': '0001234', 'qty_diminta': '3', 'min_qty_diminta': '1'},
            {'barang': '0001235', 'qty_diminta': '2', 'min_qty_diminta': '2'},
        ])
        self.assertEqual(self.state(order), 'PENDING')
        self.assertEqual(
            list(order.details.values_list('qty_komputer', 'qty_alokasi')), [(None, None), (None, None)],
        )
        self.assertFalse(OrderDitolak.objects.exists())
        self.assertFalse(WorkOrder.objects.exists())
        self.assertEqual(computer_stock(['0001234'])['0001234'], 6)  # nothing claimed

    def test_ditunggu_with_every_min_met_allocates_short(self):
        order = self.make_order(min_qty_ditunggu='1')  # qty 10, min 4, stock 6
        self.assertEqual(self.line(order).qty_alokasi, 6)
        self.assertEqual(OrderDitolak.objects.get(order_id=order.pk).details.get().alasan, 'STOCK_KURANG')

    def test_existing_claims_are_not_computer_stock(self):
        self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '4'}])
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '4'}])
        line = self.line(order)
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (2, 2))

    def test_claims_walk_rak_first(self):
        rak = LokasiStock.objects.create(id='RAK01', nama='Rak', tipe='RAK')
        Stock.objects.create(barang=self.barang, lokasi=rak, qty=2)
        LokasiStock.objects.create(id='RAK02', nama='Rak mati', tipe='RAK', aktif=False)
        Stock.objects.create(barang=self.barang, lokasi_id='RAK02', qty=50)
        Stock.objects.create(barang=self.barang, lokasi_id='PCK01', qty=50)  # packing is not available stock
        self.assertEqual(computer_stock(['0001234'])['0001234'], 8)
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '5'}])
        claims = list(
            StockReservasi.objects.filter(work_order_detail__work_order__order_id=order.pk)
            .order_by('lokasi_id').values_list('lokasi_id', 'qty_reservasi')
        )
        self.assertEqual(claims, [('GDG01', 3), ('RAK01', 2)])

    def test_online_order_has_no_min(self):
        OnlineStore.objects.create(id='01', name='Toko Online', platform='SHOPEE')
        order = self.make_order('OO', lines=[
            {'barang': '0001234', 'qty_diminta': '8', 'hrg_jual': '', 'diskon_nominal': '1000'},
            {'barang': '0001235', 'qty_diminta': '1'},
        ])
        self.assertEqual(self.line(order).hrg_jual, Decimal('60000.00'))
        self.assertEqual(self.line(order).qty_alokasi, 6)
        details = {d.barang_id: d for d in OrderDitolak.objects.get(order_id=order.pk).details.all()}
        self.assertEqual((details['0001234'].alasan, details['0001234'].min_qty_diminta), ('STOCK_KURANG', None))
        self.assertEqual(details['0001235'].alasan, 'STOCK_KOSONG')
        self.assertEqual(self.state(order), 'PROSES_GUDANG')

    def test_konsinyasi_order_needs_one_lokasi(self):
        self.konsinyasi.aktif = False
        self.konsinyasi.save()
        with self.assertRaises(PostError):
            self.make_order('KO', lines=[{'barang': '0001234', 'qty_diminta': '1'}])

    def test_constraints(self):
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '3'}])
        line = self.line(order)
        for komputer, alokasi in ((2, 3), (None, 1), (5, 4), (5, -1)):
            with self.subTest(komputer=komputer, alokasi=alokasi):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    SalesOrderDetail.objects.filter(pk=line.pk).update(qty_komputer=komputer, qty_alokasi=alokasi)
        order = self.make_order(lines=[{'barang': '0001235', 'qty_diminta': '3', 'min_qty_diminta': '2'}])
        with self.assertRaises(IntegrityError), transaction.atomic():
            SalesOrderDetail.objects.filter(sales_order=order).update(qty_komputer=5, qty_alokasi=1)  # below min


class CsvConfirmTests(SalesFixture):
    # customer_lokasi and jenis_alamat are picked in the upload window, not in the file (owner, 2026-12-13).
    HEADER = 'grup,tanggal,min_qty_ditunggu,barang,qty_diminta,min_qty_diminta,msrp,diskon\n'

    def chosen(self, jenis='ALAMAT_KIRIM'):
        return {'customer_lokasi': str(self.lokasi_customer.pk), 'jenis_alamat': jenis}

    def rows(self, *rows):
        return self.HEADER + ''.join(
            f'{grup},2026-12-08,{ditunggu},{barang},{qty},{min_qty},,\n'
            for grup, ditunggu, barang, qty, min_qty in rows
        )

    def test_orders_share_stock_in_file_order_and_pending_takes_nothing(self):
        from core.sales.csv_import import confirm_orders, inspect_orders

        text = self.rows(
            ('1', 0, '0001234', 4, 0),
            ('2', 1, '0001234', 5, 5),   # 2 left, below min: PENDING, claims nothing
            ('3', 0, '0001234', 3, 0),   # still sees 2
            ('4', 0, '0001234', 1, 0),   # 0 left
        )
        preview, _ = inspect_orders('SO', text, self.chosen())
        self.assertTrue(preview['can_confirm'], preview['errors'])
        planned = [(o['result'], o['lines'][0]['qty_alokasi'], o['lines'][0]['alasan']) for o in preview['allocation']]
        self.assertEqual(planned, [
            ('ALLOCATE', 4, None), ('PENDING', None, None), ('ALLOCATE', 2, 'STOCK_KURANG'), ('ALLOCATE', 0, 'STOCK_KOSONG'),
        ])
        result, failure = confirm_orders('SO', text, self.user, self.chosen())
        self.assertIsNone(failure)
        created = result['created']
        self.assertEqual(len(created), 4)
        self.assertEqual(result['pending'], [created[1]])
        self.assertEqual(len(result['order_ditolak']), 2)
        self.assertEqual(len(result['work_orders']), 2)
        confirmed = []
        for doc_id in created:
            line = SalesOrder.objects.get(pk=doc_id).details.get()
            confirmed.append(line.qty_alokasi)
        # The preview matches confirm when stock is unchanged.
        self.assertEqual(confirmed, [row[1] for row in planned])
        self.assertEqual(
            [self.state(SalesOrder.objects.get(pk=pk)) for pk in created],
            ['PROSES_GUDANG', 'PENDING', 'PROSES_GUDANG', 'CLOSED'],
        )

    def test_csv_groups_and_header_checks(self):
        from core.sales.csv_import import confirm_orders, inspect_orders

        text = (
            self.HEADER
            + '1,2026-12-08,0,0001234,10,4,52000.00,5\n'
            + '1,2026-12-08,0,0001235,2,2,10000.00,0\n'
            + '2,2026-12-08,0,0001235,1,0,,\n'
        )
        preview, _ = inspect_orders('SO', text, self.chosen('ALAMAT_PT'))
        self.assertTrue(preview['can_confirm'], preview['errors'])
        self.assertEqual(preview['orders'], 2)
        result, failure = confirm_orders('SO', text, self.user, self.chosen('ALAMAT_PT'))
        self.assertIsNone(failure)
        self.assertEqual(len(result['created']), 2)
        # Every order of the file gets the lokasi and alamat picked in the window.
        self.assertEqual(
            set(SalesOrder.objects.filter(pk__in=result['created']).values_list('customer_lokasi_id', 'jenis_alamat')),
            {(self.lokasi_customer.pk, 'ALAMAT_PT')},
        )

        bad = text.replace('1,2026-12-08,0,0001235', '1,2026-12-09,0,0001235')
        preview, _ = inspect_orders('SO', bad, self.chosen())
        self.assertFalse(preview['can_confirm'])

        # Nothing picked, or a bad pick: no row errors, just the two choices.
        for chosen in (None, {'customer_lokasi': '999', 'jenis_alamat': 'ALAMAT_RUMAH'}):
            preview, _ = inspect_orders('SO', text, chosen)
            self.assertFalse(preview['can_confirm'])
            self.assertEqual({(e['field'], e['row']) for e in preview['errors']}, {('customer_lokasi', None), ('jenis_alamat', None)})

        # The old file with the two columns is refused.
        old_columns = 'grup,tanggal,customer_lokasi,jenis_alamat,min_qty_ditunggu,barang,qty_diminta\n'
        preview, _ = inspect_orders('KO', old_columns, self.chosen())
        self.assertFalse(preview['can_confirm'])

    def test_duplicate_barang_rejected(self):
        from core.sales.csv_import import confirm_orders, inspect_orders

        text = self.rows(('1', 0, '0001234', 1, 0), ('1', 0, '0001234', 2, 0))
        preview, _ = inspect_orders('SO', text, self.chosen())
        self.assertFalse(preview['can_confirm'])
        self.assertEqual(
            [(e['field'], e['row'], e['message']) for e in preview['errors']],
            [('barang', 2, 'Barang duplikat dalam satu order.')],
        )
        result, failure = confirm_orders('SO', text, self.user, self.chosen())
        self.assertIsNone(result)
        self.assertFalse(failure['can_confirm'])
        self.assertFalse(SalesOrder.objects.exists())


class PendingTests(SalesFixture):
    def pending(self, qty_diminta=5, min_qty=5, **kwargs):
        return self.make_order(
            min_qty_ditunggu='1',
            lines=[{'barang': '0001234', 'qty_diminta': str(qty_diminta), 'min_qty_diminta': str(min_qty)}],
            **kwargs,
        )

    def test_no_manual_reservasi_cancel(self):
        # Owner 2026-12-12: the admin cannot cancel a claim; qty_dibatal comes only from the picker or an order cancel.
        self.assertFalse(hasattr(fulfillment, 'post_cancel'))
        self.assertFalse(hasattr(fulfillment, 'preview_cancel'))
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '5'}])
        detail = fulfillment.work_order_detail(WorkOrder.objects.get(order_id=order.pk).pk)
        self.assertNotIn('can_cancel', detail)
        self.assertEqual(detail['lines'][0]['qty_order'], 5)

    def test_not_enough_stays_pending_and_oldest_wins(self):
        Stock.objects.filter(barang=self.barang).update(qty=0)
        newer = self.pending(min_qty=5, tanggal='2026-12-09')
        older = self.pending(min_qty=5, tanggal='2026-12-01', customer_lokasi=str(self.lokasi_customer.pk))
        Stock.objects.filter(barang=self.barang).update(qty=4)
        self.assertEqual(reserve.release_pending(reserve.pending_candidates(['0001234']), self.user), [])
        self.assertEqual(self.state(older), 'PENDING')
        Stock.objects.filter(barang=self.barang).update(qty=7)
        created = reserve.release_pending(reserve.pending_candidates(['0001234']), self.user)
        self.assertEqual(len(created), 1)
        self.assertEqual(self.state(older), 'PROSES_GUDANG')
        self.assertEqual(self.state(newer), 'PENDING')

    def test_cancel_only_pending_and_batal_never_released(self):
        waiting = self.pending(qty_diminta=10, min_qty=7)
        reserve.cancel_order(waiting.pk, self.user)
        waiting.refresh_from_db()
        self.assertTrue(waiting.batal)
        self.assertEqual(self.state(waiting), 'BATAL')
        self.assertIsNone(self.line(waiting).qty_alokasi)
        self.assertFalse(OrderDitolak.objects.exists())
        with self.assertRaises(PostError):
            reserve.cancel_order(waiting.pk, self.user)
        Stock.objects.filter(barang=self.barang).update(qty=50)
        self.assertEqual(reserve.pending_candidates(['0001234']), [])

        allocated = self.make_order()
        with self.assertRaises(PostError) as caught:
            reserve.cancel_order(allocated.pk, self.user)
        self.assertEqual(caught.exception.status, 409)

    def test_no_jenis_alamat_change_while_pending(self):
        waiting = self.pending(qty_diminta=10, min_qty=7)
        with self.assertRaises(PostError):
            orders.update_jenis_alamat(waiting.pk, 'ALAMAT_PT')
        allocated = self.make_order()
        orders.update_jenis_alamat(allocated.pk, 'ALAMAT_PT')


class PendingReserveTests(SalesFixture):
    """docs/design/pending-reserve.md: the admin holds free stock for a PENDING order."""

    def pending(self, qty_diminta, min_qty, tanggal='2026-12-08'):
        return self.make_order(
            min_qty_ditunggu='1', tanggal=tanggal,
            lines=[{'barang': '0001234', 'qty_diminta': str(qty_diminta), 'min_qty_diminta': str(min_qty)}],
        )

    def claims(self, order):
        return list(StockReservasi.objects.filter(order_id=order.pk).values_list('lokasi_id', 'qty_reservasi'))

    def test_reserve_holds_stock_and_allocation_counts_it(self):
        waiting = self.pending(10, 8)  # 6 on the lantai, below min 8
        preview = reserve.preview_reserve([waiting.pk])
        self.assertEqual(
            [(l['qty_diminta'], l['qty_reserved'], l['computer_stock'], l['reserve']) for l in preview['orders'][0]['lines']],
            [(10, 0, 6, 6)],
        )
        self.assertFalse(WorkOrder.objects.exists())
        result = reserve.post_reserve([waiting.pk], self.user)
        self.assertEqual(result['orders'][0]['reserved'], 6)
        # Still PENDING: no snapshot, no OD, and no work order (owner, 2026-12-13): the claim
        # is held on the order and barang.
        self.assertEqual(self.state(waiting), 'PENDING')
        line = self.line(waiting)
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (None, None))
        self.assertFalse(OrderDitolak.objects.exists())
        self.assertFalse(WorkOrder.objects.exists())
        self.assertEqual(self.claims(waiting), [('GDG01', 6)])
        self.assertIsNone(StockReservasi.objects.get().work_order_detail)
        self.assertEqual(computer_stock(['0001234'])['0001234'], 0)

        # A new order cannot take the held stock.
        newer = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '3', 'min_qty_diminta': '0'}])
        self.assertEqual(self.line(newer).qty_alokasi, 0)

        # A press that finds nothing new writes nothing.
        self.assertEqual(reserve.post_reserve([waiting.pk], self.user)['orders'][0]['reserved'], 0)
        self.assertEqual(StockReservasi.objects.count(), 1)

        # The jenis alamat still cannot change: there is no work order in the gudang.
        with self.assertRaises(PostError) as caught:
            orders.update_jenis_alamat(waiting.pk, 'ALAMAT_PT')
        self.assertEqual(caught.exception.status, 409)

        # Stock goes up by 3: 3 free + 6 held = 9 >= min 8, so the order is allocated, and only
        # now is its work order created, dated today, with the held claim moved onto it.
        candidates = reserve.pending_candidates(['0001234'])
        self.assertIn(waiting.pk, candidates)
        Stock.objects.filter(barang=self.barang).update(qty=9)
        released = reserve.release_pending(candidates, self.user)
        work_order = WorkOrder.objects.get(order_id=waiting.pk)
        self.assertEqual(released, [work_order.pk])
        self.assertEqual(work_order.tanggal, timezone.localdate())
        line = self.line(waiting)
        self.assertEqual((line.qty_komputer, line.qty_alokasi), (9, 9))
        od_line = OrderDitolak.objects.get(order_id=waiting.pk).details.get()
        self.assertEqual((od_line.qty_ditolak, od_line.alasan), (1, 'STOCK_KURANG'))
        self.assertEqual(WorkOrder.objects.filter(order_id=waiting.pk).count(), 1)
        self.assertEqual(work_order.details.get().qty_order, 9)
        # The top-up on the same lokasi raised the one reservasi, now on the work-order line.
        self.assertEqual(self.claims(waiting), [('GDG01', 9)])
        self.assertEqual(StockReservasi.objects.get().work_order_detail, work_order.details.get())
        self.assertEqual(self.state(waiting), 'PROSES_GUDANG')
        with self.assertRaises(PostError):
            reserve.post_reserve([waiting.pk], self.user)

    def test_several_orders_oldest_first_and_top_up(self):
        Stock.objects.filter(barang=self.barang).update(qty=4)
        newer = self.pending(5, 5, tanggal='2026-12-09')
        older = self.pending(5, 5, tanggal='2026-12-01')
        preview = reserve.preview_reserve([newer.pk, older.pk])
        self.assertEqual([(o['order'], o['lines'][0]['reserve']) for o in preview['orders']], [(older.pk, 4), (newer.pk, 0)])
        result = reserve.post_reserve([newer.pk, older.pk], self.user)
        self.assertEqual([(o['order'], o['reserved']) for o in result['orders']], [(older.pk, 4), (newer.pk, 0)])
        self.assertFalse(WorkOrder.objects.filter(order_id=newer.pk).exists())

        rak = LokasiStock.objects.create(id='RAK01', nama='Rak', tipe='RAK')
        Stock.objects.create(barang=self.barang, lokasi=rak, qty=3)  # 3 free now, rak first
        result = reserve.post_reserve([older.pk, newer.pk], self.user)
        self.assertEqual([o['reserved'] for o in result['orders']], [1, 2])
        self.assertEqual(sorted(self.claims(older)), [('GDG01', 4), ('RAK01', 1)])
        self.assertEqual(self.claims(newer), [('RAK01', 2)])
        self.assertFalse(WorkOrder.objects.exists())

        # The release: older is covered by what it holds; newer (2 held, 0 free) waits.
        self.assertEqual(len(reserve.release_pending(reserve.pending_candidates(['0001234']), self.user)), 1)
        self.assertEqual(self.state(older), 'PROSES_GUDANG')
        self.assertEqual(self.state(newer), 'PENDING')
        self.assertEqual(WorkOrder.objects.get(order_id=older.pk).details.get().qty_order, 5)
        self.assertEqual(
            sorted(StockReservasi.objects.filter(order_id=older.pk).values_list('lokasi_id', 'work_order_detail__qty_order')),
            [('GDG01', 5), ('RAK01', 5)],
        )
        self.assertFalse(WorkOrder.objects.filter(order_id=newer.pk).exists())

    def test_cancel_holding_order_frees_claims_and_releases(self):
        holder = self.pending(10, 8)
        reserve.post_reserve([holder.pk], self.user)
        other = self.pending(5, 5, tanggal='2026-12-09')
        self.assertEqual(self.state(other), 'PENDING')
        released = reserve.cancel_order(holder.pk, self.user)
        self.assertEqual(len(released), 1)
        # The held claim is closed: its open qty goes to qty_dibatal, no document is written.
        held = StockReservasi.objects.get(order_id=holder.pk)
        self.assertEqual((held.qty_reservasi, held.qty_dipakai, held.qty_dibatal, held.qty_sisa), (6, 0, 6, 0))
        self.assertFalse(ReferenceDocument.objects.filter(document_type='RB').exists())
        self.assertEqual(self.state(holder), 'BATAL')
        self.assertFalse(WorkOrder.objects.filter(order_id=holder.pk).exists())
        self.assertEqual(self.state(other), 'PROSES_GUDANG')
        self.assertEqual(computer_stock(['0001234'])['0001234'], 1)

    def test_only_pending_customer_orders(self):
        allocated = self.make_order()
        for ids in ([], [allocated.pk], ['A80XX0000001'], 'not-a-list'):
            with self.assertRaises(PostError):
                reserve.post_reserve(ids, self.user)
        self.assertFalse(StockReservasi.objects.exclude(work_order_detail__work_order__order_id=allocated.pk).exists())


class PickingAndAgreementTests(SalesFixture):
    def reserved(self, **kwargs):
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '4', 'min_qty_diminta': '0'}], **kwargs)
        work_order = WorkOrder.objects.get(order_id=order.pk)
        claim = StockReservasi.objects.get(work_order_detail__work_order=work_order)
        return order, work_order, claim

    def test_picking_requires_every_open_claim_and_posts_once(self):
        _, work_order, claim = self.reserved()
        with self.assertRaises(PostError):
            pick(work_order.pk, self.user, 'PCK01', {})
        with self.assertRaises(PostError):
            pick(work_order.pk, self.user, 'DLV01', {claim.pk: 4})
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        self.assertFalse(StockOpname.objects.exists())
        with self.assertRaises(PostError):
            pick(work_order.pk, self.user, 'PCK01', {claim.pk: 4})

    def test_nothing_found_closes(self):
        _, work_order, claim = self.reserved()
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 0})
        self.assertEqual(fulfillment.work_order_detail(work_order.pk)['state'], 'CLOSED')
        claim.refresh_from_db()
        self.assertEqual((claim.qty_dipakai, claim.qty_dibatal, claim.qty_sisa), (0, 4, 0))
        # Nothing went to packing, so the work order has no packing area.
        work_order.refresh_from_db()
        self.assertIsNone(work_order.packing)
        self.assertEqual(
            fulfillment._penalty_users(work_order)['short_pack'],
            [{'barang': '0001234', 'picker': self.user.username, 'stock_opname_user': self.user.username}],
        )
        self.assertEqual(qty('0001234', 'GDG01'), 2)
        with self.assertRaises(PostError):
            fulfillment.print_data(work_order.pk)

    def test_extra_units_and_konsinyasi_destination(self):
        order = self.make_order('KO', lines=[{'barang': '0001234', 'qty_diminta': '3'}])
        work_order = WorkOrder.objects.get(order_id=order.pk)
        claim = StockReservasi.objects.get(work_order_detail__work_order=work_order)
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 3})
        fulfillment.post_load(work_order.pk, self.user)
        with self.assertRaises(PostError):
            fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 10}, 'BARANG_RUSAK')
        preview = fulfillment.preview_agreement(work_order.pk, {'0001234': 5}, 'BARANG_RUSAK')
        self.assertEqual(preview['konsinyasi'], 'KNS01')
        self.assertEqual(sum(move.get('konsinyasi', 0) for move in preview['moves']), 5)
        fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 5}, 'BARANG_RUSAK')
        # The gudang's stock leaves to OUT01; the store's KonsinyasiStock follows it.
        self.assertEqual(qty('0001234', 'OUT01'), 5)
        self.assertEqual(kqty('0001234', 'KNS01'), 5)
        self.assertEqual(qty('0001234', 'GDG01'), 1)
        self.assertIsNone(fulfillment.faktur_csv(work_order.pk))

        # Delivery edit after close: returns must still be at the store.
        with self.assertRaises(PostError):
            Stock.objects.filter(barang=self.barang, lokasi_id='OUT01').update(qty=50)
            KonsinyasiStock.objects.filter(barang=self.barang).update(qty=1)
            fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, 'SALAH_KIRIM')
        Stock.objects.filter(barang=self.barang, lokasi_id='OUT01').update(qty=5)
        KonsinyasiStock.objects.filter(barang=self.barang).update(qty=5)
        result = fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, 'SALAH_KIRIM')
        self.assertEqual((qty('0001234', 'OUT01'), kqty('0001234', 'KNS01'), qty('0001234', 'GDG01')), (3, 3, 3))
        result = fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 2}, 'BARANG_RUSAK')
        rusak = BarangRusak.objects.get(sumber_id=result['delivery_edit'])
        self.assertEqual((rusak.lokasi_id, rusak.qty), ('OUT01', 1))
        self.assertEqual((qty('0001234', 'OUT01'), kqty('0001234', 'KNS01')), (2, 2))
        self.assertEqual(
            list(KonsinyasiStockLog.objects.order_by('pk').values_list('qty', flat=True)), [2, 3, -2, -1],
        )

    def test_matching_agreement_has_no_delivery_edit(self):
        _, work_order, claim = self.reserved()
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        result = fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4})
        self.assertIsNone(result['delivery_edit'])
        self.assertEqual(StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id='OUT01').count(), 1)
        self.assertEqual(qty('0001234', 'OUT01'), 4)
        with self.assertRaises(PostError):
            fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4})

    def test_customer_keeps_nothing(self):
        _, work_order, claim = self.reserved()
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        waiting = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '5', 'min_qty_diminta': '5'}], min_qty_ditunggu='1')
        self.assertEqual(computer_stock(['0001234'])['0001234'], 2)
        result = fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 0}, 'SALAH_KIRIM')
        edit = DeliveryEdit.objects.get(pk=result['delivery_edit'])
        self.assertEqual(edit.details.get().qty_final, 0)
        self.assertEqual(qty('0001234', 'PCK01'), 0)
        self.assertEqual(qty('0001234', 'GDG01'), 6)
        # The return released the PENDING order.
        self.assertEqual(len(result['work_orders_created']), 1)
        self.assertEqual(WorkOrder.objects.get(order_id=waiting.pk).details.get().qty_order, 5)
        self.assertEqual(qty('0001234', 'DLV01'), 0)
        self.assertEqual(qty('0001234', 'OUT01'), 0)
        self.assertFalse(StockLog.objects.filter(dari_id='DLV01').exists())
        self.assertEqual(fulfillment.work_order_detail(work_order.pk)['state'], 'CLOSED')
        self.assertIsNone(fulfillment.faktur_csv(work_order.pk))

    def test_rusak_short_units_become_barang_rusak(self):
        """Owner 2026-12-11: at the agreement, short units with alasan Barang Rusak are a BR, not sellable."""
        _, work_order, claim = self.reserved()
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        waiting = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '5', 'min_qty_diminta': '5'}], min_qty_ditunggu='1')
        preview = fulfillment.preview_agreement(work_order.pk, {'0001234': 1}, 'BARANG_RUSAK')
        self.assertIn({'kind': 'RUSAK', 'barang': '0001234', 'dari': 'DLV01', 'ke': 'RUSAK', 'qty': 3}, preview['moves'])
        result = fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 1}, 'BARANG_RUSAK')
        rusak = BarangRusak.objects.get()
        self.assertEqual((rusak.lokasi_id, rusak.qty, rusak.sumber_id), ('DLV01', 3, result['delivery_edit']))
        self.assertEqual((qty('0001234', 'DLV01'), qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (0, 1, 2))
        self.assertEqual(result['work_orders_created'], [])
        self.assertFalse(WorkOrder.objects.filter(order_id=waiting.pk).exists())

    def test_returns_split_across_two_claims(self):
        rak = LokasiStock.objects.create(id='RAK01', nama='Rak', tipe='RAK')
        Stock.objects.create(barang=self.barang, lokasi=rak, qty=2)
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '8', 'min_qty_diminta': '0'}])
        work_order = WorkOrder.objects.get(order_id=order.pk)
        claims = {c.lokasi_id: c for c in StockReservasi.objects.filter(work_order_detail__work_order=work_order)}
        pick(work_order.pk, self.user, 'PCK01', {claims['GDG01'].pk: 6, claims['RAK01'].pk: 2})
        fulfillment.post_load(work_order.pk, self.user)
        # One load log per barang from the work order's packing area (both claims were packed there).
        self.assertEqual(StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id='DLV01').count(), 1)
        result = fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 1}, 'SALAH_KIRIM', '2026-12-11')
        returns = StockLog.objects.filter(reference_doc_id=result['delivery_edit'], qty__lt=0)
        self.assertEqual(sum(log.qty for log in returns), -7)
        self.assertEqual({log.dari_id for log in returns}, {'GDG01'})  # rak picks return to the lantai
        self.assertEqual(qty('0001234', 'PCK01'), 0)
        self.assertEqual(qty('0001234', 'GDG01'), 7)
        self.assertEqual(qty('0001234', 'RAK01'), 0)
        self.assertEqual(qty('0001234', 'OUT01'), 1)
        filename, text = fulfillment.faktur_csv(work_order.pk)
        self.assertIn('2026-12-11', text)

    def test_mismatch_requires_alasan(self):
        _, work_order, claim = self.reserved()
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        with self.assertRaises(PostError):
            fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 3})
        self.assertFalse(DeliveryEdit.objects.exists())


class DeliveryEditAfterCloseTests(SalesFixture):
    """Owner decisions 2026-12-11: any number of DEs on a closed, delivered order;
    returns go to the gudang (Salah Kirim) or a Barang Rusak document (Barang Rusak);
    increases come from sellable stock."""

    reserved = PickingAndAgreementTests.reserved

    def closed(self):
        _, work_order, claim = self.reserved()
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        return work_order

    def test_not_before_close(self):
        work_order = self.closed()
        self.assertFalse(fulfillment.work_order_detail(work_order.pk)['can_delivery_edit'])
        with self.assertRaises(PostError):
            fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, 'SALAH_KIRIM')

    def test_returns_and_increase_chain(self):
        work_order = self.closed()
        fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4})
        self.assertTrue(fulfillment.work_order_detail(work_order.pk)['can_delivery_edit'])
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (4, 2))

        # Salah Kirim: one unit back to the gudang floor.
        first = fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, 'SALAH_KIRIM', '2026-12-11')
        line = DeliveryEdit.objects.get(pk=first['delivery_edit']).details.get()
        self.assertEqual((line.qty_asli, line.qty_selisih), (4, -1))
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (3, 3))

        # Barang Rusak: starts from 3, two units leave OUT01 into an open BR.
        second = fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 1}, 'BARANG_RUSAK')
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (1, 3))
        rusak = BarangRusak.objects.get()
        self.assertEqual((rusak.lokasi_id, rusak.qty, rusak.sumber_id), ('OUT01', 2, second['delivery_edit']))
        self.assertEqual(write_off_balance(BarangRusak), {'0001234': 2})

        # Increase: one unit from sellable stock.
        last = fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 2}, 'SALAH_KIRIM')
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (2, 2))
        self.assertEqual(DeliveryEdit.objects.filter(order_id=work_order.order_id).count(), 3)

        _, text = fulfillment.faktur_csv(work_order.pk)
        row = text.splitlines()[1].split(',')
        self.assertIn(last['delivery_edit'], row)
        self.assertIn('2', row)

    def test_salah_kirim_return_releases_pending(self):
        work_order = self.closed()
        fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4})
        waiting = self.make_order(
            lines=[{'barang': '0001234', 'qty_diminta': '3', 'min_qty_diminta': '3'}], min_qty_ditunggu='1',
        )
        self.assertEqual(self.state(waiting), 'PENDING')  # 2 on the lantai
        result = fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, 'SALAH_KIRIM')
        self.assertEqual(len(result['work_orders_created']), 1)
        self.assertEqual(self.state(waiting), 'PROSES_GUDANG')

    def test_refuses_unchanged_and_short_stock(self):
        work_order = self.closed()
        fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4})
        with self.assertRaises(PostError):
            fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 4}, 'SALAH_KIRIM')
        with self.assertRaises(PostError):
            fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 50}, 'SALAH_KIRIM')
        with self.assertRaises(PostError):
            fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, None)
        self.assertEqual(qty('0001234', 'OUT01'), 4)


class KonsinyasiPenjualanTests(SalesFixture):
    def test_post_and_reject_duplicate_month(self):
        KonsinyasiStock.objects.create(barang=self.barang, lokasi=self.konsinyasi, qty=5)
        doc_id = konsinyasi.create_from_form(
            {'periode': '2026-11', 'lokasi': 'KNS01'},
            [{'barang': '0001234', 'qty': '2', 'diskon_persentase': '10'}],
            self.user,
        )
        self.assertEqual(kqty('0001234', 'KNS01'), 3)
        log = KonsinyasiStockLog.objects.get(reference_doc_id=doc_id)
        self.assertEqual((log.lokasi_id, log.qty), ('KNS01', -2))
        # The gudang's Stock is not touched: it sent the units to OUT01 at the KO agreement.
        self.assertFalse(StockLog.objects.filter(reference_doc_id=doc_id).exists())
        filename, text = konsinyasi.download_csv(doc_id)
        self.assertTrue(text.strip().endswith('108000.00'))
        with self.assertRaises(PostError):
            konsinyasi.create_from_form(
                {'periode': '2026-11-01', 'lokasi': 'KNS01'}, [{'barang': '0001234', 'qty': '1'}], self.user,
            )
        with self.assertRaises(PostError):
            konsinyasi.create_from_form(
                {'periode': '2026-12-01', 'lokasi': 'KNS01'}, [{'barang': '0001234', 'qty': '9'}], self.user,
            )
        self.assertEqual(KonsinyasiPenjualan.objects.count(), 1)


class SalesApiTests(SalesFixture):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_HRD_TOKEN] = 'token'
        session[SESSION_MUST_CHANGE_PASSWORD] = False
        session.save()

    def test_import_allocates_and_order_ditolak_api(self):
        # Orders are created only from CSV.
        response = self.client.post(reverse('sales-orders'), {'type': 'SO'}, format='json')
        self.assertEqual(response.status_code, 405)
        text = (
            'grup,tanggal,min_qty_ditunggu,barang,qty_diminta,min_qty_diminta,msrp,diskon\n'
            '1,2026-12-08,0,0001234,10,4,,\n'
            '1,2026-12-08,0,0001235,3,0,,\n'
            '2,2026-12-08,1,0001235,3,3,,\n'
        )
        # The upload window's lokasi list gives the address of each jenis alamat (KO: konsinyasi lokasi only).
        lokasi = self.client.get(reverse('sales-orders-lokasi') + '?type=SO').json()['results']
        self.assertEqual(lokasi[0]['alamat'], {'ALAMAT_KIRIM': 'Jl Kirim', 'ALAMAT_TOKO': 'Jl Toko', 'ALAMAT_PT': 'Jl PT'})
        self.assertEqual([row['konsinyasi_lokasi'] for row in self.client.get(reverse('sales-orders-lokasi') + '?type=KO').json()['results']], ['KNS01'])
        picked = f'?type=SO&customer_lokasi={self.lokasi_customer.pk}&jenis_alamat=ALAMAT_KIRIM'
        response = self.client.post(
            reverse('sales-orders-import') + picked,
            {'file': SimpleUploadedFile('so.csv', text.encode('utf-8'), content_type='text/csv')},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['can_confirm'], response.content)
        self.assertEqual([o['result'] for o in response.json()['allocation']], ['ALLOCATE', 'PENDING'])
        response = self.client.post(reverse('sales-orders-import-confirm') + picked, {}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        order_id, pending_id = body['created']
        self.assertEqual(body['pending'], [pending_id])

        data = self.client.get(reverse('sales-order-detail', args=[order_id])).json()
        self.assertEqual(data['state'], 'PROSES_GUDANG')
        self.assertEqual(data['order_ditolak'], body['order_ditolak'][0])
        self.assertEqual(
            [(l['qty_diminta'], l['qty_komputer'], l['qty_alokasi']) for l in data['lines']], [(10, 6, 6), (3, 0, 0)],
        )
        self.assertEqual(self.client.get(reverse('sales-work-order', args=[data['work_order']])).json()['state'], 'PROSES_GUDANG')
        self.assertEqual(self.client.get(reverse('sales-orders'), {'state': 'PROSES_GUDANG'}).json()['count'], 1)

        od = self.client.get(reverse('sales-order-ditolak-detail', args=[data['order_ditolak']])).json()
        self.assertEqual(od['order'], order_id)
        self.assertEqual([(l['barang'], l['qty_ditolak'], l['alasan']) for l in od['lines']], [
            ('0001234', 4, 'STOCK_KURANG'), ('0001235', 3, 'STOCK_KOSONG'),
        ])
        listing = self.client.get(reverse('sales-order-ditolak'), {'type': 'SO', 'customer': 'CUST01'}).json()
        self.assertEqual(listing['count'], 1)
        self.assertEqual(self.client.get(reverse('sales-order-ditolak'), {'type': 'OO'}).json()['count'], 0)

        pending = self.client.get(reverse('sales-order-detail', args=[pending_id])).json()
        self.assertEqual((pending['state'], pending['can_cancel']), ('PENDING', True))
        self.assertEqual(pending['lines'][0]['computer_stock'], 0)
        self.assertEqual(self.client.put(reverse('sales-order-detail', args=[pending_id]), {}, format='json').status_code, 405)
        self.assertEqual(self.client.delete(reverse('sales-order-detail', args=[pending_id])).status_code, 405)
        response = self.client.patch(reverse('sales-order-alamat', args=[pending_id]), {'jenis_alamat': 'ALAMAT_PT'}, format='json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.client.post(reverse('sales-order-cancel', args=[order_id])).status_code, 409)
        response = self.client.post(reverse('sales-order-cancel', args=[pending_id]))
        self.assertEqual(response.json()['state'], 'BATAL')

    def test_reserve_api(self):
        waiting = self.make_order(
            min_qty_ditunggu='1', lines=[{'barang': '0001234', 'qty_diminta': '10', 'min_qty_diminta': '8'}],
        )
        response = self.client.post(reverse('sales-orders-reserve-preview'), {'orders': [waiting.pk]}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['can_post'])
        response = self.client.post(reverse('sales-orders-reserve'), {'orders': [waiting.pk]}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        data = self.client.get(reverse('sales-order-detail', args=[waiting.pk])).json()
        self.assertEqual((data['state'], data['can_reserve'], data['qty_reserved']), ('PENDING', True, 6))
        self.assertEqual((data['lines'][0]['qty_reserved'], data['lines'][0]['computer_stock']), (6, 0))
        self.assertIsNone(data['work_order'])
        listing = self.client.get(reverse('sales-orders'), {'state': 'PENDING'}).json()
        self.assertEqual([o['id'] for o in listing['results']], [waiting.pk])
        response = self.client.post(reverse('sales-orders-reserve'), {'orders': ['nope']}, format='json')
        self.assertEqual(response.status_code, 409)
        response = self.client.post(reverse('sales-order-cancel', args=[waiting.pk]))
        self.assertEqual((response.json()['state'], response.json()['qty_reserved']), ('BATAL', 0))

    def test_requires_changed_password(self):
        session = self.client.session
        session[SESSION_MUST_CHANGE_PASSWORD] = True
        session.save()
        response = self.client.get(reverse('sales-orders'))
        self.assertEqual(response.status_code, 403)
