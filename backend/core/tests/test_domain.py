from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.utils import timezone

from core.models import (
    Barang,
    BarangHilang,
    BarangKetemu,
    BarangRusak,
    Customer,
    DeliveryEdit,
    DeliveryEditDetail,
    KonsinyasiLokasi,
    KonsinyasiPenjualan,
    LokasiCustomer,
    LokasiStock,
    PenerimaanBarang,
    PurchaseOrder,
    PurchaseOrderDetail,
    ReferenceDocument,
    StockLog,
    StockOpname,
    StockReservasi,
    Supplier,
    WorkOrder,
    WorkOrderDetail,
)


class DomainConstraintTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='domain-user')
        self.supplier = Supplier.objects.create(id='SUP1', nama='Sumber')
        self.barang = Barang.objects.create(
            id='0000001',
            nama='Kertas',
            supplier_default=self.supplier,
        )
        self.gudang = LokasiStock.objects.create(id='GDG01', nama='Gudang', tipe='LANTAI')
        self.other = LokasiStock.objects.create(id='RAK02', nama='Rak 2', tipe='RAK')

    def test_reference_document_identity_and_timestamp(self):
        doc = ReferenceDocument.buat('SO', self.user)
        self.assertEqual(doc.document_type, 'SO')
        self.assertEqual(doc.id[3:5], 'SO')
        self.assertEqual(int(doc.id[11:18]), self.user.pk)

        original = doc.dibuat
        doc.dibuat = original + timedelta(days=3)
        doc.save()
        doc.refresh_from_db()
        self.assertEqual(doc.dibuat, original)

        doc.document_type = 'PO'
        with self.assertRaises(ValidationError):
            doc.save()

        mismatched = ReferenceDocument(
            id=f'A80SO{timezone.localdate():%y%m%d}{self.user.pk:07d}00099',
            document_type='PO',
            user=self.user,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ReferenceDocument.objects.bulk_create([mismatched])

    def test_header_type_and_update_terakhir(self):
        doc = ReferenceDocument.buat('PO', self.user)
        past = timezone.now() - timedelta(days=2)
        ReferenceDocument.objects.filter(pk=doc.pk).update(update_terakhir=past, dibuat=past)
        PurchaseOrder.objects.create(dokumen=doc, supplier=self.supplier)
        doc.refresh_from_db()
        self.assertGreater(doc.update_terakhir, past)
        self.assertEqual(doc.dibuat, past)

        wrong = ReferenceDocument.buat('SO', self.user)
        with self.assertRaises(ValidationError):
            PurchaseOrder.objects.create(dokumen=wrong, supplier=self.supplier)

    def test_lokasi_tipe_choices_and_write_off_documents(self):
        self.assertEqual(
            set(LokasiStock.Tipe.values), {'RAK', 'DELIVERY', 'LANTAI', 'PACKING'},
        )
        self.assertFalse(hasattr(LokasiStock, 'gudang'))
        rusak = BarangRusak.objects.create(
            dokumen=ReferenceDocument.buat('BR', self.user), barang=self.barang, lokasi=self.gudang, qty=2,
        )
        self.assertEqual(rusak.dokumen.document_type, 'BR')
        with self.assertRaises(ValidationError):  # a BH document cannot hold a BarangRusak
            BarangRusak.objects.create(
                dokumen=ReferenceDocument.buat('BH', self.user), barang=self.barang, lokasi=self.gudang, qty=1,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            BarangHilang.objects.create(
                dokumen=ReferenceDocument.buat('BH', self.user), barang=self.barang, lokasi=self.gudang, qty=0,
            )
        # Barang Ketemu (BK, opname, 2026-12-17): its own document type, qty above 0.
        with self.assertRaises(ValidationError):
            BarangKetemu.objects.create(
                dokumen=ReferenceDocument.buat('BH', self.user), barang=self.barang, lokasi=self.gudang, qty=1,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            BarangKetemu.objects.create(
                dokumen=ReferenceDocument.buat('BK', self.user), barang=self.barang, lokasi=self.gudang, qty=-1,
            )

    def test_barang_arrival_order_and_positive_qty(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Barang.objects.bulk_create([
                    Barang(
                        id='0000002',
                        nama='Salah',
                        supplier_default=self.supplier,
                        tanggal_pertama_datang=date(2026, 2, 2),
                        tanggal_terakhir_datang=date(2026, 1, 1),
                    ),
                ])
        order = ReferenceDocument.buat('PO', self.user)
        purchase = PurchaseOrder.objects.create(dokumen=order, supplier=self.supplier)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PurchaseOrderDetail.objects.create(
                    purchase_order=purchase,
                    barang=self.barang,
                    qty=0,
                )

    def test_computed_properties_and_claim_protect(self):
        order = ReferenceDocument.buat('SO', self.user)
        work = WorkOrder.objects.create(
            dokumen=ReferenceDocument.buat('WO', self.user),
            order=order,
            tanggal=timezone.localdate(),
        )
        line = WorkOrderDetail.objects.create(
            work_order=work,
            barang=self.barang,
            qty_order=5,
            qty_ketemu=0,
        )
        # A reservasi is not a document (owner, 2026-12-17): it has its own id.
        claim = StockReservasi.objects.create(
            order=order,
            barang=self.barang,
            work_order_detail=line,
            lokasi=self.gudang,
            qty_reservasi=5,
        )
        self.assertEqual((claim.qty_dipakai, claim.qty_dibatal, claim.qty_sisa), (0, 0, 5))
        claim.qty_dipakai, claim.qty_dibatal = 1, 2
        claim.save()
        self.assertEqual(claim.qty_sisa, 2)
        # Dipakai plus dibatal never exceeds what was reserved.
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockReservasi.objects.filter(pk=claim.pk).update(qty_dibatal=5)
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockReservasi.objects.filter(pk=claim.pk).update(qty_dipakai=-1)
        with self.assertRaises(ProtectedError):
            line.delete()

        purchase_doc = ReferenceDocument.buat('PO', self.user)
        purchase = PurchaseOrder.objects.create(dokumen=purchase_doc, supplier=self.supplier)
        self.assertFalse(purchase.received)
        PenerimaanBarang.objects.create(
            dokumen=ReferenceDocument.buat('PB', self.user),
            purchase_order=purchase,
        )
        purchase.refresh_from_db()
        self.assertTrue(purchase.received)

        edit = DeliveryEdit.objects.create(
            dokumen=ReferenceDocument.buat('DE', self.user),
            order=order,
            tanggal=timezone.localdate(),
            alasan='SALAH_KIRIM',
        )
        detail = DeliveryEditDetail.objects.create(
            delivery_edit=edit,
            barang=self.barang,
            qty_asli=4,
            qty_selisih=-1,
        )
        self.assertEqual(detail.qty_final, 3)
        opname = StockOpname.objects.create(
            barang=self.barang,
            lokasi=self.gudang,
            qty_komputer=8,
            qty_fisik=5,
            user=self.user,
        )
        self.assertEqual(opname.selisih, -3)

        with self.assertRaises(ValidationError):
            WorkOrder.objects.create(
                dokumen=ReferenceDocument.buat('WO', self.user),
                order=purchase_doc,
                tanggal=timezone.localdate(),
            )
        customer = Customer.objects.create(id='CUST01', nama='Toko')
        toko = LokasiCustomer.objects.create(id='LOK001', nama='Toko', customer=customer, alamat_toko='a', alamat_kirim='b', nama_pic='c')
        with self.assertRaises(ValidationError):
            KonsinyasiPenjualan.objects.create(
                dokumen=ReferenceDocument.buat('KP', self.user),
                periode=date(2026, 1, 2),
                lokasi=KonsinyasiLokasi.objects.create(id='KNS01', nama='Konsinyasi', customer_lokasi=toko),
            )

    def test_stock_log_sign(self):
        purchase = ReferenceDocument.buat('PO', self.user)
        with self.assertRaises(ValidationError):
            StockLog.objects.create(
                tanggal=timezone.now(),
                barang=self.barang,
                dari=self.gudang,
                ke=self.other,
                reference_doc=purchase,
                qty=-1,
                user=self.user,
            )
        edit = ReferenceDocument.buat('PE', self.user)
        StockLog.objects.create(
            tanggal=timezone.now(),
            barang=self.barang,
            dari=self.gudang,
            ke=self.other,
            reference_doc=edit,
            qty=-1,
            user=self.user,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StockLog.objects.bulk_create([
                    StockLog(
                        tanggal=timezone.now(),
                        barang=self.barang,
                        dari=self.gudang,
                        ke=self.other,
                        reference_doc=purchase,
                        qty=0,
                        user=self.user,
                    ),
                ])
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StockLog.objects.bulk_create([
                    StockLog(
                        tanggal=timezone.now(),
                        barang=self.barang,
                        dari=self.gudang,
                        ke=self.gudang,
                        reference_doc=purchase,
                        qty=1,
                        user=self.user,
                    ),
                ])
