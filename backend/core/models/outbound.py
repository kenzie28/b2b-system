"""Penjualan documents: the four order kinds, Order Ditolak, Work Order, Surat Jalan, Delivery Edit, Konsinyasi Penjualan.

Map: map/objects/outbound/.
"""


from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from .base import CorrectionReason, money_field, nonnegative_qty, percent_field, positive_qty
from .documents import (
    DocumentHeader,
    OutboundOrder,
    ReferenceDocument,
    _validate_order_link,
    allocation_constraints,
    document_pk,
)
from .masters import Barang, KonsinyasiLokasi, LokasiStock, OnlineStore


class SalesOrder(OutboundOrder):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.SALES_ORDER

    dokumen = document_pk('sales_order')

    class Meta:
        verbose_name = 'sales order'
        verbose_name_plural = 'sales orders'

    def __str__(self):
        return self.pk


class SalesOrderDetail(models.Model):
    sales_order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='sales_order_lines')
    qty_diminta = models.IntegerField()
    min_qty_diminta = models.IntegerField()
    qty_komputer = models.IntegerField(null=True, blank=True)
    qty_alokasi = models.IntegerField(null=True, blank=True)
    msrp = money_field()
    diskon = percent_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['sales_order', 'barang'], name='sales_order_detail_barang_unique'),
            nonnegative_qty('qty_diminta', 'sales_order_detail_qty_diminta_nonnegative'),
            nonnegative_qty('min_qty_diminta', 'sales_order_detail_min_qty_diminta_nonnegative'),
            *allocation_constraints('sales_order_detail', customer=True),
        ]

    def __str__(self):
        return f'{self.sales_order_id} {self.barang_id}'


class KonsinyasiOrder(OutboundOrder):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.KONSINYASI_ORDER

    dokumen = document_pk('konsinyasi_order')

    class Meta:
        verbose_name = 'konsinyasi order'
        verbose_name_plural = 'konsinyasi orders'

    def __str__(self):
        return self.pk


class KonsinyasiOrderDetail(models.Model):
    konsinyasi_order = models.ForeignKey(
        KonsinyasiOrder,
        on_delete=models.CASCADE,
        related_name='details',
    )
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='konsinyasi_order_lines')
    qty_diminta = models.IntegerField()
    min_qty_diminta = models.IntegerField()
    qty_komputer = models.IntegerField(null=True, blank=True)
    qty_alokasi = models.IntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['konsinyasi_order', 'barang'],
                name='konsinyasi_order_detail_barang_unique',
            ),
            nonnegative_qty('qty_diminta', 'konsinyasi_order_detail_qty_diminta_nonnegative'),
            nonnegative_qty('min_qty_diminta', 'konsinyasi_order_detail_min_qty_diminta_nonnegative'),
            *allocation_constraints('konsinyasi_order_detail', customer=True),
        ]

    def __str__(self):
        return f'{self.konsinyasi_order_id} {self.barang_id}'


class TransferOrder(OutboundOrder):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.TRANSFER_ORDER

    dokumen = document_pk('transfer_order')

    class Meta:
        verbose_name = 'transfer order'
        verbose_name_plural = 'transfer orders'

    def __str__(self):
        return self.pk


class TransferOrderDetail(models.Model):
    transfer_order = models.ForeignKey(
        TransferOrder,
        on_delete=models.CASCADE,
        related_name='details',
    )
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='transfer_order_lines')
    qty_diminta = models.IntegerField()
    min_qty_diminta = models.IntegerField()
    qty_komputer = models.IntegerField(null=True, blank=True)
    qty_alokasi = models.IntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['transfer_order', 'barang'],
                name='transfer_order_detail_barang_unique',
            ),
            nonnegative_qty('qty_diminta', 'transfer_order_detail_qty_diminta_nonnegative'),
            nonnegative_qty('min_qty_diminta', 'transfer_order_detail_min_qty_diminta_nonnegative'),
            *allocation_constraints('transfer_order_detail', customer=True),
        ]

    def __str__(self):
        return f'{self.transfer_order_id} {self.barang_id}'


class OnlineOrder(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.ONLINE_ORDER

    dokumen = document_pk('online_order')
    tanggal = models.DateField()
    online_store = models.ForeignKey(OnlineStore, on_delete=models.PROTECT, related_name='orders')

    class Meta:
        verbose_name = 'online order'
        verbose_name_plural = 'online orders'

    def __str__(self):
        return self.pk


class OnlineOrderDetail(models.Model):
    online_order = models.ForeignKey(OnlineOrder, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='online_order_lines')
    qty_diminta = models.IntegerField()
    qty_komputer = models.IntegerField(null=True, blank=True)
    qty_alokasi = models.IntegerField(null=True, blank=True)
    hrg_jual = money_field()
    diskon_nominal = money_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['online_order', 'barang'], name='online_order_detail_barang_unique'),
            nonnegative_qty('qty_diminta', 'online_order_detail_qty_diminta_nonnegative'),
            *allocation_constraints('online_order_detail', customer=False),
        ]

    def __str__(self):
        return f'{self.online_order_id} {self.barang_id}'


class OrderDitolak(DocumentHeader):
    """What an outbound order asked for and did not get. At most one per order (owner, 2026-12-17).

    Written at the order's allocation. When an opname count cancels the order's reservasi and
    the order is decided again, the same OD is modified (new snapshot, ``tanggal`` of the
    latest decision, a line added for a newly refused barang); a line only ever grows.

    Map: map/objects/outbound/order-ditolak.md.
    """

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.ORDER_DITOLAK

    dokumen = document_pk('order_ditolak')
    order = models.OneToOneField(ReferenceDocument, on_delete=models.PROTECT, related_name='ditolak')
    tanggal = models.DateField()

    class Meta:
        verbose_name = 'order ditolak'
        verbose_name_plural = 'order ditolak'

    def __str__(self):
        return self.pk

    def save(self, *args, **kwargs):
        _validate_order_link(self.order_id, self.order if self.order_id else None)
        super().save(*args, **kwargs)


class OrderDitolakDetail(models.Model):
    class Alasan(models.TextChoices):
        STOCK_KOSONG = 'STOCK_KOSONG', 'Stock Kosong'
        DI_BAWAH_MIN_QTY = 'DI_BAWAH_MIN_QTY', 'Di Bawah Min Qty'
        STOCK_KURANG = 'STOCK_KURANG', 'Stock Kurang'

    order_ditolak = models.ForeignKey(OrderDitolak, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='order_ditolak_lines')
    qty_diminta = models.IntegerField()
    min_qty_diminta = models.IntegerField(null=True, blank=True)  # NULL on an online order
    qty_komputer = models.IntegerField()
    qty_alokasi = models.IntegerField()
    qty_ditolak = models.IntegerField()
    alasan = models.CharField(max_length=20, choices=Alasan.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['order_ditolak', 'barang'], name='order_ditolak_detail_barang_unique'),
            nonnegative_qty('qty_komputer', 'order_ditolak_detail_qty_komputer_nonnegative'),
            nonnegative_qty('qty_alokasi', 'order_ditolak_detail_qty_alokasi_nonnegative'),
            positive_qty('qty_ditolak', 'order_ditolak_detail_qty_ditolak_positive'),
            models.CheckConstraint(
                check=models.Q(qty_ditolak=models.F('qty_diminta') - models.F('qty_alokasi')),
                name='order_ditolak_detail_qty_ditolak_is_selisih',
            ),
        ]

    def __str__(self):
        return f'{self.order_ditolak_id} {self.barang_id}'


class KonsinyasiPenjualan(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.KONSINYASI_PENJUALAN

    dokumen = document_pk('konsinyasi_penjualan')
    periode = models.DateField()
    lokasi = models.ForeignKey(KonsinyasiLokasi, on_delete=models.PROTECT, related_name='konsinyasi_penjualan')

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=models.Q(periode__day=1),
                name='konsinyasi_penjualan_periode_first',
            ),
        ]
        verbose_name = 'konsinyasi penjualan'
        verbose_name_plural = 'konsinyasi penjualan'

    def __str__(self):
        return self.pk

    def save(self, *args, **kwargs):
        if self.periode is None or self.periode.day != 1:
            raise ValidationError({'periode': 'Periode harus tanggal 1.'})
        super().save(*args, **kwargs)


class KonsinyasiPenjualanDetail(models.Model):
    konsinyasi_penjualan = models.ForeignKey(
        KonsinyasiPenjualan,
        on_delete=models.CASCADE,
        related_name='details',
    )
    barang = models.ForeignKey(
        Barang,
        on_delete=models.PROTECT,
        related_name='konsinyasi_penjualan_lines',
    )
    qty = models.IntegerField()
    hrg_jual = money_field()
    diskon_persentase = percent_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['konsinyasi_penjualan', 'barang'],
                name='konsinyasi_penjualan_detail_barang_unique',
            ),
            nonnegative_qty('qty', 'konsinyasi_penjualan_detail_qty_nonnegative'),
        ]

    def __str__(self):
        return f'{self.konsinyasi_penjualan_id} {self.barang_id}'


class WorkOrder(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.WORK_ORDER

    dokumen = document_pk('work_order')
    order = models.ForeignKey(
        ReferenceDocument,
        on_delete=models.PROTECT,
        related_name='work_orders',
    )
    tanggal = models.DateField()
    # Picking on the warehouse app (owner, 2026-12-17). A picker takes the oldest waiting work
    # order (Terima Work Order): ``picker`` and ``diterima``. When they have put everything on
    # the checker area (a PACKING lokasi) the work order is ``selesai``: every reservasi is
    # closed (qty_dipakai / qty_dibatal) and ``packing`` is that area. ``packing`` stays empty
    # when nothing was found.
    picker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='work_orders_dipick',
    )
    diterima = models.DateTimeField(null=True, blank=True)
    selesai = models.DateTimeField(null=True, blank=True)
    packing = models.ForeignKey(
        LokasiStock,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='work_orders_packed',
    )
    # Checking on the warehouse app (owner, 2026-12-17). A checker takes the oldest picked work
    # order (Check Work Order) and counts it blind, without its qty. ``checker_selesai`` is when
    # the count was accepted: it set every line's qty_ketemu and made the Surat Jalan.
    checker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='work_orders_dicek',
    )
    checker_diterima = models.DateTimeField(null=True, blank=True)
    checker_selesai = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=models.Q(picker__isnull=True, diterima__isnull=True)
                | models.Q(picker__isnull=False, diterima__isnull=False),
                name='work_order_picker_with_diterima',
            ),
            models.CheckConstraint(
                check=models.Q(selesai__isnull=True) | models.Q(picker__isnull=False),
                name='work_order_selesai_needs_picker',
            ),
            models.CheckConstraint(
                check=models.Q(packing__isnull=True) | models.Q(selesai__isnull=False),
                name='work_order_packing_only_when_selesai',
            ),
            models.CheckConstraint(
                check=models.Q(checker__isnull=True, checker_diterima__isnull=True)
                | models.Q(checker__isnull=False, checker_diterima__isnull=False, selesai__isnull=False),
                name='work_order_checker_after_picking',
            ),
            models.CheckConstraint(
                check=models.Q(checker_selesai__isnull=True) | models.Q(checker__isnull=False),
                name='work_order_checker_selesai_needs_checker',
            ),
        ]
        verbose_name = 'work order'
        verbose_name_plural = 'work orders'

    def __str__(self):
        return self.pk

    def save(self, *args, **kwargs):
        _validate_order_link(self.order_id, self.order if self.order_id else None)
        super().save(*args, **kwargs)


class WorkOrderDetail(models.Model):
    """One barang on a work order. Map: map/objects/outbound/work-order.md.

    ``qty_order`` is the qty asked of the gudang. Once the order is allocated it equals the
    order line's qty_alokasi and never changes. A work order exists only once its order is
    allocated (owner, 2026-12-13). ``qty_dipick`` is what the picker put on the checker area.
    ``qty_ketemu`` is what the checker counted (owner, 2026-12-17): the work order's final qty,
    the qty on its Surat Jalan, and what is loaded; 0 until the check.
    """

    work_order = models.ForeignKey(WorkOrder, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='work_order_lines')
    qty_order = models.IntegerField()
    qty_dipick = models.IntegerField(default=0)
    qty_ketemu = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['work_order', 'barang'], name='work_order_detail_barang_unique'),
            nonnegative_qty('qty_order', 'work_order_detail_qty_order_nonnegative'),
            nonnegative_qty('qty_ketemu', 'work_order_detail_qty_ketemu_nonnegative'),
            nonnegative_qty('qty_dipick', 'work_order_detail_qty_dipick_nonnegative'),
        ]

    def __str__(self):
        return f'{self.work_order_id} {self.barang_id}'


class SuratJalan(DocumentHeader):
    """The delivery note of a work order, made when the checker's count is accepted (owner, 2026-12-17).

    Its lines are the checked qty (the work order's qty_ketemu). The admin prints it; the
    address and contact come from the order at print time. A work order whose check found
    nothing has none. Map: map/objects/outbound/surat-jalan.md.
    """

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.SURAT_JALAN

    dokumen = document_pk('surat_jalan')
    work_order = models.OneToOneField(WorkOrder, on_delete=models.PROTECT, related_name='surat_jalan')
    tanggal = models.DateField()

    class Meta:
        verbose_name = 'surat jalan'
        verbose_name_plural = 'surat jalan'

    def __str__(self):
        return self.pk


class SuratJalanDetail(models.Model):
    surat_jalan = models.ForeignKey(SuratJalan, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='surat_jalan_lines')
    qty = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['surat_jalan', 'barang'], name='surat_jalan_detail_barang_unique'),
            positive_qty('qty', 'surat_jalan_detail_qty_positive'),
        ]

    def __str__(self):
        return f'{self.surat_jalan_id} {self.barang_id}'


class DeliveryEdit(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.DELIVERY_EDIT

    dokumen = document_pk('delivery_edit')
    order = models.ForeignKey(
        ReferenceDocument,
        on_delete=models.PROTECT,
        related_name='delivery_edits',
    )
    tanggal = models.DateField()
    alasan = models.CharField(max_length=20, choices=CorrectionReason.choices)

    class Meta:
        verbose_name = 'delivery edit'
        verbose_name_plural = 'delivery edits'

    def __str__(self):
        return self.pk

    def save(self, *args, **kwargs):
        _validate_order_link(self.order_id, self.order if self.order_id else None)
        super().save(*args, **kwargs)


class DeliveryEditDetail(models.Model):
    delivery_edit = models.ForeignKey(DeliveryEdit, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='delivery_edit_lines')
    qty_asli = models.IntegerField()
    qty_selisih = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['delivery_edit', 'barang'],
                name='delivery_edit_detail_barang_unique',
            ),
            nonnegative_qty('qty_asli', 'delivery_edit_detail_qty_asli_nonnegative'),
        ]

    def __str__(self):
        return f'{self.delivery_edit_id} {self.barang_id}'

    @property
    def qty_final(self):
        return self.qty_asli + self.qty_selisih
