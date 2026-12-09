from django.core.management import call_command
from django.test import TestCase

from core.models import (
    Barang,
    Customer,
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
        self.assertEqual(rak.gudang_id, 'GDG01')
        toko = LokasiStock.objects.get(pk='TOK01')
        self.assertEqual(toko.customer_lokasi.nama_pic, 'Ani')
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
        self.assertTrue(LokasiStock.objects.filter(pk__in=('HIL01', 'OUT01', 'PCK01')).count() == 3)
        call_command('seed_test_data', reset=True, stock=True)
        self.assertEqual(Stock.objects.count(), 3)
