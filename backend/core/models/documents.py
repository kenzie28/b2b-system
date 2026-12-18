"""Every document's ReferenceDocument (its id and serial), and the shared header and order bases.

Map: map/objects/documents/. The documents themselves are in inbound.py, outbound.py, stock.py and retur.py.
"""

from datetime import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models.functions import Substr
from django.utils import timezone

from .base import JenisAlamat
from .masters import LokasiCustomer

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
        SURAT_JALAN = 'SJ', 'Surat Jalan'
        BARANG_PINDAH = 'BP', 'Barang Pindah'
        BARANG_RUSAK = 'BR', 'Barang Rusak'
        BARANG_HILANG = 'BH', 'Barang Hilang'
        BARANG_KETEMU = 'BK', 'Barang Ketemu'
        ORDER_DITOLAK = 'OD', 'Order Ditolak'
        # Retur (map/objects/retur/): goods back from a customer, or back to a supplier.
        SALES_RETUR = 'SR', 'Sales Retur'
        ONLINE_RETUR = 'OR', 'Online Retur'
        KONSINYASI_RETUR = 'KR', 'Konsinyasi Retur'
        TRANSFER_RETUR = 'TR', 'Transfer Retur'
        PURCHASE_RETUR = 'PR', 'Purchase Retur'
        # Stock set by the transformer to match app80 / konsinyasi. Removed at cutover.
        MIGRASI_STOCK = 'MS', 'Migrasi Stock'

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
    # Set only on documents the transformer copied in: the source's own number, prefixed by
    # the source (A80:8026120001 for app80, KNS:8026129001 for konsinyasi). Empty otherwise.
    no_sumber = models.CharField(max_length=40, null=True, blank=True)
    # The source's status when last copied (app80 pos N/Y; konsinyasi PO status).
    status_sumber = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ['-dibuat']
        constraints = [
            models.UniqueConstraint(
                fields=['document_type', 'no_sumber'],
                name='reference_document_no_sumber_unique',
            ),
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

    @property
    def disinkron(self):
        """Copied in by the transformer: a record only, it never posted stock."""
        return bool(self.no_sumber)

    @classmethod
    def buat(cls, document_type, user, retries=5, *, tanggal=None, **fields):
        """A new id for ``user`` and ``tanggal`` (default today). ``fields`` are stored on the row."""
        if document_type not in cls.DocumentType.values:
            raise ValueError(f'Unknown document type: {document_type!r}')
        if not user.pk or user.pk > cls.MAX_USER_ID:
            raise ValueError(f'User id {user.pk} does not fit in 7 digits')

        tanggal = tanggal or timezone.localdate()
        prefix = f'{cls.ID_PREFIX}{document_type}{tanggal:%y%m%d}{user.pk:07d}'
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
                        **fields,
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
