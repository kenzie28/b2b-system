from datetime import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import Sum
from django.db.models.functions import Substr
from django.utils import timezone

from .base import (
    CorrectionReason,
    JenisAlamat,
    ends_differ,
    money_field,
    nonnegative_qty,
    nonzero_qty,
    percent_field,
    positive_qty,
)
from .masters import Barang, KonsinyasiLokasi, LokasiCustomer, LokasiStock, OnlineStore, Supplier

ORDER_DOCUMENT_TYPES = frozenset({'SO', 'TO', 'KO', 'OO'})
EDIT_DOCUMENT_TYPES = frozenset({'PE', 'DE'})


def document_pk(related_name):
    return models.OneToOneField(
        'ReferenceDocument',
        on_delete=models.PROTECT,
        primary_key=True,
        related_name=related_name,
    )


class ReferenceDocument(models.Model):
    class DocumentType(models.TextChoices):
        PURCHASE_ORDER = 'PO', 'Purchase Order'
        PENERIMAAN_BARANG = 'PB', 'Penerimaan Barang'
        PENERIMAAN_BARANG_EDIT = 'PE', 'Penerimaan Barang Edit'
        SALES_ORDER = 'SO', 'Sales Order'
        KONSINYASI_ORDER = 'KO', 'Konsinyasi Order'
        KONSINYASI_PENJUALAN = 'KP', 'Konsinyasi Penjualan'
        TRANSFER_ORDER = 'TO', 'Transfer Order'
        ONLINE_ORDER = 'OO', 'Online Order'
        WORK_ORDER = 'WO', 'Work Order'
        DELIVERY_EDIT = 'DE', 'Delivery Edit'
        STOCK_RESERVASI = 'SR', 'Stock Reservasi'
        RESERVASI_BATAL = 'RB', 'Reservasi Batal'
        RESERVASI_PACKING = 'RP', 'Reservasi Packing'
        BARANG_PINDAH = 'BP', 'Barang Pindah'
        BARANG_RUSAK = 'BR', 'Barang Rusak'
        BARANG_LOST = 'BL', 'Barang Hilang'
        ORDER_DITOLAK = 'OD', 'Order Ditolak'

    ID_PREFIX = 'A80'
    MAX_USER_ID = 9_999_999
    MAX_SERIAL = 99_999

    # A80 + type(2) + yymmdd(6) + user id(7) + serial(5)
    id = models.CharField(primary_key=True, max_length=23)
    document_type = models.CharField(max_length=2, choices=DocumentType.choices)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='reference_documents',
    )
    dibuat = models.DateTimeField(default=timezone.now)
    update_terakhir = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-dibuat']
        constraints = [
            models.CheckConstraint(
                check=models.Q(document_type=Substr(models.F('id'), 4, 2)),
                name='reference_document_type_matches_id',
            ),
        ]
        verbose_name = 'reference document'
        verbose_name_plural = 'reference documents'

    def __str__(self):
        return self.id

    def save(self, *args, **kwargs):
        self._validate_identity()
        if not self._state.adding:
            original = (
                type(self).objects.filter(pk=self.pk).values_list('dibuat', flat=True).first()
            )
            if original is not None:
                self.dibuat = original
                update_fields = kwargs.get('update_fields')
                if update_fields is not None:
                    kwargs['update_fields'] = [field for field in update_fields if field != 'dibuat']
        super().save(*args, **kwargs)

    def _validate_identity(self):
        if not isinstance(self.id, str) or len(self.id) != 23 or not self.id.startswith(self.ID_PREFIX):
            raise ValidationError({'id': 'Id dokumen harus 23 karakter dan diawali A80.'})
        type_code = self.id[3:5]
        if self.document_type != type_code:
            raise ValidationError({'document_type': 'Tipe dokumen harus sama dengan karakter 4–5 id.'})
        if self.document_type not in self.DocumentType.values:
            raise ValidationError({'document_type': 'Tipe dokumen tidak dikenal.'})
        date_part, user_part, serial_part = self.id[5:11], self.id[11:18], self.id[18:23]
        if not (date_part.isdigit() and user_part.isdigit() and serial_part.isdigit()):
            raise ValidationError({'id': 'Id dokumen tidak sesuai pola.'})
        try:
            datetime.strptime(date_part, '%y%m%d')
        except ValueError as exc:
            raise ValidationError({'id': 'Tanggal pada id dokumen tidak valid.'}) from exc
        if not self.user_id or int(user_part) != self.user_id:
            raise ValidationError({'user': 'User tidak sesuai dengan id dokumen.'})
        serial = int(serial_part)
        if serial < 1 or serial > self.MAX_SERIAL:
            raise ValidationError({'id': 'Serial id dokumen tidak valid.'})

    @classmethod
    def buat(cls, document_type, user, retries=5):
        if document_type not in cls.DocumentType.values:
            raise ValueError(f'Unknown document type: {document_type!r}')
        if not user.pk or user.pk > cls.MAX_USER_ID:
            raise ValueError(f'User id {user.pk} does not fit in 7 digits')

        prefix = f'{cls.ID_PREFIX}{document_type}{timezone.localdate():%y%m%d}{user.pk:07d}'
        for _ in range(retries):
            last_id = (
                cls.objects.filter(id__startswith=prefix)
                .order_by('-id')
                .values_list('id', flat=True)
                .first()
            )
            serial = int(last_id[len(prefix):]) + 1 if last_id else 1
            if serial > cls.MAX_SERIAL:
                raise ValueError(f'Serial exhausted for prefix {prefix}')
            try:
                with transaction.atomic():
                    return cls.objects.create(
                        id=f'{prefix}{serial:05d}',
                        document_type=document_type,
                        user=user,
                    )
            except IntegrityError:
                continue
        raise IntegrityError(f'Could not allocate a serial for prefix {prefix}')


class DocumentHeader(models.Model):
    DOCUMENT_TYPE = ''

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not getattr(self, 'dokumen_id', None):
            raise ValidationError({'dokumen': 'Dokumen wajib diisi.'})
        if self.dokumen.document_type != self.DOCUMENT_TYPE:
            raise ValidationError({'dokumen': f'Dokumen harus bertipe {self.DOCUMENT_TYPE}.'})
        super().save(*args, **kwargs)
        ReferenceDocument.objects.filter(pk=self.dokumen_id).update(update_terakhir=timezone.now())


class OutboundOrder(DocumentHeader):
    tanggal = models.DateField()
    customer_lokasi = models.ForeignKey(LokasiCustomer, on_delete=models.PROTECT)
    jenis_alamat = models.CharField(max_length=12, choices=JenisAlamat.choices)
    min_qty_ditunggu = models.BooleanField(default=False)
    # Set only by cancelling a PENDING order (map/objects/outbound/outbound-orders.md).
    batal = models.BooleanField(default=False)

    class Meta:
        abstract = True


def _validate_order_link(order_id, order):
    if not order_id:
        raise ValidationError({'order': 'Order wajib diisi.'})
    if order.document_type not in ORDER_DOCUMENT_TYPES:
        raise ValidationError({'order': 'Order harus bertipe SO, TO, KO, atau OO.'})


def allocation_constraints(prefix, *, customer):
    """Checks on an order line's allocation (map/objects/outbound/order-ditolak.md).

    qty_komputer and qty_alokasi are NULL while the order is PENDING, and set together
    when it is allocated. 0 <= qty_alokasi <= min(qty_diminta, qty_komputer). On customer
    kinds a line is rejected (0) or gets at least min_qty_diminta.
    """
    Q, F = models.Q, models.F
    pending = Q(qty_komputer__isnull=True, qty_alokasi__isnull=True)
    checks = [
        models.CheckConstraint(
            check=pending | Q(qty_komputer__isnull=False, qty_alokasi__isnull=False),
            name=f'{prefix}_allocation_both_or_neither',
        ),
        models.CheckConstraint(
            check=pending | Q(qty_komputer__gte=0, qty_alokasi__gte=0, qty_alokasi__lte=F('qty_diminta')),
            name=f'{prefix}_qty_alokasi_range',
        ),
        models.CheckConstraint(
            check=pending | Q(qty_alokasi__lte=F('qty_komputer')),
            name=f'{prefix}_qty_alokasi_within_komputer',
        ),
    ]
    if customer:
        checks.append(models.CheckConstraint(
            check=pending | Q(qty_alokasi=0) | Q(qty_alokasi__gte=F('min_qty_diminta')),
            name=f'{prefix}_qty_alokasi_meets_min',
        ))
    return checks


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
    """What an outbound order asked for and did not get, written once at its allocation.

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
    # Set only on a saran remade after a PE lowered a received qty.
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
            # One original saran per OD line; the rest are remade after a PE.
            models.UniqueConstraint(
                fields=['order_ditolak_detail'], condition=models.Q(asal__isnull=True),
                name='saran_purchase_order_one_original_per_od_line',
            ),
            models.CheckConstraint(
                check=models.Q(asal__isnull=True, penerimaan_barang_edit__isnull=True)
                | models.Q(asal__isnull=False, penerimaan_barang_edit__isnull=False),
                name='saran_purchase_order_remade_has_pe',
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

    class Meta:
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
    allocated (owner, 2026-12-13). ``qty_ketemu`` is what checkout found.
    """

    work_order = models.ForeignKey(WorkOrder, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='work_order_lines')
    qty_order = models.IntegerField()
    qty_ketemu = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['work_order', 'barang'], name='work_order_detail_barang_unique'),
            nonnegative_qty('qty_order', 'work_order_detail_qty_order_nonnegative'),
            nonnegative_qty('qty_ketemu', 'work_order_detail_qty_ketemu_nonnegative'),
        ]

    def __str__(self):
        return f'{self.work_order_id} {self.barang_id}'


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


class Stock(models.Model):
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='stock_rows')
    lokasi = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='stock_rows')
    qty = models.IntegerField(default=0)
    update_terakhir = models.DateField(default=timezone.localdate)
    # When this row last went from empty to holding qty. Cleared when qty reaches 0.
    # On the gudang row it is how long stock has waited for a rak (map/processes/pindah-barang.md, Belum di rak).
    masuk_sejak = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['barang', 'lokasi'], name='stock_barang_lokasi_unique'),
            nonnegative_qty('qty', 'stock_qty_nonnegative'),
        ]
        verbose_name = 'stock'
        verbose_name_plural = 'stock'

    def __str__(self):
        return f'{self.barang_id} @ {self.lokasi_id}'

    def save(self, *args, **kwargs):
        if self.qty <= 0:
            self.masuk_sejak = None
        elif self.masuk_sejak is None:
            self.masuk_sejak = timezone.now()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'qty' in update_fields:
            kwargs['update_fields'] = {*update_fields, 'masuk_sejak'}
        super().save(*args, **kwargs)


class StockReservasi(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.STOCK_RESERVASI

    dokumen = document_pk('stock_reservasi')
    # The order and barang the stock is held for. A claim made by Reserve stock on a PENDING
    # order has no work-order line yet: the work order is created only when the order is
    # allocated, so its number and date mark when the work really started (owner, 2026-12-13).
    # Allocation moves the held claim onto the new work-order line.
    order = models.ForeignKey(ReferenceDocument, on_delete=models.PROTECT, related_name='order_claims')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='claims')
    work_order_detail = models.ForeignKey(
        WorkOrderDetail,
        on_delete=models.PROTECT,
        related_name='claims',
        null=True,
        blank=True,
    )
    lokasi = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='claims')
    qty = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'barang', 'lokasi'],
                name='stock_reservasi_order_barang_lokasi_unique',
            ),
            positive_qty('qty', 'stock_reservasi_qty_positive'),
        ]
        verbose_name = 'stock reservasi'
        verbose_name_plural = 'stock reservasi'

    def __str__(self):
        return self.pk

    @property
    def qty_sisa(self):
        batal = self.batal.aggregate(total=Sum('qty'))['total'] or 0
        packed = self.packing.aggregate(total=Sum('qty'))['total'] or 0
        return self.qty - batal - packed


class ReservasiBatal(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.RESERVASI_BATAL

    dokumen = document_pk('reservasi_batal')
    stock_reservasi = models.ForeignKey(
        StockReservasi,
        on_delete=models.PROTECT,
        related_name='batal',
    )
    qty = models.IntegerField()

    class Meta:
        constraints = [
            positive_qty('qty', 'reservasi_batal_qty_positive'),
        ]
        verbose_name = 'batal reservasi'
        verbose_name_plural = 'batal reservasi'

    def __str__(self):
        return self.pk


class ReservasiPacking(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.RESERVASI_PACKING

    dokumen = document_pk('reservasi_packing')
    stock_reservasi = models.ForeignKey(
        StockReservasi,
        on_delete=models.PROTECT,
        related_name='packing',
    )
    lokasi = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='packing')
    qty = models.IntegerField()

    class Meta:
        constraints = [
            nonnegative_qty('qty', 'reservasi_packing_qty_nonnegative'),
        ]
        verbose_name = 'reservasi packing'
        verbose_name_plural = 'reservasi packing'

    def __str__(self):
        return self.pk


class BarangPindah(DocumentHeader):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.BARANG_PINDAH

    dokumen = document_pk('barang_pindah')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='pindah')
    dari = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='pindah_out')
    ke = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='pindah_in')
    qty = models.IntegerField()

    class Meta:
        constraints = [
            positive_qty('qty', 'barang_pindah_qty_positive'),
            ends_differ('barang_pindah_ends_differ'),
        ]
        verbose_name = 'barang pindah'
        verbose_name_plural = 'barang pindah'

    def __str__(self):
        return self.pk

    def save(self, *args, **kwargs):
        if self.dari_id and self.dari_id == self.ke_id:
            raise ValidationError({'ke': 'Lokasi awal dan tujuan harus berbeda.'})
        super().save(*args, **kwargs)


class StockWriteOff(DocumentHeader):
    """Stock that left every lokasi (rusak or hilang), or came back from it.

    qty > 0: taken off ``lokasi``. qty < 0: put back on ``lokasi`` (kembali). The open
    balance per barang is the sum of qty and never goes below 0. ``sumber`` is the document
    that caused it (a DE or a WO checkout), empty when marked in Gudang.
    Map: map/objects/stock/barang-rusak-lost.md.
    """

    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='%(class)s_rows')
    lokasi = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='%(class)s_rows')
    qty = models.IntegerField()
    sumber = models.ForeignKey(
        ReferenceDocument,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='%(class)s_caused',
    )
    keterangan = models.CharField(max_length=200, blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.pk


class BarangRusak(StockWriteOff):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.BARANG_RUSAK

    dokumen = document_pk('barang_rusak')

    class Meta:
        constraints = [nonzero_qty('qty', 'barang_rusak_qty_nonzero')]
        verbose_name = 'barang rusak'
        verbose_name_plural = 'barang rusak'


class BarangLost(StockWriteOff):
    DOCUMENT_TYPE = ReferenceDocument.DocumentType.BARANG_LOST

    dokumen = document_pk('barang_lost')

    class Meta:
        constraints = [nonzero_qty('qty', 'barang_lost_qty_nonzero')]
        verbose_name = 'barang hilang'
        verbose_name_plural = 'barang hilang'


class StockOpname(models.Model):
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='opname')
    lokasi = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='opname')
    tanggal = models.DateField(default=timezone.localdate)
    qty_komputer = models.IntegerField()
    qty_fisik = models.IntegerField()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='stock_opname',
    )
    keterangan = models.TextField(blank=True)
    tugas = models.ForeignKey(
        'TugasOpname',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='opname',
    )

    class Meta:
        constraints = [
            nonnegative_qty('qty_komputer', 'stock_opname_qty_komputer_nonnegative'),
            nonnegative_qty('qty_fisik', 'stock_opname_qty_fisik_nonnegative'),
        ]
        verbose_name = 'stock opname'
        verbose_name_plural = 'stock opname'

    def __str__(self):
        return f'{self.barang_id} @ {self.lokasi_id} {self.tanggal}'

    @property
    def selisih(self):
        return self.qty_fisik - self.qty_komputer


class KonsinyasiStock(models.Model):
    """Stock at a konsinyasi store: ours until a KP reports it sold.

    Kept apart from Stock: the gudang's StockLog has already sent these units to OUT01.
    Changed only through post_konsinyasi, which writes a KonsinyasiStockLog.
    """

    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='konsinyasi_stock_rows')
    lokasi = models.ForeignKey(KonsinyasiLokasi, on_delete=models.PROTECT, related_name='stock_rows')
    qty = models.IntegerField(default=0)
    update_terakhir = models.DateField(default=timezone.localdate)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['barang', 'lokasi'], name='konsinyasi_stock_barang_lokasi_unique'),
            nonnegative_qty('qty', 'konsinyasi_stock_qty_nonnegative'),
        ]
        verbose_name = 'konsinyasi stock'
        verbose_name_plural = 'konsinyasi stock'

    def __str__(self):
        return f'{self.barang_id} @ {self.lokasi_id}'


class KonsinyasiStockLog(models.Model):
    """One change to KonsinyasiStock. qty > 0 arrives (KO, DE extra); qty < 0 leaves (KP, DE return)."""

    tanggal = models.DateTimeField(db_index=True)
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='konsinyasi_stock_logs')
    lokasi = models.ForeignKey(KonsinyasiLokasi, on_delete=models.PROTECT, related_name='logs')
    reference_doc = models.ForeignKey(
        ReferenceDocument,
        on_delete=models.PROTECT,
        related_name='konsinyasi_stock_logs',
    )
    qty = models.IntegerField()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='konsinyasi_stock_logs',
    )

    class Meta:
        constraints = [nonzero_qty('qty', 'konsinyasi_stock_log_qty_nonzero')]
        verbose_name = 'konsinyasi stock log'
        verbose_name_plural = 'konsinyasi stock logs'

    def __str__(self):
        return f'{self.barang_id} @ {self.lokasi_id} {self.qty}'


class StockLog(models.Model):
    tanggal = models.DateTimeField(db_index=True)
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='stock_logs')
    dari = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='logs_out')
    ke = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='logs_in')
    reference_doc = models.ForeignKey(
        ReferenceDocument,
        on_delete=models.PROTECT,
        related_name='stock_logs',
    )
    qty = models.IntegerField()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='stock_logs',
    )

    class Meta:
        constraints = [
            nonzero_qty('qty', 'stock_log_qty_nonzero'),
            ends_differ('stock_log_ends_differ'),
        ]
        verbose_name = 'stock log'
        verbose_name_plural = 'stock logs'

    def __str__(self):
        return f'{self.barang_id} {self.dari_id}->{self.ke_id} {self.qty}'

    def save(self, *args, **kwargs):
        if self.dari_id and self.dari_id == self.ke_id:
            raise ValidationError({'ke': 'Lokasi awal dan tujuan harus berbeda.'})
        if self.qty == 0:
            raise ValidationError({'qty': 'Qty tidak boleh nol.'})
        if not self.reference_doc_id:
            raise ValidationError({'reference_doc': 'Dokumen wajib diisi.'})
        if self.qty < 0 and self.reference_doc.document_type not in EDIT_DOCUMENT_TYPES:
            raise ValidationError({'qty': 'Qty negatif hanya untuk dokumen PE atau DE.'})
        super().save(*args, **kwargs)
