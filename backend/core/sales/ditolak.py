"""Order Ditolak: read-only list and detail. Written only by reserve.allocate.

Map: map/objects/outbound/order-ditolak.md.
"""

from datetime import datetime

from django.db.models import Q

from core.errors import PostError
from core.models import OrderDitolak

from .orders import kind_of, load_order

ORDER_HEADERS = ('sales_order', 'konsinyasi_order', 'transfer_order')


def _parse_date(text):
    try:
        return datetime.strptime(text, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def queryset(params):
    """OrderDitolak filtered by type, customer, online_store, order, tanggal_dari, tanggal_sampai."""
    qs = OrderDitolak.objects.select_related('dokumen__user', 'order').order_by('-tanggal', '-pk')
    codes = {c.strip() for c in (params.get('type') or '').upper().split(',') if c.strip()}
    if codes:
        qs = qs.filter(order__document_type__in=codes)
    customer = (params.get('customer') or '').strip().upper()
    if customer:
        match = Q()
        for name in ORDER_HEADERS:
            match |= Q(**{f'order__{name}__customer_lokasi__customer_id': customer})
        qs = qs.filter(match)
    store = (params.get('online_store') or '').strip()
    if store:
        qs = qs.filter(order__online_order__online_store_id=store)
    order = (params.get('order') or '').strip()
    if order:
        qs = qs.filter(order_id__icontains=order)
    dari = _parse_date(params.get('tanggal_dari'))
    if dari:
        qs = qs.filter(tanggal__gte=dari)
    sampai = _parse_date(params.get('tanggal_sampai'))
    if sampai:
        qs = qs.filter(tanggal__lte=sampai)
    return qs


def _party(order_id):
    kind, order = load_order(order_id)
    if kind is None or order is None:
        return {}
    if kind.customer:
        customer = order.customer_lokasi.customer
        return {'customer': customer.pk, 'customer_nama': customer.nama}
    return {'online_store': order.online_store_id, 'online_store_name': order.online_store.name}


def serialize(od, *, detail=False):
    lines = list(od.details.select_related('barang').order_by('barang_id'))
    data = {
        'id': od.pk,
        'order': od.order_id,
        'type': kind_of(od.order_id).code,
        'tanggal': od.tanggal.isoformat(),
        'user': od.dokumen.user.username,
        'dibuat': od.dokumen.dibuat.isoformat(),
        'lines_count': len(lines),
        'qty_ditolak': sum(line.qty_ditolak for line in lines),
        **_party(od.order_id),
    }
    if detail:
        data['lines'] = [
            {
                'barang': line.barang_id,
                'nama': line.barang.nama,
                'satuan': line.barang.satuan,
                'qty_diminta': line.qty_diminta,
                'min_qty_diminta': line.min_qty_diminta,
                'qty_komputer': line.qty_komputer,
                'qty_alokasi': line.qty_alokasi,
                'qty_ditolak': line.qty_ditolak,
                'alasan': line.alasan,
            }
            for line in lines
        ]
    return data


def load(pk):
    od = OrderDitolak.objects.select_related('dokumen__user', 'order').filter(pk=pk).first()
    if od is None:
        raise PostError('Order ditolak tidak ditemukan.', status=404)
    return od


def for_order(order_id):
    """The OrderDitolak id of an order, or None."""
    return OrderDitolak.objects.filter(order_id=order_id).values_list('pk', flat=True).first()
