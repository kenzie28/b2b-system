"""Stock check, purchase orders for shortages, reservation, and the waiting retry."""

from collections import OrderedDict

from django.db import transaction
from django.utils import timezone

from core.models import (
    PurchaseOrder,
    PurchaseOrderDetail,
    ReferenceDocument,
    StockReservasi,
    WorkOrder,
    WorkOrderDetail,
)
from core.registration.parsing import field_error

from .orders import CUSTOMER_KINDS, KINDS, details_of, load_order, touch, work_order_for
from .state import open_purchase_by_barang, pre_work_order_state
from .stock import (
    PostError,
    computer_stock,
    konsinyasi_lokasi_for,
    lock_barang,
    round_money,
    sellable_walk,
    take_slices,
)

SHIP = 'SHIP'
WAIT = 'WAIT'
REMOVE = 'REMOVE'
HOLD = 'HOLD'
RESERVE = 'RESERVE'


def _line_result(kind, order, line, stock):
    min_qty = line.min_qty if kind.customer else 0
    flag = order.min_qty_ditunggu if kind.customer else False
    if not line.barang.aktif:
        return WAIT if flag else REMOVE
    if not kind.customer:
        return SHIP if stock > 0 else REMOVE
    if stock >= min_qty and stock >= 1:
        return SHIP
    if stock == 0 and min_qty == 0:
        return REMOVE
    if stock < min_qty and not flag:
        return REMOVE
    return WAIT


def build_plan(kind, order, lines, promised=None, walk=None):
    """The stock-check preview. ``promised`` maps barang id to an edited promised qty."""
    promised = promised or {}
    walk = sellable_walk() if walk is None else walk
    stock = computer_stock([line.barang_id for line in lines], walk)
    errors = []
    rows = []
    for line in lines:
        computer = stock.get(line.barang_id, 0)
        result = _line_result(kind, order, line, computer)
        min_qty = line.min_qty if kind.customer else 0
        row = {
            'barang': line.barang_id,
            'nama': line.barang.nama,
            'barang_aktif': line.barang.aktif,
            'qty': line.qty,
            'min_qty': line.min_qty if kind.customer else None,
            'computer_stock': computer,
            'result': result,
            'promised': None,
            'promised_default': None,
            'need': 0,
            'purchase': None,
            'slices': [],
        }
        if result == SHIP:
            default = min(line.qty, computer)
            row['promised_default'] = default
            value = promised.get(line.barang_id, default)
            try:
                value = int(value)
            except (TypeError, ValueError):
                value = None
            if value is None or value < min_qty or value > min(line.qty, computer) or value < 1:
                errors.append(field_error(
                    f'Promised harus dari {max(min_qty, 1)} sampai {min(line.qty, computer)}.',
                    field='promised',
                    index=len(rows),
                ))
                value = default
            row['promised'] = value
        rows.append(row)

    outcome = None
    if any(row['result'] == WAIT for row in rows):
        outcome = HOLD
        for row in rows:
            row['promised'] = None
            row['need'] = max(0, row['qty'] - row['computer_stock'])
    elif any(row['result'] == SHIP for row in rows):
        outcome = RESERVE
        for row in rows:
            if row['result'] == SHIP:
                row['need'] = row['qty'] - row['promised']
            else:
                row['need'] = max(0, row['qty'] - row['computer_stock'])

    # Purchase plan.
    by_barang = {line.barang_id: line for line in lines}
    open_lines = open_purchase_by_barang([row['barang'] for row in rows if row['need'] > 0])
    purchases = OrderedDict()
    for row in rows:
        line = by_barang[row['barang']]
        open_qty = sum(qty for _, qty in open_lines.get(row['barang'], []))
        remainder = row['need'] - open_qty
        if outcome is None:
            continue
        if remainder > 0:
            barang = line.barang
            if not barang.aktif or not barang.supplier_default.aktif:
                row['purchase'] = {'kind': 'BLOCKED'}
            else:
                row['purchase'] = {'kind': 'NEW', 'qty': remainder, 'supplier': barang.supplier_default_id}
                purchases.setdefault(barang.supplier_default_id, []).append({
                    'barang': barang.pk,
                    'qty': remainder,
                    'dpp': format(round_money(barang.hrg_beli_terakhir * remainder), 'f'),
                    'ppn': '0.00',
                })
        elif row['need'] > 0 and open_lines.get(row['barang']):
            row['purchase'] = {
                'kind': 'OPEN',
                'purchase_orders': [po_id for po_id, _ in open_lines[row['barang']]],
            }
        elif not line.barang.aktif:
            row['purchase'] = {'kind': 'BLOCKED'} if row['need'] > 0 else None

    # Slices for the claims.
    if outcome == RESERVE and not errors:
        for row in rows:
            if row['result'] == SHIP:
                slices = take_slices(row['barang'], row['promised'], walk) or []
                row['slices'] = [{'lokasi': lokasi_id, 'qty': qty} for lokasi_id, qty in slices]

    blocked_reason = None
    if kind.customer and not order.customer_lokasi.customer.aktif:
        blocked_reason = 'Customer tidak aktif.'
    elif kind.code == 'KO' and konsinyasi_lokasi_for(order.customer_lokasi_id) is None:
        blocked_reason = 'Lokasi customer harus memiliki tepat satu stock lokasi KONSINYASI yang aktif.'
    elif outcome is None:
        blocked_reason = 'Semua baris akan dihapus. Ubah order terlebih dahulu.'
    elif outcome == HOLD and not purchases:
        blocked_reason = 'Tidak ada baris yang akan ditulis.'

    purchase_list = [
        {
            'supplier': supplier_id,
            'dpp': format(sum(round_money(item['dpp']) for item in items), 'f'),
            'ppn': '0.00',
            'lines': items,
        }
        for supplier_id, items in purchases.items()
    ]
    return {
        'order': order.pk,
        'type': kind.code,
        'outcome': outcome,
        'rows': rows,
        'purchase_orders': purchase_list,
        'errors': errors,
        'can_post': blocked_reason is None and not errors,
        'blocked_reason': blocked_reason,
    }


def _create_purchase_orders(purchase_list, user):
    created = []
    for purchase in purchase_list:
        doc = ReferenceDocument.buat('PO', user)
        po = PurchaseOrder.objects.create(
            dokumen=doc,
            supplier_id=purchase['supplier'],
            tanggal=timezone.localdate(),
            dpp=round_money(purchase['dpp']),
            ppn=0,
            batal=False,
        )
        PurchaseOrderDetail.objects.bulk_create([
            PurchaseOrderDetail(
                purchase_order=po,
                barang_id=item['barang'],
                qty=item['qty'],
                dpp=round_money(item['dpp']),
                ppn=0,
            )
            for item in purchase['lines']
        ])
        created.append(po.pk)
    return created


def create_work_order(order_doc, promised_by_barang, user, walk=None):
    """One work order, its details, and the claims. Caller holds the barang locks."""
    walk = sellable_walk() if walk is None else walk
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


def preview_stock_check(doc_id, promised=None):
    kind, order = load_order(doc_id)
    if order is None:
        raise PostError('Order tidak ditemukan.', status=404)
    if work_order_for(doc_id) is not None:
        raise PostError('Order sudah memiliki work order.', status=409)
    return build_plan(kind, order, details_of(kind, order), promised)


def post_stock_check(doc_id, user, promised=None, expected_stock=None):
    """Run the plan again under lock and write it. Returns (plan, result)."""
    with transaction.atomic():
        kind, order = load_order(doc_id, lock=True)
        if order is None:
            raise PostError('Order tidak ditemukan.', status=404)
        if work_order_for(doc_id) is not None:
            raise PostError('Order sudah memiliki work order.', status=409)
        lines = details_of(kind, order)
        lock_barang([line.barang_id for line in lines])
        walk = sellable_walk()
        plan = build_plan(kind, order, lines, promised, walk)
        if expected_stock is not None:
            changed = [
                row['barang'] for row in plan['rows']
                if str(expected_stock.get(row['barang'])) != str(row['computer_stock'])
            ]
            if changed:
                raise PostError(
                    'Stock sudah berubah. Periksa jumlah terbaru.',
                    payload={'plan': build_plan(kind, order, lines, None, walk)},
                    status=409,
                )
        if not plan['can_post']:
            raise PostError(
                plan['blocked_reason'] or 'Rencana tidak valid.',
                errors=plan['errors'],
                payload={'plan': plan},
            )
        purchase_ids = _create_purchase_orders(plan['purchase_orders'], user)
        result = {'purchase_orders': purchase_ids, 'work_order': None}
        if plan['outcome'] == RESERVE:
            by_barang = {line.barang_id: line for line in lines}
            promised_by_barang = {}
            for row in plan['rows']:
                line = by_barang[row['barang']]
                if row['result'] == SHIP:
                    if line.qty != row['promised']:
                        line.qty = row['promised']
                        line.save(update_fields=['qty'])
                    promised_by_barang[line.barang_id] = row['promised']
                else:
                    line.delete()
            touch(order.pk)
            work_order = create_work_order(order.dokumen, promised_by_barang, user, walk)
            result['work_order'] = work_order.pk
        return plan, result


# Waiting retry ------------------------------------------------------------------

def waiting_candidates(barang_ids):
    """Waiting orders touching these barang that are below some line's min_qty now.

    Call before the post's increases.
    """
    barang_ids = set(barang_ids)
    if not barang_ids:
        return []
    candidates = []
    for code in CUSTOMER_KINDS:
        kind = KINDS[code]
        filters = {
            'min_qty_ditunggu': True,
            'details__barang_id__in': barang_ids,
        }
        headers = (
            kind.header_model.objects.filter(**filters)
            .exclude(dokumen__work_orders__isnull=False)
            .distinct()
            .values_list('pk', flat=True)
        )
        candidates.extend(headers)
    below = []
    for doc_id in candidates:
        kind, order = load_order(doc_id)
        lines = details_of(kind, order)
        stock = computer_stock([line.barang_id for line in lines])
        if any(stock.get(line.barang_id, 0) < line.min_qty for line in lines):
            below.append(doc_id)
    return below


def run_waiting_retry(candidate_ids, user):
    """Reserve each candidate whose every line is now covered. Returns work-order ids.

    Computer stock is read again for each order, so an earlier order (by tanggal,
    then id) takes stock first.
    """
    loaded = []
    for doc_id in candidate_ids:
        kind, order = load_order(doc_id, lock=True)
        if order is None or not order.min_qty_ditunggu or work_order_for(doc_id) is not None:
            continue
        loaded.append((order.tanggal, doc_id, kind, order))
    loaded.sort(key=lambda item: (item[0], item[1]))
    created = []
    for _, doc_id, kind, order in loaded:
        if not order.customer_lokasi.customer.aktif:
            continue
        if kind.code == 'KO' and konsinyasi_lokasi_for(order.customer_lokasi_id) is None:
            continue
        lines = details_of(kind, order)
        if any(not line.barang.aktif for line in lines):
            continue
        lock_barang([line.barang_id for line in lines])
        walk = sellable_walk()
        stock = computer_stock([line.barang_id for line in lines], walk)
        if any(stock.get(line.barang_id, 0) < line.min_qty for line in lines):
            continue
        promised = {line.barang_id: min(line.qty, stock.get(line.barang_id, 0)) for line in lines}
        if not any(value > 0 for value in promised.values()):
            continue
        for line in lines:
            value = promised[line.barang_id]
            if value == 0:
                line.delete()
                del promised[line.barang_id]
            elif value != line.qty:
                line.qty = value
                line.save(update_fields=['qty'])
        touch(order.pk)
        work_order = create_work_order(order.dokumen, promised, user, walk)
        created.append(work_order.pk)
    return created


def order_overview(kind, order, lines, stock=None):
    """State for an order with or without a work order."""
    from .state import work_order_state

    work_order = work_order_for(order.pk)
    if work_order is not None:
        return work_order_state(work_order), work_order
    return pre_work_order_state(kind, order, lines, stock), None

