"""Models for the in-warehouse admin tools. See docs/gudang-flow.md."""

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
