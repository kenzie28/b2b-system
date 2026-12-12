"""Allocation of an outbound order, PENDING orders and their release, and the work order with its claims.

Every order is decided once (map/objects/outbound/order-ditolak.md):
- at CSV confirm, or
- when a PENDING order is released because stock went up.

Step 1: an SO / KO / TO with min_qty_ditunggu where some line has computer stock below its
min_qty_diminta is PENDING: nothing is allocated, rejected or claimed.
Step 2: otherwise each line gets qty_komputer (the computer stock now) and
qty_alokasi = min(qty_komputer, qty_diminta), or 0 when the line is rejected. Every shortfall
is an OrderDitolakDetail, and the allocated qty is claimed on a new work order in the same
transaction.
"""

from django.db import transaction
from django.utils import timezone

from core.models import (
    OrderDitolak,
    OrderDitolakDetail,
    ReferenceDocument,
    StockReservasi,
    WorkOrder,
    WorkOrderDetail,
)

from .orders import KINDS, details_of, load_order, work_order_for
from .state import pre_work_order_state
from .stock import (
    PostError,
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


# Allocation -------------------------------------------------------------------------

def allocate(kind, order, lines, stock, user, walk):
    """Step 2: write the snapshot on every line, the OrderDitolak, and the work order with its claims.

    The caller holds the barang locks and read ``stock`` under them. Returns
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

    work_order = create_work_order(order.dokumen, promised, user, walk) if promised else None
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


def create_work_order(order_doc, promised_by_barang, user, walk=None):
    """One work order, its details, and the claims. Caller holds the barang locks."""
    walk = lokasi_available_stock() if walk is None else walk
    doc = ReferenceDocument.buat('WO', user)
    work_order = WorkOrder.objects.create(dokumen=doc, order=order_doc, tanggal=timezone.localdate())
    for barang_id in sorted(promised_by_barang):
        qty = promised_by_barang[barang_id]
        slices = take_slices(barang_id, qty, walk)
        if slices is None:
            raise PostError(f'Stock {barang_id} tidak cukup untuk reservasi.', status=409)
        detail = WorkOrderDetail.objects.create(
            work_order=work_order, barang_id=barang_id, qty_diminta=qty, qty_ketemu=0
        )
        for lokasi_id, take in slices:
            claim_doc = ReferenceDocument.buat('SR', user)
            StockReservasi.objects.create(
                dokumen=claim_doc, work_order_detail=detail, lokasi_id=lokasi_id, qty=take
            )
    return work_order


# PENDING ----------------------------------------------------------------------------

def is_pending(kind, order, lines=None):
    """No work order, not batal, and its lines not allocated."""
    if kind.customer and order.batal:
        return False
    lines = details_of(kind, order) if lines is None else lines
    if not lines or any(line.qty_alokasi is not None for line in lines):
        return False
    return work_order_for(order.pk) is None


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
        candidates.extend(
            qs.exclude(dokumen__work_orders__isnull=False).distinct().values_list('pk', flat=True)
        )
    return candidates


def release_pending(candidate_ids, user):
    """Allocate each candidate that is no longer short of a min. Returns the work-order ids created.

    Oldest first (tanggal, then id); computer stock is read again for each order, so an
    earlier order takes the stock first. The caller is inside a transaction.
    """
    loaded = []
    for doc_id in set(candidate_ids):
        kind, order = load_order(doc_id, lock=True)
        if order is None or not is_pending(kind, order):
            continue
        loaded.append((order.tanggal, doc_id, kind, order))
    loaded.sort(key=lambda item: (item[0], item[1]))
    created = []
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
        stock = computer_stock([line.barang_id for line in lines], walk)
        if is_pending_now(kind, order, lines, stock):
            continue
        result = allocate(kind, order, lines, stock, user, walk)
        if result['work_order']:
            created.append(result['work_order'])
    return created


def cancel_order(doc_id):
    """Cancel a PENDING order: batal = true. Nothing else is written."""
    with transaction.atomic():
        kind, order = load_order(doc_id, lock=True)
        if order is None:
            raise PostError('Order tidak ditemukan.', status=404)
        if not kind.customer or not is_pending(kind, order):
            raise PostError('Hanya order PENDING yang dapat dibatalkan.', status=409)
        order.batal = True
        order.save()
        return order


def order_overview(kind, order, lines):
    """(state, work order or None)."""
    from .state import work_order_state

    work_order = work_order_for(order.pk)
    if work_order is not None:
        return work_order_state(work_order), work_order
    return pre_work_order_state(kind, order, lines), None
