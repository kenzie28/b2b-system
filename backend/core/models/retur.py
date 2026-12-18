"""Retur: goods a customer sends back (SR, OR, KR, TR) and goods we send back to a supplier (PR).

Map: map/objects/retur/. Owner decisions, 2026-12-18:

- Undamaged goods only for now: no retur handles Barang Rusak yet.
- The admin enters every retur (KR too: not the konsinyasi project's customer tiket).
- A customer retur is counted blind on the warehouse app (Retur, its own AksesGudang tick). The
  count is final: counted units go OUT01 -> lantai; a KR also takes them off KonsinyasiStock.
- A purchase retur is posted directly by the admin, with no picking, for now.
- Delivery Edit after close stays; it and the retur share one cap (core/retur/customer.py).
"""

from django.conf import settings
from django.db import models

from .base import money_field, positive_qty
from .documents import DocumentHeader, ReferenceDocument, document_pk
from .masters import Barang, KonsinyasiLokasi, LokasiCustomer, Supplier
from .outbound import OnlineOrder, SalesOrder


class AlasanRetur(models.TextChoices):
    SALAH_KIRIM = 'SALAH_KIRIM', 'Salah Kirim'
    TIDAK_LAKU = 'TIDAK_LAKU', 'Tidak Laku'
    LAINNYA = 'LAINNYA', 'Lainnya'


def customer_retur_constraints(prefix):
    """A retur is taken by one worker (penghitung + diterima), counted once (dihitung), and a
    cancelled one was never counted."""
    Q = models.Q
    return [
        models.CheckConstraint(
            check=Q(penghitung__isnull=True, diterima__isnull=True)
            | Q(penghitung__isnull=False, diterima__isnull=False),
            name=f'{prefix}_penghitung_with_diterima',
        ),
        models.CheckConstraint(
            check=Q(dihitung__isnull=True) | Q(penghitung__isnull=False),
            name=f'{prefix}_dihitung_needs_penghitung',
        ),
        models.CheckConstraint(
            check=Q(batal=False) | Q(dihitung__isnull=True),
            name=f'{prefix}_batal_not_dihitung',
        ),
    ]


def retur_line_constraints(prefix):
    """One line per barang; 1 <= qty_diajukan; qty_diterima NULL until counted, then 0..qty_diajukan."""
    Q, F = models.Q, models.F
    return [
        models.UniqueConstraint(fields=['retur', 'barang'], name=f'{prefix}_barang_unique'),
        positive_qty('qty_diajukan', f'{prefix}_qty_diajukan_positive'),
        models.CheckConstraint(
            check=Q(qty_diterima__isnull=True) | Q(qty_diterima__gte=0, qty_diterima__lte=F('qty_diajukan')),
            name=f'{prefix}_qty_diterima_range',
        ),
    ]


class CustomerRetur(DocumentHeader):
    """The header every customer retur shares. State is derived (core/retur/customer.py):
    BATAL, SELESAI (counted), SEDANG_DIHITUNG (a worker took it), else DIAJUKAN."""

    tanggal = models.DateField()
    alasan = models.CharField(max_length=12, choices=AlasanRetur.choices)
    keterangan = models.CharField(max_length=200, blank=True)
    # Set only by the admin's cancel, and only before the count.
    batal = models.BooleanField(default=False)
    # The warehouse worker who took it on the Retur screen, and when; then when the count was accepted.
    penghitung = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='%(class)s_dihitung',
    )
    diterima = models.DateTimeField(null=True, blank=True)
    dihitung = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.pk


class CustomerReturDetail(models.Model):
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='%(class)s_lines')
    qty_diajukan = models.IntegerField()
    qty_diterima = models.IntegerField(null=True, blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return f'{self.retur_id} {self.barang_id}'


class SalesRetur(CustomerRetur):
    """SR: goods back from one Sales Order. The Nota Retur prices them from the SO lines."""

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.SALES_RETUR

    dokumen = document_pk('sales_retur')
    sales_order = models.ForeignKey(SalesOrder, on_delete=models.PROTECT, related_name='retur')

    class Meta:
        constraints = customer_retur_constraints('sales_retur')
        verbose_name = 'sales retur'
        verbose_name_plural = 'sales retur'


class SalesReturDetail(CustomerReturDetail):
    retur = models.ForeignKey(SalesRetur, on_delete=models.CASCADE, related_name='details')

    class Meta:
        constraints = retur_line_constraints('sales_retur_detail')


class OnlineRetur(CustomerRetur):
    """OR: goods back from one Online Order. The Nota Retur prices them from the OO lines."""

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.ONLINE_RETUR

    dokumen = document_pk('online_retur')
    online_order = models.ForeignKey(OnlineOrder, on_delete=models.PROTECT, related_name='retur')

    class Meta:
        constraints = customer_retur_constraints('online_retur')
        verbose_name = 'online retur'
        verbose_name_plural = 'online retur'


class OnlineReturDetail(CustomerReturDetail):
    retur = models.ForeignKey(OnlineRetur, on_delete=models.CASCADE, related_name='details')

    class Meta:
        constraints = retur_line_constraints('online_retur_detail')


class KonsinyasiRetur(CustomerRetur):
    """KR: goods back from a konsinyasi store. Its stock is pooled, so a KR names the
    KonsinyasiLokasi, not one KO; the cap is its KonsinyasiStock. No Nota Retur: never invoiced."""

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.KONSINYASI_RETUR

    dokumen = document_pk('konsinyasi_retur')
    lokasi = models.ForeignKey(KonsinyasiLokasi, on_delete=models.PROTECT, related_name='retur')

    class Meta:
        constraints = customer_retur_constraints('konsinyasi_retur')
        verbose_name = 'konsinyasi retur'
        verbose_name_plural = 'konsinyasi retur'


class KonsinyasiReturDetail(CustomerReturDetail):
    retur = models.ForeignKey(KonsinyasiRetur, on_delete=models.CASCADE, related_name='details')

    class Meta:
        constraints = retur_line_constraints('konsinyasi_retur_detail')


class TransferRetur(CustomerRetur):
    """TR: goods back from a lokasi customer we send Transfer Orders to, pooled over its TOs:
    stock is not tracked after OUT01 (owner, 2026-12-12). Internal: no Nota Retur."""

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.TRANSFER_RETUR

    dokumen = document_pk('transfer_retur')
    customer_lokasi = models.ForeignKey(LokasiCustomer, on_delete=models.PROTECT, related_name='transfer_retur')

    class Meta:
        constraints = customer_retur_constraints('transfer_retur')
        verbose_name = 'transfer retur'
        verbose_name_plural = 'transfer retur'


class TransferReturDetail(CustomerReturDetail):
    retur = models.ForeignKey(TransferRetur, on_delete=models.CASCADE, related_name='details')

    class Meta:
        constraints = retur_line_constraints('transfer_retur_detail')


class PurchaseRetur(DocumentHeader):
    """PR: goods sent back to a supplier. Posted directly by the admin (owner, 2026-12-18): it
    takes the qty off the lantai, after moving unclaimed rak qty there. Never edited or cancelled."""

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.PURCHASE_RETUR

    dokumen = document_pk('purchase_retur')
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='purchase_retur')
    tanggal = models.DateField()
    alasan = models.CharField(max_length=12, choices=AlasanRetur.choices)
    keterangan = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = 'purchase retur'
        verbose_name_plural = 'purchase retur'

    def __str__(self):
        return self.pk


class PurchaseReturDetail(models.Model):
    """One barang sent back. dpp and ppn are line totals, as on a PO line."""

    retur = models.ForeignKey(PurchaseRetur, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='purchase_retur_lines')
    qty = models.IntegerField()
    dpp = money_field()
    ppn = money_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['retur', 'barang'], name='purchase_retur_detail_barang_unique'),
            positive_qty('qty', 'purchase_retur_detail_qty_positive'),
        ]

    def __str__(self):
        return f'{self.retur_id} {self.barang_id}'
