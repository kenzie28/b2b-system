"""Derived order state. Nothing on the header stores it."""

from django.db.models import Sum

from core.models import (
    ReservasiBatal,
    DeliveryEdit,
    ReservasiPacking,
    StockLog,
)

from .stock import DLV01

PENDING = 'PENDING'
BATAL = 'BATAL'
PROSES_GUDANG = 'PROSES_GUDANG'
READY = 'READY'
IN_DELIVERY = 'IN_DELIVERY'
CLOSED = 'CLOSED'
# A work order exists only once its order is allocated (owner, 2026-12-13): no DITAHAN.
STATES = (PENDING, PROSES_GUDANG, READY, IN_DELIVERY, CLOSED, BATAL)
WORK_ORDER_STATES = (PROSES_GUDANG, READY, IN_DELIVERY, CLOSED, BATAL)


def is_checked_out(work_order):
    return ReservasiPacking.objects.filter(stock_reservasi__work_order_detail__work_order=work_order).exists()


def is_loaded(work_order):
    return StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id=DLV01, qty__gt=0).exists()


def is_handed_off(work_order):
    if DeliveryEdit.objects.filter(order_id=work_order.order_id).exists():
        return True
    return StockLog.objects.filter(reference_doc_id=work_order.pk, dari_id=DLV01).exists()


def work_order_state(work_order):
    if is_checked_out(work_order):
        if not work_order.details.filter(qty_ketemu__gt=0).exists():
            return CLOSED
        if not is_loaded(work_order):
            return READY
        if is_handed_off(work_order):
            return CLOSED
        return IN_DELIVERY
    return PROSES_GUDANG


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
    """{work_order_detail_id: missing qty} from the RB written by the checkout.

    A checkout RB is an RB on a claim that also has a ReservasiPacking, written at or after
    that RP. An RB on a claim with no RP is an order-cancel RB (a PENDING order that held
    stock was cancelled), not a checkout shortage. Older test data may still hold manual
    cancel RBs written before the RP; they are not counted either.
    """
    result = {}
    packed_claims = set(
        ReservasiPacking.objects.filter(
            stock_reservasi__work_order_detail__work_order=work_order
        ).values_list('stock_reservasi_id', flat=True)
    )
    if not packed_claims:
        return result
    first_rp = {}
    for claim_id, doc_dibuat in ReservasiPacking.objects.filter(
        stock_reservasi_id__in=packed_claims
    ).values_list('stock_reservasi_id', 'dokumen__dibuat'):
        first_rp[claim_id] = min(first_rp.get(claim_id, doc_dibuat), doc_dibuat)
    for claim_id, line_id, qty, dibuat in ReservasiBatal.objects.filter(
        stock_reservasi_id__in=packed_claims
    ).values_list('stock_reservasi_id', 'stock_reservasi__work_order_detail_id', 'qty', 'dokumen__dibuat'):
        if dibuat >= first_rp[claim_id]:
            result[line_id] = result.get(line_id, 0) + qty
    return result


def load_logs(work_order):
    return list(
        StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id=DLV01, qty__gt=0).order_by('pk')
    )


def packing_total(work_order):
    return (
        ReservasiPacking.objects.filter(
            stock_reservasi__work_order_detail__work_order=work_order
        ).aggregate(total=Sum('qty'))['total']
        or 0
    )
