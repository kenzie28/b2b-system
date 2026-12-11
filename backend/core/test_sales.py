from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from core.models import (
    Barang,
    BarangLost,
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
    PurchaseOrder,
    PurchaseOrderDetail,
    ReservasiBatal,
    ReservasiPacking,
    SalesOrder,
    Stock,
    StockLog,
    StockOpname,
    StockReservasi,
    Supplier,
    WorkOrder,
)
from core.permissions import SESSION_HRD_TOKEN, SESSION_MUST_CHANGE_PASSWORD
from core.sales import fulfillment, konsinyasi, orders, reserve
from core.sales.stock import PostError, computer_stock, write_off_balance


def qty(barang, lokasi):
    return Stock.objects.filter(barang_id=barang, lokasi_id=lokasi).values_list('qty', flat=True).first() or 0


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
            customer=self.customer, alamat_toko='Jl Toko', alamat_kirim='Jl Kirim', nama_pic='Ani', no_hp='0812',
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
            lines = [{'barang': '0001234', 'qty': '10', 'min_qty': '4', 'msrp': '52000.00', 'diskon': '5'}]
        return orders.create_order(kind, raw_header, lines, self.user)


@override_settings(SALES_CREATE_PURCHASE_ORDERS=True)
class WorkedExampleTests(SalesFixture):
    def test_spec_worked_example(self):
        order = self.make_order()
        plan = reserve.preview_stock_check(order.pk)
        row = plan['rows'][0]
        self.assertEqual(plan['outcome'], 'RESERVE')
        self.assertEqual(row['promised'], 6)
        self.assertEqual(row['need'], 4)
        self.assertEqual(plan['purchase_orders'][0]['lines'][0]['dpp'], '180000.00')

        _, result = reserve.post_stock_check(order.pk, self.user, expected_stock={'0001234': 6})
        self.assertEqual(order.details.get().qty, 10)  # the order keeps what was asked
        po = PurchaseOrder.objects.get(pk=result['purchase_orders'][0])
        self.assertEqual(po.dpp, Decimal('180000.00'))
        self.assertEqual(po.details.get().qty, 4)
        work_order = WorkOrder.objects.get(pk=result['work_order'])
        detail = work_order.details.get()
        self.assertEqual(detail.qty_diminta, 6)
        claim = StockReservasi.objects.get(work_order_detail=detail)
        self.assertEqual((claim.lokasi_id, claim.qty, claim.qty_sisa), ('GDG01', 6, 6))
        self.assertEqual(qty('0001234', 'GDG01'), 6)
        self.assertEqual(computer_stock(['0001234'])['0001234'], 0)
        self.assertFalse(StockLog.objects.exists())

        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 5})
        rp = ReservasiPacking.objects.get()
        self.assertEqual(rp.qty, 5)
        self.assertEqual(ReservasiBatal.objects.get().qty, 1)
        opname = StockOpname.objects.get()
        self.assertEqual((opname.qty_komputer, opname.qty_fisik), (1, 0))
        self.assertEqual(qty('0001234', 'GDG01'), 0)
        self.assertEqual(qty('0001234', 'PCK01'), 5)
        lost = BarangLost.objects.get()
        self.assertEqual((lost.lokasi_id, lost.qty, lost.sumber_id), ('GDG01', 1, work_order.pk))
        self.assertEqual(write_off_balance(BarangLost), {'0001234': 1})
        detail.refresh_from_db()
        self.assertEqual((detail.qty_ketemu, detail.qty_diminta), (5, 6))
        claim.refresh_from_db()
        self.assertEqual((claim.qty, claim.qty_sisa), (6, 0))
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

    def test_waiting_order_reserves_after_increase(self):
        Stock.objects.filter(barang=self.barang).update(qty=3)
        waiting = self.make_order(min_qty_ditunggu='1')
        plan, result = reserve.post_stock_check(waiting.pk, self.user)
        self.assertEqual(plan['outcome'], 'HOLD')
        self.assertIsNone(result['work_order'])
        self.assertEqual(PurchaseOrderDetail.objects.get().qty, 7)
        self.assertEqual(waiting.details.get().qty, 10)
        self.assertEqual(reserve.order_overview(orders.KINDS['SO'], waiting, list(waiting.details.all()))[0], 'WAITING')

        # Another order holds 5 of the stock; cancelling it increases computer stock.
        Stock.objects.filter(barang=self.barang).update(qty=8)
        holder = self.make_order(lines=[{'barang': '0001234', 'qty': '5', 'min_qty': '0'}])
        _, held = reserve.post_stock_check(holder.pk, self.user)
        self.assertEqual(computer_stock(['0001234'])['0001234'], 3)
        claim = StockReservasi.objects.get(work_order_detail__work_order_id=held['work_order'])
        result = fulfillment.post_cancel(held['work_order'], self.user, {claim.pk: 5})
        self.assertEqual(len(result['work_orders_created']), 1)
        self.assertEqual(waiting.details.get().qty, 10)
        new_wo = WorkOrder.objects.get(pk=result['work_orders_created'][0])
        self.assertEqual(new_wo.details.get().qty_diminta, 8)
        self.assertEqual(PurchaseOrder.objects.count(), 1)
        self.assertEqual(fulfillment.work_order_detail(held['work_order'])['state'], 'CLOSED')


class StockCheckRuleTests(SalesFixture):
    def test_no_purchase_orders_by_default(self):
        order = self.make_order()
        plan, _ = reserve.post_stock_check(order.pk, self.user)
        self.assertEqual(plan['rows'][0]['purchase'], {'kind': 'SHORT', 'qty': 4})
        self.assertFalse(PurchaseOrder.objects.exists())
        Stock.objects.filter(barang=self.barang).update(qty=3)
        waiting = self.make_order(min_qty_ditunggu='1')
        plan = reserve.preview_stock_check(waiting.pk)
        self.assertEqual(plan['outcome'], 'HOLD')
        self.assertFalse(plan['can_post'])

    def test_remove_line_below_min_without_wait(self):
        order = self.make_order(lines=[
            {'barang': '0001234', 'qty': '3', 'min_qty': '1'},
            {'barang': '0001235', 'qty': '2', 'min_qty': '2'},
        ])
        plan = reserve.preview_stock_check(order.pk)
        results = {row['barang']: row['result'] for row in plan['rows']}
        self.assertEqual(results, {'0001234': 'SHIP', '0001235': 'REMOVE'})
        reserve.post_stock_check(order.pk, self.user)
        self.assertEqual(order.details.count(), 2)
        work_order = WorkOrder.objects.get(order_id=order.pk)
        self.assertEqual(list(work_order.details.values_list('barang_id', flat=True)), ['0001234'])

    def test_promised_edit_limits(self):
        order = self.make_order()
        plan = reserve.preview_stock_check(order.pk, {'0001234': 3})
        self.assertTrue(plan['errors'])
        plan = reserve.preview_stock_check(order.pk, {'0001234': 5})
        self.assertFalse(plan['errors'])
        self.assertEqual(plan['rows'][0]['need'], 5)

    def test_changed_stock_writes_nothing(self):
        order = self.make_order()
        with self.assertRaises(PostError) as caught:
            reserve.post_stock_check(order.pk, self.user, expected_stock={'0001234': 9})
        self.assertEqual(caught.exception.status, 409)
        self.assertFalse(WorkOrder.objects.exists())
        self.assertFalse(PurchaseOrder.objects.exists())

    def test_all_remove_is_unavailable(self):
        order = self.make_order(lines=[{'barang': '0001235', 'qty': '2', 'min_qty': '0'}])
        plan = reserve.preview_stock_check(order.pk)
        self.assertFalse(plan['can_post'])

    def test_reserve_walk_order_uses_rak_first(self):
        rak = LokasiStock.objects.create(id='RAK01', nama='Rak', tipe='RAK')
        Stock.objects.create(barang=self.barang, lokasi=rak, qty=2)
        LokasiStock.objects.create(id='RAK02', nama='Rak mati', tipe='RAK', aktif=False)
        Stock.objects.create(barang=self.barang, lokasi_id='RAK02', qty=50)
        Stock.objects.create(barang=self.barang, lokasi_id='PCK01', qty=50)  # packing is not sellable
        self.assertEqual(computer_stock(['0001234'])['0001234'], 8)
        order = self.make_order(lines=[{'barang': '0001234', 'qty': '5', 'min_qty': '0'}])
        _, result = reserve.post_stock_check(order.pk, self.user)
        claims = list(
            StockReservasi.objects.filter(work_order_detail__work_order_id=result['work_order'])
            .order_by('lokasi_id').values_list('lokasi_id', 'qty')
        )
        self.assertEqual(claims, [('GDG01', 3), ('RAK01', 2)])

    def test_online_order_ship_or_remove(self):
        OnlineStore.objects.create(id='01', name='Toko Online', platform='SHOPEE')
        order = self.make_order('OO', lines=[
            {'barang': '0001234', 'qty': '2', 'hrg_jual': '', 'diskon_nominal': '1000'},
            {'barang': '0001235', 'qty': '1'},
        ])
        self.assertEqual(order.details.get(barang_id='0001234').hrg_jual, Decimal('60000.00'))
        plan = reserve.preview_stock_check(order.pk)
        self.assertEqual([row['result'] for row in plan['rows']], ['SHIP', 'REMOVE'])

    def test_konsinyasi_order_needs_one_lokasi(self):
        self.konsinyasi.aktif = False
        self.konsinyasi.save()
        with self.assertRaises(PostError):
            self.make_order('KO', lines=[{'barang': '0001234', 'qty': '1'}])


class OrderEntryTests(SalesFixture):
    def test_edit_and_delete_before_work_order(self):
        order = self.make_order()
        orders.update_order(order.pk, {
            'tanggal': '2026-12-09', 'customer_lokasi': str(self.lokasi_customer.pk),
            'jenis_alamat': 'ALAMAT_TOKO',
        }, [{'barang': '0001235', 'qty': '3'}])
        order.refresh_from_db()
        self.assertEqual(order.jenis_alamat, 'ALAMAT_TOKO')
        line = order.details.get()
        self.assertEqual((line.barang_id, line.msrp), ('0001235', Decimal('10000.00')))
        orders.delete_order(order.pk)
        self.assertFalse(SalesOrder.objects.exists())

    def test_frozen_after_work_order(self):
        order = self.make_order()
        reserve.post_stock_check(order.pk, self.user)
        with self.assertRaises(PostError):
            orders.update_order(order.pk, {}, [])
        with self.assertRaises(PostError):
            orders.delete_order(order.pk)
        orders.update_jenis_alamat(order.pk, 'ALAMAT_PT')

    def test_duplicate_barang_rejected(self):
        with self.assertRaises(PostError):
            self.make_order(lines=[{'barang': '0001234', 'qty': '1'}, {'barang': '0001234', 'qty': '2'}])

    def test_csv_groups_orders(self):
        from core.sales.csv_import import confirm_orders, inspect_orders

        lokasi = self.lokasi_customer.pk
        text = (
            'grup,tanggal,customer_lokasi,jenis_alamat,min_qty_ditunggu,barang,qty,min_qty,msrp,diskon\n'
            f'1,2026-12-08,{lokasi},ALAMAT_KIRIM,0,0001234,10,4,52000.00,5\n'
            f'1,2026-12-08,{lokasi},ALAMAT_KIRIM,0,0001235,2,2,10000.00,0\n'
            f'2,2026-12-08,{lokasi},ALAMAT_PT,0,0001235,1,0,,\n'
        )
        preview, _ = inspect_orders('SO', text)
        self.assertTrue(preview['can_confirm'], preview['errors'])
        self.assertEqual(preview['orders'], 2)
        created, failure = confirm_orders('SO', text, self.user)
        self.assertIsNone(failure)
        self.assertEqual(len(created), 2)

        bad = text.replace('ALAMAT_PT,0,0001235', 'ALAMAT_PT,0,0001235').replace(
            f'1,2026-12-08,{lokasi},ALAMAT_KIRIM,0,0001235', f'1,2026-12-09,{lokasi},ALAMAT_KIRIM,0,0001235'
        )
        preview, _ = inspect_orders('SO', bad)
        self.assertFalse(preview['can_confirm'])

        ko = 'grup,tanggal,customer_lokasi,jenis_alamat,min_qty_ditunggu,barang,qty,min_qty,msrp\n'
        preview, _ = inspect_orders('KO', ko)
        self.assertFalse(preview['can_confirm'])


class CheckoutAndAgreementTests(SalesFixture):
    def reserved(self, **kwargs):
        order = self.make_order(lines=[{'barang': '0001234', 'qty': '4', 'min_qty': '0'}], **kwargs)
        _, result = reserve.post_stock_check(order.pk, self.user)
        work_order = WorkOrder.objects.get(pk=result['work_order'])
        claim = StockReservasi.objects.get(work_order_detail__work_order=work_order)
        return order, work_order, claim

    def test_checkout_requires_every_open_claim_and_posts_once(self):
        _, work_order, claim = self.reserved()
        with self.assertRaises(PostError):
            fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {})
        with self.assertRaises(PostError):
            fulfillment.post_checkout(work_order.pk, self.user, 'DLV01', {claim.pk: 4})
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        self.assertFalse(StockOpname.objects.exists())
        with self.assertRaises(PostError):
            fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        with self.assertRaises(PostError):
            fulfillment.post_cancel(work_order.pk, self.user, {claim.pk: 1})

    def test_nothing_found_closes(self):
        _, work_order, claim = self.reserved()
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 0})
        self.assertEqual(fulfillment.work_order_detail(work_order.pk)['state'], 'CLOSED')
        self.assertEqual(qty('0001234', 'GDG01'), 2)
        with self.assertRaises(PostError):
            fulfillment.print_data(work_order.pk)

    def test_extra_units_and_konsinyasi_destination(self):
        order = self.make_order('KO', lines=[{'barang': '0001234', 'qty': '3'}])
        _, result = reserve.post_stock_check(order.pk, self.user)
        work_order = WorkOrder.objects.get(pk=result['work_order'])
        claim = StockReservasi.objects.get(work_order_detail__work_order=work_order)
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 3})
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
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        result = fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4})
        self.assertIsNone(result['delivery_edit'])
        self.assertEqual(StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id='OUT01').count(), 1)
        self.assertEqual(qty('0001234', 'OUT01'), 4)
        with self.assertRaises(PostError):
            fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 4})

    def test_customer_keeps_nothing(self):
        _, work_order, claim = self.reserved()
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        waiting = self.make_order(lines=[{'barang': '0001234', 'qty': '5', 'min_qty': '5'}], min_qty_ditunggu='1')
        self.assertEqual(computer_stock(['0001234'])['0001234'], 2)
        result = fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 0}, 'SALAH_KIRIM')
        edit = DeliveryEdit.objects.get(pk=result['delivery_edit'])
        self.assertEqual(edit.details.get().qty_final, 0)
        self.assertEqual(qty('0001234', 'PCK01'), 0)
        self.assertEqual(qty('0001234', 'GDG01'), 6)
        # The return released the waiting order.
        self.assertEqual(len(result['work_orders_created']), 1)
        self.assertEqual(WorkOrder.objects.get(order_id=waiting.pk).details.get().qty_diminta, 5)
        self.assertEqual(qty('0001234', 'DLV01'), 0)
        self.assertEqual(qty('0001234', 'OUT01'), 0)
        self.assertFalse(StockLog.objects.filter(dari_id='DLV01').exists())
        self.assertEqual(fulfillment.work_order_detail(work_order.pk)['state'], 'CLOSED')
        self.assertIsNone(fulfillment.faktur_csv(work_order.pk))

    def test_rusak_short_units_become_barang_rusak(self):
        """Owner 2026-12-11: at the agreement, short units with alasan Barang Rusak are a BR, not sellable."""
        _, work_order, claim = self.reserved()
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        waiting = self.make_order(lines=[{'barang': '0001234', 'qty': '5', 'min_qty': '5'}], min_qty_ditunggu='1')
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
        order = self.make_order(lines=[{'barang': '0001234', 'qty': '8', 'min_qty': '0'}])
        _, result = reserve.post_stock_check(order.pk, self.user)
        work_order = WorkOrder.objects.get(pk=result['work_order'])
        claims = {c.lokasi_id: c for c in StockReservasi.objects.filter(work_order_detail__work_order=work_order)}
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claims['GDG01'].pk: 6, claims['RAK01'].pk: 2})
        fulfillment.post_load(work_order.pk, self.user)
        self.assertEqual(StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id='DLV01').count(), 2)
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
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
        fulfillment.post_load(work_order.pk, self.user)
        with self.assertRaises(PostError):
            fulfillment.post_agreement(work_order.pk, self.user, {'0001234': 3})
        self.assertFalse(DeliveryEdit.objects.exists())


class DeliveryEditAfterCloseTests(SalesFixture):
    """Owner decisions 2026-12-11: any number of DEs on a closed, delivered order;
    returns go to the gudang (Salah Kirim) or a Barang Rusak document (Barang Rusak);
    increases come from sellable stock."""

    reserved = CheckoutAndAgreementTests.reserved

    def closed(self):
        _, work_order, claim = self.reserved()
        fulfillment.post_checkout(work_order.pk, self.user, 'PCK01', {claim.pk: 4})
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

    def test_create_order_and_check(self):
        # Orders are created only from CSV.
        response = self.client.post(reverse('sales-orders'), {'type': 'SO'}, format='json')
        self.assertEqual(response.status_code, 405)
        text = (
            'grup,tanggal,customer_lokasi,jenis_alamat,min_qty_ditunggu,barang,qty,min_qty,msrp,diskon\n'
            f'1,2026-12-08,{self.lokasi_customer.pk},ALAMAT_KIRIM,0,0001234,10,4,,\n'
        )
        response = self.client.post(
            reverse('sales-orders-import') + '?type=SO',
            {'file': SimpleUploadedFile('so.csv', text.encode('utf-8'), content_type='text/csv')},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['can_confirm'], response.content)
        response = self.client.post(reverse('sales-orders-import-confirm') + '?type=SO', {}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        order_id = response.json()['created'][0]
        response = self.client.get(reverse('sales-order-detail', args=[order_id]))
        self.assertEqual(response.json()['state'], 'ENTERED')
        self.assertEqual(response.json()['lines'][0]['computer_stock'], 6)

        response = self.client.post(reverse('sales-stock-check-preview', args=[order_id]), {}, format='json')
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            reverse('sales-stock-check', args=[order_id]),
            {'expected_stock': {'0001234': 6}},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        wo = response.json()['work_order']
        response = self.client.get(reverse('sales-work-order', args=[wo]))
        self.assertEqual(response.json()['state'], 'PICKING')

        response = self.client.get(reverse('sales-orders'), {'state': 'PICKING'})
        self.assertEqual(response.json()['count'], 1)

    def test_requires_changed_password(self):
        session = self.client.session
        session[SESSION_MUST_CHANGE_PASSWORD] = True
        session.save()
        response = self.client.get(reverse('sales-orders'))
        self.assertEqual(response.status_code, 403)
