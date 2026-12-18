"""Stock and what moves it: Stock, StockLog, reservasi, Pindah barang, rusak / hilang / ketemu, opname, konsinyasi stock.

Map: map/objects/stock/.
"""


from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .base import ends_differ, nonnegative_qty, nonzero_qty, positive_qty
from .documents import EDIT_DOCUMENT_TYPES, DocumentHeader, ReferenceDocument, document_pk
from .masters import Barang, KonsinyasiLokasi, LokasiStock
from .outbound import WorkOrderDetail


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


class StockReservasi(models.Model):
    """A claim on stock at one lokasi for an order and barang. Map: map/objects/stock/reservasi.md.

    Not a document (owner, 2026-12-17): a reservasi moves no stock, so it has no
    ReferenceDocument, and there is no Reservasi Batal or Reservasi Packing. ``qty_reservasi``
    is what is held; ``qty_dipakai`` (put on the packing area) and ``qty_dibatal`` (not: not
    found, or the order was cancelled) are filled in when the picker finishes the work order.
    ``qty_sisa`` is what is still held.
    """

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
    qty_reservasi = models.IntegerField()
    qty_dipakai = models.IntegerField(default=0)
    qty_dibatal = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'barang', 'lokasi'],
                name='stock_reservasi_order_barang_lokasi_unique',
            ),
            positive_qty('qty_reservasi', 'stock_reservasi_qty_reservasi_positive'),
            nonnegative_qty('qty_dipakai', 'stock_reservasi_qty_dipakai_nonnegative'),
            nonnegative_qty('qty_dibatal', 'stock_reservasi_qty_dibatal_nonnegative'),
            models.CheckConstraint(
                check=models.Q(qty_reservasi__gte=models.F('qty_dipakai') + models.F('qty_dibatal')),
                name='stock_reservasi_closed_within_reservasi',
            ),
        ]
        verbose_name = 'stock reservasi'
        verbose_name_plural = 'stock reservasi'

    def __str__(self):
        return f'{self.order_id} {self.barang_id} @ {self.lokasi_id}'

    @property
    def qty_sisa(self):
        return self.qty_reservasi - self.qty_dipakai - self.qty_dibatal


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
    that caused it (a DE, or a WO for the picker's and checker's shortfalls), empty when marked in Gudang.
    Map: map/objects/stock/barang-rusak-hilang.md.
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


class BarangHilang(StockWriteOff):
    """Barang Hilang (BH; was BarangLost / BL until 2026-12-17)."""

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.BARANG_HILANG

    dokumen = document_pk('barang_hilang')

    class Meta:
        constraints = [nonzero_qty('qty', 'barang_hilang_qty_nonzero')]
        verbose_name = 'barang hilang'
        verbose_name_plural = 'barang hilang'


class BarangKetemu(DocumentHeader):
    """Barang Ketemu (BK): stock an opname count found on a lokasi beyond what the computer had.

    Map: map/objects/stock/barang-rusak-hilang.md. Puts qty onto ``lokasi``; there is no open
    balance and no kembali. A BK never changes an earlier Barang Hilang (owner, 2026-12-17):
    both stay as the record of each count, to be reconciled later by summing them.
    """

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.BARANG_KETEMU

    dokumen = document_pk('barang_ketemu')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='barang_ketemu_rows')
    lokasi = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='barang_ketemu_rows')
    qty = models.IntegerField()
    sumber = models.ForeignKey(
        ReferenceDocument, on_delete=models.PROTECT, null=True, blank=True, related_name='barang_ketemu_caused',
    )
    keterangan = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [positive_qty('qty', 'barang_ketemu_qty_positive')]
        verbose_name = 'barang ketemu'
        verbose_name_plural = 'barang ketemu'

    def __str__(self):
        return self.pk


class MigrasiStock(DocumentHeader):
    """Migrasi Stock (MS): the transformer setting b2b stock to match app80 and konsinyasi.

    Map: map/objects/stock/migrasi-stock.md. One per ingest batch, by the MIGRASI user. Each line
    sets one Stock row (``lokasi``) or one KonsinyasiStock row (``konsinyasi_lokasi``) from
    qty_sebelum to qty_sesudah. It writes no StockLog. Removed with the transformer at cutover.
    """

    DOCUMENT_TYPE = ReferenceDocument.DocumentType.MIGRASI_STOCK

    dokumen = document_pk('migrasi_stock')
    keterangan = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = 'migrasi stock'
        verbose_name_plural = 'migrasi stock'

    def __str__(self):
        return self.pk


class MigrasiStockDetail(models.Model):
    migrasi = models.ForeignKey(MigrasiStock, on_delete=models.CASCADE, related_name='details')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='migrasi_stock_lines')
    lokasi = models.ForeignKey(
        LokasiStock, on_delete=models.PROTECT, null=True, blank=True, related_name='migrasi_stock_lines',
    )
    konsinyasi_lokasi = models.ForeignKey(
        KonsinyasiLokasi, on_delete=models.PROTECT, null=True, blank=True, related_name='migrasi_stock_lines',
    )
    qty_sebelum = models.IntegerField()
    qty_sesudah = models.IntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=models.Q(lokasi__isnull=False, konsinyasi_lokasi__isnull=True)
                | models.Q(lokasi__isnull=True, konsinyasi_lokasi__isnull=False),
                name='migrasi_stock_detail_one_lokasi',
            ),
            nonnegative_qty('qty_sesudah', 'migrasi_stock_detail_qty_sesudah_nonnegative'),
        ]

    def __str__(self):
        return f'{self.migrasi_id} {self.barang_id}'


class StockOpname(models.Model):
    """One count of one barang at one lokasi: what the computer had and what was there.

    Written by the opname count on the warehouse app (``tugas`` set), and by the picker and the
    checker for what they did not find. ``dokumen_selisih`` is the Barang Hilang or Barang
    Ketemu the count caused, empty when it matched.
    """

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
    dokumen_selisih = models.ForeignKey(
        ReferenceDocument, on_delete=models.PROTECT, null=True, blank=True, related_name='opname_selisih',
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
