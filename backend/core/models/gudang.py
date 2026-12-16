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


class OpnameAkses(models.Model):
    """The one Opname module password, hashed. Set with `manage.py set_opname_password`."""

    password_hash = models.CharField(max_length=256)
    diubah = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = 'opname akses'
        verbose_name_plural = 'opname akses'


class DenahGudang(models.Model):
    """The floor plan of the one gudang: its outline. Map: map/objects/gudang/denah-gudang.md.

    One row (pk 1), made by the first save. Its rak are DenahRak rows. Lengths are whole centimetres;
    x grows to the right and y grows down, as seen from above. A save replaces the whole plan and adds
    one to ``versi``; a save made from an older versi is refused (core/gudang/denah.py).
    """

    outline = models.JSONField(default=list)  # [[x, y], ...] cm, in drawing order, at least 3 points
    versi = models.PositiveIntegerField(default=0)
    diubah_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='denah_gudang_diubah',
    )
    diubah = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'denah gudang'
        verbose_name_plural = 'denah gudang'

    def __str__(self):
        return f'Denah gudang v{self.versi}'


class DenahRak(models.Model):
    """One rak drawn on the DenahGudang, linked to at most one LokasiStock of tipe RAK.

    (x, y) is the centre; ``panjang`` runs along the rak's own x axis and ``lebar`` along its y axis
    before it is turned ``rotasi`` degrees clockwise. Its front is the +y side. A rak may be drawn
    before its lokasi exists, so ``lokasi`` is optional; a lokasi is on the plan at most once.
    """

    denah = models.ForeignKey(DenahGudang, on_delete=models.CASCADE, related_name='rak')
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
        ordering = ['denah_id', 'urutan', 'id']
        verbose_name = 'denah rak'
        verbose_name_plural = 'denah rak'

    def __str__(self):
        return f'{self.lokasi_id or self.label or "rak"} @ ({self.x}, {self.y})'
