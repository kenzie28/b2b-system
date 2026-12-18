"""Who may do what: the sign-in lists of the two apps, the warehouse module ticks, Saran dismiss.

The lists are edited on System Controls (core/system/views.py). The system admin
(settings.SYSTEM_ADMIN_ID) is on none of them and may always do everything.
"""

from django.conf import settings

from .models import AksesB2B, AksesGudang, SaranDismissAkses
from .permissions import APP_ADMIN, APP_GUDANG

# Warehouse modules ticked per person on the warehouse app list (owner, 2026-12-18; Retur the
# same day, map/processes/retur-customer.md).
WAREHOUSE_MODUL = ('picker', 'checker', 'retur')


def is_system_admin_id(karyawan_id):
    return bool(settings.SYSTEM_ADMIN_ID) and str(karyawan_id) == settings.SYSTEM_ADMIN_ID


def is_allowed(karyawan_id, aplikasi=APP_ADMIN):
    """Admin app: the system admin, B2B_LOGIN_ALLOWLIST, or AksesB2B. Warehouse app: the system
    admin or AksesGudang (its own list, owner, 2026-12-17)."""
    karyawan_id = str(karyawan_id)
    if is_system_admin_id(karyawan_id):
        return True
    if aplikasi == APP_GUDANG:
        return AksesGudang.objects.filter(pk=karyawan_id).exists()
    return (
        karyawan_id in settings.B2B_LOGIN_ALLOWLIST
        or AksesB2B.objects.filter(pk=karyawan_id).exists()
    )


def warehouse_modul(karyawan_id):
    """{picker, checker, retur}: which of these warehouse modules ``karyawan_id`` may use. The ticks
    on their AksesGudang row; the system admin may use all. Opname has no tick (Tugas Opname)."""
    if is_system_admin_id(karyawan_id):
        return {modul: True for modul in WAREHOUSE_MODUL}
    row = AksesGudang.objects.filter(pk=str(karyawan_id)).values(*WAREHOUSE_MODUL).first() or {}
    return {modul: bool(row.get(modul)) for modul in WAREHOUSE_MODUL}


def may_dismiss_saran(karyawan_id):
    """Pembelian → Saran Purchase Order dismiss: the System Controls list, or the system admin."""
    return is_system_admin_id(karyawan_id) or SaranDismissAkses.objects.filter(pk=str(karyawan_id)).exists()
