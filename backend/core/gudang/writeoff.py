"""Barang Rusak (BR) and Barang Hilang (BH, code BarangHilang): stock that is not on any lokasi.

Map: map/objects/stock/barang-rusak-hilang.md. Rusak and hilang are not lokasi. Marking takes
qty off a warehouse lokasi into an open balance per barang; kembali puts it back on the
lantai or an active rak. Delivery Edit (Barang Rusak) and the warehouse app's picker and checker
(missing qty) write the same documents through core.stock.write_off.
"""

from django.db import transaction

from core.errors import PostError, raise_if
from core.models import Barang, LokasiStock
from core.registration.parsing import as_text, field_error
from core.stock import WRITE_OFF_MODELS, lock_barang, write_off, write_off_balance

from .service import (
    INT_RE,
    LANTAI,
    MAX_LINES,
    PACKING,
    RAK,
    RAK_NONAKTIF,
    _packed_waiting,
    available_on,
    role_of,
)

# Lokasi roles qty can be marked rusak or hilang from, and roles it can come back to.
FROM_ROLES = {LANTAI, RAK, RAK_NONAKTIF, PACKING}
BACK_ROLES = {LANTAI, RAK}


def model_for(jenis):
    model = WRITE_OFF_MODELS.get((jenis or '').upper())
    if model is None:
        raise PostError('Jenis harus RUSAK atau HILANG.', status=404)
    return model


def _parse(raw_lines):
    if not isinstance(raw_lines, list):
        raise PostError('Baris tidak valid.')
    lines, errors = [], []
    for index, raw in enumerate(raw_lines):
        raw = raw if isinstance(raw, dict) else {}
        barang_id = as_text(raw.get('barang'))
        lokasi_id = as_text(raw.get('lokasi')).upper()
        qty_text = as_text(raw.get('qty'))
        keterangan = as_text(raw.get('keterangan'))
        if not (barang_id or lokasi_id or qty_text):
            continue  # A blank line is dropped.
        qty = int(qty_text) if INT_RE.fullmatch(qty_text) else 0
        if qty < 1:
            errors.append(field_error('Qty harus bilangan bulat dari 1.', field='qty', index=index))
        if len(keterangan) > 200:
            errors.append(field_error('Keterangan paling banyak 200 karakter.', field='keterangan', index=index))
        lines.append({'index': index, 'barang': barang_id, 'lokasi': lokasi_id, 'qty': qty, 'keterangan': keterangan})
    if not lines:
        raise PostError('Isi paling sedikit satu baris.')
    if len(lines) > MAX_LINES:
        raise PostError(f'Paling banyak {MAX_LINES} baris.')
    raise_if(errors)
    known = set(Barang.objects.filter(pk__in={line['barang'] for line in lines}).values_list('pk', flat=True))
    lokasi = {row.pk: row for row in LokasiStock.objects.filter(pk__in={line['lokasi'] for line in lines})}
    for line in lines:
        if line['barang'] not in known:
            errors.append(field_error('Barang tidak dikenal.', field='barang', index=line['index']))
        line['role'] = role_of(lokasi.get(line['lokasi']))
    return lines, errors


def catat(jenis, raw_lines, user):
    """Mark qty on warehouse lokasi as rusak or hilang: one BR/BH per line, all or nothing."""
    model = model_for(jenis)
    lines, errors = _parse(raw_lines)
    for line in lines:
        if line['role'] not in FROM_ROLES:
            errors.append(field_error('Lokasi harus lantai gudang, rak, atau area packing.', field='lokasi', index=line['index']))
    raise_if(errors)
    barang_ids = sorted({line['barang'] for line in lines})
    with transaction.atomic():
        lock_barang(barang_ids)
        available = available_on(barang_ids, {line['lokasi'] for line in lines})
        packing = {line['lokasi'] for line in lines if line['role'] == PACKING}
        if packing:
            # Packed qty waiting for its load is not free to mark.
            for key, waiting in _packed_waiting(packing).items():
                if key in available:
                    available[key] -= waiting
        for line in lines:
            key = (line['barang'], line['lokasi'])
            left = available.get(key, 0)
            if line['qty'] > left:
                errors.append(field_error(f'Tersedia {max(left, 0)}.', field='qty', index=line['index']))
            available[key] = left - line['qty']
        if errors:
            raise PostError('Stock tidak cukup. Jumlah tersedia sudah diperbarui.', errors=errors)
        return [
            write_off(
                model, barang_id=line['barang'], lokasi_id=line['lokasi'], qty=line['qty'],
                user=user, keterangan=line['keterangan'],
            )
            for line in lines
        ]


def kembali(jenis, raw_lines, user):
    """Put rusak or hilang qty back on the lantai or an active rak; releases PENDING orders."""
    from core.sales import reserve

    model = model_for(jenis)
    lines, errors = _parse(raw_lines)
    for line in lines:
        if line['role'] not in BACK_ROLES:
            errors.append(field_error('Tujuan harus lantai gudang atau rak yang aktif.', field='lokasi', index=line['index']))
    raise_if(errors)
    barang_ids = sorted({line['barang'] for line in lines})
    with transaction.atomic():
        lock_barang(barang_ids)
        # Lantai and rak are computer stock, so every kembali is an increase.
        candidates = reserve.pending_candidates(barang_ids)
        balance = write_off_balance(model, barang_ids)
        for line in lines:
            left = balance.get(line['barang'], 0)
            if line['qty'] > left:
                errors.append(field_error(f'Tercatat {max(left, 0)}.', field='qty', index=line['index']))
            balance[line['barang']] = left - line['qty']
        if errors:
            raise PostError(f'Qty melebihi yang tercatat {model._meta.verbose_name}.', errors=errors)
        rows = [
            write_off(
                model, barang_id=line['barang'], lokasi_id=line['lokasi'], qty=-line['qty'],
                user=user, keterangan=line['keterangan'],
            )
            for line in lines
        ]
        work_orders = []
        if candidates:
            try:
                with transaction.atomic():
                    work_orders = reserve.release_pending(candidates, user)
            except PostError:
                work_orders = []  # The return stands; the order waits for the next increase.
    return rows, work_orders


def saldo(jenis):
    """Barang with an open rusak or hilang balance, in id order."""
    model = model_for(jenis)
    balance = write_off_balance(model)
    names = dict(Barang.objects.filter(pk__in=list(balance)).values_list('pk', 'nama'))
    return [{'barang': pk, 'nama': names.get(pk, ''), 'qty': qty} for pk, qty in sorted(balance.items())]


def serialize(row):
    return {
        'id': row.pk,
        'tanggal': row.dokumen.dibuat.isoformat(),
        'user': row.dokumen.user.username,
        'barang': row.barang_id,
        'nama': row.barang.nama,
        'lokasi': row.lokasi_id,
        'qty': row.qty,
        'sumber': row.sumber_id,
        'keterangan': row.keterangan,
    }
