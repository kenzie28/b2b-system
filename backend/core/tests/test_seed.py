from django.core.management import call_command
from django.test import TestCase

from core.models import (
    Barang,
    Customer,
    KonsinyasiLokasi,
    LokasiCustomer,
    LokasiStock,
    OnlineStore,
    ReferenceDocument,
    Stock,
    Supplier,
)


class SeedTestDataTests(TestCase):
    def test_seed_is_idempotent_and_leaves_stock_alone(self):
        call_command('seed_test_data')
        call_command('seed_test_data')

        supplier = Supplier.objects.get(pk='SUP1')
        self.assertEqual(supplier.npwp, '012345678901000')
        self.assertEqual(supplier.termin_hari, 14)
        self.assertEqual(supplier.pics.count(), 2)
        self.assertFalse(Supplier.objects.get(pk='OFF1').aktif)

        customer = Customer.objects.get(pk='CUST01')
        self.assertEqual(customer.pics.count(), 1)
        self.assertEqual(customer.lokasi.count(), 2)
        self.assertFalse(Customer.objects.get(pk='CUST02').aktif)

        barang = Barang.objects.get(pk='0001002')
        self.assertTrue(barang.is_import)
        self.assertEqual(barang.supplier_default_id, 'SUP2')
        self.assertFalse(Barang.objects.get(pk='0001003').aktif)

        rak = LokasiStock.objects.get(pk='RAK01')
        self.assertEqual(rak.tipe, 'RAK')
        self.assertEqual(LokasiStock.objects.get(pk='GDG01').tipe, 'LANTAI')
        self.assertEqual(LokasiStock.objects.get(pk='PCK01').tipe, 'PACKING')
        self.assertFalse(LokasiStock.objects.filter(pk__in=['TOK01', 'KNS01']).exists())
        self.assertEqual(KonsinyasiLokasi.objects.get(pk='KNS01').customer_lokasi.nama_pic, 'Dedi')
        self.assertEqual(OnlineStore.objects.get(pk='01').platform, 'SHOPEE')
        self.assertEqual(LokasiCustomer.objects.filter(customer_id='CUST01').count(), 2)

        self.assertEqual(Stock.objects.count(), 0)
        self.assertEqual(ReferenceDocument.objects.count(), 0)

        call_command('seed_test_data', reset=True)
        self.assertEqual(Supplier.objects.filter(pk='SUP1').count(), 1)
        self.assertEqual(Supplier.objects.get(pk='SUP1').pics.count(), 2)

    def test_seed_stock_flag_sets_sample_stock(self):
        call_command('seed_test_data', stock=True)
        self.assertEqual(Stock.objects.get(barang_id='0001001', lokasi_id='GDG01').qty, 20)
        self.assertEqual(LokasiStock.objects.filter(pk__in=('DLV01', 'OUT01', 'PCK01')).count(), 3)
        call_command('seed_test_data', reset=True, stock=True)
        self.assertEqual(Stock.objects.count(), 3)


class SeedTestScriptTests(TestCase):
    """./seed-test.py drives every flow through the services; keep it working as they change."""

    def test_seed_test_script_runs(self):
        import importlib.util
        from io import StringIO
        from pathlib import Path

        from core.models import AksesB2B, DeliveryEdit, KonsinyasiPenjualan, TugasOpname

        path = Path(__file__).resolve().parents[3] / 'seed-test.py'
        spec = importlib.util.spec_from_file_location('seed_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        call_command('seed_test_data', stdout=StringIO())
        seeder = module.Seeder()
        seeder.report = lambda: None
        seeder.run()

        # Every order type in every state it can reach, as the order list computes it.
        from core.sales import orders
        from core.sales.views import _order_summary

        from core.models import OrderDitolakDetail

        seen = set()
        closed_without_work_order = set()
        for doc in ReferenceDocument.objects.filter(pk__regex=r'^...(SO|KO|TO|OO)'):
            kind, order = orders.load_order(doc.pk)
            summary = _order_summary(kind, order, {})
            seen.add((kind.code, summary['state']))
            if summary['state'] == 'CLOSED' and summary['work_order'] is None:
                self.assertIsNotNone(summary['order_ditolak'])
                closed_without_work_order.add(kind.code)
        every = {'PENDING', 'BATAL', 'PROSES_GUDANG', 'READY', 'IN_DELIVERY', 'CLOSED'}
        expected = {(code, state) for code in ('SO', 'KO', 'TO') for state in every}
        expected |= {('OO', state) for state in every - {'PENDING', 'BATAL'}}
        expected.add(('SO', 'PROSES_CHECKER'))
        self.assertEqual(seen, expected)
        # Every alasan, and an order whose every line was rejected, for each customer type.
        self.assertEqual(set(OrderDitolakDetail.objects.values_list('alasan', flat=True)), set(OrderDitolakDetail.Alasan.values))
        self.assertEqual(closed_without_work_order, {'SO', 'KO', 'TO'})

        from core.models import PurchaseOrder
        from core.purchasing.service import po_status

        self.assertEqual({po_status(po) for po in PurchaseOrder.objects.all()}, {'OPEN', 'RECEIVED', 'CANCELLED'})
        self.assertEqual(DeliveryEdit.objects.count(), 3)
        self.assertEqual(KonsinyasiPenjualan.objects.count(), 1)
        self.assertEqual(TugasOpname.objects.count(), 2)
        self.assertEqual(AksesB2B.objects.count(), 3)
        # Denah Gudang: two blok, some rak linked, some only drawn, and a RAK lokasi left off the plan.
        from core.gudang import denah

        plan = denah.payload()
        self.assertEqual([(blok['nama'], blok['versi']) for blok in plan['blok']], [('Lantai 1', 1), ('Lantai 2', 1)])
        tied = {row['lokasi'] for blok in plan['blok'] for row in blok['rak']}
        self.assertEqual(tied, {'RAK01', 'RAK02', 'RAK03', 'RAK04', None})
        self.assertIn('RAK05', {row['id'] for row in plan['lokasi']})
        # Rusak: 2 still open from Gudang, plus the Delivery Edit Barang Rusak. Hilang: the picker's short finish.
        from core.models import BarangHilang, BarangRusak
        from core.stock import write_off_balance

        self.assertTrue(BarangRusak.objects.filter(sumber__document_type='DE').exists())
        self.assertGreaterEqual(write_off_balance(BarangRusak).get('0001001', 0), 2)
        self.assertTrue(BarangHilang.objects.filter(sumber__document_type='WO').exists())

        # A PENDING SO that holds stock with no work order (made only at allocation). A claim on
        # a work-order line is closed only by the picker's Selesai: a finished work order has no
        # open claim, an unfinished one has nothing dipakai or dibatal, and per line dipakai is
        # what the picker found (qty_ketemu).
        from django.db.models import Sum

        from core.models import AksesGudang, StockReservasi, WorkOrder

        held = StockReservasi.objects.filter(work_order_detail__isnull=True)
        self.assertEqual(held.values('order').distinct().count(), 1)
        self.assertFalse(WorkOrder.objects.filter(order_id=held.first().order_id).exists())
        for work_order in WorkOrder.objects.prefetch_related('details'):
            claims = StockReservasi.objects.filter(work_order_detail__work_order=work_order)
            if work_order.selesai is None:
                self.assertFalse(claims.filter(qty_dipakai__gt=0).exists() or claims.filter(qty_dibatal__gt=0).exists())
                continue
            self.assertIsNotNone(work_order.picker_id)
            for line in work_order.details.all():
                line_claims = claims.filter(work_order_detail=line)
                self.assertEqual(line_claims.aggregate(total=Sum('qty_dipakai'))['total'], line.qty_dipick)
                self.assertFalse(any(claim.qty_sisa for claim in line_claims))
            # Checked with something counted: a Surat Jalan with the counted qty.
            if work_order.checker_selesai and any(line.qty_ketemu for line in work_order.details.all()):
                self.assertEqual(
                    dict(work_order.surat_jalan.details.values_list('barang_id', 'qty')),
                    {line.barang_id: line.qty_ketemu for line in work_order.details.all() if line.qty_ketemu},
                )
        # Pickers: one work order being picked, others waiting for Terima, one waiting for the
        # checker, and who may sign in.
        self.assertTrue(WorkOrder.objects.filter(picker__isnull=False, selesai__isnull=True).exists())
        self.assertTrue(WorkOrder.objects.filter(selesai__isnull=False, checker__isnull=True, details__qty_dipick__gt=0).exists())
        self.assertTrue(WorkOrder.objects.filter(picker__isnull=True, selesai__isnull=True).exists())
        self.assertEqual(
            set(AksesGudang.objects.values_list('pk', 'picker', 'checker', 'retur')),
            {('0000011', True, False, True), ('0000012', True, True, True)},
        )

        # Retur: each customer type, SR in every state, and a Retur Pembelian.
        from core.models import PurchaseRetur
        from core.retur import customer as retur

        states = {}
        for code, kind in retur.KINDS.items():
            for header in kind.header_model.objects.all():
                states.setdefault(code, set()).add(retur.retur_state(header))
        self.assertEqual(states['SR'], {'DIAJUKAN', 'SEDANG_DIHITUNG', 'SELESAI', 'BATAL'})
        self.assertEqual(set(states), {'SR', 'OR', 'KR', 'TR'})
        self.assertEqual(PurchaseRetur.objects.count(), 1)

        # One Saran Purchase Order per Order Ditolak line, in every status.
        from core.models import SaranPurchaseOrder

        self.assertEqual(SaranPurchaseOrder.objects.count(), OrderDitolakDetail.objects.count())
        self.assertEqual(set(SaranPurchaseOrder.objects.values_list('status', flat=True)), {'PENDING', 'DALAM_PROSES', 'FULFILLED', 'DISMISSED'})

        # The sample order CSVs: the asked number of rows, and each one passes the upload preview
        # (the writer stops the seed otherwise).
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            module.OrderCsvWriter(seeder, 23, 4, out_dir=folder).write()
            for code in ('so', 'ko', 'to', 'oo'):
                lines = (Path(folder) / f'sample-{code}.csv').read_text().strip().splitlines()
                self.assertEqual(len(lines), 24, code)  # header + 23
        notes = dict(seeder.summary)
        self.assertIn('pending', notes['Sample SO CSV'])
