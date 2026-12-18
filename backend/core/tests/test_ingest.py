"""The transformer's ingest API (map/processes/transformer-sync.md)."""

import gzip
import json
import os
import tempfile
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from core.models import (
    Barang,
    Customer,
    DeliveryEdit,
    KonsinyasiOrder,
    KonsinyasiPenjualan,
    KonsinyasiStock,
    LokasiCustomer,
    MigrasiStock,
    OnlineOrder,
    OnlineStore,
    PenerimaanBarang,
    PurchaseOrder,
    ReferenceDocument,
    SalesOrder,
    Stock,
    Supplier,
    SupplierPIC,
    SuratJalan,
    WorkOrder,
)
from core.sales import orders, picking, reserve
from core.sales.state import CLOSED, IN_DELIVERY, PENDING

KEY = 'transformer-test-key'


def surat_jalan(no, tanggal, lines):
    return {'no_sumber': no, 'tanggal': tanggal, 'lines': [{'barang': b, 'qty': q} for b, q in lines]}


@override_settings(TRANSFORMER_KEY=KEY, API_KEY='')
class IngestTests(TestCase):
    def post(self, entity, rows, *, gzipped=False, key=KEY):
        body = json.dumps({'rows': rows}).encode()
        headers = {'HTTP_X_TRANSFORMER_KEY': key}
        if gzipped:
            body = gzip.compress(body)
            headers['HTTP_CONTENT_ENCODING'] = 'gzip'
        return self.client.post(f'/api/ingest/{entity}/', body, content_type='application/json', **headers)

    def ok(self, entity, rows, **kwargs):
        response = self.post(entity, rows, **kwargs)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['results']

    def masters(self):
        self.ok('lokasi_stock', [
            {'id': 'GDG01', 'nama': 'Gudang', 'tipe': 'LANTAI'},
            {'id': 'RA000', 'nama': 'Rak A000'},
            {'id': 'RA001', 'nama': 'Rak A001'},
        ])
        self.ok('supplier', [{'id': 'pc26', 'nama': 'Toko PC26', 'pics': [{'nama': 'Rina', 'no_hp': '081'}]}])
        self.ok('customer', [
            {'id': 'GLMA00', 'nama': 'PT Glamour', 'termin_hari': 30, 'limit_kredit': '5000000',
             'pics': [{'nama': 'Ani'}]},
        ])
        self.ok('lokasi_customer', [
            {'id': 'GLMA89', 'customer': 'GLMA00', 'nama': 'Glamour Pusat', 'alamat_toko': 'Jl A',
             'alamat_kirim': 'Jl B', 'nama_pic': 'Ani'},
        ])
        self.ok('konsinyasi_lokasi', [{'id': '01001', 'nama': 'Glamour Pusat', 'customer_lokasi': 'GLMA89'}])
        self.ok('barang', [
            {'id': '1000001', 'nama': 'Pensil', 'supplier_default': 'PC26', 'blokir': 0},
            {'id': '1000002', 'nama': 'Penghapus', 'supplier_default': 'PC26', 'blokir': 0},
        ])

    def test_key_and_method_and_entity(self):
        with override_settings(TRANSFORMER_KEY=''):
            self.assertEqual(self.post('barang', []).status_code, 404)
        self.assertEqual(self.post('barang', [], key='wrong').status_code, 401)
        self.assertEqual(self.client.get('/api/ingest/barang/', HTTP_X_TRANSFORMER_KEY=KEY).status_code, 405)
        self.assertEqual(self.post('nope', []).status_code, 404)
        bad = self.client.post('/api/ingest/barang/', b'{"x": 1}', content_type='application/json',
                               HTTP_X_TRANSFORMER_KEY=KEY)
        self.assertEqual(bad.status_code, 400)

    def test_masters_upsert_and_blokir(self):
        self.masters()
        self.assertEqual(LokasiCustomer.objects.get(pk='GLMA89').customer_id, 'GLMA00')
        self.assertEqual(Supplier.objects.get(pk='PC26').default_pic.nama, 'Rina')
        results = self.ok('barang', [
            {'id': '1000001', 'nama': 'Pensil', 'supplier_default': 'PC26', 'blokir': 0},
            {'id': '1000002', 'nama': 'Penghapus', 'supplier_default': 'PC26', 'blokir': 2},
            {'id': '1000003', 'nama': 'Tanpa supplier', 'supplier_default': 'NOPE'},
        ], gzipped=True)
        self.assertEqual([r['status'] for r in results], ['unchanged', 'updated', 'error'])
        blocked = Barang.objects.get(pk='1000002')
        self.assertEqual((blocked.blokir, blocked.aktif), (2, False))  # every barang, blocked ones non-aktif

        # A PIC no longer sent goes non-aktif; the first one sent is the default.
        self.ok('supplier', [{'id': 'PC26', 'nama': 'Toko PC26', 'pics': [{'nama': 'Budi'}]}])
        self.assertEqual(Supplier.objects.get(pk='PC26').default_pic.nama, 'Budi')
        self.assertFalse(SupplierPIC.objects.get(nama='Rina').aktif)
        no_pic = self.ok('customer', [{'id': 'XXXX00', 'nama': 'X', 'pics': []}])
        self.assertEqual(no_pic[0]['status'], 'error')
        self.assertFalse(Customer.objects.filter(pk='XXXX00').exists())

    def test_stock_follows_the_barang_to_its_new_rak(self):
        self.masters()
        self.ok('stock', [{'barang': '1000001', 'lokasi': 'RA000', 'qty': 7}])
        self.assertEqual(Stock.objects.get(barang_id='1000001', lokasi_id='RA000').qty, 7)
        first = MigrasiStock.objects.get()
        self.assertEqual(first.dokumen.document_type, 'MS')
        self.assertEqual(first.dokumen.user.username, 'MIGRASI')

        unchanged = self.ok('stock', [{'barang': '1000001', 'lokasi': 'RA000', 'qty': 7}])
        self.assertEqual(unchanged[0]['status'], 'unchanged')
        self.assertEqual(MigrasiStock.objects.count(), 1)  # nothing changed, no document

        results = self.ok('stock', [
            {'barang': '1000001', 'lokasi': 'RA001', 'qty': 5},
            {'barang': '1000002', 'lokasi': 'NOPE1', 'qty': 1},
        ])
        self.assertEqual([r['status'] for r in results], ['updated', 'error'])
        self.assertEqual(Stock.objects.get(barang_id='1000001', lokasi_id='RA000').qty, 0)
        self.assertEqual(Stock.objects.get(barang_id='1000001', lokasi_id='RA001').qty, 5)
        moved = MigrasiStock.objects.exclude(pk=first.pk).get()
        self.assertEqual(
            sorted(moved.details.values_list('lokasi_id', 'qty_sebelum', 'qty_sesudah')),
            [('RA000', 7, 0), ('RA001', 0, 5)],
        )

        self.ok('konsinyasi_stock', [{'barang': '1000001', 'konsinyasi_lokasi': '01001', 'qty': 4}])
        self.ok('konsinyasi_stock', [{'barang': '1000001', 'konsinyasi_lokasi': '01001', 'qty': 1}])
        self.assertEqual(KonsinyasiStock.objects.get(barang_id='1000001', lokasi_id='01001').qty, 1)

    def sales_order(self, **extra):
        row = {
            'no_sumber': 'A80:8026120001', 'tanggal': '2026-12-02', 'customer_lokasi': 'GLMA89',
            'jenis_alamat': 'ALAMAT_KIRIM', 'status': 'N', 'allocated': False,
            'lines': [
                {'barang': '1000001', 'qty_diminta': 10, 'min_qty_diminta': 0, 'msrp': '1500', 'diskon': '10'},
                {'barang': '1000002', 'qty_diminta': 4, 'min_qty_diminta': 0, 'msrp': '900', 'diskon': '0'},
            ],
            'surat_jalan': None,
        }
        row.update(extra)
        return row

    def state(self, order):
        kind = orders.KINDS[order.dokumen.document_type]
        return reserve.order_overview(kind, order, list(order.details.all()))[0]

    def test_sales_order_with_its_surat_jalan(self):
        self.masters()
        self.assertEqual(self.ok('sales_order', [self.sales_order()])[0]['status'], 'created')
        order = SalesOrder.objects.get()
        self.assertEqual(order.dokumen.no_sumber, 'A80:8026120001')
        self.assertTrue(order.dokumen.pk.startswith('A80SO261202'))  # the source date, not today
        self.assertEqual(self.state(order), PENDING)
        self.assertEqual(Stock.objects.count(), 0)  # a copied order never posts stock

        delivered = self.sales_order(status='Y', allocated=True, surat_jalan=surat_jalan(
            'A80:8026120044', '2026-12-03', [('1000001', 8), ('1000001', 1)],
        ))
        results = self.ok('sales_order', [delivered])
        self.assertEqual(results[0]['status'], 'updated')
        self.assertIn('warnings', results[0])  # the barang sent twice
        order.refresh_from_db()
        lines = {line.barang_id: line for line in order.details.all()}
        self.assertEqual((lines['1000001'].qty_alokasi, lines['1000002'].qty_alokasi), (9, 0))
        work_order = WorkOrder.objects.get()
        self.assertIsNone(work_order.picker_id)
        self.assertEqual(list(work_order.details.values_list('qty_order', 'qty_ketemu')), [(9, 9)])
        self.assertEqual(SuratJalan.objects.get().details.get().qty, 9)
        self.assertEqual(self.state(order), CLOSED)
        self.assertFalse(picking._waiting().exists())  # never in the picker's queue
        self.assertEqual(Stock.objects.count(), 0)

        # The faktur went batal in app80: its Surat Jalan and Work Order leave b2b.
        self.ok('sales_order', [self.sales_order(status='Y', allocated=True)])
        self.assertFalse(WorkOrder.objects.exists())
        self.assertFalse(SuratJalan.objects.exists())

        self.assertEqual(self.ok('sales_order', [self.sales_order(batal=True)])[0]['status'], 'batal')
        order.refresh_from_db()
        self.assertTrue(order.batal)
        never = self.ok('sales_order', [self.sales_order(no_sumber='A80:8026120002', batal=True)])
        self.assertEqual(never[0]['status'], 'skipped')
        self.assertEqual(SalesOrder.objects.count(), 1)

    def test_konsinyasi_order_delivery_then_selesai(self):
        self.masters()
        row = {
            'no_sumber': 'KNS:8026129001', 'tanggal': '2026-12-04', 'customer_lokasi': 'GLMA89',
            'jenis_alamat': 'ALAMAT_TOKO', 'min_qty_ditunggu': True, 'status': 'delivery', 'allocated': True,
            'lines': [{'barang': '1000001', 'qty_diminta': 10, 'min_qty_diminta': 2, 'qty_alokasi': 6}],
            'surat_jalan': surat_jalan('KNS:8026129001', '2026-12-05', [('1000001', 6)]),
        }
        self.ok('konsinyasi_order', [row])
        order = KonsinyasiOrder.objects.get()
        self.assertEqual(self.state(order), IN_DELIVERY)
        row.update(status='selesai', delivery_edit={
            'no_sumber': 'KNS:8026129001', 'tanggal': '2026-12-09',
            'lines': [{'barang': '1000001', 'qty_asli': 6, 'qty_selisih': -1}],
        })
        self.assertEqual(self.ok('konsinyasi_order', [row])[0]['status'], 'updated')
        self.assertEqual(self.state(order), CLOSED)
        self.assertEqual(DeliveryEdit.objects.get().details.get().qty_selisih, -1)

    def test_purchase_order_and_receipt(self):
        self.masters()
        po = {'no_sumber': 'A80:8026120100', 'tanggal': '2026-12-01', 'supplier': 'PC26', 'status': 'Y',
              'lines': [{'barang': '1000001', 'qty': 12, 'dpp': '12000', 'ppn': '1320'}]}
        pb = {'no_sumber': 'A80:8026120200', 'purchase_order': 'A80:8026120100', 'tanggal': '2026-12-03',
              'lines': [{'barang': '1000001', 'qty': 10, 'dpp': '10000', 'ppn': '1100'}]}
        orphan = {**pb, 'no_sumber': 'A80:8026120201', 'purchase_order': 'A80:8026129999'}
        results = self.ok('penerimaan_barang', [orphan])
        self.assertEqual(results[0]['status'], 'error')
        self.ok('purchase_order', [po])
        self.ok('penerimaan_barang', [pb])
        self.assertEqual(PenerimaanBarang.objects.get().purchase_order.dokumen.no_sumber, 'A80:8026120100')
        self.assertEqual(Stock.objects.count(), 0)  # a copied receipt never posts stock
        self.assertEqual(self.ok('penerimaan_barang', [{**pb, 'batal': True}])[0]['status'], 'deleted')
        self.assertFalse(PenerimaanBarang.objects.exists())
        self.assertFalse(ReferenceDocument.objects.filter(document_type='PB').exists())
        self.ok('purchase_order', [{**po, 'batal': True}])
        self.assertTrue(PurchaseOrder.objects.get().batal)

    def test_online_order_and_konsinyasi_penjualan(self):
        self.masters()
        struk = {'no_sumber': 'A80:STRUK:2026-12-05:15', 'tanggal': '2026-12-05', 'online_store': 'TOKOPEDIA B2B',
                 'platform': 'TIKTOK', 'lines': [{'barang': '1000001', 'qty_diminta': 2, 'hrg_jual': '3000'}]}
        self.ok('online_order', [struk])
        order = OnlineOrder.objects.get()
        self.assertEqual((order.online_store.name, order.online_store.platform), ('TOKOPEDIA B2B', 'TIKTOK'))
        self.assertEqual(self.state(order), CLOSED)  # a struk is a finished sale
        self.ok('online_order', [{**struk, 'no_sumber': 'A80:STRUK:2026-12-05:16'}])
        self.assertEqual(OnlineStore.objects.count(), 1)

        kp = {'no_sumber': 'KNS:01001:2026-12', 'periode': '2026-12-01', 'konsinyasi_lokasi': '01001',
              'lines': [{'barang': '1000001', 'qty': 3}]}
        not_first = self.ok('konsinyasi_penjualan', [{**kp, 'periode': '2026-12-02'}])
        self.assertEqual(not_first[0]['status'], 'error')
        self.ok('konsinyasi_penjualan', [kp])
        self.assertEqual(KonsinyasiPenjualan.objects.get().details.get().qty, 3)
        self.ok('konsinyasi_penjualan', [{**kp, 'batal': True}])
        self.assertFalse(KonsinyasiPenjualan.objects.exists())

    def test_ingest_file_command(self):
        self.masters()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'barang.json.gz')
            with gzip.open(path, 'wt', encoding='utf-8') as handle:
                json.dump({'rows': [{'id': '1000009', 'nama': 'Spidol', 'supplier_default': 'PC26'}]}, handle)
            out = StringIO()
            call_command('ingest_file', 'barang', path, stdout=out)
        self.assertIn("'created': 1", out.getvalue())
        self.assertTrue(Barang.objects.filter(pk='1000009').exists())
