"""System Controls: settings that only the system admin (settings.SYSTEM_ADMIN_ID) changes."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class AksesB2B(models.Model):
    """One karyawan allowed to sign in, added on System Controls.

    Sign-in also accepts B2B_LOGIN_ALLOWLIST (docker/.env) and the system admin.
    """

    karyawan_id = models.CharField(primary_key=True, max_length=7)
    keterangan = models.CharField(max_length=150, blank=True)
    ditambah_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    ditambah = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['karyawan_id']
        verbose_name = 'akses B2B'
        verbose_name_plural = 'akses B2B'

    def __str__(self):
        return self.karyawan_id


class AksesGudang(models.Model):
    """One karyawan allowed to sign in to the warehouse app (warehouse-frontend).

    Its own list (owner, 2026-12-17): being on it does not open the admin app, and being on
    AksesB2B does not open the warehouse app. The system admin may always sign in to both, and
    is the only one who edits this list (System Controls). Map: map/objects/platform/akses-gudang.md.

    ``picker``, ``checker`` and ``retur`` say which of those modules this karyawan may use (owner,
    2026-12-18; Retur added the same day): all start off for a new row. The system admin may always
    use all of them. Opname needs no tick: Tugas Opname decides who counts which rak.
    """

    karyawan_id = models.CharField(primary_key=True, max_length=7)
    keterangan = models.CharField(max_length=150, blank=True)
    picker = models.BooleanField(default=False)
    checker = models.BooleanField(default=False)
    retur = models.BooleanField(default=False)
    ditambah_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    ditambah = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['karyawan_id']
        verbose_name = 'akses gudang'
        verbose_name_plural = 'akses gudang'

    def __str__(self):
        return self.karyawan_id


class SaranDismissAkses(models.Model):
    """One karyawan allowed to dismiss a Saran Purchase Order, edited on System Controls.

    The system admin may always dismiss. Map: map/objects/inbound/saran-purchase-order.md.
    """

    karyawan_id = models.CharField(primary_key=True, max_length=7)
    keterangan = models.CharField(max_length=150, blank=True)
    ditambah_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    ditambah = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['karyawan_id']
        verbose_name = 'akses dismiss saran'
        verbose_name_plural = 'akses dismiss saran'

    def __str__(self):
        return self.karyawan_id
