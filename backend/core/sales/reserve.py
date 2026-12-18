"""Allocation of an outbound order, PENDING orders and their release, and the work order with its claims.

Every order is decided once (map/objects/outbound/order-ditolak.md):
- at CSV confirm, or
- when a PENDING order is released because stock went up.

Step 1: an SO / KO / TO with min_qty_ditunggu where some line has computer stock below its
min_qty_diminta is PENDING: nothing is allocated, rejected or claimed.
Step 2: otherwise each line gets qty_komputer (the computer stock now) and
qty_alokasi = min(qty_komputer, qty_diminta), or 0 when the line is rejected. Every shortfall
is an OrderDitolakDetail, and the allocated qty is claimed on the order's work order in the
same transaction. Once allocated, every work-order line has qty_order == qty_alokasi.

Decided again (map/processes/opname.md): when an opname count finds less on a rak than the
open claims there hold, the newest of those orders is decided again as if it had just come
in (``cover_opname_shortfall``). It keeps one OrderDitolak, which only grows: a line never
gets more than its earlier decision gave it. Its work order is revised, or deleted when the
order turns PENDING (owner, 2026-12-17).

Reserve stock (map/processes/pending-reserve.md): the admin can hold the stock that is free
now for a PENDING order. The claims are held on the order and barang, with no work order: the
work order is created only at allocation, so its number and date mark when the work started
(owner, 2026-12-13). Allocation moves the held claims onto the new work order's lines. The
order's own held claims count as its computer stock at allocation.
"""

from collections import defaultdict

from django.db import transaction
from django.utils import timezone

from core.errors import PostError
from core.models import (
    OrderDitolak,
    OrderDitolakDetail,
    ReferenceDocument,
    StockReservasi,
    WorkOrder,
    WorkOrderDetail,
)
from core.stock import (
    claims_with_sisa,
    computer_stock,
    konsinyasi_lokasi_for,
    lock_barang,
    lokasi_available_stock,
    open_claims,
    stock_qty,
    take_slices,
)

from .orders import KINDS, details_of, load_order, touch, work_order_for
from .state import pre_work_order_state

STOCK_KOSONG = OrderDitolakDetail.Alasan.STOCK_KOSONG
DI_BAWAH_MIN_QTY = OrderDitolakDetail.Alasan.DI_BAWAH_MIN_QTY
STOCK_KURANG = OrderDitolakDetail.Alasan.STOCK_KURANG


# The rule ---------------------------------------------------------------------------
#
# On plain values, so the CSV preview (dicts) and the allocation (model rows) share it.

def waits(customer, min_qty_ditunggu, lines):
    """Step 1. ``lines`` is [(min_qty_diminta, qty_komputer)]. True: the order is PENDING."""
    if not customer or not min_qty_ditunggu:
        return False
    return any(komputer < min_qty for min_qty, komputer in lines)


def line_allocation(customer, qty_diminta, min_qty_diminta, qty_komputer):
    """Step 2 for one line: (qty_alokasi, alasan or None)."""
    if qty_komputer <= 0:
        return 0, STOCK_KOSONG
    if customer and qty_komputer < min_qty_diminta:
        return 0, DI_BAWAH_MIN_QTY
    alokasi = min(qty_komputer, qty_diminta)
    return alokasi, (STOCK_KURANG if alokasi < qty_diminta else None)


def _min_of(kind, line):
    return line.min_qty_diminta if kind.customer else 0


def is_pending_now(kind, order, lines, stock):
    return waits(
        kind.customer,
        kind.customer and order.min_qty_ditunggu,
        [(_min_of(kind, line), stock.get(line.barang_id, 0)) for line in lines],
    )


# Claims ---------------------------------------------------------------------------

def held_claims(order_id):
    """Open claims Reserve stock holds for a PENDING order: no work-order line yet."""
    return claims_with_sisa().filter(order_id=order_id, work_order_detail__isnull=True, sisa_db__gt=0)


def held_by_barang(order_id):
    """{barang_id: open qty_sisa} the order holds before allocation."""
    result = defaultdict(int)
    for barang_id, sisa in held_claims(order_id).values_list('barang_id', 'sisa_db'):
        result[barang_id] += sisa
    return dict(result)


def _claim(order_id, barang_id, lokasi_id, qty):
    """Claim ``qty`` of a barang on ``lokasi_id`` for an order, with no work-order line yet.

    An order has at most one reservasi per barang and lokasi. A top-up on a lokasi it already
    claims raises that reservasi's qty_reservasi; this happens only before the order is
    allocated or right at allocation, so nothing of it is dipakai or dibatal yet.
    """
    existing = (
        StockReservasi.objects.select_for_update()
        .filter(order_id=order_id, barang_id=barang_id, lokasi_id=lokasi_id)
        .first()
    )
    if existing is None:
        StockReservasi.objects.create(
            order_id=order_id, barang_id=barang_id, lokasi_id=lokasi_id, qty_reservasi=qty,
        )
        return
    if existing.work_order_detail_id is not None or existing.qty_dipakai or existing.qty_dibatal:
        raise PostError(f'Reservasi {existing.pk} sudah ditutup.', status=409)
    existing.qty_reservasi += qty
    existing.save(update_fields=['qty_reservasi'])


def _claim_for(order_id, qty_by_barang, walk):
    """Claim each {barang_id: qty} for an order, from the lokasi in ``walk`` order."""
    for barang_id in sorted(qty_by_barang):
        qty = qty_by_barang[barang_id]
        if qty <= 0:
            continue
        slices = take_slices(barang_id, qty, walk)
        if slices is None:
            raise PostError(f'Stock {barang_id} tidak cukup untuk reservasi.', status=409)
        for lokasi_id, take in slices:
            _claim(order_id, barang_id, lokasi_id, take)


def create_work_order(order_doc, promised_by_barang, user, walk=None):
    """The order's work order at allocation: one line per promised barang with qty_order = the
    promised qty. Claims what the order does not hold yet, then moves every held claim onto
    the lines. Caller holds the barang locks."""
    walk = lokasi_available_stock() if walk is None else walk
    held = held_by_barang(order_doc.pk)
    for barang_id, qty_held in held.items():
        if promised_by_barang.get(barang_id, 0) < qty_held:
            raise PostError(f'Alokasi {barang_id} lebih kecil dari stock yang ditahan.', status=409)
    _claim_for(order_doc.pk, {b: qty - held.get(b, 0) for b, qty in promised_by_barang.items()}, walk)
    work_order = WorkOrder.objects.create(
        dokumen=ReferenceDocument.buat('WO', user), order=order_doc, tanggal=timezone.localdate(),
    )
    for barang_id in sorted(promised_by_barang):
        detail = WorkOrderDetail.objects.create(
            work_order=work_order, barang_id=barang_id, qty_order=promised_by_barang[barang_id], qty_ketemu=0,
        )
        _attach_claims(order_doc.pk, detail)
    return work_order


def _attach_claims(order_id, detail):
    StockReservasi.objects.filter(
        order_id=order_id, barang_id=detail.barang_id, work_order_detail__isnull=True,
    ).update(work_order_detail=detail)


def delete_work_order(work_order):
    """Delete a work order nobody has picked, with its lines and its document. Its claims must be gone."""
    dokumen = work_order.dokumen
    work_order.details.all().delete()
    work_order.delete()
    dokumen.delete()


def revise_work_order(work_order, order_id, promised_by_barang, walk):
    """An opname reprocess: the order's work order follows its new allocation.

    The caller released the order's open claims. Each line's qty_order becomes the promised
    qty; a line at 0 is dropped; with no line left the work order is deleted (returns None).
    """
    _claim_for(order_id, promised_by_barang, walk)
    details = {detail.barang_id: detail for detail in work_order.details.all()}
    for barang_id, detail in details.items():
        qty = promised_by_barang.get(barang_id, 0)
        if qty <= 0:
            detail.delete()
        elif qty != detail.qty_order:
            detail.qty_order = qty
            detail.save(update_fields=['qty_order'])
    for barang_id in sorted(promised_by_barang):
        detail = details.get(barang_id)
        if detail is None:
            detail = WorkOrderDetail.objects.create(
                work_order=work_order, barang_id=barang_id, qty_order=promised_by_barang[barang_id], qty_ketemu=0,
            )
        _attach_claims(order_id, detail)
    if not promised_by_barang:
        delete_work_order(work_order)
        return None
    return work_order


def check_work_order(lines, work_order):
    """Once allocated: every WO line has qty_order == qty_alokasi, and every allocated line has a WO line."""
    expected = {line.barang_id: line.qty_alokasi for line in lines if line.qty_alokasi}
    actual = {} if work_order is None else dict(work_order.details.values_list('barang_id', 'qty_order'))
    if actual != expected:
        raise PostError('Work order tidak sama dengan alokasi order.', status=409)


# Allocation -------------------------------------------------------------------------

def _od_line(kind, line, alasan):
    return {
        'barang_id': line.barang_id,
        'qty_diminta': line.qty_diminta,
        'min_qty_diminta': line.min_qty_diminta if kind.customer else None,
        'qty_komputer': line.qty_komputer,
        'qty_alokasi': line.qty_alokasi,
        'qty_ditolak': line.qty_diminta - line.qty_alokasi,
        'alasan': alasan,
    }


def _write_order_ditolak(kind, order, order_ditolak, refused, grown, user):
    """Write the order's one OrderDitolak: new, or the existing one modified (owner, 2026-12-17).

    ``grown`` is [(line, alasan)] for each line refusing more than before. A line refused for
    the first time is added to the OD with a new saran; a line already on it takes the new
    decision's snapshot, and its saran grows by the extra refused qty.
    """
    from core.purchasing import saran

    if order_ditolak is None:
        order_ditolak = OrderDitolak.objects.create(
            dokumen=ReferenceDocument.buat('OD', user), order=order.dokumen, tanggal=timezone.localdate(),
        )
        OrderDitolakDetail.objects.bulk_create([
            OrderDitolakDetail(order_ditolak=order_ditolak, **_od_line(kind, line, alasan)) for line, alasan in grown
        ])
        # Every OD line is also a suggestion to buy (Saran Purchase Order).
        saran.create_for(order_ditolak)
        return order_ditolak
    order_ditolak.tanggal = timezone.localdate()
    order_ditolak.save(update_fields=['tanggal'])
    added = []
    for line, alasan in grown:
        values = _od_line(kind, line, alasan)
        earlier = refused.get(line.barang_id)
        if earlier is None:
            added.append(OrderDitolakDetail.objects.create(order_ditolak=order_ditolak, **values))
            continue
        extra = values['qty_ditolak'] - earlier.qty_ditolak
        for field in ('qty_komputer', 'qty_alokasi', 'qty_ditolak', 'alasan'):
            setattr(earlier, field, values[field])
        earlier.save(update_fields=['qty_komputer', 'qty_alokasi', 'qty_ditolak', 'alasan'])
        saran.grow(earlier, extra)
    saran.create_for(order_ditolak, added)
    return order_ditolak


def allocate(kind, order, lines, stock, user, walk):
    """Step 2: write the snapshot on every line, the OrderDitolak, and the work order with its claims.

    The caller holds the barang locks and read ``stock`` under them; for an order that holds
    stock, ``stock`` already counts its own held claims (own_stock). An order that holds stock
    gets its work order now, with the held claims on it, and claims only the rest. Returns
    {'work_order': id or None, 'order_ditolak': id or None}.

    An order decided before (an opname reprocess, or a PENDING order it sent back and a later
    increase releases) keeps its one OrderDitolak: a line gets at most qty_diminta minus what
    its OD line already refuses (once refused, always refused), and the OD is modified, never
    a second one written. An order that still has its work order (an opname reprocess, which
    released the claims) gets that work order revised.
    """
    order_ditolak = OrderDitolak.objects.select_for_update().filter(order_id=order.pk).first()
    refused = {} if order_ditolak is None else {row.barang_id: row for row in order_ditolak.details.all()}
    grown = []
    promised = {}
    for line in lines:
        komputer = max(stock.get(line.barang_id, 0), 0)
        alokasi, alasan = line_allocation(kind.customer, line.qty_diminta, _min_of(kind, line), komputer)
        earlier = refused.get(line.barang_id)
        cap = line.qty_diminta - (earlier.qty_ditolak if earlier else 0)
        alokasi = min(alokasi, cap)
        line.qty_komputer = komputer
        line.qty_alokasi = alokasi
        if alokasi > 0:
            promised[line.barang_id] = alokasi
        if alokasi < cap:  # then alasan is set: alokasi is below qty_diminta
            grown.append((line, alasan))
    kind.detail_model.objects.bulk_update(lines, ['qty_komputer', 'qty_alokasi'])

    if grown:
        order_ditolak = _write_order_ditolak(kind, order, order_ditolak, refused, grown, user)

    # The work order is made now, never earlier: an order that held stock gets it here too,
    # and its held claims move onto it. An order decided again keeps its work order, revised.
    work_order = work_order_for(order.pk)
    if work_order is not None:
        work_order = revise_work_order(work_order, order.pk, promised, walk)
    elif promised:
        work_order = create_work_order(order.dokumen, promised, user, walk)
    check_work_order(lines, work_order)
    return {
        'work_order': work_order.pk if work_order else None,
        'order_ditolak': order_ditolak.pk if order_ditolak else None,
    }


def place_order(kind, order, user, walk):
    """A freshly inserted order: PENDING, or allocated now. The caller holds the barang locks.

    Returns {'pending': bool, 'work_order': ..., 'order_ditolak': ...}.
    """
    lines = details_of(kind, order)
    stock = computer_stock([line.barang_id for line in lines], walk)
    if is_pending_now(kind, order, lines, stock):
        return {'pending': True, 'work_order': None, 'order_ditolak': None}
    return {'pending': False, **allocate(kind, order, lines, stock, user, walk)}


def own_stock(order, barang_ids, walk):
    """{barang_id: computer stock for this order}: the free computer stock (not below 0) plus
    the order's own open held claims on that barang (Reserve stock)."""
    free = computer_stock(barang_ids, walk)
    held = held_by_barang(order.pk)
    return {barang_id: max(qty, 0) + held.get(barang_id, 0) for barang_id, qty in free.items()}


# PENDING ----------------------------------------------------------------------------

def is_pending(kind, order, lines=None):
    """Not batal and its lines not allocated. It may hold stock (Reserve stock)."""
    if kind.customer and order.batal:
        return False
    lines = details_of(kind, order) if lines is None else lines
    return bool(lines) and all(line.qty_alokasi is None for line in lines)


def pending_candidates(barang_ids):
    """PENDING orders with a line on one of these barang. Call before the post's increases."""
    barang_ids = set(barang_ids)
    if not barang_ids:
        return []
    candidates = []
    for kind in KINDS.values():
        qs = kind.header_model.objects.filter(
            details__barang_id__in=barang_ids, details__qty_alokasi__isnull=True,
        )
        if kind.customer:
            qs = qs.filter(batal=False)
        candidates.extend(qs.distinct().values_list('pk', flat=True))
    return candidates


def release_pending(candidate_ids, user):
    """Allocate each candidate that is no longer short of a min. Returns the work-order ids allocated.

    Oldest first (tanggal, then id); computer stock is read again for each order, so an
    earlier order takes the stock first. Stock another order holds is not free; an order's own
    held stock counts for it. The caller is inside a transaction.
    """
    loaded = []
    for doc_id in set(candidate_ids):
        kind, order = load_order(doc_id, lock=True)
        if order is None or not is_pending(kind, order):
            continue
        loaded.append((order.tanggal, doc_id, kind, order))
    loaded.sort(key=lambda item: (item[0], item[1]))
    allocated = []
    for _, doc_id, kind, order in loaded:
        # A customer or barang retired since, or a KO that lost its konsinyasi lokasi, stays PENDING.
        if kind.customer and not order.customer_lokasi.customer.aktif:
            continue
        if kind.code == 'KO' and konsinyasi_lokasi_for(order.customer_lokasi_id) is None:
            continue
        lines = details_of(kind, order)
        if any(not line.barang.aktif for line in lines):
            continue
        lock_barang([line.barang_id for line in lines])
        walk = lokasi_available_stock()
        stock = own_stock(order, [line.barang_id for line in lines], walk)
        if is_pending_now(kind, order, lines, stock):
            continue
        result = allocate(kind, order, lines, stock, user, walk)
        if result['work_order']:
            allocated.append(result['work_order'])
    return allocated


# Decided again after an opname count ---------------------------------------------------

def _newest_first(order_ids):
    loaded = []
    for doc_id in set(order_ids):
        kind, order = load_order(doc_id)
        if order is not None:
            loaded.append((order.tanggal, doc_id))
    loaded.sort(reverse=True)
    return [doc_id for _, doc_id in loaded]


def _rehold(order, barang_id):
    """A PENDING order that held stock of ``barang_id`` (Reserve stock): hold it again from the
    stock free now, up to what it held. It stays PENDING. Returns its new state."""
    claims = list(held_claims(order.pk).filter(barang_id=barang_id))
    held = sum(claim.sisa_db for claim in claims)
    for claim in claims:
        if claim.qty_dipakai or claim.qty_dibatal:
            raise PostError(f'Reservasi {claim.pk} sudah dipakai sebagian.', status=409)
        claim.delete()
    walk = lokasi_available_stock()
    free = max(computer_stock([barang_id], walk).get(barang_id, 0), 0)
    _claim_for(order.pk, {barang_id: min(held, free)}, walk)
    touch(order.pk)
    return 'PENDING'


def reprocess(doc_id, barang_id, user):
    """Decide an order again as if it had just come in (owner, 2026-12-17).

    An allocated order: its open claims are released, then the rule runs on the computer stock
    now. PENDING again: every line's snapshot is cleared and its work order deleted with its
    document; its OrderDitolak stays. Otherwise ``allocate`` decides it again, capped by what
    it was given before, and revises its work order. A PENDING order that held stock only
    holds ``barang_id`` again (_rehold). Returns 'PENDING' or 'ALOKASI'. The caller is inside
    a transaction.
    """
    kind, order = load_order(doc_id, lock=True)
    lines = details_of(kind, order)
    barang_ids = [line.barang_id for line in lines]
    lock_barang(barang_ids)
    if is_pending(kind, order, lines):
        return _rehold(order, barang_id)
    claims = list(open_claims().filter(order_id=order.pk))
    for claim in claims:
        if claim.qty_dipakai or claim.qty_dibatal:
            raise PostError(f'Reservasi {claim.pk} sudah dipakai sebagian.', status=409)
        claim.delete()
    walk = lokasi_available_stock()
    stock = computer_stock(barang_ids, walk)
    touch(order.pk)
    if is_pending_now(kind, order, lines, stock):
        for line in lines:
            line.qty_komputer = None
            line.qty_alokasi = None
        kind.detail_model.objects.bulk_update(lines, ['qty_komputer', 'qty_alokasi'])
        work_order = work_order_for(order.pk)
        if work_order is not None:
            delete_work_order(work_order)
        return 'PENDING'
    allocate(kind, order, lines, stock, user, walk)
    return 'ALOKASI'


def cover_opname_shortfall(barang_id, lokasi_id, user):
    """After an opname count lowered ``barang_id`` on ``lokasi_id``: while the open claims there
    hold more than the stock now, the newest order holding one is decided again (``reprocess``).

    Only the part the stock cannot cover is affected; each order is decided again at most
    once. Returns ([(order id, 'PENDING' or 'ALOKASI')], PENDING candidates for release_pending,
    collected before any order changed). The caller holds lock_barang([barang_id]).
    """
    done = []
    candidates = set()
    while True:
        claims = list(open_claims().filter(barang_id=barang_id, lokasi_id=lokasi_id))
        if sum(claim.sisa_db for claim in claims) <= stock_qty(barang_id, lokasi_id):
            break
        seen = {doc_id for doc_id, _ in done}
        left = _newest_first({claim.order_id for claim in claims} - seen)
        if not left:
            break
        doc_id = left[0]
        kind, order = load_order(doc_id)
        candidates.update(pending_candidates(line.barang_id for line in details_of(kind, order)))
        done.append((doc_id, reprocess(doc_id, barang_id, user)))
    candidates.difference_update(doc_id for doc_id, _ in done)
    return done, sorted(candidates)


def cancel_order(doc_id, user):
    """Cancel a PENDING order: batal = true.

    Every claim the order holds is closed: its open qty_sisa goes to qty_dibatal. The PENDING
    orders on those barang are released, all in this transaction. Returns the work-order ids
    that release allocated.
    """
    with transaction.atomic():
        kind, order = load_order(doc_id, lock=True)
        if order is None:
            raise PostError('Order tidak ditemukan.', status=404)
        if not kind.customer or not is_pending(kind, order):
            raise PostError('Hanya order PENDING yang dapat dibatalkan.', status=409)
        claims = list(held_claims(order.pk))
        barang_ids = {claim.barang_id for claim in claims}
        lock_barang(barang_ids)
        candidates = pending_candidates(barang_ids)
        for claim in claims:
            claim.qty_dibatal += claim.sisa_db
            claim.save(update_fields=['qty_dibatal'])
        order.batal = True
        order.save()
        released = []
        if candidates:
            try:
                with transaction.atomic():
                    released = release_pending(candidates, user)
            except PostError:
                released = []  # The cancel stands; the orders wait for the next increase.
        return released


# Reserve stock on PENDING orders ------------------------------------------------------

def _load_pending_orders(doc_ids, *, lock):
    """[(kind, order, lines)] oldest first (tanggal, then id). Every id must be a PENDING customer order."""
    if not isinstance(doc_ids, (list, tuple)) or not doc_ids:
        raise PostError('Pilih minimal satu order PENDING.')
    loaded = []
    errors = []
    for doc_id in dict.fromkeys(str(item or '').strip() for item in doc_ids):
        kind, order = load_order(doc_id, lock=lock)
        if order is None:
            errors.append({'message': f'{doc_id}: order tidak ditemukan.', 'field': 'orders'})
            continue
        lines = details_of(kind, order)
        if not kind.customer or not is_pending(kind, order, lines):
            errors.append({'message': f'{doc_id}: bukan order PENDING.', 'field': 'orders'})
            continue
        loaded.append((kind, order, lines))
    if errors:
        raise PostError('Hanya order PENDING yang dapat direservasi.', errors=errors, status=409)
    loaded.sort(key=lambda item: (item[1].tanggal, item[1].pk))
    return loaded


def _reserve_rows(lines, held, free):
    """Per line: qty_diminta, already held, computer stock now (free), and what a press reserves."""
    rows = []
    for line in lines:
        qty_held = held.get(line.barang_id, 0)
        stock_now = max(free.get(line.barang_id, 0), 0)
        rows.append({
            'barang': line.barang_id,
            'nama': line.barang.nama,
            'qty_diminta': line.qty_diminta,
            'qty_reserved': qty_held,
            'computer_stock': stock_now,
            'reserve': max(min(line.qty_diminta - qty_held, stock_now), 0),
        })
    return rows


def preview_reserve(doc_ids):
    """What Reserve stock would hold, per order and line, oldest first. Writes nothing."""
    loaded = _load_pending_orders(doc_ids, lock=False)
    walk = lokasi_available_stock()
    taken = defaultdict(int)
    result = []
    for kind, order, lines in loaded:
        free = computer_stock([line.barang_id for line in lines], walk)
        free = {barang_id: qty - taken[barang_id] for barang_id, qty in free.items()}
        rows = _reserve_rows(lines, held_by_barang(order.pk), free)
        for row in rows:
            taken[row['barang']] += row['reserve']
        result.append({'order': order.pk, 'type': kind.code, 'tanggal': order.tanggal.isoformat(), 'lines': rows})
    return {'orders': result, 'can_post': any(row['reserve'] for item in result for row in item['lines'])}


def post_reserve(doc_ids, user):
    """Reserve the free computer stock for each PENDING order, oldest first, in one transaction.

    Each line takes min(qty_diminta - already held, computer stock now); the min qty is not
    applied, because this is a hold, not an allocation. The claims are held on the order and
    barang; no work order is made (it is made at allocation). The order stays PENDING. A
    press that finds nothing new writes nothing.
    """
    with transaction.atomic():
        loaded = _load_pending_orders(doc_ids, lock=True)
        lock_barang([line.barang_id for _, _, lines in loaded for line in lines])
        walk = lokasi_available_stock()
        result = []
        for kind, order, lines in loaded:
            free = computer_stock([line.barang_id for line in lines], walk)
            rows = _reserve_rows(lines, held_by_barang(order.pk), free)
            wanted = {row['barang']: row['reserve'] for row in rows if row['reserve'] > 0}
            if wanted:
                _claim_for(order.pk, wanted, walk)
                touch(order.pk)
            result.append({
                'order': order.pk,
                'reserved': sum(wanted.values()),
                'lines': rows,
            })
        return {'orders': result}


def order_overview(kind, order, lines):
    """(state, work order or None).

    An order that is not allocated (PENDING or BATAL) has no work order.
    """
    from .state import work_order_state

    work_order = work_order_for(order.pk)
    if (kind.customer and order.batal) or any(line.qty_alokasi is None for line in lines):
        return pre_work_order_state(kind, order, lines), work_order
    if work_order is not None:
        return work_order_state(work_order), work_order
    return pre_work_order_state(kind, order, lines), None
