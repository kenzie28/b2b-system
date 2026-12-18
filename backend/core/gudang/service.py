"""In-warehouse stock admin: Pindah barang, Belum di rak, Stock per lokasi.

Rusak and hilang stock (BarangRusak, BarangHilang) is in writeoff.py; Cetak Barcode and Barcode ganda in barcode.py.

Map: map/processes/pindah-barang.md. Every stock change goes through the posting layer in
core.stock: lock_barang first, then post_log, so a row never goes below 0 and
two posts on one barang run one after the other.
"""

import re
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, Q, Sum
from django.utils import timezone

from core.errors import PostError, new_document, raise_if
from core.models import Barang, BarangPindah, LokasiStock, Stock, StockLog, WorkOrderDetail
from core.registration.parsing import as_text, field_error
from core.stock import DLV01, lock_barang, open_sisa_by_row, post_log

MAX_LINES = 100
INT_RE = re.compile(r'\d+')
# Stock on the gudang floor longer than this is red on Belum di rak.
UMUR_MERAH = timedelta(hours=24)

# Roles a lokasi can play inside the warehouse.
LANTAI = 'LANTAI'
RAK = 'RAK'
RAK_NONAKTIF = 'RAK_NONAKTIF'
PACKING = 'PACKING'

ROLE_LABEL = {
    LANTAI: 'Lantai (belum di rak)',
    RAK: 'Rak',
    RAK_NONAKTIF: 'Rak nonaktif',
    PACKING: 'Area packing',
}

# dari role -> ke roles allowed. See map/processes/pindah-barang.md.
# Rusak and hilang are not lokasi: mark them in writeoff.py.
ALLOWED = {
    LANTAI: {RAK},
    RAK: {RAK, LANTAI},
    RAK_NONAKTIF: {RAK, LANTAI},
    PACKING: {RAK, LANTAI},
}
# Roles whose stock counts as computer stock. A move from outside into these releases PENDING orders.
SELLABLE_ROLES = {LANTAI, RAK}


def role_of(lokasi):
    """The role a LokasiStock plays inside the warehouse, or None when it is outside it."""
    if lokasi is None:
        return None
    if lokasi.tipe == LokasiStock.Tipe.LANTAI:
        # One gudang: only its floor settings.GUDANG_ID is a LANTAI.
        return LANTAI if lokasi.aktif and lokasi.pk == settings.GUDANG_ID else None
    if lokasi.tipe == LokasiStock.Tipe.RAK:
        return RAK if lokasi.aktif else RAK_NONAKTIF
    if lokasi.tipe == LokasiStock.Tipe.PACKING:
        return PACKING if lokasi.aktif else None
    return None


def warehouse_lokasi():
    """Every lokasi that plays a role inside the warehouse, with that role, in id order."""
    rows = LokasiStock.objects.filter(
        Q(pk=settings.GUDANG_ID) | Q(tipe=LokasiStock.Tipe.RAK) | Q(tipe=LokasiStock.Tipe.PACKING)
    ).order_by('pk')
    result = []
    for row in rows:
        role = role_of(row)
        if role is not None:
            result.append((row, role))
    return result


# Pindah barang -------------------------------------------------------------------

def _parse_lines(raw_lines):
    if not isinstance(raw_lines, list):
        raise PostError('Baris pindah tidak valid.')
    lines = []
    errors = []
    for index, raw in enumerate(raw_lines):
        raw = raw if isinstance(raw, dict) else {}
        barang_id = as_text(raw.get('barang'))
        dari_id = as_text(raw.get('dari')).upper()
        ke_id = as_text(raw.get('ke')).upper()
        qty_text = as_text(raw.get('qty'))
        if not (barang_id or dari_id or ke_id or qty_text):
            continue  # A blank line is dropped.
        qty = int(qty_text) if INT_RE.fullmatch(qty_text) else 0
        if qty < 1:
            errors.append(field_error('Qty harus bilangan bulat dari 1.', field='qty', index=index))
        lines.append({'index': index, 'barang': barang_id, 'dari': dari_id, 'ke': ke_id, 'qty': qty})
    if not lines:
        raise PostError('Isi paling sedikit satu baris.')
    if len(lines) > MAX_LINES:
        raise PostError(f'Paling banyak {MAX_LINES} baris.')
    raise_if(errors)
    return lines


def _check_ends(lines):
    lokasi_ids = {line['dari'] for line in lines} | {line['ke'] for line in lines}
    lokasi = {row.pk: row for row in LokasiStock.objects.filter(pk__in=lokasi_ids)}
    barang = {row.pk: row for row in Barang.objects.filter(pk__in={line['barang'] for line in lines})}
    errors = []
    for line in lines:
        index = line['index']
        if line['barang'] not in barang:
            errors.append(field_error('Barang tidak dikenal.', field='barang', index=index))
        dari_role = role_of(lokasi.get(line['dari']))
        ke_role = role_of(lokasi.get(line['ke']))
        if dari_role is None:
            errors.append(field_error(
                'Asal harus lantai gudang, rak, atau area packing.', field='dari', index=index,
            ))
        if ke_role is None or ke_role not in ALLOWED.get(dari_role, set()):
            errors.append(field_error(
                'Tujuan tidak boleh untuk asal ini. Rak tujuan harus aktif.', field='ke', index=index,
            ))
        elif line['dari'] == line['ke']:
            errors.append(field_error('Asal dan tujuan harus berbeda.', field='ke', index=index))
        line['dari_role'] = dari_role
        line['ke_role'] = ke_role
    raise_if(errors)


def available_on(barang_ids, lokasi_ids):
    """{(barang, lokasi): Stock.qty minus open claims} for these rows."""
    qty = {
        (b, l): q
        for b, l, q in Stock.objects.filter(barang_id__in=barang_ids, lokasi_id__in=lokasi_ids)
        .values_list('barang_id', 'lokasi_id', 'qty')
    }
    sisa = open_sisa_by_row(barang_ids)
    return {key: qty.get(key, 0) - sisa.get(key, 0) for key in {*qty, *sisa}}


def pindah(raw_lines, user):
    """Post Pindah barang: one BarangPindah and one StockLog per line, all or nothing."""
    from core.sales import reserve

    lines = _parse_lines(raw_lines)
    _check_ends(lines)
    barang_ids = sorted({line['barang'] for line in lines})
    # Barang whose computer stock goes up: a move from outside it into it.
    increasing = sorted({
        line['barang'] for line in lines
        if line['ke_role'] in SELLABLE_ROLES and line['dari_role'] not in SELLABLE_ROLES
    })
    with transaction.atomic():
        lock_barang(barang_ids)
        candidates = reserve.pending_candidates(increasing) if increasing else []
        available = available_on(barang_ids, {line['dari'] for line in lines})
        packing = {line['dari'] for line in lines if line['dari_role'] == PACKING}
        if packing:
            # Packed qty waiting for its load stays on the packing area: only the left-over moves.
            for key, waiting in _packed_waiting(packing).items():
                if key in available:
                    available[key] -= waiting
        errors = []
        for line in lines:
            key = (line['barang'], line['dari'])
            left = available.get(key, 0)
            if line['qty'] > left:
                errors.append(field_error(f'Tersedia {max(left, 0)}.', field='qty', index=line['index']))
            available[key] = left - line['qty']
        if errors:
            raise PostError('Stock tidak cukup. Jumlah tersedia sudah diperbarui.', errors=errors)
        moves = []
        for line in lines:
            dokumen = new_document('BP', user)
            move = BarangPindah(
                dokumen=dokumen, barang_id=line['barang'], dari_id=line['dari'], ke_id=line['ke'], qty=line['qty'],
            )
            move.save()
            post_log(
                barang_id=line['barang'], dari_id=line['dari'], ke_id=line['ke'],
                qty=line['qty'], reference_doc=dokumen, user=user,
            )
            moves.append(move)
        work_orders = []
        if candidates:
            try:
                with transaction.atomic():
                    work_orders = reserve.release_pending(candidates, user)
            except PostError:
                work_orders = []  # The moves stand; the order waits for the next increase.
    return moves, work_orders


def last_rak(barang_ids):
    """{barang: the rak that last received it through a BarangPindah}."""
    result = {}
    rows = (
        BarangPindah.objects.filter(barang_id__in=barang_ids, ke__tipe=LokasiStock.Tipe.RAK, ke__aktif=True)
        .order_by('-dokumen__dibuat')
        .values_list('barang_id', 'ke_id')
    )
    for barang_id, ke_id in rows:
        result.setdefault(barang_id, ke_id)
    return result


def serialize_move(move):
    return {
        'id': move.pk,
        'tanggal': move.dokumen.dibuat.isoformat(),
        'user': move.dokumen.user.username,
        'barang': move.barang_id,
        'nama': move.barang.nama,
        'dari': move.dari_id,
        'ke': move.ke_id,
        'qty': move.qty,
    }


# Belum di rak ----------------------------------------------------------------------

def belum_di_rak(now=None):
    """Rows of qty on the gudang floor, oldest first, with age and the red flag."""
    now = now or timezone.now()
    rows = list(
        Stock.objects.filter(lokasi_id=settings.GUDANG_ID, qty__gt=0)
        .select_related('barang')
        .order_by('masuk_sejak', 'barang_id')
    )
    barang_ids = [row.barang_id for row in rows]
    sisa = open_sisa_by_row(barang_ids)
    saran = last_rak(barang_ids)
    result = []
    for row in rows:
        claimed = sisa.get((row.barang_id, row.lokasi_id), 0)
        umur = (now - row.masuk_sejak) if row.masuk_sejak else None
        result.append({
            'barang': row.barang_id,
            'nama': row.barang.nama,
            'barcode': row.barang.barcode or '',
            'lokasi': row.lokasi_id,
            'qty': row.qty,
            'diklaim': claimed,
            'tersedia': row.qty - claimed,
            'masuk_sejak': row.masuk_sejak.isoformat() if row.masuk_sejak else None,
            'umur_jam': int(umur.total_seconds() // 3600) if umur is not None else None,
            'merah': bool(umur is not None and umur > UMUR_MERAH),
            'saran_rak': saran.get(row.barang_id),
        })
    return result


def jumlah_merah(now=None):
    now = now or timezone.now()
    return Stock.objects.filter(
        lokasi_id=settings.GUDANG_ID, qty__gt=0, masuk_sejak__lt=now - UMUR_MERAH,
    ).count()


# Stock per lokasi ---------------------------------------------------------------------

def _packed_waiting(lokasi_ids):
    """{(barang, packing lokasi): qty there for work orders that are not loaded yet}.

    Before the checker's count it is what the picker brought (qty_dipick); after it, the
    checked qty (qty_ketemu), which is what the load takes.
    """
    loaded = StockLog.objects.filter(reference_doc_id=OuterRef('work_order_id'), ke_id=DLV01, qty__gt=0)
    lines = (
        WorkOrderDetail.objects.filter(work_order__packing_id__in=lokasi_ids)
        .annotate(loaded=Exists(loaded))
        .filter(loaded=False)
    )
    totals = {}
    for field, checked in (('qty_dipick', True), ('qty_ketemu', False)):
        rows = (
            lines.filter(work_order__checker_selesai__isnull=checked, **{f'{field}__gt': 0})
            .values('barang_id', 'work_order__packing_id')
            .annotate(total=Sum(field))
        )
        for row in rows:
            key = (row['barang_id'], row['work_order__packing_id'])
            totals[key] = totals.get(key, 0) + row['total']
    return totals


def stock_per_lokasi(barang_id=None, lokasi_id=None):
    """Stock rows inside the warehouse, filtered by barang and/or lokasi."""
    roles = {row.pk: (row, role) for row, role in warehouse_lokasi()}
    qs = Stock.objects.filter(lokasi_id__in=list(roles), qty__gt=0).select_related('barang')
    if barang_id:
        qs = qs.filter(barang_id=barang_id)
    if lokasi_id:
        qs = qs.filter(lokasi_id=lokasi_id)
    rows = list(qs.order_by('lokasi_id', 'barang_id')[:2000])
    barang_ids = sorted({row.barang_id for row in rows})
    sisa = open_sisa_by_row(barang_ids)
    packing_ids = [pk for pk, (_, role) in roles.items() if role == PACKING]
    waiting = _packed_waiting(packing_ids) if packing_ids else {}
    result = []
    for row in rows:
        lokasi, role = roles[row.lokasi_id]
        claimed = sisa.get((row.barang_id, row.lokasi_id), 0)
        entry = {
            'barang': row.barang_id,
            'nama': row.barang.nama,
            'barcode': row.barang.barcode or '',
            'lokasi': row.lokasi_id,
            'lokasi_nama': lokasi.nama,
            'peran': role,
            'peran_label': ROLE_LABEL[role],
            'qty': row.qty,
            'diklaim': claimed,
            'tersedia': row.qty - claimed,
            'masuk_sejak': row.masuk_sejak.isoformat() if row.masuk_sejak else None,
            'sisa_packing': None,
        }
        if role == PACKING:
            # Qty here that no unloaded work order is waiting for: put it back on a rak.
            entry['sisa_packing'] = max(row.qty - waiting.get((row.barang_id, row.lokasi_id), 0), 0)
            entry['tersedia'] = entry['sisa_packing']
        result.append(entry)
    return result


def lokasi_options():
    return [
        {'id': row.pk, 'nama': row.nama, 'peran': role, 'peran_label': ROLE_LABEL[role], 'aktif': row.aktif}
        for row, role in warehouse_lokasi()
    ]
