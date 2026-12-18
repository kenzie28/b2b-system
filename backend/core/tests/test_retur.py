"""Retur (owner, 2026-12-18): SR / OR / KR / TR counted on the warehouse app, PR posted directly.

Undamaged goods only; the admin enters every retur; Delivery Edit after close shares one cap.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from core.errors import PostError
from core.models import (
    AksesGudang,
    BarangSupplier,
    KonsinyasiStock,
    KonsinyasiStockLog,
    LokasiStock,
    OnlineStore,
    PurchaseRetur,
    SalesRetur,
    Stock,
    StockLog,
    StockReservasi,
    Supplier,
    WorkOrder,
)
from core.permissions import APP_ADMIN, APP_GUDANG, SESSION_APLIKASI, SESSION_HRD_TOKEN, SESSION_MUST_CHANGE_PASSWORD
from core.retur import counting, customer, pembelian
from core.sales import fulfillment, konsinyasi
from core.tests.test_sales import SalesFixture, kqty, pick, qty

HEADER = {'alasan': 'TIDAK_LAKU', 'tanggal': '2026-12-18'}


class ReturFixture(SalesFixture):
    def setUp(self):
        super().setUp()
        self.worker = get_user_model().objects.create_user(username='0000021')
        self.other = get_user_model().objects.create_user(username='0000022')

    def delivered(self, code='SO', qty_diminta=4, diterima=None, **header):
        """An order of ``code`` picked, checked, loaded and agreed: (order, work order)."""
        line = {'barang': '0001234', 'qty_diminta': str(qty_diminta)}
        if code != 'OO':
            line['min_qty_diminta'] = '0'
        if code == 'SO':
            line.update({'msrp': '52000.00', 'diskon': '5'})
        if code == 'OO':
            line.update({'hrg_jual': '60000.00', 'diskon_nominal': '4000.00'})
        order = self.make_order(code, lines=[line], **header)
        work_order = WorkOrder.objects.get(order_id=order.pk)
        claims = StockReservasi.objects.filter(work_order_detail__work_order=work_order)
        pick(work_order.pk, self.user, 'PCK01', {claim.pk: claim.qty_reservasi for claim in claims})
        fulfillment.post_load(work_order.pk, self.user)
        fulfillment.post_agreement(work_order.pk, self.user, {'0001234': qty_diminta if diterima is None else diterima}, 'SALAH_KIRIM')
        return order, work_order

    def enter(self, code, sumber, qty, barang='0001234', **header):
        return customer.create(code, {**HEADER, 'sumber': sumber, **header}, [{'barang': barang, 'qty': str(qty)}], self.user)

    def count(self, doc_id, qty, terima=True, user=None, barang='0001234'):
        user = user or self.worker
        counting.terima(user, doc_id)
        return counting.selesai(user, doc_id, [{'barang': barang, 'qty': qty}], terima_selisih=terima)

    def rstate(self, doc_id):
        return customer.retur_state(customer.load(doc_id)[1])


class SalesReturTests(ReturFixture):
    def test_enter_count_and_nota(self):
        order, _ = self.delivered()
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (4, 2))
        detail = customer.sumber_detail('SR', order.pk)
        self.assertEqual(detail['lines'][0]['bisa_diretur'], 4)
        self.assertEqual([row['id'] for row in customer.sumber_options('SR')], [order.pk])

        doc_id = self.enter('SR', order.pk, 3)
        # Entering moves nothing; it holds 3 of the 4 at once.
        self.assertEqual(self.rstate(doc_id), 'DIAJUKAN')
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (4, 2))
        self.assertEqual(customer.sumber_detail('SR', order.pk)['lines'][0]['bisa_diretur'], 1)
        with self.assertRaises(PostError):
            self.enter('SR', order.pk, 2)

        # The warehouse sees it, with no qty, and counts it blind.
        waiting = counting.current(self.worker)['antrian']
        self.assertEqual([(row['id'], row['barang']) for row in waiting], [(doc_id, 1)])
        taken = counting.terima(self.worker, doc_id)
        self.assertEqual(taken['retur']['barang'][0]['barang'], '0001234')
        self.assertNotIn('qty', str(taken['retur']))
        self.assertEqual(self.rstate(doc_id), 'SEDANG_DIHITUNG')
        with self.assertRaises(PostError) as raised:
            counting.selesai(self.worker, doc_id, [{'barang': '0001234', 'qty': 2}])
        self.assertEqual(raised.exception.status, 409)
        self.assertEqual(raised.exception.payload, {
            'selisih': [{'barang': '0001234', 'nama': 'Kertas', 'satuan': 'PCS'}], 'bisa_terima': True,
        })
        result = counting.selesai(self.worker, doc_id, [{'barang': '0001234', 'qty': 2}], terima_selisih=True)
        self.assertEqual(result['dihitung'], 2)

        # Only the counted units came back: OUT01 -> lantai under the SR.
        self.assertEqual(self.rstate(doc_id), 'SELESAI')
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (2, 4))
        log = StockLog.objects.get(reference_doc_id=doc_id)
        self.assertEqual((log.dari_id, log.ke_id, log.qty), ('OUT01', 'GDG01', 2))
        # The undelivered unit is free again: 4 - 2 counted.
        self.assertEqual(customer.sumber_detail('SR', order.pk)['lines'][0]['bisa_diretur'], 2)

        filename, text = customer.nota_csv(doc_id)
        self.assertEqual(filename, f'nota-retur-{doc_id}.csv')
        row = dict(zip(customer.NOTA_COLUMNS, text.splitlines()[1].split(',')))
        self.assertEqual((row['qty'], row['msrp'], row['diskon'], row['nilai']), ('2', '52000.00', '5.00', '98800.00'))
        # The faktur is unchanged: the order still delivered 4.
        self.assertIn(',4,', fulfillment.faktur_csv(WorkOrder.objects.get(order_id=order.pk).pk)[1])

    def test_count_above_the_retur_is_never_accepted(self):
        order, _ = self.delivered()
        doc_id = self.enter('SR', order.pk, 2)
        with self.assertRaises(PostError) as raised:
            self.count(doc_id, 3)
        self.assertFalse(raised.exception.payload['bisa_terima'])
        self.assertEqual(self.rstate(doc_id), 'SEDANG_DIHITUNG')
        self.assertEqual(qty('0001234', 'OUT01'), 4)
        counting.selesai(self.worker, doc_id, [{'barang': '0001234', 'qty': 2}])
        self.assertEqual(qty('0001234', 'OUT01'), 2)

    def test_not_delivered_and_wrong_input(self):
        order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '2', 'min_qty_diminta': '0'}])
        self.assertEqual(customer.sumber_detail('SR', order.pk)['lines'], [])
        preview = customer.preview('SR', {**HEADER, 'sumber': order.pk}, [{'barang': '0001234', 'qty': '1'}])
        self.assertFalse(preview['can_post'])
        delivered, _ = self.delivered()
        preview = customer.preview('SR', {'sumber': delivered.pk, 'alasan': 'RUSAK'}, [
            {'barang': '0001234', 'qty': '1'}, {'barang': '0001234', 'qty': '1'}, {'barang': '9999999', 'qty': '1'},
        ])
        fields = sorted((error['field'], error['index']) for error in preview['errors'])
        self.assertEqual(fields, [('alasan', None), ('barang', 1), ('barang', 2)])
        with self.assertRaises(PostError):
            customer.create('XX', HEADER, [], self.user)

    def test_cancel_frees_the_cap_and_ends_the_count(self):
        order, _ = self.delivered()
        doc_id = self.enter('SR', order.pk, 4)
        counting.terima(self.worker, doc_id)
        customer.cancel(doc_id, self.user)
        self.assertEqual(self.rstate(doc_id), 'BATAL')
        with self.assertRaises(PostError):
            counting.selesai(self.worker, doc_id, [{'barang': '0001234', 'qty': 4}])
        self.assertEqual(counting.current(self.worker)['retur'], None)
        with self.assertRaises(PostError):
            customer.cancel(doc_id, self.user)
        again = self.enter('SR', order.pk, 4)
        self.count(again, 4)
        with self.assertRaises(PostError):
            customer.cancel(again, self.user)
        self.assertIsNone(customer.nota_csv(doc_id))

    def test_delivery_edit_shares_the_cap(self):
        """Owner 2026-12-18, option A: a DE after close may not take back what a retur holds."""
        order, work_order = self.delivered()
        doc_id = self.enter('SR', order.pk, 3)
        with self.assertRaises(PostError):
            fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 2}, 'SALAH_KIRIM')
        preview = fulfillment.preview_delivery_edit(work_order.pk, {'0001234': 3}, 'SALAH_KIRIM')
        self.assertEqual(preview['rows'][0]['qty_minimal'], 3)
        fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, 'SALAH_KIRIM')
        # Now nothing more can be retur'd, and the open retur still counts.
        self.assertEqual(customer.sumber_detail('SR', order.pk)['lines'], [])
        self.count(doc_id, 3)
        self.assertEqual((qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (0, 6))

    def test_agreement_below_the_load_is_offered(self):
        """An agreement below the load posts the DLV01 move under its DE, not the work order:
        the order is still handed over and offered on the form."""
        order, _ = self.delivered(diterima=3)
        options = [row['id'] for row in customer.sumber_options('SR', order.pk)]
        self.assertEqual(options, [order.pk])
        self.assertEqual(customer.sumber_detail('SR', order.pk)['lines'][0]['bisa_diretur'], 3)

    def test_count_releases_pending(self):
        order, _ = self.delivered()
        waiting = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '4', 'min_qty_diminta': '4'}], min_qty_ditunggu='1')
        self.assertEqual(self.state(waiting), 'PENDING')
        doc_id = self.enter('SR', order.pk, 2)
        result = self.count(doc_id, 2)
        self.assertEqual(len(result['work_orders_created']), 1)
        self.assertEqual(self.state(waiting), 'PROSES_GUDANG')

    def test_one_retur_at_a_time_and_never_two_workers(self):
        order, _ = self.delivered()
        first = self.enter('SR', order.pk, 1)
        second = self.enter('SR', order.pk, 1)
        counting.terima(self.worker, first)
        with self.assertRaises(PostError):
            counting.terima(self.worker, second)
        with self.assertRaises(PostError):
            counting.terima(self.other, first)
        with self.assertRaises(PostError):
            counting.selesai(self.other, first, [{'barang': '0001234', 'qty': 1}])
        self.assertEqual([row['id'] for row in counting.current(self.other)['antrian']], [second])


class OnlineReturTests(ReturFixture):
    def test_nota_takes_its_share_of_the_discount(self):
        OnlineStore.objects.create(id='01', name='Toko Online', platform='SHOPEE')
        order, _ = self.delivered('OO')
        doc_id = self.enter('OR', order.pk, 1)
        self.count(doc_id, 1)
        row = dict(zip(customer.NOTA_COLUMNS, customer.nota_csv(doc_id)[1].splitlines()[1].split(',')))
        self.assertEqual((row['online_store'], row['hrg_jual'], row['diskon_nominal'], row['nilai']),
                         ('01', '60000.00', '1000.00', '59000.00'))


class KonsinyasiReturTests(ReturFixture):
    def test_count_takes_it_off_konsinyasi_stock(self):
        self.delivered('KO', qty_diminta=5, diterima=5)
        self.assertEqual((kqty('0001234', 'KNS01'), qty('0001234', 'OUT01')), (5, 5))
        self.assertEqual(customer.sumber_detail('KR', 'kns01')['lines'][0]['bisa_diretur'], 5)
        doc_id = self.enter('KR', 'KNS01', 3)
        # KP sees only what no KR waits for.
        self.assertEqual(customer.konsinyasi_tersedia('0001234', 'KNS01'), 2)
        with self.assertRaises(PostError):
            konsinyasi.create_from_form({'periode': '2026-12', 'lokasi': 'KNS01'}, [{'barang': '0001234', 'qty': '3'}], self.user)
        konsinyasi.create_from_form({'periode': '2026-12', 'lokasi': 'KNS01'}, [{'barang': '0001234', 'qty': '2'}], self.user)
        self.count(doc_id, 3)
        self.assertEqual((kqty('0001234', 'KNS01'), qty('0001234', 'OUT01'), qty('0001234', 'GDG01')), (0, 2, 4))
        self.assertEqual(KonsinyasiStockLog.objects.get(reference_doc_id=doc_id).qty, -3)
        self.assertIsNone(customer.nota_csv(doc_id))

    def test_delivery_edit_on_ko_respects_open_kr(self):
        _, work_order = self.delivered('KO', qty_diminta=5, diterima=5)
        self.enter('KR', 'KNS01', 4)
        with self.assertRaises(PostError):
            fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 3}, 'SALAH_KIRIM')
        fulfillment.post_delivery_edit(work_order.pk, self.user, {'0001234': 4}, 'SALAH_KIRIM')
        self.assertEqual(KonsinyasiStock.objects.get(lokasi_id='KNS01').qty, 4)


class TransferReturTests(ReturFixture):
    def test_pooled_over_the_lokasi_transfer_orders(self):
        _, first = self.delivered('TO', qty_diminta=2)
        _, second = self.delivered('TO', qty_diminta=2)
        lokasi = self.lokasi_customer.pk
        self.assertEqual(customer.sumber_detail('TR', lokasi)['lines'][0]['bisa_diretur'], 4)
        self.assertEqual([row['id'] for row in customer.sumber_options('TR')], [lokasi])
        doc_id = self.enter('TR', lokasi, 3)
        # The other TO covers 2 of the 3, so the first may go down to 1, not 0.
        self.assertEqual(customer.delivery_edit_floor('TO', first.order.transfer_order), {'0001234': 1})
        with self.assertRaises(PostError):
            fulfillment.post_delivery_edit(first.pk, self.user, {'0001234': 0}, 'SALAH_KIRIM')
        fulfillment.post_delivery_edit(first.pk, self.user, {'0001234': 1}, 'SALAH_KIRIM')
        self.count(doc_id, 3)
        self.assertEqual(qty('0001234', 'OUT01'), 0)
        self.assertIsNone(customer.nota_csv(doc_id))


class ReturApiTests(ReturFixture):
    def client_for(self, user, app):
        client = APIClient()
        client.force_login(user)
        session = client.session
        session.update({SESSION_HRD_TOKEN: 'tok', SESSION_MUST_CHANGE_PASSWORD: False, SESSION_APLIKASI: [app]})
        session.save()
        return client

    def test_admin_and_warehouse_api(self):
        order, _ = self.delivered()
        admin = self.client_for(self.user, APP_ADMIN)
        body = {'type': 'SR', 'header': {**HEADER, 'sumber': order.pk}, 'lines': [{'barang': '0001234', 'qty': '2'}]}
        self.assertTrue(admin.post('/api/retur/customer/preview/', body, format='json').json()['can_post'])
        created = admin.post('/api/retur/customer/', body, format='json')
        self.assertEqual(created.status_code, 201, created.content)
        doc_id = created.json()['id']
        self.assertEqual(created.json()['state'], 'DIAJUKAN')
        listed = admin.get('/api/retur/customer/?type=SR&state=DIAJUKAN').json()
        self.assertEqual([row['id'] for row in listed['results']], [doc_id])
        self.assertEqual(admin.get('/api/retur/customer/?state=SELESAI').json()['count'], 0)
        for query in (doc_id[-6:], order.pk, 'toko maju'):
            self.assertEqual(admin.get('/api/retur/customer/', {'q': query}).json()['count'], 1, query)
        self.assertEqual(admin.get('/api/retur/customer/', {'q': 'tidak ada'}).json()['count'], 0)
        options = admin.get('/api/retur/customer/sumber/', {'type': 'SR', 'q': order.pk[-8:]}).json()['results']
        self.assertEqual([row['id'] for row in options], [order.pk])
        self.assertEqual(admin.get(f'/api/retur/customer/sumber/SR/{order.pk}/').json()['lines'][0]['bisa_diretur'], 2)
        self.assertEqual(admin.get(f'/api/retur/customer/{doc_id}/nota/').status_code, 404)
        self.assertEqual(admin.get(f'/api/sales/orders/{order.pk}/').json()['retur'], [{'id': doc_id, 'state': 'DIAJUKAN'}])

        # The warehouse app needs the Retur tick.
        AksesGudang.objects.create(karyawan_id=self.worker.username, picker=True, ditambah_oleh=self.user)
        gudang = self.client_for(self.worker, APP_GUDANG)
        refused = gudang.get('/api/warehouse/retur/')
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.json()['code'], 'no_module_access')
        AksesGudang.objects.filter(pk=self.worker.username).update(retur=True)
        self.assertEqual([row['id'] for row in gudang.get('/api/warehouse/retur/').json()['antrian']], [doc_id])
        self.assertEqual(gudang.post('/api/warehouse/retur/terima/', {'retur': doc_id}, format='json').status_code, 200)
        differs = gudang.post('/api/warehouse/retur/selesai/', {'retur': doc_id, 'items': [{'barang': '0001234', 'qty': 1}]}, format='json')
        self.assertEqual(differs.status_code, 409)
        self.assertEqual(differs.json()['selisih'][0]['barang'], '0001234')
        done = gudang.post('/api/warehouse/retur/selesai/', {'retur': doc_id, 'items': [{'barang': '0001234', 'qty': 2}]}, format='json')
        self.assertEqual(done.status_code, 201, done.content)
        nota = admin.get(f'/api/retur/customer/{doc_id}/nota/')
        self.assertEqual(nota.status_code, 200)
        self.assertEqual(admin.post(f'/api/retur/customer/{doc_id}/cancel/', {}, format='json').status_code, 409)
        # The admin sign-in does not open the warehouse API, and the other way round.
        self.assertEqual(admin.get('/api/warehouse/retur/').status_code, 403)
        self.assertEqual(gudang.get('/api/retur/customer/').status_code, 403)

    def test_warehouse_list_csv_without_retur_column(self):
        """The Retur column came later: an older file still reads, with Retur off."""
        get_user_model().objects.filter(pk=self.user.pk).update(username='0000001')
        self.user.refresh_from_db()
        from django.test import override_settings

        with override_settings(SYSTEM_ADMIN_ID='0000001'):
            admin = self.client_for(self.user, APP_ADMIN)
            old = 'id_karyawan,picker,checker\n0000021,TRUE,FALSE\n'
            response = admin.post('/api/system/akses-gudang/csv/', {
                'file': SimpleUploadedFile('a.csv', old.encode(), content_type='text/csv'),
            }, format='multipart')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()['rows'], [{'karyawan_id': '0000021', 'picker': True, 'checker': False, 'retur': False}])
            new = 'id_karyawan,picker,checker,retur\n0000021,FALSE,FALSE,TRUE\n'
            response = admin.post('/api/system/akses-gudang/csv/', {
                'file': SimpleUploadedFile('a.csv', new.encode(), content_type='text/csv'),
            }, format='multipart')
            self.assertEqual(response.json()['rows'][0]['retur'], True)


class PurchaseReturTests(ReturFixture):
    def setUp(self):
        super().setUp()
        LokasiStock.objects.create(id='RAK01', nama='Rak', tipe='RAK')
        Stock.objects.create(barang=self.barang, lokasi_id='RAK01', qty=3)
        self.order = self.make_order(lines=[{'barang': '0001234', 'qty_diminta': '2', 'min_qty_diminta': '0'}])

    def header(self, **extra):
        return {'supplier': 'SUP1', 'alasan': 'TIDAK_LAKU', **extra}

    def test_takes_unclaimed_stock_lantai_first(self):
        # GDG01 6 and RAK01 3; the order claimed 2 on RAK01 (rak first), so 7 are free.
        claimed = {c.lokasi_id: c.qty_reservasi for c in StockReservasi.objects.all()}
        self.assertEqual(claimed, {'RAK01': 2})
        preview = pembelian.preview(self.header(), [{'barang': '0001234', 'qty': '8'}])
        self.assertFalse(preview['can_post'])
        preview = pembelian.preview(self.header(), [{'barang': '0001234', 'qty': '7'}])
        self.assertTrue(preview['can_post'], preview['errors'])
        # dpp defaults to the last buy price times qty, ppn to 0.
        self.assertEqual((preview['lines'][0]['dpp'], preview['lines'][0]['ppn']), ('315000.00', '0.00'))
        doc_id = pembelian.create(self.header(), [{'barang': '0001234', 'qty': '7', 'ppn': '1000'}], self.user)
        self.assertEqual((qty('0001234', 'GDG01'), qty('0001234', 'RAK01')), (0, 2))
        log = StockLog.objects.get(reference_doc_id=doc_id)
        self.assertEqual((log.dari_id, log.ke_id, log.qty), ('RAK01', 'GDG01', 1))
        # The claim is untouched.
        self.assertEqual(StockReservasi.objects.get().qty_reservasi, 2)
        retur = PurchaseRetur.objects.get()
        self.assertEqual(retur.details.get().qty, 7)
        filename, text = pembelian.nota_csv(doc_id)
        self.assertTrue(text.splitlines()[1].endswith('7,315000.00,1000.00,316000.00'))

    def test_barang_must_come_from_the_supplier(self):
        other = Supplier.objects.create(id='SUP2', nama='Lain')
        preview = pembelian.preview(self.header(supplier='SUP2'), [{'barang': '0001234', 'qty': '1'}])
        self.assertEqual(preview['errors'][0]['field'], 'barang')
        BarangSupplier.objects.create(barang=self.barang, supplier=other, hrg_beli_terakhir=Decimal('40000'))
        preview = pembelian.preview(self.header(supplier='SUP2'), [{'barang': '0001234', 'qty': '1'}])
        self.assertTrue(preview['can_post'], preview['errors'])
        self.assertEqual(preview['lines'][0]['dpp'], '40000.00')
        with self.assertRaises(PostError):
            pembelian.create(self.header(alasan=''), [{'barang': '0001234', 'qty': '1'}], self.user)
        self.assertFalse(PurchaseRetur.objects.exists())
        self.assertFalse(SalesRetur.objects.exists())

    def test_api(self):
        admin = ReturApiTests.client_for(self, self.user, APP_ADMIN)
        created = admin.post('/api/retur/pembelian/', {'header': self.header(), 'lines': [{'barang': '0001234', 'qty': '1'}]}, format='json')
        self.assertEqual(created.status_code, 201, created.content)
        doc_id = created.json()['id']
        self.assertEqual(admin.get('/api/retur/pembelian/?q=SUP1').json()['results'][0]['id'], doc_id)
        self.assertEqual(admin.get(f'/api/retur/pembelian/{doc_id}/').json()['lines'][0]['qty'], 1)
        self.assertEqual(admin.get(f'/api/retur/pembelian/{doc_id}/nota/').status_code, 200)
