"""Stock posting layer for the outbound flow.

Every outbound post runs inside one transaction. Before it reads stock it calls
``lock_barang`` for each barang it may touch. The barang row is the mutex: two
posts on the same barang run one after the other, so a missing ``Stock`` row
cannot be created twice and a claim cannot take quantity another post already
took. ``Stock`` rows are locked too, so a post that only reads them still waits.
"""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import F, IntegerField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.models import (
    BatalReservasi,
    Barang,
    LokasiStock,
    ReservasiPacking,
    Stock,
    StockLog,
    StockReservasi,
)

HIL01 = 'HIL01'
DLV01 = 'DLV01'
OUT01 = 'OUT01'
# Damaged stock waiting for a decision (map/objects/masters/lokasi-stock.md). Registered like HIL01.
RSK01 = 'RSK01'
SPECIAL_LOKASI = frozenset({HIL01, DLV01, OUT01, RSK01})
# Gudang-tipe holding bins that are never sold from.
NOT_SELLABLE = frozenset({HIL01, RSK01})


class PostError(Exception):
    """A post that fails a check. The transaction rolls back; nothing is written."""

    def __init__(self, message, *, errors=None, payload=None, status=400):
        super().__init__(message)
        self.message = message
        self.errors = errors or []
        self.payload = payload
        self.status = status

    def body(self):
        body = {'detail': self.message, 'errors': self.errors}
        if self.payload is not None:
            body.update(self.payload)
        return body


def round_money(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


# Locks ----------------------------------------------------------------------

def lock_barang(barang_ids):
    """Lock barang rows and their stock rows in id order. Call inside atomic()."""
    ids = sorted(set(barang_ids))
    if not ids:
        return {}
    rows = {row.pk: row for row in Barang.objects.select_for_update().filter(pk__in=ids).order_by('pk')}
    list(Stock.objects.select_for_update().filter(barang_id__in=ids).order_by('pk').values_list('pk', flat=True))
    return rows


# Claims ---------------------------------------------------------------------

def _sum_subquery(model, total_field='qty'):
    return Coalesce(
        Subquery(
            model.objects.filter(stock_reservasi=OuterRef('pk'))
            .values('stock_reservasi')
            .annotate(total=Sum(total_field))
            .values('total')[:1],
            output_field=IntegerField(),
        ),
        Value(0),
    )


def claims_with_sisa():
    """StockReservasi annotated with ``sisa`` (qty_sisa computed in SQL)."""
    return StockReservasi.objects.annotate(
        batal_total=_sum_subquery(BatalReservasi),
        packing_total=_sum_subquery(ReservasiPacking),
    ).annotate(sisa_db=F('qty') - F('batal_total') - F('packing_total'))


def open_claims():
    return claims_with_sisa().filter(sisa_db__gt=0)


def open_sisa_by_row(barang_ids):
    """{(barang_id, lokasi_id): open qty_sisa} for these barang."""
    totals = defaultdict(int)
    rows = open_claims().filter(work_order_detail__barang_id__in=list(barang_ids)).values_list(
        'work_order_detail__barang_id', 'lokasi_id', 'sisa_db'
    )
    for barang_id, lokasi_id, sisa in rows:
        totals[(barang_id, lokasi_id)] += sisa
    return totals


# Sellable lokasi --------------------------------------------------------------

def sellable_walk():
    """Lokasi ids a reserve can take, in the reserve walk order.

    Active gudang other than HIL01 and RSK01 in id order. Inside each, its active rak in
    id order, then the gudang's own row.
    """
    gudang_ids = list(
        LokasiStock.objects.filter(tipe=LokasiStock.Tipe.GUDANG, aktif=True)
        .exclude(pk__in=NOT_SELLABLE)
        .order_by('pk')
        .values_list('pk', flat=True)
    )
    rak_by_gudang = defaultdict(list)
    for rak_id, gudang_id in (
        LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK, aktif=True, gudang_id__in=gudang_ids)
        .order_by('pk')
        .values_list('pk', 'gudang_id')
    ):
        rak_by_gudang[gudang_id].append(rak_id)
    walk = []
    for gudang_id in gudang_ids:
        walk.extend(rak_by_gudang[gudang_id])
        walk.append(gudang_id)
    return walk


def stock_qty_by_row(barang_ids, lokasi_ids=None):
    qs = Stock.objects.filter(barang_id__in=list(barang_ids))
    if lokasi_ids is not None:
        qs = qs.filter(lokasi_id__in=list(lokasi_ids))
    return {(b, l): q for b, l, q in qs.values_list('barang_id', 'lokasi_id', 'qty')}


def available_rows(barang_id, walk=None):
    """[(lokasi_id, available)] on sellable rows in walk order, available > 0."""
    walk = sellable_walk() if walk is None else walk
    qty = stock_qty_by_row([barang_id], walk)
    sisa = open_sisa_by_row([barang_id])
    rows = []
    for lokasi_id in walk:
        available = qty.get((barang_id, lokasi_id), 0) - sisa.get((barang_id, lokasi_id), 0)
        if available > 0:
            rows.append((lokasi_id, available))
    return rows


def computer_stock(barang_ids, walk=None):
    """{barang_id: computer stock}. Missing barang count as 0."""
    barang_ids = list(set(barang_ids))
    walk = sellable_walk() if walk is None else walk
    walk_set = set(walk)
    result = {barang_id: 0 for barang_id in barang_ids}
    for (barang_id, lokasi_id), qty in stock_qty_by_row(barang_ids, walk).items():
        result[barang_id] += qty
    for (barang_id, lokasi_id), sisa in open_sisa_by_row(barang_ids).items():
        if lokasi_id in walk_set:
            result[barang_id] -= sisa
    return result


def take_slices(barang_id, qty, walk=None):
    """Slices [(lokasi_id, take)] covering ``qty`` from available stock, or None if short."""
    needed = qty
    slices = []
    for lokasi_id, available in available_rows(barang_id, walk):
        if needed <= 0:
            break
        take = min(available, needed)
        slices.append((lokasi_id, take))
        needed -= take
    if needed > 0:
        return None
    return slices


# Lokasi checks ----------------------------------------------------------------

def require_lokasi(lokasi_id, tipe):
    row = LokasiStock.objects.filter(pk=lokasi_id).first()
    if row is None or not row.aktif or row.tipe != tipe:
        raise PostError(f'Stock lokasi {lokasi_id} harus terdaftar, aktif, dan bertipe {tipe}.')
    return row


def konsinyasi_lokasi_for(customer_lokasi_id):
    rows = list(
        LokasiStock.objects.filter(
            tipe=LokasiStock.Tipe.KONSINYASI,
            aktif=True,
            customer_lokasi_id=customer_lokasi_id,
        )[:2]
    )
    return rows[0] if len(rows) == 1 else None


# Writes -----------------------------------------------------------------------

def _change_row(barang_id, lokasi_id, delta, today):
    row = Stock.objects.select_for_update().filter(barang_id=barang_id, lokasi_id=lokasi_id).first()
    if row is None:
        if delta < 0:
            raise PostError(f'Stock {barang_id} di {lokasi_id} tidak cukup.')
        row = Stock(barang_id=barang_id, lokasi_id=lokasi_id, qty=0)
    new_qty = row.qty + delta
    if new_qty < 0:
        raise PostError(f'Stock {barang_id} di {lokasi_id} tidak cukup.')
    if new_qty != row.qty or row.pk is None:
        row.qty = new_qty
        row.update_terakhir = today
        row.save()
    return row


def post_log(*, barang_id, dari_id, ke_id, qty, reference_doc, user, when=None):
    """Write one StockLog and apply it: dari changes by -qty, ke by +qty."""
    if qty == 0:
        return None
    when = when or timezone.now()
    today = timezone.localdate(when)
    log = StockLog(
        tanggal=when,
        barang_id=barang_id,
        dari_id=dari_id,
        ke_id=ke_id,
        reference_doc=reference_doc,
        qty=qty,
        user=user,
    )
    log.save()
    # Apply the side that decreases first so a shortfall fails before any increase.
    if qty > 0:
        _change_row(barang_id, dari_id, -qty, today)
        _change_row(barang_id, ke_id, qty, today)
    else:
        _change_row(barang_id, ke_id, qty, today)
        _change_row(barang_id, dari_id, -qty, today)
    return log


def set_stock_qty(barang_id, lokasi_id, qty):
    row = Stock.objects.select_for_update().filter(barang_id=barang_id, lokasi_id=lokasi_id).first()
    if row is None:
        row = Stock(barang_id=barang_id, lokasi_id=lokasi_id, qty=0)
    if row.qty != qty or row.pk is None:
        row.qty = qty
        row.update_terakhir = timezone.localdate()
        row.save()
    return row


def stock_qty(barang_id, lokasi_id):
    return (
        Stock.objects.filter(barang_id=barang_id, lokasi_id=lokasi_id).values_list('qty', flat=True).first()
        or 0
    )
