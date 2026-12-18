"""Pembelian documents: Purchase Order, Penerimaan Barang (PB), its edits (PE), and Saran Purchase Order.

Map: map/objects/inbound/.
"""


from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .base import CorrectionReason, money_field, positive_qty
from .documents import DocumentHeader, ReferenceDocument, document_pk
from .masters import Barang, Supplier
from .outbound import OrderDitolakDetail


class PurchaseOrder(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.PURCHASE_ORDER

    dokumen = document_pk('purchase_order')
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='purchase_orders')
    tanggal = models.DateField(default=timezone.localdate)
    dpp = money_field()
    ppn = money_field()
    batal = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'purchase order'
        verbose_name_plural = 'purchase orders'

    def __str__(self):
        return self.pk

    @property
    def received(self):
        try:
            self.penerimaan
        except PenerimaanBarang.DoesNotExist:
            return False
        return True


class PurchaseOrderDetail(models.Model):
    purchase_order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.CASCADE,
        related_name='details',
    )
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='purchase_order_lines')
    qty = models.IntegerField()
    dpp = money_field()
    ppn = money_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['purchase_order', 'barang'],
                name='purchase_order_detail_barang_unique',
            ),
            positive_qty('qty', 'purchase_order_detail_qty_positive'),
        ]

    def __str__(self):
        return f'{self.purchase_order_id} {self.barang_id}'


class PenerimaanBarang(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.PENERIMAAN_BARANG

    dokumen = document_pk('penerimaan_barang')
    purchase_order = models.OneToOneField(
        PurchaseOrder,
        on_delete=models.PROTECT,
        related_name='penerimaan',
    )
    dpp_final = money_field()
    ppn_final = money_field()

    class Meta:
        verbose_name = 'penerimaan barang'
        verbose_name_plural = 'penerimaan barang'

    def __str__(self):
        return self.pk


class PenerimaanBarangDetail(models.Model):
    penerimaan = models.ForeignKey(
        PenerimaanBarang,
        on_delete=models.CASCADE,
        related_name='details',
    )
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='penerimaan_lines')
    qty = models.IntegerField()
    dpp = money_field()
    ppn = money_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['penerimaan', 'barang'],
                name='penerimaan_barang_detail_barang_unique',
            ),
            positive_qty('qty', 'penerimaan_barang_detail_qty_positive'),
        ]

    def __str__(self):
        return f'{self.penerimaan_id} {self.barang_id}'


class PenerimaanBarangEdit(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.PENERIMAAN_BARANG_EDIT

    dokumen = document_pk('penerimaan_barang_edit')
    purchase_order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.PROTECT,
        related_name='edits',
    )
    tanggal_edit = models.DateField(default=timezone.localdate)
    keterangan = models.CharField(max_length=20, choices=CorrectionReason.choices)

    class Meta:
        verbose_name = 'penerimaan barang edit'
        verbose_name_plural = 'penerimaan barang edits'

    def __str__(self):
        return self.pk


class PenerimaanBarangEditDetail(models.Model):
    edit = models.ForeignKey(
        PenerimaanBarangEdit,
        on_delete=models.CASCADE,
        related_name='details',
    )
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='penerimaan_edit_lines')
    qty_delta = models.IntegerField()
    dpp_terbaru = money_field()
    ppn_terbaru = money_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['edit', 'barang'],
                name='penerimaan_barang_edit_detail_barang_unique',
            ),
        ]

    def __str__(self):
        return f'{self.edit_id} {self.barang_id}'


class _NeverDeletedQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError('Saran purchase order tidak pernah dihapus; gunakan status DISMISSED.')


class SaranPurchaseOrder(models.Model):
    """A suggestion to buy what an Order Ditolak line did not get. Map: map/objects/inbound/saran-purchase-order.md.

    Not a document: no ReferenceDocument. One per OrderDitolakDetail, written with it; barang
    and qty (= qty_ditolak) are copied, so there is no detail table. Never deleted (owner,
    2026-12-12): ``status`` separates them.

    - PENDING: waiting for a Purchase Order. ``purchase_order`` is NULL.
    - DALAM_PROSES: a Purchase Order was made from it (``purchase_order`` set), not yet
      received. Cancelling that PO, or an edit that drops its barang, puts it back to PENDING.
    - FULFILLED: a Penerimaan Barang was created for its PO (owner, 2026-12-12). Final: a
      received PO can no longer be edited or cancelled.

    A Penerimaan Barang Edit that lowers a received qty below what the saran asked for does not
    undo a FULFILLED saran: it writes a NEW PENDING saran for the shortfall (owner, 2026-12-12),
    same OD line, with ``asal`` = the fulfilled saran and ``penerimaan_barang_edit`` = the PE.
    - DISMISSED: set aside by someone on the System Controls dismiss list (``dismissed_by``,
      ``dismissed_at``, ``alasan_dismiss``). Only a PENDING saran can be dismissed.

    When an opname reprocess makes an OD line refuse more (owner, 2026-12-17), a PENDING saran
    of that line is raised by the growth; if the line has none, a NEW PENDING saran is added
    for it, with ``asal`` = the line's original saran and no ``penerimaan_barang_edit``.

    The supplier is the barang's supplier_default when the PO is made, not stored here.
    """

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        DALAM_PROSES = 'DALAM_PROSES', 'Dalam Proses'
        FULFILLED = 'FULFILLED', 'Fulfilled'
        DISMISSED = 'DISMISSED', 'Dismissed'

    order_ditolak_detail = models.ForeignKey(
        OrderDitolakDetail, on_delete=models.PROTECT, related_name='saran_purchase_order',
    )
    # Set on a saran remade after a PE lowered a received qty (with the PE), or added when the
    # OD line grew (without one).
    asal = models.ForeignKey('self', on_delete=models.PROTECT, related_name='diganti', null=True, blank=True)
    penerimaan_barang_edit = models.ForeignKey(
        PenerimaanBarangEdit, on_delete=models.PROTECT, related_name='saran', null=True, blank=True,
    )
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='saran_purchase_order')
    qty = models.IntegerField()
    dibuat = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    purchase_order = models.ForeignKey(
        'PurchaseOrder', on_delete=models.PROTECT, related_name='saran', null=True, blank=True,
    )
    dismissed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+', null=True, blank=True,
    )
    dismissed_at = models.DateTimeField(null=True, blank=True)
    alasan_dismiss = models.CharField(max_length=200, blank=True)

    objects = _NeverDeletedQuerySet.as_manager()

    class Meta:
        constraints = [
            positive_qty('qty', 'saran_purchase_order_qty_positive'),
            # One original saran per OD line; the rest are remade after a PE or added when the line grew.
            models.UniqueConstraint(
                fields=['order_ditolak_detail'], condition=models.Q(asal__isnull=True),
                name='saran_purchase_order_one_original_per_od_line',
            ),
            models.CheckConstraint(
                check=models.Q(penerimaan_barang_edit__isnull=True) | models.Q(asal__isnull=False),
                name='saran_purchase_order_pe_has_asal',
            ),
            # purchase_order is set exactly when DALAM_PROSES or FULFILLED; dismissed_* exactly when DISMISSED.
            models.CheckConstraint(
                check=(
                    models.Q(status__in=['DALAM_PROSES', 'FULFILLED'], purchase_order__isnull=False)
                    | (~models.Q(status__in=['DALAM_PROSES', 'FULFILLED']) & models.Q(purchase_order__isnull=True))
                ),
                name='saran_purchase_order_fulfilled_has_po',
            ),
            models.CheckConstraint(
                check=(
                    models.Q(status='DISMISSED', dismissed_by__isnull=False, dismissed_at__isnull=False)
                    | (~models.Q(status='DISMISSED') & models.Q(dismissed_by__isnull=True, dismissed_at__isnull=True))
                ),
                name='saran_purchase_order_dismissed_has_who',
            ),
        ]
        indexes = [models.Index(fields=['status'], name='saran_po_status_idx')]
        verbose_name = 'saran purchase order'
        verbose_name_plural = 'saran purchase order'

    def __str__(self):
        return f'Saran {self.pk} {self.barang_id} x{self.qty} {self.status}'

    def delete(self, *args, **kwargs):
        raise ValidationError('Saran purchase order tidak pernah dihapus; gunakan status DISMISSED.')
