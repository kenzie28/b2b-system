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

Reserve stock (map/processes/pending-reserve.md): the admin can hold the stock that is free
now for a PENDING order. The claims are held on the order and barang, with no work order: the
work order is created only at allocation, so its number and date mark when the work started
(owner, 2026-12-13). Allocation moves the held claims onto the new work order's lines. The
order's own held claims count as its computer stock at allocation.
"""

from collections import defaultdict

from django.db import transaction
from django.utils import timezone

from core.models import (
    OrderDitolak,
    OrderDitolakDetail,
    ReferenceDocument,
    ReservasiBatal,
    StockReservasi,
    WorkOrder,
    WorkOrderDetail,
)

from .orders import KINDS, details_of, load_order, touch, work_order_for
from .state import pre_work_order_state
from .stock import (
    PostError,
    claims_with_sisa,
    computer_stock,
    konsinyasi_lokasi_for,
    lock_barang,
    lokasi_available_stock,
    take_slices,
)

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


def _claim(order_id, barang_id, lokasi_id, qty, user):
    """Claim ``qty`` of a barang on ``lokasi_id`` for an order, with no work-order line yet.

    An order has at most one SR per barang and lokasi. A top-up on a lokasi it already claims
    raises that SR's qty; this happens only before the order is allocated or right at
    allocation, so the SR has no RP yet.
    """
    existing = (
        StockReservasi.objects.select_for_update()
        .filter(order_id=order_id, barang_id=barang_id, lokasi_id=lokasi_id)
        .first()
    )
    if existing is None:
        StockReservasi.objects.create(
            dokumen=ReferenceDocument.buat('SR', user), order_id=order_id, barang_id=barang_id,
            lokasi_id=lokasi_id, qty=qty,
        )
        return
    if existing.work_order_detail_id is not None or existing.packing.exists() or existing.batal.exists():
        raise PostError(f'Reservasi {existing.pk} sudah ditutup.', status=409)
    existing.qty += qty
    existing.save(update_fields=['qty'])


def _claim_for(order_id, qty_by_barang, user, walk):
    """Claim each {barang_id: qty} for an order, from the lokasi in ``walk`` order."""
    for barang_id in sorted(qty_by_barang):
        qty = qty_by_barang[barang_id]
        if qty <= 0:
            continue
        slices = take_slices(barang_id, qty, walk)
        if slices is None:
            raise PostError(f'Stock {barang_id} tidak cukup untuk reservasi.', status=409)
        for lokasi_id, take in slices:
            _claim(order_id, barang_id, lokasi_id, take, user)


def create_work_order(order_doc, promised_by_barang, user, walk=None):
    """The order's work order at allocation: one line per promised barang with qty_order = the
    promised qty. Claims what the order does not hold yet, then moves every held claim onto
    the lines. Caller holds the barang locks."""
    walk = lokasi_available_stock() if walk is None else walk
    held = held_by_barang(order_doc.pk)
    for barang_id, qty_held in held.items():
        if promised_by_barang.get(barang_id, 0) < qty_held:
            raise PostError(f'Alokasi {barang_id} lebih kecil dari stock yang ditahan.', status=409)
    _claim_for(
        order_doc.pk, {b: qty - held.get(b, 0) for b, qty in promised_by_barang.items()}, user, walk,
    )
    work_order = WorkOrder.objects.create(
        dokumen=ReferenceDocument.buat('WO', user), order=order_doc, tanggal=timezone.localdate(),
    )
    for barang_id in sorted(promised_by_barang):
        detail = WorkOrderDetail.objects.create(
            work_order=work_order, barang_id=barang_id, qty_order=promised_by_barang[barang_id], qty_ketemu=0,
        )
        StockReservasi.objects.filter(
            order_id=order_doc.pk, barang_id=barang_id, work_order_detail__isnull=True,
        ).update(work_order_detail=detail)
    return work_order


def check_work_order(lines, work_order):
    """Once allocated: every WO line has qty_order == qty_alokasi, and every allocated line has a WO line."""
    expected = {line.barang_id: line.qty_alokasi for line in lines if line.qty_alokasi}
    actual = {} if work_order is None else dict(work_order.details.values_list('barang_id', 'qty_order'))
    if actual != expected:
        raise PostError('Work order tidak sama dengan alokasi order.', status=409)


# Allocation -------------------------------------------------------------------------

def allocate(kind, order, lines, stock, user, walk):
    """Step 2: write the snapshot on every line, the OrderDitolak, and the work order with its claims.

    The caller holds the barang locks and read ``stock`` under them; for an order that holds
    stock, ``stock`` already counts its own held claims (own_stock). An order that holds stock
    gets its work order now, with the held claims on it, and claims only the rest. Returns
    {'work_order': id or None, 'order_ditolak': id or None}.
    """
    ditolak = []
    promised = {}
    for line in lines:
        komputer = max(stock.get(line.barang_id, 0), 0)
        alokasi, alasan = line_allocation(kind.customer, line.qty_diminta, _min_of(kind, line), komputer)
        line.qty_komputer = komputer
        line.qty_alokasi = alokasi
        if alokasi > 0:
            promised[line.barang_id] = alokasi
        if alasan is not None:
            ditolak.append((line, alasan))
    kind.detail_model.objects.bulk_update(lines, ['qty_komputer', 'qty_alokasi'])

    order_ditolak = None
    if ditolak:
        order_ditolak = OrderDitolak.objects.create(
            dokumen=ReferenceDocument.buat('OD', user),
            order=order.dokumen,
            tanggal=timezone.localdate(),
        )
        OrderDitolakDetail.objects.bulk_create([
            OrderDitolakDetail(
                order_ditolak=order_ditolak,
                barang_id=line.barang_id,
                qty_diminta=line.qty_diminta,
                min_qty_diminta=line.min_qty_diminta if kind.customer else None,
                qty_komputer=line.qty_komputer,
                qty_alokasi=line.qty_alokasi,
                qty_ditolak=line.qty_diminta - line.qty_alokasi,
                alasan=alasan,
            )
            for line, alasan in ditolak
        ])
        # Every OD line is also a suggestion to buy (Saran Purchase Order).
        from core.purchasing import saran

        saran.create_for(order_ditolak)

    # The work order is made now, never earlier: an order that held stock gets it here too,
    # and its held claims move onto it.
    work_order = create_work_order(order.dokumen, promised, user, walk) if promised else None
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


def cancel_order(doc_id, user):
    """Cancel a PENDING order: batal = true.

    An order that holds stock gets one RB for the open qty_sisa of every claim it holds, and
    the PENDING orders on those barang are released, all in this transaction. Returns the
    work-order ids that release allocated.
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
            ReservasiBatal.objects.create(
                dokumen=ReferenceDocument.buat('RB', user), stock_reservasi=claim, qty=claim.sisa_db,
            )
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
                _claim_for(order.pk, wanted, user, walk)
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
