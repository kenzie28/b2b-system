"""Derived order state. Nothing on the header stores it."""

from django.db.models import Sum

from core.models import (
    ReservasiBatal,
    DeliveryEdit,
    PurchaseOrderDetail,
    ReservasiPacking,
    StockLog,
)

from .stock import DLV01, computer_stock

ENTERED = 'ENTERED'
WAITING = 'WAITING'
BLOCKED = 'BLOCKED'
PICKING = 'PICKING'
READY = 'READY'
IN_DELIVERY = 'IN_DELIVERY'
CLOSED = 'CLOSED'
STATES = (ENTERED, WAITING, BLOCKED, PICKING, READY, IN_DELIVERY, CLOSED)


def is_checked_out(work_order):
    return ReservasiPacking.objects.filter(stock_reservasi__work_order_detail__work_order=work_order).exists()


def is_loaded(work_order):
    return StockLog.objects.filter(reference_doc_id=work_order.pk, ke_id=DLV01, qty__gt=0).exists()


def is_handed_off(work_order):
    if DeliveryEdit.objects.filter(order_id=work_order.order_id).exists():
        return True
    return StockLog.objects.filter(reference_doc_id=work_order.pk, dari_id=DLV01).exists()


def is_closed_by_cancel(work_order):
    return not work_order.details.filter(qty_diminta__gt=0).exists()


def work_order_state(work_order):
    if is_checked_out(work_order):
        if not work_order.details.filter(qty_ketemu__gt=0).exists():
            return CLOSED
        if not is_loaded(work_order):
            return READY
        if is_handed_off(work_order):
            return CLOSED
        return IN_DELIVERY
    if is_closed_by_cancel(work_order):
        return CLOSED
    return PICKING


def open_purchase_by_barang(barang_ids):
    """{barang_id: [(purchase_order_id, qty)]} for open purchase lines."""
    result = {}
    rows = (
        PurchaseOrderDetail.objects.filter(
            barang_id__in=list(barang_ids),
            purchase_order__batal=False,
            purchase_order__penerimaan__isnull=True,
        )
        .order_by('purchase_order_id')
        .values_list('barang_id', 'purchase_order_id', 'qty')
    )
    for barang_id, po_id, qty in rows:
        result.setdefault(barang_id, []).append((po_id, qty))
    return result


def pre_work_order_state(kind, order, lines, stock=None):
    """ENTERED, WAITING, or BLOCKED for an order with no work order."""
    if not kind.customer or not order.min_qty_ditunggu:
        return ENTERED
    stock = stock if stock is not None else computer_stock([line.barang_id for line in lines])
    short = [line for line in lines if stock.get(line.barang_id, 0) < line.min_qty]
    if not short:
        return ENTERED
    open_lines = open_purchase_by_barang([line.barang_id for line in short])
    for line in short:
        if line.barang_id in open_lines:
            continue
        barang = line.barang
        if not barang.aktif or not barang.supplier_default.aktif:
            return BLOCKED
    return WAITING


def missing_by_line(work_order):
    """{work_order_detail_id: missing qty} from the BR written by the packing save.

    A packing save's BR is a BR on a claim that also has a ReservasiPacking and was
    written at checkout. Cancels before checkout are BRs written before any RP.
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
