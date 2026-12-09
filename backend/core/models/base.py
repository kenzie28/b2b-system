from django.db import models
from django.utils import timezone

from core.validators import npwp_validator


class UpperCaseCharField(models.CharField):
    def to_python(self, value):
        value = super().to_python(value)
        return value.upper() if isinstance(value, str) else value

    def pre_save(self, model_instance, add):
        value = getattr(model_instance, self.attname)
        if isinstance(value, str):
            value = value.upper()
            setattr(model_instance, self.attname, value)
        return value


def money_field():
    return models.DecimalField(max_digits=15, decimal_places=2, default=0)


def percent_field():
    return models.DecimalField(max_digits=5, decimal_places=2, default=0)


def positive_qty(field, name):
    return models.CheckConstraint(check=models.Q(**{f'{field}__gt': 0}), name=name)


def nonnegative_qty(field, name):
    return models.CheckConstraint(check=models.Q(**{f'{field}__gte': 0}), name=name)


def nonzero_qty(field, name):
    return models.CheckConstraint(
        check=models.Q(**{f'{field}__gt': 0}) | models.Q(**{f'{field}__lt': 0}),
        name=name,
    )


def ends_differ(name):
    return models.CheckConstraint(check=~models.Q(dari=models.F('ke')), name=name)


class Partner(models.Model):
    nama = models.CharField(max_length=200)
    npwp = models.CharField(max_length=16, blank=True, validators=[npwp_validator])
    alamat = models.TextField(blank=True)
    kota = models.CharField(max_length=100, blank=True)
    no_telp = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    tanggal_daftar = models.DateField(default=timezone.localdate)
    aktif = models.BooleanField(default=True)
    keterangan = models.TextField(blank=True)
    termin_hari = models.PositiveSmallIntegerField(default=0)

    class Meta:
        abstract = True

    def __str__(self):
        return f'{self.pk} - {self.nama}'


class PIC(models.Model):
    nama = models.CharField(max_length=150)
    jabatan = models.CharField(max_length=100, blank=True)
    no_hp = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    aktif = models.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ['nama']

    def __str__(self):
        return self.nama


class CorrectionReason(models.TextChoices):
    SALAH_KIRIM = 'SALAH_KIRIM', 'Salah Kirim'
    BARANG_RUSAK = 'BARANG_RUSAK', 'Barang Rusak'


class JenisAlamat(models.TextChoices):
    ALAMAT_KIRIM = 'ALAMAT_KIRIM', 'Alamat Kirim'
    ALAMAT_TOKO = 'ALAMAT_TOKO', 'Alamat Toko'
    ALAMAT_PT = 'ALAMAT_PT', 'Alamat PT'
