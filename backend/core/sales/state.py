"""Derived order state. Nothing on the header stores it."""

from core.models import (
    DeliveryEdit,
    StockLog,
    StockReservasi,
)

from core.stock import DLV01

PENDING = 'PENDING'
BATAL = 'BATAL'
PROSES_GUDANG = 'PROSES_GUDANG'
# Picked and waiting on the checker area for the checker's count (owner, 2026-12-17).
PROSES_CHECKER = 'PROSES_CHECKER'
READY = 'READY'
IN_DELIVERY = 'IN_DELIVERY'
CLOSED = 'CLOSED'
# A work order exists only once its order is allocated (owner, 2026-12-13): no DITAHAN.
STATES = (PENDING, PROSES_GUDANG, PROSES_CHECKER, READY, IN_DELIVERY, CLOSED, BATAL)


def is_selesai(work_order):
    """The picker has finished: what was found is on the checker area, every reservasi closed."""
    return work_order.selesai is not None


def is_dicek(work_order):
    """The checker's count was accepted: qty_ketemu is final and the Surat Jalan exists (if any qty)."""
    return work_order.checker_selesai is not None


def is_loaded(work_order):
    return StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id=DLV01, qty__gt=0).exists()


def is_handed_off(work_order):
    if DeliveryEdit.objects.filter(order_id=work_order.order_id).exists():
        return True
    return StockLog.objects.filter(reference_doc_id=work_order.pk, dari_id=DLV01).exists()


# A work order the transformer copied in reads IN_DELIVERY while its source order is still out
# with the store (konsinyasi delivery / revisi), else CLOSED (map/processes/transformer-sync.md).
SYNCED_IN_DELIVERY = frozenset({'delivery', 'revisi'})


def work_order_state(work_order):
    """PROSES_GUDANG until the picker's Selesai; PROSES_CHECKER until the checker's count is
    accepted; then READY until load, IN_DELIVERY until the agreement, CLOSED. A pick that found
    nothing, or a check that accepted nothing, is CLOSED (nothing to send, no Surat Jalan).
    A copied work order never posted stock, so its state comes from its source status."""
    if work_order.dokumen.no_sumber:
        return IN_DELIVERY if work_order.dokumen.status_sumber in SYNCED_IN_DELIVERY else CLOSED
    if not is_selesai(work_order):
        return PROSES_GUDANG
    if not is_dicek(work_order):
        if not work_order.details.filter(qty_dipick__gt=0).exists():
            return CLOSED
        return PROSES_CHECKER
    if not work_order.details.filter(qty_ketemu__gt=0).exists():
        return CLOSED
    if not is_loaded(work_order):
        return READY
    if is_handed_off(work_order):
        return CLOSED
    return IN_DELIVERY


def pre_work_order_state(kind, order, lines):
    """BATAL, PENDING, or CLOSED for an order that is not allocated or has no work order.

    Cancelled while PENDING: BATAL. Lines not allocated yet: PENDING, even when it holds
    stock (Reserve stock). Allocated with no work order (every line rejected): CLOSED.
    """
    if kind.customer and order.batal:
        return BATAL
    if any(line.qty_alokasi is None for line in lines):
        return PENDING
    return CLOSED


def missing_by_line(work_order):
    """{work_order_detail_id: missing qty}.

    Once checked: qty_order - qty_ketemu (what the checker did not count). Before that: the
    qty_dibatal of the work order's claims. Only the picker's finish closes a claim on a
    work-order line, so its qty_dibatal is what the picker did not find; an order cancel closes
    only held claims, which have no work-order line.
    """
    if is_dicek(work_order):
        return {
            line_id: order - ketemu
            for line_id, order, ketemu in work_order.details.values_list('pk', 'qty_order', 'qty_ketemu')
            if order > ketemu
        }
    result = {}
    for line_id, dibatal in StockReservasi.objects.filter(
        work_order_detail__work_order=work_order, qty_dibatal__gt=0,
    ).values_list('work_order_detail_id', 'qty_dibatal'):
        result[line_id] = result.get(line_id, 0) + dibatal
    return result
