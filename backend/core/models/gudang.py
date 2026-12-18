"""Models for the in-warehouse admin tools. See map/objects/gudang/."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from .masters import Barang, LokasiStock


class Kunci(models.Model):
    """A named row that a post locks so it runs one at a time (for example Cetak Barcode)."""

    nama = models.CharField(primary_key=True, max_length=40)

    class Meta:
        verbose_name = 'kunci'
        verbose_name_plural = 'kunci'

    def __str__(self):
        return self.nama

    @classmethod
    def ambil(cls, nama):
        """Lock the named row until the transaction ends. Call inside atomic()."""
        cls.objects.get_or_create(nama=nama)
        return cls.objects.select_for_update().get(nama=nama)


class BarcodeHistori(models.Model):
    """One barcode change made by Cetak Barcode. Not a ReferenceDocument."""

    class Sumber(models.TextChoices):
        MANUAL = 'MANUAL', 'Manual'
        OTOMATIS = 'OTOMATIS', 'Otomatis'

    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='barcode_histori')
    barcode_lama = models.CharField(max_length=50, blank=True)
    barcode_baru = models.CharField(max_length=50)
    sumber = models.CharField(max_length=10, choices=Sumber.choices, default=Sumber.MANUAL)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='barcode_histori')
    waktu = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-waktu', '-id']
        verbose_name = 'barcode histori'
        verbose_name_plural = 'barcode histori'

    def __str__(self):
        return f'{self.barang_id}: {self.barcode_lama} -> {self.barcode_baru}'


class TugasOpname(models.Model):
    """Who counts one lokasi in one month. ``periode`` is the first day of that month."""

    periode = models.DateField()
    lokasi = models.ForeignKey(LokasiStock, on_delete=models.PROTECT, related_name='tugas_opname')
    karyawan_id = models.CharField(max_length=7)
    diubah_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='tugas_opname_diubah',
    )
    diubah = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['periode', 'lokasi_id']
        constraints = [
            models.UniqueConstraint(fields=['periode', 'lokasi'], name='tugas_opname_periode_lokasi_unique'),
        ]
        verbose_name = 'tugas opname'
        verbose_name_plural = 'tugas opname'

    def __str__(self):
        return f'{self.periode:%Y-%m} {self.lokasi_id} {self.karyawan_id}'


class OpnamePercobaan(models.Model):
    """One try at counting one barang on a Tugas Opname's rak, on the warehouse app.

    Map: map/processes/opname.md. A worker has three tries per barang (owner, 2026-12-17); the
    tries live here, so reloading the phone never gives more. ``qty_komputer`` is what the rak
    held at that moment (never shown to the worker). The try that ends the count (a match, or
    the third) links the StockOpname it wrote.
    """

    tugas = models.ForeignKey(TugasOpname, on_delete=models.PROTECT, related_name='percobaan')
    barang = models.ForeignKey(Barang, on_delete=models.PROTECT, related_name='opname_percobaan')
    ke = models.PositiveSmallIntegerField()
    qty = models.PositiveIntegerField()
    qty_komputer = models.IntegerField()
    sesuai = models.BooleanField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='opname_percobaan')
    waktu = models.DateTimeField(default=timezone.now)
    opname = models.ForeignKey(
        'StockOpname', on_delete=models.PROTECT, null=True, blank=True, related_name='percobaan',
    )

    class Meta:
        ordering = ['tugas_id', 'barang_id', 'ke']
        constraints = [
            models.UniqueConstraint(fields=['tugas', 'barang', 'ke'], name='opname_percobaan_tugas_barang_ke_unique'),
            models.CheckConstraint(check=models.Q(ke__gte=1, ke__lte=3), name='opname_percobaan_ke_1_to_3'),
        ]
        verbose_name = 'opname percobaan'
        verbose_name_plural = 'opname percobaan'

    def __str__(self):
        return f'{self.tugas_id} {self.barang_id} #{self.ke}'


class OpnameAkses(models.Model):
    """The one Opname module password, hashed. Set with `manage.py set_opname_password`."""

    password_hash = models.CharField(max_length=256)
    diubah = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = 'opname akses'
        verbose_name_plural = 'opname akses'


class DenahBlok(models.Model):
    """One blok of the gudang floor plan (a floor, or a separate hall): its outline.

    Map: map/objects/gudang/denah-gudang.md. The gudang may have several blok (owner, 2026-12-16: two
    floors with different shapes). Each has its own coordinates and its own DenahRak rows, and is saved
    on its own: a save replaces that blok's plan and adds one to its ``versi``; a save made from an older
    versi is refused (core/gudang/denah.py). Lengths are whole centimetres; x grows to the right and y
    grows down, as seen from above. ``nama`` is free text and is not the LANTAI lokasi.
    """

    nama = models.CharField(max_length=40, unique=True)
    urutan = models.PositiveIntegerField(default=0)  # tab order
    outline = models.JSONField(default=list)  # [[x, y], ...] cm, in drawing order; empty until the first save
    versi = models.PositiveIntegerField(default=0)
    diubah_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='denah_blok_diubah',
    )
    diubah = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['urutan', 'id']
        verbose_name = 'denah blok'
        verbose_name_plural = 'denah blok'

    def __str__(self):
        return f'{self.nama} v{self.versi}'


class DenahRak(models.Model):
    """One rak drawn on a DenahBlok, linked to at most one LokasiStock of tipe RAK.

    (x, y) is the centre; ``panjang`` runs along the rak's own x axis and ``lebar`` along its y axis
    before it is turned ``rotasi`` degrees clockwise. Its front is the +y side. A rak may be drawn
    before its lokasi exists, so ``lokasi`` is optional; a lokasi stands on the plan at most once,
    across every blok.
    """

    blok = models.ForeignKey(DenahBlok, on_delete=models.CASCADE, related_name='rak')
    urutan = models.PositiveIntegerField(default=0)
    label = models.CharField(max_length=40, blank=True)
    x = models.IntegerField()
    y = models.IntegerField()
    panjang = models.PositiveIntegerField()
    lebar = models.PositiveIntegerField()
    rotasi = models.PositiveSmallIntegerField(default=0)
    lokasi = models.OneToOneField(
        LokasiStock,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        limit_choices_to={'tipe': 'RAK'},
        related_name='denah_rak',
    )

    class Meta:
        ordering = ['blok_id', 'urutan', 'id']
        verbose_name = 'denah rak'
        verbose_name_plural = 'denah rak'

    def __str__(self):
        return f'{self.lokasi_id or self.label or "rak"} @ ({self.x}, {self.y})'
