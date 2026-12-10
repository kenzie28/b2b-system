from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.validators import alnum_id, numeric_id

from .base import PIC, Partner, UpperCaseCharField, money_field


class Supplier(Partner):
    id = UpperCaseCharField(primary_key=True, max_length=4, validators=[alnum_id(4)])
    default_pic = models.ForeignKey(
        'SupplierPIC',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='+',
    )

    class Meta:
        ordering = ['id']
        verbose_name = 'supplier'
        verbose_name_plural = 'suppliers'

    def save(self, *args, **kwargs):
        if self.default_pic_id and not SupplierPIC.objects.filter(
            pk=self.default_pic_id,
            supplier_id=self.pk,
        ).exists():
            raise ValidationError({'default_pic': 'Default PIC harus milik supplier ini.'})
        super().save(*args, **kwargs)


class SupplierPIC(PIC):
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='pics')

    class Meta:
        ordering = ['nama']
        verbose_name = 'supplier PIC'
        verbose_name_plural = 'supplier PICs'


class Customer(Partner):
    id = UpperCaseCharField(primary_key=True, max_length=6, validators=[alnum_id(6)])
    limit_kredit = money_field()
    default_pic = models.ForeignKey(
        'CustomerPIC',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='+',
    )

    class Meta:
        ordering = ['id']
        verbose_name = 'customer'
        verbose_name_plural = 'customers'

    def save(self, *args, **kwargs):
        if self.default_pic_id and not CustomerPIC.objects.filter(
            pk=self.default_pic_id,
            customer_id=self.pk,
        ).exists():
            raise ValidationError({'default_pic': 'Default PIC harus milik customer ini.'})
        super().save(*args, **kwargs)


class CustomerPIC(PIC):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='pics')

    class Meta:
        ordering = ['nama']
        verbose_name = 'customer PIC'
        verbose_name_plural = 'customer PICs'


class LokasiCustomer(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='lokasi')
    alamat_toko = models.TextField()
    alamat_kirim = models.TextField()
    nama_pic = models.CharField(max_length=150)
    jabatan_pic = models.CharField(max_length=100, blank=True)
    no_hp = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'lokasi customer'
        verbose_name_plural = 'lokasi customer'

    def __str__(self):
        return f'{self.pk} - {self.customer_id} - {self.nama_pic}'


class BarangSupplier(models.Model):
    barang = models.ForeignKey(
        'Barang',
        on_delete=models.PROTECT,
        related_name='supplier_links',
    )
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='barang_links')
    tanggal_pertama = models.DateField(null=True, blank=True)
    tanggal_terakhir = models.DateField(null=True, blank=True)
    hrg_beli_terakhir = money_field()
    hrg_beli_rata_rata = money_field()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['barang', 'supplier'],
                name='barang_supplier_unique',
            ),
        ]
        verbose_name = 'barang supplier'
        verbose_name_plural = 'barang suppliers'

    def __str__(self):
        return f'{self.barang_id} - {self.supplier_id}'


class Barang(models.Model):
    id = models.CharField(primary_key=True, max_length=7, validators=[numeric_id(7)])
    # Not unique: a legacy import may bring clashing codes. Cetak Barcode never creates one.
    barcode = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    nama = models.CharField(max_length=200)
    satuan = models.CharField(max_length=10, default='PCS')
    tanggal_didaftar = models.DateField(default=timezone.localdate)
    tanggal_pertama_datang = models.DateField(null=True, blank=True)
    tanggal_terakhir_datang = models.DateField(null=True, blank=True)
    is_import = models.BooleanField(default=False)
    supplier_default = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='default_barang',
    )
    supplier_terakhir = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='last_barang',
        null=True,
        blank=True,
    )
    supplier_history = models.ManyToManyField(
        Supplier,
        through=BarangSupplier,
        through_fields=('barang', 'supplier'),
        related_name='barang_history',
        blank=True,
    )
    hrg_beli_terakhir = money_field()
    hrg_beli_rata_rata = money_field()
    hrg_retail = money_field()
    aktif = models.BooleanField(default=True)
    keterangan = models.TextField(blank=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(tanggal_terakhir_datang__isnull=True)
                    | models.Q(tanggal_pertama_datang__isnull=True)
                    | models.Q(tanggal_terakhir_datang__gte=models.F('tanggal_pertama_datang'))
                ),
                name='barang_arrival_dates_ordered',
            ),
        ]
        verbose_name = 'barang'
        verbose_name_plural = 'barang'

    def __str__(self):
        return f'{self.pk} - {self.nama}'


class LokasiStock(models.Model):
    class Tipe(models.TextChoices):
        GUDANG = 'GUDANG', 'Gudang'
        RAK = 'RAK', 'Rak'
        TOKO = 'TOKO', 'Toko'
        KONSINYASI = 'KONSINYASI', 'Konsinyasi'
        DELIVERY = 'DELIVERY', 'Delivery'

    id = UpperCaseCharField(primary_key=True, max_length=5, validators=[alnum_id(5)])
    nama = models.CharField(max_length=100)
    tipe = models.CharField(max_length=10, choices=Tipe.choices, default=Tipe.GUDANG)
    gudang = models.ForeignKey(
        'self',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='rak',
    )
    customer_lokasi = models.ForeignKey(
        LokasiCustomer,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='stock_lokasi',
    )
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.CheckConstraint(
                check=(
                    (models.Q(tipe='RAK') & models.Q(gudang__isnull=False))
                    | (~models.Q(tipe='RAK') & models.Q(gudang__isnull=True))
                ),
                name='lokasi_stock_gudang_only_for_rak',
            ),
        ]
        verbose_name = 'lokasi stock'
        verbose_name_plural = 'lokasi stock'

    def __str__(self):
        return f'{self.pk} - {self.nama}'

    def save(self, *args, **kwargs):
        if self.tipe == self.Tipe.RAK:
            if not self.gudang_id:
                raise ValidationError({'gudang': 'Rak wajib memiliki gudang.'})
            if self.gudang_id == self.id:
                raise ValidationError({'gudang': 'Rak tidak dapat menunjuk dirinya sendiri.'})
            parent_tipe = (
                type(self).objects.filter(pk=self.gudang_id).values_list('tipe', flat=True).first()
            )
            if parent_tipe != self.Tipe.GUDANG:
                raise ValidationError({'gudang': 'Gudang harus bertipe GUDANG.'})
        elif self.gudang_id:
            raise ValidationError({'gudang': 'Gudang diisi hanya jika tipe RAK.'})
        super().save(*args, **kwargs)


class OnlineStore(models.Model):
    class Platform(models.TextChoices):
        TIKTOK = 'TIKTOK', 'TikTok'
        SHOPEE = 'SHOPEE', 'Shopee'

    id = models.CharField(primary_key=True, max_length=2, validators=[numeric_id(2)])
    name = models.CharField(max_length=200)
    platform = models.CharField(max_length=10, choices=Platform.choices)

    class Meta:
        ordering = ['id']
        verbose_name = 'online store'
        verbose_name_plural = 'online stores'

    def __str__(self):
        return f'{self.id} - {self.name}'
