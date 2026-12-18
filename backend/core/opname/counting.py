"""Opname count on the warehouse app. Map: map/processes/opname.md.

Owner, 2026-12-17:
- A worker counts the rak their Tugas Opname gives them this month, shown by rak code only.
  The Tugas is the gate: there is no Opname password on the warehouse app.
- The rak's barang are every barang with stock on it, reserved or not: reservasi do not move
  stock, so reserved units are still on the rak. A barang with no stock there is not shown.
- One barang at a time, the first (by id) not counted yet for this Tugas. Its qty is never
  shown. The worker scans its barcode (or taps, for one without a barcode) and types the qty.
- Kirim compares the qty with the rak's stock at that moment. A match is "Tercatat". A miss
  is "Tidak Sesuai", with no hint of more or less, and costs one of three tries; the third is
  final and "Tercatat" either way. Each try is an OpnamePercobaan, so a reload gives no more.
- A final count writes one StockOpname. Less than the computer: a Barang Hilang for the
  difference; more: a Barang Ketemu. A Barang Ketemu never changes an earlier Barang Hilang.
- When the rak now holds less than its open reservasi, the newest orders holding them are
  decided again (reserve.cover_opname_shortfall), and PENDING orders on the barang involved
  are released where they now can be, all in the same transaction.
- There is no guard against picking: opname runs in the morning, before the pickers start.
"""

from django.db import transaction
from django.utils import timezone

from core.errors import PostError
from core.models import (
    Barang,
    BarangHilang,
    OpnamePercobaan,
    Stock,
    StockOpname,
    TugasOpname,
)
from core.sales.reserve import cover_opname_shortfall, pending_candidates, release_pending
from core.stock import ketemu, lock_barang, stock_qty, write_off

from .service import current_periode, eligible

MAX_TRIES = 3
TERCATAT = 'TERCATAT'
TIDAK_SESUAI = 'TIDAK_SESUAI'


def _my_tugas(user):
    return TugasOpname.objects.filter(periode=current_periode(), karyawan_id=user.username).select_related('lokasi')


def _tugas_for(user, rak, *, lock=False):
    """This month's Tugas Opname of ``rak`` for the signed-in worker, or PostError."""
    rak = str(rak or '').strip().upper()
    qs = TugasOpname.objects.filter(periode=current_periode(), lokasi_id=rak).select_related('lokasi')
    if lock:
        qs = qs.select_for_update()
    tugas = qs.first()
    if tugas is None or tugas.karyawan_id != user.username:
        # 404, not 403: the warehouse app reads a 403 as signed out.
        raise PostError(f'Rak {rak} bukan tugas opname Anda bulan ini.', status=404)
    if not eligible(tugas.lokasi):
        raise PostError(f'Rak {rak} tidak aktif.', status=409)
    return tugas


def _counted(tugas):
    return set(StockOpname.objects.filter(tugas=tugas).values_list('barang_id', flat=True))


def _on_rak(lokasi_id):
    """Barang ids with stock on the rak now, reserved units included."""
    return set(Stock.objects.filter(lokasi_id=lokasi_id, qty__gt=0).values_list('barang_id', flat=True))


def _tries(tugas, barang_id):
    return OpnamePercobaan.objects.filter(tugas=tugas, barang_id=barang_id).count()


def _barang_json(barang):
    return {'barang': barang.pk, 'nama': barang.nama, 'satuan': barang.satuan, 'barcode': barang.barcode or ''}


def rak_state(tugas):
    """The rak: how many barang there are and how many are counted, and the next barang
    (never its qty) with the tries it has left."""
    counted = _counted(tugas)
    left = sorted(_on_rak(tugas.lokasi_id) - counted)
    state = {
        'rak': tugas.lokasi_id,
        'total': len(counted) + len(left),
        'dihitung': len(counted),
        'barang': None,
        'sisa_percobaan': MAX_TRIES,
    }
    if left:
        state['barang'] = _barang_json(Barang.objects.get(pk=left[0]))
        state['sisa_percobaan'] = MAX_TRIES - _tries(tugas, left[0])
    return state


def my_rak(user):
    """This month's rak of the signed-in worker, by rak code, with how far each is counted."""
    rows = []
    for tugas in _my_tugas(user).order_by('lokasi_id'):
        if not eligible(tugas.lokasi):
            continue
        state = rak_state(tugas)
        rows.append({'rak': tugas.lokasi_id, 'total': state['total'], 'dihitung': state['dihitung']})
    return {'periode': current_periode().strftime('%Y-%m'), 'rak': rows}


def rak(user, rak_id):
    return rak_state(_tugas_for(user, rak_id))


def _parse_qty(raw):
    try:
        qty = int(str(raw).strip())
    except (TypeError, ValueError):
        raise PostError('Isi jumlah dengan angka.', status=400) from None
    if qty < 0 or qty > 999_999:
        raise PostError('Jumlah tidak valid.', status=400)
    return qty


def _release(candidates, user):
    """Release PENDING orders the count made room for. The count stands if this fails."""
    if not candidates:
        return []
    try:
        with transaction.atomic():
            return release_pending(candidates, user)
    except PostError:
        return []


def kirim(user, rak_id, barang_id, raw_qty):
    """One try at counting ``barang_id`` on the worker's rak. Returns {hasil, sisa_percobaan, rak}.

    ``hasil`` is TERCATAT (a match, or the third try) or TIDAK_SESUAI. The answer never
    carries the computer's qty.
    """
    qty = _parse_qty(raw_qty)
    barang_id = str(barang_id or '').strip()
    with transaction.atomic():
        tugas = _tugas_for(user, rak_id, lock=True)
        lokasi_id = tugas.lokasi_id
        lock_barang([barang_id])
        if StockOpname.objects.filter(tugas=tugas, barang_id=barang_id).exists():
            raise PostError('Barang ini sudah tercatat. Ambil barang berikutnya.', status=409)
        tries = _tries(tugas, barang_id)
        if barang_id not in _on_rak(lokasi_id) and not tries:
            raise PostError(f'Barang {barang_id} tidak ada di rak {lokasi_id}.', status=404)
        if tries >= MAX_TRIES:  # cannot happen: the third try writes the StockOpname
            raise PostError('Kesempatan menghitung barang ini sudah habis.', status=409)
        now = timezone.now()
        komputer = stock_qty(barang_id, lokasi_id)
        sesuai = qty == komputer
        ke = tries + 1
        percobaan = OpnamePercobaan.objects.create(
            tugas=tugas, barang_id=barang_id, ke=ke, qty=qty, qty_komputer=komputer, sesuai=sesuai,
            user=user, waktu=now,
        )
        if not sesuai and ke < MAX_TRIES:
            return {'hasil': TIDAK_SESUAI, 'sisa_percobaan': MAX_TRIES - ke, 'rak': rak_state(tugas)}

        keterangan = f'Opname rak {lokasi_id} {tugas.periode:%Y-%m}'
        selisih = None
        candidates = set()
        if qty < komputer:
            selisih = write_off(
                BarangHilang, barang_id=barang_id, lokasi_id=lokasi_id, qty=komputer - qty, user=user,
                keterangan=keterangan, when=now,
            )
            _, released_for = cover_opname_shortfall(barang_id, lokasi_id, user)
            candidates.update(released_for)
        elif qty > komputer:
            candidates.update(pending_candidates([barang_id]))
            selisih = ketemu(
                barang_id=barang_id, lokasi_id=lokasi_id, qty=qty - komputer, user=user,
                keterangan=keterangan, when=now,
            )
        opname = StockOpname.objects.create(
            barang_id=barang_id, lokasi_id=lokasi_id, tanggal=timezone.localdate(now), qty_komputer=komputer,
            qty_fisik=qty, user=user, keterangan=keterangan, tugas=tugas,
            dokumen_selisih=selisih.dokumen if selisih else None,
        )
        percobaan.opname = opname
        percobaan.save(update_fields=['opname'])
        _release(sorted(candidates), user)
        return {'hasil': TERCATAT, 'sisa_percobaan': 0, 'rak': rak_state(tugas)}

