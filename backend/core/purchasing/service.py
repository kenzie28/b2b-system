"""Purchasing flow: purchase order, receipt (PB), receipt corrections (PE), putaway.

Map: map/processes/pembelian.md. Every post runs in one transaction. The purchase
order row is locked first, then the barang rows (see core.sales.stock.lock_barang),
so cancel, edit, receive, and correct on one order run one after the other, and
stock posts on one barang never interleave.

A correction (PE) may be posted any time after the receipt: a week or a month
later works the same way. It never rewrites the PO or the PB. The current
receipt is always derived from the PB plus every PE in order (current_receipt).
"""

import re
from collections import OrderedDict
from datetime import datetime
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from core.models import (
    Barang,
    BarangPindah,
    BarangSupplier,
    LokasiStock,
    PenerimaanBarang,
    PenerimaanBarangDetail,
    PenerimaanBarangEdit,
    PenerimaanBarangEditDetail,
    PurchaseOrder,
    PurchaseOrderDetail,
    ReferenceDocument,
    Stock,
    Supplier,
)
from core.models.base import CorrectionReason
from core.registration.parsing import MONEY_RE, as_text, field_error
from core.sales.stock import (
    OUT01,
    PostError,
    lock_barang,
    open_sisa_by_row,
    post_log,
    round_money,
)

from . import saran

MAX_LINES = 100
MONEY_LIMIT = Decimal('10000000000000')  # 13 digits before the decimal point
INT_RE = re.compile(r'\d+')
SIGNED_INT_RE = re.compile(r'-?\d+')
ZERO = Decimal('0.00')

# Lokasi whose stock is not ours any more. Left out of on-hand for the moving average.
NOT_ON_HAND = frozenset({OUT01})


# Small helpers ------------------------------------------------------------------

def _money(text):
    if MONEY_RE.fullmatch(text) is None:
        return None
    return Decimal(text).quantize(Decimal('0.01'))


MONEY_MESSAGE = 'Harus angka dari 0 dengan paling banyak 13 digit sebelum titik dan 2 digit sesudahnya.'


def _date(text):
    try:
        return datetime.strptime(text, '%Y-%m-%d').date()
    except ValueError:
        return None


def _doc_date(dokumen):
    return timezone.localtime(dokumen.dibuat).date()


def _new_document(code, user):
    try:
        return ReferenceDocument.buat(code, user)
    except ValueError as exc:
        raise PostError(str(exc)) from exc


def _raise_if(errors, message='Periksa isian yang ditandai.'):
    if errors:
        raise PostError(message, errors=errors)


def _rows(raw_lines, fields):
    """Non-blank line dicts with their submitted index."""
    if raw_lines is None:
        return []
    if not isinstance(raw_lines, list):
        raise PostError('Lines harus berupa daftar.')
    rows = []
    for index, raw in enumerate(raw_lines):
        raw = raw if isinstance(raw, dict) else {}
        values = {name: as_text(raw.get(name)) for name in fields}
        if any(values.values()):
            rows.append((index, values))
    if len(rows) > MAX_LINES:
        raise PostError(f'Paling banyak {MAX_LINES} baris.')
    return rows


def last_buy_price(supplier_id, barang):
    """Link price for this supplier when the link exists, else Barang.hrg_beli_terakhir."""
    link = BarangSupplier.objects.filter(barang_id=barang.pk, supplier_id=supplier_id).first()
    if link is not None:
        return link.hrg_beli_terakhir
    return barang.hrg_beli_terakhir


def scale(amount, qty, base_qty):
    """amount * qty / base_qty, half up to 2 decimals. Equal qty returns amount unchanged."""
    if qty == base_qty:
        return amount
    if base_qty == 0:
        return ZERO
    return round_money(Decimal(amount) * qty / base_qty)


def _lock_po(po_id):
    po = (
        PurchaseOrder.objects.select_for_update(of=('self',))
        .select_related('dokumen', 'supplier')
        .filter(pk=po_id)
        .first()
    )
    if po is None:
        raise PostError('Purchase order tidak ditemukan.', status=404)
    return po


def _penerimaan(po_id):
    return (
        PenerimaanBarang.objects.select_related('dokumen')
        .filter(purchase_order_id=po_id)
        .first()
    )


def po_status(po):
    if po.batal:
        return 'CANCELLED'
    if PenerimaanBarang.objects.filter(purchase_order_id=po.pk).exists():
        return 'RECEIVED'
    return 'OPEN'


# Purchase order -----------------------------------------------------------------

def _parse_po_lines(supplier_id, raw_lines, existing_barang=frozenset()):
    rows = _rows(raw_lines, ('barang', 'qty', 'dpp', 'ppn'))
    errors = []
    if not rows:
        errors.append(field_error('Purchase order harus punya paling sedikit satu baris.', field='lines'))
        return [], errors
    ids = {values['barang'] for _, values in rows}
    barang_by_id = Barang.objects.in_bulk(list(ids))
    seen = set()
    lines = []
    for index, values in rows:
        barang = barang_by_id.get(values['barang'])
        if barang is None:
            errors.append(field_error('Barang tidak dikenal.', index=index, field='barang'))
            continue
        if barang.pk in seen:
            errors.append(field_error('Barang yang sama hanya satu baris.', index=index, field='barang'))
            continue
        seen.add(barang.pk)
        if not barang.aktif and barang.pk not in existing_barang:
            errors.append(field_error('Barang tidak aktif.', index=index, field='barang'))
        qty = int(values['qty']) if INT_RE.fullmatch(values['qty']) else 0
        if qty < 1:
            errors.append(field_error('Qty harus bilangan bulat dari 1.', index=index, field='qty'))
            continue
        if values['dpp']:
            dpp = _money(values['dpp'])
            if dpp is None:
                errors.append(field_error(MONEY_MESSAGE, index=index, field='dpp'))
        else:
            dpp = round_money(last_buy_price(supplier_id, barang) * qty)
        ppn = _money(values['ppn']) if values['ppn'] else ZERO
        if ppn is None:
            errors.append(field_error(MONEY_MESSAGE, index=index, field='ppn'))
        if dpp is None or ppn is None:
            continue
        if dpp >= MONEY_LIMIT or ppn >= MONEY_LIMIT:
            errors.append(field_error(MONEY_MESSAGE, index=index, field='dpp'))
            continue
        lines.append({'barang': barang, 'qty': qty, 'dpp': dpp, 'ppn': ppn})
    if not errors:
        if sum(line['dpp'] for line in lines) >= MONEY_LIMIT or sum(line['ppn'] for line in lines) >= MONEY_LIMIT:
            errors.append(field_error('Total dpp atau ppn melewati batas uang.', field='lines'))
    return lines, errors


def _parse_tanggal(raw_header, errors):
    text = as_text((raw_header or {}).get('tanggal'))
    if not text:
        errors.append(field_error('Tanggal wajib diisi.', field='tanggal'))
        return None
    value = _date(text)
    if value is None:
        errors.append(field_error('Tanggal harus YYYY-MM-DD.', field='tanggal'))
    return value


def _write_po_lines(po, lines):
    PurchaseOrderDetail.objects.bulk_create([
        PurchaseOrderDetail(purchase_order=po, barang=line['barang'], qty=line['qty'], dpp=line['dpp'], ppn=line['ppn'])
        for line in lines
    ])


def create_po(raw_header, raw_lines, user):
    raw_header = raw_header if isinstance(raw_header, dict) else {}
    errors = []
    supplier_id = as_text(raw_header.get('supplier')).upper()
    supplier = Supplier.objects.filter(pk=supplier_id).first() if supplier_id else None
    if supplier is None:
        errors.append(field_error('Supplier wajib diisi dan terdaftar.', field='supplier'))
    elif not supplier.aktif:
        errors.append(field_error('Supplier tidak aktif.', field='supplier'))
    tanggal = _parse_tanggal(raw_header, errors)
    lines, line_errors = _parse_po_lines(supplier_id, raw_lines)
    errors.extend(line_errors)
    # Made from Saran Purchase Order: the saran ids this PO covers (purchasing/saran.py).
    saran_ids, saran_errors = saran.parse_ids(raw_header.get('saran'))
    errors.extend(saran_errors)
    _raise_if(errors)
    with transaction.atomic():
        dokumen = _new_document('PO', user)
        po = PurchaseOrder(
            dokumen=dokumen,
            supplier=supplier,
            tanggal=tanggal,
            dpp=sum(line['dpp'] for line in lines),
            ppn=sum(line['ppn'] for line in lines),
        )
        po.save()
        _write_po_lines(po, lines)
        saran.link(po, saran_ids)
    return po


def edit_po(po_id, raw_header, raw_lines, user):
    raw_header = raw_header if isinstance(raw_header, dict) else {}
    with transaction.atomic():
        po = _lock_po(po_id)
        _require_open(po)
        errors = []
        tanggal = _parse_tanggal(raw_header, errors)
        existing = set(po.details.values_list('barang_id', flat=True))
        lines, line_errors = _parse_po_lines(po.supplier_id, raw_lines, existing)
        errors.extend(line_errors)
        _raise_if(errors)
        po.details.all().delete()
        _write_po_lines(po, lines)
        po.tanggal = tanggal
        po.dpp = sum(line['dpp'] for line in lines)
        po.ppn = sum(line['ppn'] for line in lines)
        po.save()
        saran.unlink_removed(po)
    return po


def _require_open(po):
    if po.batal:
        raise PostError('Purchase order sudah dibatalkan.', status=409)
    if PenerimaanBarang.objects.filter(purchase_order_id=po.pk).exists():
        raise PostError('Purchase order sudah diterima.', status=409)


def cancel_po(po_id, user):
    with transaction.atomic():
        po = _lock_po(po_id)
        _require_open(po)
        po.batal = True
        po.save()
        saran.release_po(po)
    return po


# Current receipt ---------------------------------------------------------------

def _edits_in_order(po_id):
    return list(
        PenerimaanBarangEdit.objects.filter(purchase_order_id=po_id)
        .select_related('dokumen', 'dokumen__user')
        .prefetch_related('details')
        .order_by('dokumen__dibuat', 'dokumen_id')
    )


def _pb_state(pb):
    state = OrderedDict()
    if pb is None:
        return state
    for line in pb.details.order_by('barang_id'):
        state[line.barang_id] = {'pb_qty': line.qty, 'qty_now': line.qty, 'dpp_now': line.dpp, 'ppn_now': line.ppn}
    return state


def _apply_edit(state, edit):
    for line in edit.details.all():
        row = state.setdefault(line.barang_id, {'pb_qty': 0, 'qty_now': 0, 'dpp_now': ZERO, 'ppn_now': ZERO})
        row['qty_now'] += line.qty_delta
        row['dpp_now'] = line.dpp_terbaru
        row['ppn_now'] = line.ppn_terbaru


def current_receipt(po_id, pb=None, edits=None):
    """{barang_id: {pb_qty, qty_now, dpp_now, ppn_now}} from the PB plus every PE in order."""
    pb = _penerimaan(po_id) if pb is None else pb
    state = _pb_state(pb)
    for edit in _edits_in_order(po_id) if edits is None else edits:
        _apply_edit(state, edit)
    return state


def _totals(state):
    return (
        sum((row['dpp_now'] for row in state.values()), ZERO),
        sum((row['ppn_now'] for row in state.values()), ZERO),
    )


# On-hand, cost, supplier history ----------------------------------------------------

def _on_hand(barang_id):
    return (
        Stock.objects.filter(barang_id=barang_id).exclude(lokasi_id__in=NOT_ON_HAND)
        .aggregate(total=Sum('qty'))['total'] or 0
    )


def _introducing_pe_qty(barang_id, supplier_id):
    """Sum of qty_delta on PE lines that introduced this barang to a receipt of this supplier."""
    total = 0
    pe_lines = (
        PenerimaanBarangEditDetail.objects.filter(
            barang_id=barang_id,
            edit__purchase_order__supplier_id=supplier_id,
        )
        .select_related('edit', 'edit__dokumen')
        .order_by('edit__dokumen__dibuat', 'edit_id')
    )
    seen_po = set()
    on_pb = set(
        PenerimaanBarangDetail.objects.filter(
            barang_id=barang_id, penerimaan__purchase_order__supplier_id=supplier_id,
        ).values_list('penerimaan__purchase_order_id', flat=True)
    )
    for line in pe_lines:
        po_id = line.edit.purchase_order_id
        if po_id in on_pb or po_id in seen_po:
            continue
        seen_po.add(po_id)
        total += line.qty_delta
    return total


def _qty_posted(barang_id, supplier_id):
    pb_total = (
        PenerimaanBarangDetail.objects.filter(
            barang_id=barang_id, penerimaan__purchase_order__supplier_id=supplier_id,
        ).aggregate(total=Sum('qty'))['total'] or 0
    )
    return pb_total + _introducing_pe_qty(barang_id, supplier_id)


def _moving_average(average, on_hand, amount, qty, unit):
    if on_hand <= 0:
        return unit
    return round_money((Decimal(average) * on_hand + amount) / (on_hand + qty))


def _set_dates(row, first_field, last_field, when):
    setattr(row, last_field, when)
    first = getattr(row, first_field)
    if first is None or first > when:
        setattr(row, first_field, when)


def post_introducing_cost(barang, supplier_id, amount, qty, when):
    """Barang and BarangSupplier updates for a PB line, or a PE line that introduces a barang.

    Call before this line's stock increase and before its detail row exists.
    """
    unit = round_money(Decimal(amount) / qty)
    on_hand = _on_hand(barang.pk)
    _set_dates(barang, 'tanggal_pertama_datang', 'tanggal_terakhir_datang', when)
    barang.supplier_terakhir_id = supplier_id
    barang.hrg_beli_terakhir = unit
    barang.hrg_beli_rata_rata = _moving_average(barang.hrg_beli_rata_rata, on_hand, amount, qty, unit)
    barang.save(update_fields=[
        'tanggal_pertama_datang', 'tanggal_terakhir_datang', 'supplier_terakhir',
        'hrg_beli_terakhir', 'hrg_beli_rata_rata',
    ])
    link, _ = BarangSupplier.objects.select_for_update().get_or_create(barang_id=barang.pk, supplier_id=supplier_id)
    qty_posted = _qty_posted(barang.pk, supplier_id)
    link.hrg_beli_rata_rata = _moving_average(link.hrg_beli_rata_rata, qty_posted, amount, qty, unit)
    link.hrg_beli_terakhir = unit
    _set_dates(link, 'tanggal_pertama', 'tanggal_terakhir', when)
    link.save()


def post_existing_cost(barang, supplier_id, dpp_terbaru, qty_after, pb_date, introducing_unit):
    """Updates for a PE line on a barang already on this receipt. Average cost stays."""
    link = BarangSupplier.objects.select_for_update().filter(barang_id=barang.pk, supplier_id=supplier_id).first()
    if link is None:
        # Only rows from before this flow existed can lack the link.
        link = BarangSupplier(
            barang_id=barang.pk, supplier_id=supplier_id,
            tanggal_pertama=pb_date, tanggal_terakhir=pb_date,
            hrg_beli_terakhir=introducing_unit, hrg_beli_rata_rata=introducing_unit,
        )
    if qty_after > 0:
        unit = round_money(Decimal(dpp_terbaru) / qty_after)
        barang.hrg_beli_terakhir = unit
        barang.save(update_fields=['hrg_beli_terakhir'])
        link.hrg_beli_terakhir = unit
    link.save()


# Stock at the receiving gudang ------------------------------------------------------

def _increase(barang_id, lokasi_id, qty, when):
    row = Stock.objects.select_for_update().filter(barang_id=barang_id, lokasi_id=lokasi_id).first()
    if row is None:
        row = Stock(barang_id=barang_id, lokasi_id=lokasi_id, qty=0)
    row.qty += qty
    row.update_terakhir = when
    row.save()


def drawable_rows(barang_id, gudang_id):
    """[(lokasi_id, available)] for a correction: the gudang first, then every rak in id order.

    Every rak is a shelf of the one gudang. Available is Stock.qty minus open claims on that row.
    """
    rak_ids = list(
        LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK).order_by('pk').values_list('pk', flat=True)
    )
    order = [gudang_id, *rak_ids]
    qty = dict(
        Stock.objects.filter(barang_id=barang_id, lokasi_id__in=order).values_list('lokasi_id', 'qty')
    )
    sisa = open_sisa_by_row([barang_id])
    rows = []
    for lokasi_id in order:
        available = qty.get(lokasi_id, 0) - sisa.get((barang_id, lokasi_id), 0)
        if available > 0:
            rows.append((lokasi_id, available))
    return rows


def _decrease_for_correction(barang_id, gudang_id, qty, dokumen, user, when):
    """Remove qty from the gudang. Unclaimed qty on a rak is moved back to the gudang first.

    Each move from a rak is a StockLog (rak -> gudang) whose reference is the PE,
    so the trail shows where the corrected units were taken from.
    """
    rows = drawable_rows(barang_id, gudang_id)
    if sum(available for _, available in rows) < qty:
        raise PostError(
            f'Stock {barang_id} di gudang {gudang_id} dan rak tidak cukup untuk koreksi {qty}.',
            payload={'available': [{'lokasi': lokasi, 'available': available} for lokasi, available in rows]},
        )
    needed = qty
    for lokasi_id, available in rows:
        if needed <= 0:
            break
        take = min(available, needed)
        if lokasi_id != gudang_id:
            post_log(barang_id=barang_id, dari_id=lokasi_id, ke_id=gudang_id, qty=take, reference_doc=dokumen, user=user)
        needed -= take
    row = Stock.objects.select_for_update().get(barang_id=barang_id, lokasi_id=gudang_id)
    row.qty -= qty
    row.update_terakhir = when
    row.save()


def _release_pending(barang_ids):
    """Hook into the sales flow: release PENDING orders that this increase now covers."""
    from core.sales import reserve

    candidates = reserve.pending_candidates(barang_ids)

    def finish(user):
        if not candidates:
            return []
        try:
            with transaction.atomic():
                return reserve.release_pending(candidates, user)
        except PostError:
            return []

    return finish


# Receive (PB) --------------------------------------------------------------------

def the_gudang():
    """The one warehouse: LokasiStock settings.GUDANG_ID. Every receipt lands here.

    Its floor is the LANTAI row with that id. Raises PostError when that row is missing,
    inactive, or not LANTAI, so a post writes nothing instead of guessing another lokasi.
    """
    row = LokasiStock.objects.filter(pk=settings.GUDANG_ID).first()
    if row is None or not row.aktif or row.tipe != LokasiStock.Tipe.LANTAI:
        raise PostError(
            f'Gudang {settings.GUDANG_ID} harus terdaftar, aktif, dan bertipe LANTAI.',
            errors=[field_error(f'Gudang {settings.GUDANG_ID} tidak tersedia.', field='gudang')],
        )
    return row


def receive(po_id, raw, user):
    raw = raw if isinstance(raw, dict) else {}
    with transaction.atomic():
        po = _lock_po(po_id)
        _require_open(po)
        gudang = the_gudang()
        errors = []
        po_lines = {line.barang_id: line for line in po.details.select_related('barang')}
        rows = _rows(raw.get('lines'), ('barang', 'qty', 'dpp', 'ppn'))
        if not rows:
            errors.append(field_error('Penerimaan harus punya paling sedikit satu baris.', field='lines'))
        lines = []
        seen = set()
        for index, values in rows:
            po_line = po_lines.get(values['barang'])
            if po_line is None:
                errors.append(field_error('Barang tidak ada di purchase order.', index=index, field='barang'))
                continue
            if po_line.barang_id in seen:
                errors.append(field_error('Barang yang sama hanya satu baris.', index=index, field='barang'))
                continue
            seen.add(po_line.barang_id)
            qty = int(values['qty']) if INT_RE.fullmatch(values['qty']) else 0
            if qty < 1:
                errors.append(field_error('Qty harus bilangan bulat dari 1.', index=index, field='qty'))
                continue
            dpp = _money(values['dpp']) if values['dpp'] else scale(po_line.dpp, qty, po_line.qty)
            ppn = _money(values['ppn']) if values['ppn'] else scale(po_line.ppn, qty, po_line.qty)
            if dpp is None or dpp >= MONEY_LIMIT:
                errors.append(field_error(MONEY_MESSAGE, index=index, field='dpp'))
                continue
            if ppn is None or ppn >= MONEY_LIMIT:
                errors.append(field_error(MONEY_MESSAGE, index=index, field='ppn'))
                continue
            lines.append({'barang': po_line.barang, 'qty': qty, 'dpp': dpp, 'ppn': ppn})
        if lines and (
            sum(line['dpp'] for line in lines) >= MONEY_LIMIT or sum(line['ppn'] for line in lines) >= MONEY_LIMIT
        ):
            errors.append(field_error('Total dpp atau ppn melewati batas uang.', field='lines'))
        _raise_if(errors)

        barang_ids = [line['barang'].pk for line in lines]
        locked = lock_barang(barang_ids)
        finish_release = _release_pending(barang_ids)
        dokumen = _new_document('PB', user)
        when = _doc_date(dokumen)
        pb = PenerimaanBarang(
            dokumen=dokumen,
            purchase_order=po,
            dpp_final=sum(line['dpp'] for line in lines),
            ppn_final=sum(line['ppn'] for line in lines),
        )
        pb.save()
        ReferenceDocument.objects.filter(pk=dokumen.pk).update(update_terakhir=dokumen.dibuat)
        saran.fulfil(po)
        for line in lines:
            barang = locked[line['barang'].pk]
            post_introducing_cost(barang, po.supplier_id, line['dpp'], line['qty'], when)
            _increase(barang.pk, gudang.pk, line['qty'], when)
        PenerimaanBarangDetail.objects.bulk_create([
            PenerimaanBarangDetail(penerimaan=pb, barang_id=line['barang'].pk, qty=line['qty'], dpp=line['dpp'], ppn=line['ppn'])
            for line in lines
        ])
        released = finish_release(user)
    return pb, released


# Correct the receipt (PE) ---------------------------------------------------------

def correct(po_id, raw, user):
    """Post one PE. Allowed any time after the PB, however long after."""
    raw = raw if isinstance(raw, dict) else {}
    with transaction.atomic():
        po = _lock_po(po_id)
        if po.batal:
            raise PostError('Purchase order sudah dibatalkan.', status=409)
        pb = _penerimaan(po.pk)
        if pb is None:
            raise PostError('Purchase order belum diterima. Koreksi hanya untuk order yang sudah diterima.', status=409)
        gudang = the_gudang()
        errors = []
        keterangan = as_text(raw.get('keterangan')).upper()
        if keterangan not in CorrectionReason.values:
            errors.append(field_error('Pilih Salah Kirim atau Barang Rusak.', field='keterangan'))
        pb_date = _doc_date(pb.dokumen)
        today = timezone.localdate()
        tanggal_text = as_text(raw.get('tanggal_edit'))
        tanggal_edit = _date(tanggal_text) if tanggal_text else today
        if tanggal_edit is None or tanggal_edit < pb_date or tanggal_edit > today:
            errors.append(field_error(
                f'Tanggal edit harus dari {pb_date.isoformat()} sampai {today.isoformat()}.', field='tanggal_edit',
            ))

        edits = _edits_in_order(po.pk)
        state = current_receipt(po.pk, pb, edits)
        rows = _rows(raw.get('lines'), ('barang', 'qty_delta', 'dpp_terbaru', 'ppn_terbaru'))
        if not rows:
            errors.append(field_error('Koreksi harus punya paling sedikit satu baris.', field='lines'))
        barang_by_id = Barang.objects.in_bulk([values['barang'] for _, values in rows])
        lines = []
        seen = set()
        for index, values in rows:
            barang = barang_by_id.get(values['barang'])
            if barang is None:
                errors.append(field_error('Barang tidak dikenal.', index=index, field='barang'))
                continue
            if barang.pk in seen:
                errors.append(field_error('Barang yang sama hanya satu baris.', index=index, field='barang'))
                continue
            seen.add(barang.pk)
            if SIGNED_INT_RE.fullmatch(values['qty_delta'] or '0') is None:
                errors.append(field_error('Qty delta harus bilangan bulat.', index=index, field='qty_delta'))
                continue
            delta = int(values['qty_delta'] or '0')
            current = state.get(barang.pk)
            on_receipt = current is not None
            if keterangan == CorrectionReason.BARANG_RUSAK:
                if not on_receipt:
                    errors.append(field_error('Barang Rusak hanya untuk barang yang sudah diterima.', index=index, field='barang'))
                    continue
                if delta > 0:
                    errors.append(field_error('Barang Rusak: qty delta 0 atau negatif.', index=index, field='qty_delta'))
                    continue
            if not on_receipt and delta <= 0:
                errors.append(field_error('Barang baru di penerimaan ini harus qty delta positif.', index=index, field='qty_delta'))
                continue
            qty_before = current['qty_now'] if on_receipt else 0
            qty_after = qty_before + delta
            if qty_after < 0:
                errors.append(field_error(
                    f'Qty hasil tidak boleh di bawah 0 (sekarang {qty_before}).', index=index, field='qty_delta',
                ))
                continue
            suggest_dpp, suggest_ppn = suggest_correction(po.supplier_id, barang, current, delta)
            dpp = _money(values['dpp_terbaru']) if values['dpp_terbaru'] else suggest_dpp
            ppn = _money(values['ppn_terbaru']) if values['ppn_terbaru'] else suggest_ppn
            if dpp is None or dpp >= MONEY_LIMIT:
                errors.append(field_error(MONEY_MESSAGE, index=index, field='dpp_terbaru'))
                continue
            if ppn is None or ppn >= MONEY_LIMIT:
                errors.append(field_error(MONEY_MESSAGE, index=index, field='ppn_terbaru'))
                continue
            lines.append({
                'barang': barang, 'delta': delta, 'dpp': dpp, 'ppn': ppn,
                'on_receipt': on_receipt, 'qty_before': qty_before, 'qty_after': qty_after,
            })
        _raise_if(errors)

        barang_ids = [line['barang'].pk for line in lines]
        locked = lock_barang(barang_ids)
        increases = [line['barang'].pk for line in lines if line['delta'] > 0]
        finish_release = _release_pending(increases)
        dokumen = _new_document('PE', user)
        when = _doc_date(dokumen)
        edit = PenerimaanBarangEdit(
            dokumen=dokumen, purchase_order=po, tanggal_edit=tanggal_edit, keterangan=keterangan,
        )
        edit.save()
        ReferenceDocument.objects.filter(pk=dokumen.pk).update(update_terakhir=dokumen.dibuat)
        pb_units = {line.barang_id: line for line in pb.details.all()}
        for line in lines:
            barang = locked[line['barang'].pk]
            if line['on_receipt']:
                pb_line = pb_units.get(barang.pk)
                introducing_unit = round_money(pb_line.dpp / pb_line.qty) if pb_line else ZERO
                post_existing_cost(barang, po.supplier_id, line['dpp'], line['qty_after'], pb_date, introducing_unit)
            else:
                post_introducing_cost(barang, po.supplier_id, line['dpp'], line['delta'], when)
            if line['delta'] > 0:
                _increase(barang.pk, gudang.pk, line['delta'], when)
            elif line['delta'] < 0:
                _decrease_for_correction(barang.pk, gudang.pk, -line['delta'], dokumen, user, when)
        PenerimaanBarangEditDetail.objects.bulk_create([
            PenerimaanBarangEditDetail(
                edit=edit, barang_id=line['barang'].pk, qty_delta=line['delta'],
                dpp_terbaru=line['dpp'], ppn_terbaru=line['ppn'],
            )
            for line in lines
        ])
        saran.remake_after_edit(po, edit, [(line['barang'].pk, line['qty_before'], line['qty_after']) for line in lines])
        released = finish_release(user)
    return edit, released


def suggest_correction(supplier_id, barang, current, delta):
    """Suggested (dpp_terbaru, ppn_terbaru) for one correction line."""
    if current is None:
        return round_money(last_buy_price(supplier_id, barang) * delta), ZERO
    qty_after = current['qty_now'] + delta
    if qty_after <= 0:
        return ZERO, ZERO
    return (
        scale(current['dpp_now'], qty_after, current['qty_now']),
        scale(current['ppn_now'], qty_after, current['qty_now']),
    )


# Putaway (BP) -------------------------------------------------------------------

def putaway(raw, user):
    """Move qty from the one gudang onto a rak."""
    raw = raw if isinstance(raw, dict) else {}
    gudang = the_gudang()
    errors = []
    rak_id = as_text(raw.get('rak')).upper()
    rak = LokasiStock.objects.filter(pk=rak_id).first() if rak_id else None
    if rak is None or not rak.aktif or rak.tipe != LokasiStock.Tipe.RAK:
        errors.append(field_error('Pilih rak yang aktif.', field='rak'))
    barang = Barang.objects.filter(pk=as_text(raw.get('barang'))).first()
    if barang is None:
        errors.append(field_error('Barang tidak dikenal.', field='barang'))
    qty_text = as_text(raw.get('qty'))
    qty = int(qty_text) if INT_RE.fullmatch(qty_text) else 0
    if qty < 1:
        errors.append(field_error('Qty harus bilangan bulat dari 1.', field='qty'))
    _raise_if(errors)
    with transaction.atomic():
        lock_barang([barang.pk])
        on_row = Stock.objects.filter(barang_id=barang.pk, lokasi_id=gudang.pk).values_list('qty', flat=True).first() or 0
        available = on_row - open_sisa_by_row([barang.pk]).get((barang.pk, gudang.pk), 0)
        if qty > available:
            raise PostError(
                f'Tersedia di {gudang.pk} hanya {max(available, 0)}.',
                errors=[field_error(f'Tersedia {max(available, 0)}.', field='qty')],
            )
        dokumen = _new_document('BP', user)
        move = BarangPindah(dokumen=dokumen, barang=barang, dari=gudang, ke=rak, qty=qty)
        move.save()
        post_log(barang_id=barang.pk, dari_id=gudang.pk, ke_id=rak.pk, qty=qty, reference_doc=dokumen, user=user)
    return move


# Serialization -------------------------------------------------------------------

def _m(value):
    return format(value, 'f') if value is not None else None


def serialize_po(po, *, detail=False):
    data = {
        'id': po.pk,
        'supplier': po.supplier_id,
        'supplier_nama': po.supplier.nama,
        'supplier_aktif': po.supplier.aktif,
        'termin_hari': po.supplier.termin_hari,
        'tanggal': po.tanggal.isoformat(),
        'dpp': _m(po.dpp),
        'ppn': _m(po.ppn),
        'status': po_status(po),
        'user': po.dokumen.user.username,
        'dibuat': po.dokumen.dibuat.isoformat(),
        'update_terakhir': po.dokumen.update_terakhir.isoformat(),
    }
    if not detail:
        return data
    data['saran'] = saran.for_po(po)
    po_lines = list(po.details.select_related('barang').order_by('barang_id'))
    data['lines'] = [
        {
            'barang': line.barang_id, 'nama': line.barang.nama, 'barcode': line.barang.barcode or '',
            'satuan': line.barang.satuan, 'aktif': line.barang.aktif,
            'qty': line.qty, 'dpp': _m(line.dpp), 'ppn': _m(line.ppn),
        }
        for line in po_lines
    ]
    pb = _penerimaan(po.pk)
    data['penerimaan'] = None
    data['edits'] = []
    data['receipt'] = []
    if pb is None:
        return data
    edits = _edits_in_order(po.pk)
    data['penerimaan'] = {
        'id': pb.pk,
        'tanggal': _doc_date(pb.dokumen).isoformat(),
        'user': pb.dokumen.user.username,
        'gudang': settings.GUDANG_ID,
        'dpp_final': _m(pb.dpp_final),
        'ppn_final': _m(pb.ppn_final),
    }
    state = _pb_state(pb)
    po_qty = {line.barang_id: line.qty for line in po_lines}
    for edit in edits:
        before = _totals(state)
        _apply_edit(state, edit)
        after = _totals(state)
        data['edits'].append({
            'id': edit.pk,
            'tanggal_edit': edit.tanggal_edit.isoformat(),
            'tanggal_dokumen': _doc_date(edit.dokumen).isoformat(),
            'keterangan': edit.keterangan,
            'user': edit.dokumen.user.username,
            # Change to the receipt totals this correction made. This is what accounting books.
            'dpp_selisih': _m(after[0] - before[0]),
            'ppn_selisih': _m(after[1] - before[1]),
            'lines': [
                {
                    'barang': line.barang_id, 'qty_delta': line.qty_delta,
                    'dpp_terbaru': _m(line.dpp_terbaru), 'ppn_terbaru': _m(line.ppn_terbaru),
                }
                for line in sorted(edit.details.all(), key=lambda item: item.barang_id)
            ],
        })
    names = dict(Barang.objects.filter(pk__in=list(state)).values_list('pk', 'nama'))
    data['receipt'] = [
        {
            'barang': barang_id, 'nama': names.get(barang_id, ''),
            'po_qty': po_qty.get(barang_id, 0), 'pb_qty': row['pb_qty'], 'qty_now': row['qty_now'],
            'dpp_now': _m(row['dpp_now']), 'ppn_now': _m(row['ppn_now']),
        }
        for barang_id, row in state.items()
    ]
    totals = _totals(state)
    data['penerimaan']['dpp_now'] = _m(totals[0])
    data['penerimaan']['ppn_now'] = _m(totals[1])
    return data


def load_po(po_id):
    po = PurchaseOrder.objects.select_related('dokumen', 'dokumen__user', 'supplier').filter(pk=po_id).first()
    if po is None:
        raise PostError('Purchase order tidak ditemukan.', status=404)
    return po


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

