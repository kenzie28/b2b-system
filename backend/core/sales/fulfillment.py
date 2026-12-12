"""Work-order posts: cancel a claim, checkout, load, agreement, delivery edits after close, and the faktur file."""

import csv
import io
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.models import (
    BarangLost,
    BarangRusak,
    DeliveryEdit,
    DeliveryEditDetail,
    LokasiStock,
    ReferenceDocument,
    ReservasiBatal,
    ReservasiPacking,
    StockLog,
    StockOpname,
    WorkOrder,
)
from core.models.base import CorrectionReason
from core.registration.parsing import field_error

from .orders import details_of, load_order, resolve_address, touch
from .reserve import pending_candidates, release_pending
from .state import (
    CLOSED,
    IN_DELIVERY,
    PROSES_GUDANG,
    READY,
    is_checked_out,
    is_handed_off,
    is_loaded,
    missing_by_line,
    work_order_state,
)
from .stock import (
    DLV01,
    OUT01,
    PostError,
    claims_with_sisa,
    konsinyasi_lokasi_for,
    konsinyasi_qty,
    lock_barang,
    post_konsinyasi,
    post_log,
    require_lokasi,
    round_money,
    lokasi_available_stock,
    stock_qty,
    take_slices,
    write_off,
)


# Delivery Edit Barang Rusak sends returns here: not a lokasi, a BarangRusak document.
RUSAK = 'RUSAK'


def load_work_order(wo_id, *, lock=False):
    qs = WorkOrder.objects.select_related('dokumen', 'dokumen__user', 'order')
    if lock:
        qs = qs.select_for_update(of=('self',))
    work_order = qs.filter(pk=wo_id).first()
    if work_order is None:
        raise PostError('Work order tidak ditemukan.', status=404)
    return work_order


def _lines(work_order):
    return list(work_order.details.select_related('barang').order_by('barang_id'))


def _claims(work_order, *, open_only=False):
    qs = (
        claims_with_sisa()
        .filter(work_order_detail__work_order=work_order)
        .select_related('lokasi', 'work_order_detail', 'work_order_detail__barang', 'dokumen__user')
        .order_by('work_order_detail__barang_id', 'lokasi_id')
    )
    if open_only:
        qs = qs.filter(sisa_db__gt=0)
    return list(qs)


def _claim_json(claim):
    return {
        'id': claim.pk,
        'barang': claim.work_order_detail.barang_id,
        'nama': claim.work_order_detail.barang.nama,
        'lokasi': claim.lokasi_id,
        'qty': claim.qty,
        'qty_sisa': claim.sisa_db,
    }


def _int_entries(raw, *, key, minimum, field='qty'):
    """Parse [{key, qty}] or {key: qty}. Blank values are skipped."""
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, list):
        items = [((item or {}).get(key), (item or {}).get(field)) for item in raw]
    else:
        items = []
    entries = {}
    errors = []
    for index, (ident, value) in enumerate(items):
        text = '' if value is None else str(value).strip()
        if text == '':
            continue
        ident = str(ident or '').strip()
        if ident in entries:
            errors.append(field_error('Baris duplikat.', field=key, index=index))
            continue
        if not text.isdigit() or int(text) < minimum:
            errors.append(field_error(f'Harus bilangan bulat {minimum} atau lebih.', field=field, index=index))
            continue
        entries[ident] = int(text)
    return entries, errors


# Detail ---------------------------------------------------------------------------

def work_order_detail(wo_id):
    work_order = load_work_order(wo_id)
    kind, order = load_order(work_order.order_id)
    state = work_order_state(work_order)
    missing = missing_by_line(work_order) if is_checked_out(work_order) else {}
    lines = []
    for line in _lines(work_order):
        lines.append({
            'id': line.pk,
            'barang': line.barang_id,
            'nama': line.barang.nama,
            'satuan': line.barang.satuan,
            'qty_diminta': line.qty_diminta,
            'qty_ketemu': line.qty_ketemu,
            'qty_hilang': missing.get(line.pk, 0),
        })
    delivery_edits = list(_delivery_edits(work_order))
    current = current_delivered(work_order) if is_handed_off(work_order) else {}
    for line in lines:
        line['qty_terkirim'] = current.get(line['barang'])
    return {
        'id': work_order.pk,
        'order': work_order.order_id,
        'type': kind.code,
        'tanggal': work_order.tanggal.isoformat(),
        'user': work_order.dokumen.user.username,
        'state': state,
        'checked_out': is_checked_out(work_order),
        'loaded': is_loaded(work_order),
        'handed_off': is_handed_off(work_order),
        'delivery_edit': delivery_edits[0].pk if delivery_edits else None,
        'delivery_edits': [
            {'id': de.pk, 'tanggal': de.tanggal.isoformat(), 'alasan': de.alasan, 'user': de.dokumen.user.username}
            for de in delivery_edits
        ],
        'lines': lines,
        'claims': [_claim_json(claim) for claim in _claims(work_order)],
        'can_cancel': state == PROSES_GUDANG,
        'can_checkout': state == PROSES_GUDANG,
        'can_print': state in (READY, IN_DELIVERY) or (state == CLOSED and is_loaded(work_order)),
        'can_load': state == READY,
        'can_agree': state == IN_DELIVERY,
        'can_delivery_edit': can_delivery_edit(work_order, state),
        'has_faktur': kind.code != 'KO' and is_handed_off(work_order) and bool(_faktur_lines(work_order)),
    }


# Cancel a claim ---------------------------------------------------------------------

def _cancel_plan(work_order, raw_entries):
    if is_checked_out(work_order):
        raise PostError('Work order sudah checkout. Batal reservasi tidak tersedia.', status=409)
    claims = {claim.pk: claim for claim in _claims(work_order, open_only=True)}
    entries, errors = _int_entries(raw_entries, key='id', minimum=1)
    rows = []
    for claim_id, qty in entries.items():
        claim = claims.get(claim_id)
        if claim is None:
            errors.append(field_error(f'{claim_id} bukan reservasi terbuka pada work order ini.', field='id'))
            continue
        if qty > claim.sisa_db:
            errors.append(field_error(f'{claim_id}: qty paling banyak {claim.sisa_db}.', field='qty'))
            continue
        rows.append({**_claim_json(claim), 'batal': qty, 'qty_sisa_baru': claim.sisa_db - qty})
    if not rows and not errors:
        errors.append(field_error('Isi qty pada minimal satu reservasi.'))
    return rows, errors


def preview_cancel(wo_id, raw_entries):
    work_order = load_work_order(wo_id)
    rows, errors = _cancel_plan(work_order, raw_entries)
    return {'rows': rows, 'errors': errors, 'can_post': not errors}


def post_cancel(wo_id, user, raw_entries):
    with transaction.atomic():
        work_order = load_work_order(wo_id, lock=True)
        barang_ids = [line.barang_id for line in _lines(work_order)]
        lock_barang(barang_ids)
        rows, errors = _cancel_plan(work_order, raw_entries)
        if errors:
            raise PostError('Batal reservasi tidak dapat disimpan.', errors=errors)
        touched = {row['barang'] for row in rows}
        candidates = pending_candidates(touched)
        created = []
        lines = {line.barang_id: line for line in _lines(work_order)}
        for row in rows:
            doc = ReferenceDocument.buat('RB', user)
            batal = ReservasiBatal.objects.create(dokumen=doc, stock_reservasi_id=row['id'], qty=row['batal'])
            created.append(batal.pk)
            line = lines[row['barang']]
            line.qty_diminta -= row['batal']
            line.save(update_fields=['qty_diminta'])
        touch(work_order.pk)
        retried = release_pending(candidates, user)
        return {'reservasi_batal': created, 'work_orders_created': retried}


# Checkout -----------------------------------------------------------------------

def _packing_lokasi(lokasi_id):
    lokasi_id = (lokasi_id or '').strip().upper()
    row = LokasiStock.objects.filter(pk=lokasi_id).first()
    if row is None or not row.aktif or row.tipe != LokasiStock.Tipe.PACKING:
        return None
    return row


def _latest_opname(barang_id, lokasi_id):
    opname = (
        StockOpname.objects.filter(barang_id=barang_id, lokasi_id=lokasi_id)
        .select_related('user')
        .order_by('-tanggal', '-pk')
        .first()
    )
    if opname is None:
        return None
    return {
        'id': opname.pk,
        'user': opname.user.username if opname.user else None,
        'tanggal': opname.tanggal.isoformat(),
        'qty_komputer': opname.qty_komputer,
        'qty_fisik': opname.qty_fisik,
    }


def _checkout_plan(work_order, lokasi_id, raw_entries):
    state = work_order_state(work_order)
    if is_checked_out(work_order):
        raise PostError('Checkout sudah diposting.', status=409)
    if state != PROSES_GUDANG:
        raise PostError('Work order sudah ditutup.', status=409)
    errors = []
    packing = _packing_lokasi(lokasi_id)
    if packing is None:
        errors.append(field_error(
            'Lokasi packing harus stock lokasi PACKING yang aktif.',
            field='lokasi',
        ))
    claims = _claims(work_order, open_only=True)
    by_id = {claim.pk: claim for claim in claims}
    entries, entry_errors = _int_entries(raw_entries, key='id', minimum=0)
    errors.extend(entry_errors)
    for claim_id in entries:
        if claim_id not in by_id:
            errors.append(field_error(f'{claim_id} bukan reservasi terbuka pada work order ini.', field='id'))
    rows = []
    for claim in claims:
        qty = entries.get(claim.pk)
        if qty is None:
            errors.append(field_error(f'{claim.pk}: qty wajib diisi.', field='qty'))
        elif qty > claim.sisa_db:
            errors.append(field_error(f'{claim.pk}: qty paling banyak {claim.sisa_db}.', field='qty'))
        found = qty if qty is not None and qty <= claim.sisa_db else None
        rows.append({
            **_claim_json(claim),
            'packing_qty': found,
            'missing': None if found is None else claim.sisa_db - found,
            'latest_opname': _latest_opname(claim.work_order_detail.barang_id, claim.lokasi_id),
        })
    return packing, claims, entries, rows, errors


def preview_checkout(wo_id, lokasi_id, raw_entries):
    work_order = load_work_order(wo_id)
    _, _, _, rows, errors = _checkout_plan(work_order, lokasi_id, raw_entries)
    return {'rows': rows, 'errors': errors, 'can_post': not errors}


def post_checkout(wo_id, user, lokasi_id, raw_entries):
    with transaction.atomic():
        work_order = load_work_order(wo_id, lock=True)
        lines = _lines(work_order)
        lock_barang([line.barang_id for line in lines])
        packing, claims, entries, rows, errors = _checkout_plan(work_order, lokasi_id, raw_entries)
        if errors:
            raise PostError('Checkout tidak dapat disimpan.', errors=errors, payload={'rows': rows})
        found_by_line = {}
        for claim in claims:
            barang_id = claim.work_order_detail.barang_id
            found = entries[claim.pk]
            missing = claim.sisa_db - found
            rp_doc = ReferenceDocument.buat('RP', user)
            ReservasiPacking.objects.create(dokumen=rp_doc, stock_reservasi=claim, lokasi=packing, qty=found)
            if found > 0:
                post_log(
                    barang_id=barang_id,
                    dari_id=claim.lokasi_id,
                    ke_id=packing.pk,
                    qty=found,
                    reference_doc=rp_doc,
                    user=user,
                )
            if missing > 0:
                rb_doc = ReferenceDocument.buat('RB', user)
                ReservasiBatal.objects.create(dokumen=rb_doc, stock_reservasi=claim, qty=missing)
                komputer = stock_qty(barang_id, claim.lokasi_id)
                fisik = komputer - missing
                StockOpname.objects.create(
                    barang_id=barang_id,
                    lokasi_id=claim.lokasi_id,
                    tanggal=timezone.localdate(),
                    qty_komputer=komputer,
                    qty_fisik=fisik,
                    user=user,
                    keterangan=f'Checkout {work_order.pk}, reservasi {claim.pk}',
                )
                # The missing qty is hilang, not gone: a BL (Barang Hilang) keeps it until it is found (kembali).
                write_off(
                    BarangLost,
                    barang_id=barang_id,
                    lokasi_id=claim.lokasi_id,
                    qty=missing,
                    user=user,
                    sumber=work_order.dokumen,
                    keterangan=f'Checkout {work_order.pk}, reservasi {claim.pk}',
                )
            found_by_line[claim.work_order_detail_id] = found_by_line.get(claim.work_order_detail_id, 0) + found
        for line in lines:
            line.qty_ketemu = found_by_line.get(line.pk, 0)
            line.save(update_fields=['qty_ketemu'])
        touch(work_order.pk)
        return {'state': work_order_state(work_order)}


# Surat jalan and load ----------------------------------------------------------

def print_data(wo_id):
    work_order = load_work_order(wo_id)
    state = work_order_state(work_order)
    if not (state in (READY, IN_DELIVERY) or (state == CLOSED and is_loaded(work_order))):
        raise PostError('Surat jalan tersedia setelah checkout dengan qty ditemukan.', status=409)
    kind, order = load_order(work_order.order_id)
    lines = _lines(work_order)
    data = {
        'order': order.pk,
        'type': kind.code,
        'work_order': work_order.pk,
        'tanggal_order': order.tanggal.isoformat(),
        'tanggal_cetak': timezone.localdate().isoformat(),
        'lines': [
            {'barang': line.barang_id, 'nama': line.barang.nama, 'satuan': line.barang.satuan, 'qty': line.qty_ketemu}
            for line in lines if line.qty_ketemu > 0
        ],
        'lines_tidak_ditemukan': [
            {'barang': line.barang_id, 'nama': line.barang.nama, 'satuan': line.barang.satuan, 'qty': 0}
            for line in lines if line.qty_ketemu == 0 and line.qty_diminta > 0
        ],
    }
    if kind.customer:
        lokasi = order.customer_lokasi
        data.update({
            'customer': lokasi.customer_id,
            'customer_nama': lokasi.customer.nama,
            'jenis_alamat': order.jenis_alamat,
            'alamat': resolve_address(kind, order),
            'nama_pic': lokasi.nama_pic,
            'no_hp': lokasi.no_hp,
        })
    else:
        data.update({
            'online_store': order.online_store_id,
            'online_store_name': order.online_store.name,
            'platform': order.online_store.platform,
        })
    return data


def _packings(work_order):
    return list(
        ReservasiPacking.objects.filter(stock_reservasi__work_order_detail__work_order=work_order, qty__gt=0)
        .select_related('stock_reservasi__work_order_detail')
        .order_by('pk')
    )


def preview_load(wo_id):
    work_order = load_work_order(wo_id)
    if work_order_state(work_order) != READY:
        raise PostError('Load hanya untuk work order yang siap kirim.', status=409)
    return {
        'lines': [
            {'barang': line.barang_id, 'nama': line.barang.nama, 'qty': line.qty_ketemu}
            for line in _lines(work_order) if line.qty_ketemu > 0
        ],
        'logs': [
            {
                'barang': packing.stock_reservasi.work_order_detail.barang_id,
                'dari': packing.lokasi_id,
                'ke': DLV01,
                'qty': packing.qty,
            }
            for packing in _packings(work_order)
        ],
    }


def post_load(wo_id, user):
    with transaction.atomic():
        work_order = load_work_order(wo_id, lock=True)
        lines = _lines(work_order)
        lock_barang([line.barang_id for line in lines])
        if is_loaded(work_order):
            raise PostError('Load sudah diposting.', status=409)
        if work_order_state(work_order) != READY:
            raise PostError('Load hanya untuk work order yang siap kirim.', status=409)
        require_lokasi(DLV01, LokasiStock.Tipe.DELIVERY)
        when = timezone.now()
        for packing in _packings(work_order):
            post_log(
                barang_id=packing.stock_reservasi.work_order_detail.barang_id,
                dari_id=packing.lokasi_id,
                ke_id=DLV01,
                qty=packing.qty,
                reference_doc=work_order.dokumen,
                user=user,
                when=when,
            )
        return {'state': work_order_state(work_order)}


# Agreement ------------------------------------------------------------------------

def _destination(kind, order):
    """(OUT01, the KO's KonsinyasiLokasi or None). Every delivered order leaves the gudang to OUT01."""
    konsinyasi = None
    if kind.code == 'KO':
        konsinyasi = konsinyasi_lokasi_for(order.customer_lokasi_id)
        if konsinyasi is None:
            raise PostError('Lokasi customer harus memiliki tepat satu konsinyasi lokasi yang aktif.')
    require_lokasi(OUT01, LokasiStock.Tipe.DELIVERY)
    return OUT01, konsinyasi


def _post_moves(moves, *, konsinyasi, reference, user, when, keterangan):
    """Apply planned moves. A move's ``konsinyasi`` qty (signed) also changes the KO's KonsinyasiStock."""
    for move in moves:
        if move['kind'] == RUSAK:
            write_off(
                BarangRusak,
                barang_id=move['barang'],
                lokasi_id=move['dari'],
                qty=move['qty'],
                user=user,
                sumber=reference,
                keterangan=keterangan,
                when=when,
            )
        else:
            post_log(
                barang_id=move['barang'],
                dari_id=move['dari'],
                ke_id=move['ke'],
                qty=move['qty'],
                reference_doc=reference,
                user=user,
                when=when,
            )
        if move.get('konsinyasi'):
            post_konsinyasi(
                barang_id=move['barang'],
                lokasi_id=konsinyasi.pk,
                qty=move['konsinyasi'],
                reference_doc=reference,
                user=user,
                when=when,
            )


def _penalty_users(work_order):
    from django.db.models import Q

    claims = work_order_claim_ids(work_order)
    short_batal = ReservasiBatal.objects.filter(
        stock_reservasi_id__in=claims,
        dokumen__dibuat__gte=_first_packing_time(work_order),
    ).select_related('dokumen__user', 'stock_reservasi__lokasi', 'stock_reservasi__work_order_detail')
    users = {
        'work_order': work_order.dokumen.user.username,
        'short_pack': [],
        'load': sorted({log.user.username for log in StockLog.objects.filter(
            Q(reference_doc_id=work_order.pk) & Q(ke_id=DLV01) & Q(qty__gt=0)
        ).select_related('user')}),
    }
    for batal in short_batal:
        barang_id = batal.stock_reservasi.work_order_detail.barang_id
        opname = (
            StockOpname.objects.filter(barang_id=barang_id, lokasi_id=batal.stock_reservasi.lokasi_id)
            .select_related('user')
            .order_by('-tanggal', '-pk')
            .first()
        )
        users['short_pack'].append({
            'barang': barang_id,
            'reservasi_batal_user': batal.dokumen.user.username,
            'stock_opname_user': opname.user.username if opname and opname.user else None,
        })
    return users


def work_order_claim_ids(work_order):
    from core.models import StockReservasi

    return list(StockReservasi.objects.filter(work_order_detail__work_order=work_order).values_list('pk', flat=True))


def _first_packing_time(work_order):
    first = (
        ReservasiPacking.objects.filter(stock_reservasi__work_order_detail__work_order=work_order)
        .order_by('dokumen__dibuat')
        .values_list('dokumen__dibuat', flat=True)
        .first()
    )
    return first or timezone.now()


def _agreement_plan(work_order, raw_entries, alasan, tanggal_text):
    if work_order_state(work_order) != IN_DELIVERY:
        if is_handed_off(work_order):
            raise PostError('Agreement sudah diposting.', status=409)
        raise PostError('Agreement hanya untuk work order yang sudah di-load.', status=409)
    kind, order = load_order(work_order.order_id)
    loaded = [line for line in _lines(work_order) if line.qty_ketemu > 0]
    by_barang = {line.barang_id: line for line in loaded}
    entries, errors = _int_entries(raw_entries, key='barang', minimum=0, field='qty_diterima')
    for barang_id in entries:
        if barang_id not in by_barang:
            errors.append(field_error(f'{barang_id} bukan baris yang di-load.', field='barang'))
    rows = []
    differs = False
    for line in loaded:
        diterima = entries.get(line.barang_id)
        if diterima is None:
            errors.append(field_error(f'{line.barang_id}: qty_diterima wajib diisi.', field='qty_diterima'))
        else:
            differs = differs or diterima != line.qty_ketemu
        rows.append({
            'barang': line.barang_id,
            'nama': line.barang.nama,
            'qty_ketemu': line.qty_ketemu,
            'qty_diterima': diterima,
        })
    tanggal = None
    if differs:
        if alasan not in CorrectionReason.values:
            errors.append(field_error('Pilih alasan SALAH_KIRIM atau BARANG_RUSAK.', field='alasan'))
        text = (tanggal_text or '').strip()
        if text:
            from .orders import parse_date

            tanggal, message = parse_date(text)
            if message:
                errors.append(field_error(message, field='tanggal'))
        else:
            tanggal = timezone.localdate()
    return kind, order, loaded, rows, differs, tanggal, errors


def _plan_moves(work_order, kind, order, loaded, rows, destination, walk, alasan=None, konsinyasi=None):
    """Planned moves for the agreement: returns (or rusak), extras, and exits.

    For a KO (``konsinyasi`` given) what reaches the customer also lands in KonsinyasiStock.
    """
    # Short units go back to the one gudang's lantai (settings.GUDANG_ID), also when
    # they were picked from a rak: putting them back on a rak is a Pindah barang.
    # With alasan Barang Rusak they leave the truck into a BarangRusak instead.
    picked_by_barang = {}
    for packing in (
        ReservasiPacking.objects.filter(stock_reservasi__work_order_detail__work_order=work_order, qty__gt=0)
        .select_related('stock_reservasi__work_order_detail')
        .order_by('pk')
    ):
        gudang_id = settings.GUDANG_ID
        barang_id = packing.stock_reservasi.work_order_detail.barang_id
        picked = picked_by_barang.setdefault(barang_id, {})
        picked[gudang_id] = picked.get(gudang_id, 0) + packing.qty
    moves = []
    errors = []
    for line, row in zip(loaded, rows):
        diterima = row['qty_diterima']
        if diterima is None:
            continue
        asli = line.qty_ketemu
        short = max(0, asli - diterima)
        extra = max(0, diterima - asli)
        from_truck = asli - short
        row.update({'short': short, 'extra': extra, 'from_truck': from_truck})
        remaining = short
        if short and alasan == CorrectionReason.BARANG_RUSAK:
            moves.append({'kind': RUSAK, 'barang': line.barang_id, 'dari': DLV01, 'ke': RUSAK, 'qty': short})
            remaining = 0
        for gudang_id, picked_qty in picked_by_barang.get(line.barang_id, {}).items():
            if remaining <= 0:
                break
            take = min(remaining, picked_qty)
            moves.append({'kind': 'RETURN', 'barang': line.barang_id, 'dari': gudang_id, 'ke': DLV01, 'qty': -take})
            remaining -= take
        if remaining > 0:
            errors.append(field_error(f'{line.barang_id}: qty kembali melebihi qty di truk.', field='qty_diterima'))
        if extra > 0:
            slices = take_slices(line.barang_id, extra, walk)
            if slices is None:
                errors.append(field_error(
                    f'{line.barang_id}: stock komputer tidak cukup untuk tambahan {extra}.',
                    field='qty_diterima',
                ))
            else:
                for lokasi_id, take in slices:
                    moves.append(_arrive({
                        'kind': 'EXTRA', 'barang': line.barang_id, 'dari': lokasi_id, 'ke': destination, 'qty': take,
                    }, konsinyasi))
        if from_truck > 0:
            moves.append(_arrive({
                'kind': 'EXIT', 'barang': line.barang_id, 'dari': DLV01, 'ke': destination, 'qty': from_truck,
            }, konsinyasi))
    return moves, errors


def _arrive(move, konsinyasi, qty=None):
    """Mark a move whose units reach (qty > 0) or leave (qty < 0) the KO's konsinyasi store."""
    if konsinyasi is not None:
        move['konsinyasi'] = move['qty'] if qty is None else qty
    return move


def preview_agreement(wo_id, raw_entries, alasan=None, tanggal=None):
    work_order = load_work_order(wo_id)
    kind, order, loaded, rows, differs, tanggal_value, errors = _agreement_plan(work_order, raw_entries, alasan, tanggal)
    moves = []
    konsinyasi = None
    try:
        destination, konsinyasi = _destination(kind, order)
    except PostError as exc:
        destination = None
        errors.append(field_error(exc.message))
    if destination:
        moves, move_errors = _plan_moves(
            work_order, kind, order, loaded, rows, destination, lokasi_available_stock(), alasan, konsinyasi,
        )
        errors.extend(move_errors)
    return {
        'rows': rows,
        'konsinyasi': konsinyasi.pk if konsinyasi else None,
        'delivery_edit': differs,
        'tanggal': tanggal_value.isoformat() if tanggal_value else None,
        'moves': moves,
        'penalty': _penalty_users(work_order),
        'errors': errors,
        'can_post': not errors,
    }


def post_agreement(wo_id, user, raw_entries, alasan=None, tanggal=None):
    with transaction.atomic():
        work_order = load_work_order(wo_id, lock=True)
        lines = _lines(work_order)
        lock_barang([line.barang_id for line in lines])
        kind, order, loaded, rows, differs, tanggal_value, errors = _agreement_plan(
            work_order, raw_entries, alasan, tanggal
        )
        if DeliveryEdit.objects.filter(order_id=work_order.order_id).exists():
            raise PostError('Delivery edit untuk work order ini sudah ada.', status=409)
        require_lokasi(DLV01, LokasiStock.Tipe.DELIVERY)
        destination, konsinyasi = _destination(kind, order)
        walk = lokasi_available_stock()
        moves, move_errors = _plan_moves(work_order, kind, order, loaded, rows, destination, walk, alasan, konsinyasi)
        errors.extend(move_errors)
        if errors:
            raise PostError('Agreement tidak dapat disimpan.', errors=errors, payload={'rows': rows})
        # Returns land on the lantai, so they can release PENDING orders. Rusak units do not.
        returned = {move['barang'] for move in moves if move['kind'] == 'RETURN'}
        candidates = pending_candidates(returned)
        reference = work_order.dokumen
        delivery_edit = None
        if differs:
            de_doc = ReferenceDocument.buat('DE', user)
            delivery_edit = DeliveryEdit.objects.create(
                dokumen=de_doc, order=order.dokumen, tanggal=tanggal_value, alasan=alasan
            )
            DeliveryEditDetail.objects.bulk_create([
                DeliveryEditDetail(
                    delivery_edit=delivery_edit,
                    barang_id=row['barang'],
                    qty_asli=row['qty_ketemu'],
                    qty_selisih=row['qty_diterima'] - row['qty_ketemu'],
                )
                for row in rows
            ])
            reference = de_doc
        _post_moves(
            moves, konsinyasi=konsinyasi, reference=reference, user=user, when=timezone.now(),
            keterangan=f'Agreement {work_order.pk}',
        )
        retried = release_pending(candidates, user)
        return {
            'work_orders_created': retried,
            'delivery_edit': delivery_edit.pk if delivery_edit else None,
            'faktur': kind.code != 'KO' and bool(_faktur_lines(work_order)),
        }


# Faktur ---------------------------------------------------------------------------

FAKTUR_COLUMNS = (
    'order_id', 'order_type', 'work_order_id', 'delivery_edit_id', 'tanggal', 'customer', 'customer_nama',
    'online_store', 'online_store_name', 'jenis_alamat', 'alamat', 'barang', 'nama', 'qty', 'msrp',
    'diskon', 'hrg_jual', 'diskon_nominal', 'nilai',
)


def _faktur_lines(work_order):
    """[(work_order_detail, qty_diterima)] with qty_diterima > 0, after the agreement."""
    if not is_handed_off(work_order):
        return []
    current = current_delivered(work_order)
    return [(line, current[line.barang_id]) for line in _lines(work_order) if current.get(line.barang_id, 0) > 0]


def faktur_csv(wo_id):
    """(filename, text) or None when there is no file."""
    work_order = load_work_order(wo_id)
    kind, order = load_order(work_order.order_id)
    if kind.code == 'KO':
        return None
    lines = _faktur_lines(work_order)
    if not lines:
        return None
    delivery_edit = _delivery_edits(work_order).last()
    if delivery_edit is not None:
        tanggal = delivery_edit.tanggal
    else:
        exit_log = (
            StockLog.objects.filter(reference_doc_id=work_order.pk, dari_id=DLV01).order_by('pk').first()
        )
        tanggal = timezone.localdate(exit_log.tanggal)
    order_lines = {line.barang_id: line for line in details_of(kind, order)}
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(FAKTUR_COLUMNS)
    for line, qty in lines:
        order_line = order_lines.get(line.barang_id)
        row = {name: '' for name in FAKTUR_COLUMNS}
        row.update({
            'order_id': order.pk,
            'order_type': kind.code,
            'work_order_id': work_order.pk,
            'delivery_edit_id': delivery_edit.pk if delivery_edit else '',
            'tanggal': tanggal.isoformat(),
            'barang': line.barang_id,
            'nama': line.barang.nama,
            'qty': qty,
            'alamat': resolve_address(kind, order),
        })
        if kind.customer:
            row.update({
                'customer': order.customer_lokasi.customer_id,
                'customer_nama': order.customer_lokasi.customer.nama,
                'jenis_alamat': order.jenis_alamat,
            })
        else:
            row.update({'online_store': order.online_store_id, 'online_store_name': order.online_store.name})
        if kind.code == 'SO' and order_line is not None:
            row['msrp'] = format(order_line.msrp, 'f')
            row['diskon'] = format(order_line.diskon, 'f')
            row['nilai'] = format(round_money(Decimal(qty) * order_line.msrp * (100 - order_line.diskon) / 100), 'f')
        if kind.code == 'OO' and order_line is not None:
            row['hrg_jual'] = format(order_line.hrg_jual, 'f')
            row['diskon_nominal'] = format(order_line.diskon_nominal, 'f')
            nilai = Decimal(qty) * order_line.hrg_jual - order_line.diskon_nominal * Decimal(qty) / Decimal(order_line.qty_diminta)
            row['nilai'] = format(round_money(nilai), 'f')
        writer.writerow([row[name] for name in FAKTUR_COLUMNS])
    return f'faktur-{order.pk}.csv', buffer.getvalue()


# Delivery edit after close ----------------------------------------------------------
#
# A closed order that reached the customer can be corrected any number of times.
# Each DE starts from the current delivered qty (after every earlier DE).
# Fewer units: they come back from the destination (OUT01) to the gudang floor for Salah Kirim,
# or into a Barang Rusak (BR) for Barang Rusak. For a KO they must still be in the
# KonsinyasiStock of its store, which goes down too.
# More units: taken from sellable stock along the reserve walk, as an agreement extra.


def _delivery_edits(work_order):
    return (
        DeliveryEdit.objects.filter(order_id=work_order.order_id)
        .select_related('dokumen', 'dokumen__user')
        .order_by('dokumen__dibuat', 'pk')
    )


def current_delivered(work_order):
    """{barang_id: qty the customer has now} for lines that were delivered."""
    current = {line.barang_id: line.qty_ketemu for line in _lines(work_order) if line.qty_ketemu > 0}
    for delivery_edit in _delivery_edits(work_order):
        for detail in delivery_edit.details.all():
            current[detail.barang_id] = detail.qty_final
    return current


def can_delivery_edit(work_order, state=None):
    state = state or work_order_state(work_order)
    return state == CLOSED and is_handed_off(work_order) and bool(current_delivered(work_order))


def _delivery_edit_plan(work_order, raw_entries, alasan, tanggal_text):
    if not can_delivery_edit(work_order):
        raise PostError('Delivery edit hanya untuk order yang sudah selesai dan pernah dikirim.', status=409)
    kind, order = load_order(work_order.order_id)
    current = current_delivered(work_order)
    names = {line.barang_id: line.barang.nama for line in _lines(work_order)}
    entries, errors = _int_entries(raw_entries, key='barang', minimum=0, field='qty_final')
    for barang_id in entries:
        if barang_id not in current:
            errors.append(field_error(f'{barang_id} bukan baris yang dikirim.', field='barang'))
    rows = []
    for barang_id, qty in current.items():
        final = entries.get(barang_id, qty)
        rows.append({
            'barang': barang_id,
            'nama': names.get(barang_id, ''),
            'qty_asli': qty,
            'qty_final': final,
            'qty_selisih': final - qty,
        })
    if not any(row['qty_selisih'] for row in rows):
        errors.append(field_error('Ubah paling sedikit satu qty.', field='qty_final'))
    if alasan not in CorrectionReason.values:
        errors.append(field_error('Pilih alasan SALAH_KIRIM atau BARANG_RUSAK.', field='alasan'))
    tanggal = timezone.localdate()
    text = (tanggal_text or '').strip()
    if text:
        from .orders import parse_date

        tanggal, message = parse_date(text)
        if message:
            errors.append(field_error(message, field='tanggal'))
    return kind, order, rows, tanggal, errors


def _delivery_edit_moves(kind, order, rows, alasan, walk):
    destination, konsinyasi = _destination(kind, order)
    # RUSAK is not a lokasi: the returned units become an open BarangRusak.
    back_to = settings.GUDANG_ID if alasan == CorrectionReason.SALAH_KIRIM else RUSAK
    moves, errors = [], []
    for row in rows:
        selisih = row['qty_selisih']
        if selisih < 0:
            if konsinyasi is not None:
                where, available = konsinyasi.pk, konsinyasi_qty(row['barang'], konsinyasi.pk)
            else:
                where, available = destination, stock_qty(row['barang'], destination)
            if available < -selisih:
                errors.append(field_error(
                    f"{row['barang']}: hanya {available} di {where} yang bisa dikembalikan.", field='qty_final',
                ))
                continue
            if back_to == RUSAK:
                # A BR on the DE takes the units off the destination.
                moves.append(_arrive({
                    'kind': RUSAK, 'barang': row['barang'], 'dari': destination, 'ke': RUSAK, 'qty': -selisih,
                }, konsinyasi, selisih))
            else:
                # Negative log on the DE: the destination loses the units, back_to gains them.
                moves.append(_arrive({
                    'kind': 'RETURN', 'barang': row['barang'], 'dari': back_to, 'ke': destination, 'qty': selisih,
                }, konsinyasi))
        elif selisih > 0:
            slices = take_slices(row['barang'], selisih, walk)
            if slices is None:
                errors.append(field_error(
                    f"{row['barang']}: stock komputer tidak cukup untuk tambahan {selisih}.", field='qty_final',
                ))
                continue
            for lokasi_id, take in slices:
                moves.append(_arrive({
                    'kind': 'EXTRA', 'barang': row['barang'], 'dari': lokasi_id, 'ke': destination, 'qty': take,
                }, konsinyasi))
    return destination, konsinyasi, back_to, moves, errors


def preview_delivery_edit(wo_id, raw_entries, alasan=None, tanggal=None):
    work_order = load_work_order(wo_id)
    kind, order, rows, tanggal_value, errors = _delivery_edit_plan(work_order, raw_entries, alasan, tanggal)
    destination, konsinyasi, back_to, moves, move_errors = _delivery_edit_moves(
        kind, order, rows, alasan, lokasi_available_stock(),
    )
    errors = errors + move_errors
    return {
        'rows': rows,
        'destination': destination,
        'konsinyasi': konsinyasi.pk if konsinyasi else None,
        'back_to': back_to,
        'moves': moves,
        'tanggal': tanggal_value.isoformat() if tanggal_value else None,
        'errors': errors,
        'can_post': not errors,
    }


def post_delivery_edit(wo_id, user, raw_entries, alasan=None, tanggal=None):
    with transaction.atomic():
        work_order = load_work_order(wo_id, lock=True)
        lock_barang([line.barang_id for line in _lines(work_order)])
        kind, order, rows, tanggal_value, errors = _delivery_edit_plan(work_order, raw_entries, alasan, tanggal)
        if alasan == CorrectionReason.SALAH_KIRIM:
            require_lokasi(settings.GUDANG_ID, LokasiStock.Tipe.LANTAI)
        walk = lokasi_available_stock()
        destination, konsinyasi, back_to, moves, move_errors = _delivery_edit_moves(kind, order, rows, alasan, walk)
        errors = errors + move_errors
        if errors:
            raise PostError('Delivery edit tidak dapat disimpan.', errors=errors)
        returned = {move['barang'] for move in moves if move['kind'] == 'RETURN' and back_to == settings.GUDANG_ID}
        candidates = pending_candidates(returned)
        doc = ReferenceDocument.buat('DE', user)
        delivery_edit = DeliveryEdit.objects.create(dokumen=doc, order=order.dokumen, tanggal=tanggal_value, alasan=alasan)
        DeliveryEditDetail.objects.bulk_create([
            DeliveryEditDetail(
                delivery_edit=delivery_edit,
                barang_id=row['barang'],
                qty_asli=row['qty_asli'],
                qty_selisih=row['qty_selisih'],
            )
            for row in rows
            if row['qty_selisih']
        ])
        _post_moves(
            moves, konsinyasi=konsinyasi, reference=doc, user=user, when=timezone.now(),
            keterangan=f'Delivery Edit {doc.pk}',
        )
        touch(work_order.pk)
        retried = release_pending(candidates, user)
        return {
            'delivery_edit': delivery_edit.pk,
            'work_orders_created': retried,
            'faktur': kind.code != 'KO' and bool(_faktur_lines(work_order)),
        }
