from django.conf import settings
from django.db.models import Exists, OuterRef, Q
from rest_framework import status
from rest_framework.response import Response

from core.models import (
    Barang,
    BarangPindah,
    LokasiStock,
    PenerimaanBarang,
    PurchaseOrder,
    Stock,
    Supplier,
)
from core.registration.views import MasterPagination, master_api
from core.sales.stock import PostError, open_sisa_by_row

from . import saran, service


def _error(exc):
    return Response(exc.body(), status=exc.status)


def _data(request):
    return request.data if isinstance(request.data, dict) else {}


@master_api(['GET', 'POST'])
def po_collection(request):
    if request.method == 'POST':
        data = _data(request)
        try:
            po = service.create_po(data.get('header'), data.get('lines'), request.user)
        except PostError as exc:
            return _error(exc)
        return Response(service.serialize_po(service.load_po(po.pk), detail=True), status=status.HTTP_201_CREATED)

    received = PenerimaanBarang.objects.filter(purchase_order_id=OuterRef('pk'))
    qs = PurchaseOrder.objects.select_related('dokumen', 'dokumen__user', 'supplier').annotate(
        is_received=Exists(received),
    )
    state = (request.query_params.get('status') or '').upper()
    if state == 'OPEN':
        qs = qs.filter(batal=False, is_received=False)
    elif state == 'RECEIVED':
        qs = qs.filter(is_received=True)
    elif state == 'CANCELLED':
        qs = qs.filter(batal=True)
    supplier = (request.query_params.get('supplier') or '').strip().upper()
    if supplier:
        qs = qs.filter(supplier_id=supplier)
    query = (request.query_params.get('q') or '').strip()
    if query:
        qs = qs.filter(
            Q(pk__icontains=query) | Q(supplier__nama__icontains=query) | Q(supplier_id__icontains=query)
            | Q(details__barang_id=query) | Q(details__barang__nama__icontains=query)
        ).distinct()
    paginator = MasterPagination()
    page = paginator.paginate_queryset(qs.order_by('-tanggal', '-pk'), request)
    return paginator.get_paginated_response([service.serialize_po(po) for po in page])


@master_api(['GET', 'PUT'])
def po_detail(request, pk):
    try:
        if request.method == 'PUT':
            data = _data(request)
            service.edit_po(pk, data.get('header'), data.get('lines'), request.user)
        return Response(service.serialize_po(service.load_po(pk), detail=True))
    except PostError as exc:
        return _error(exc)


@master_api(['POST'])
def po_cancel(request, pk):
    try:
        service.cancel_po(pk, request.user)
        return Response(service.serialize_po(service.load_po(pk), detail=True))
    except PostError as exc:
        return _error(exc)


@master_api(['POST'])
def po_receive(request, pk):
    try:
        pb, released = service.receive(pk, _data(request), request.user)
    except PostError as exc:
        return _error(exc)
    body = service.serialize_po(service.load_po(pk), detail=True)
    body['released_work_orders'] = released
    return Response(body, status=status.HTTP_201_CREATED)


@master_api(['POST'])
def po_correct(request, pk):
    try:
        edit, released = service.correct(pk, _data(request), request.user)
    except PostError as exc:
        return _error(exc)
    body = service.serialize_po(service.load_po(pk), detail=True)
    body['created_edit'] = edit.pk
    body['released_work_orders'] = released
    return Response(body, status=status.HTTP_201_CREATED)


@master_api(['GET'])
def supplier_lookup(request):
    query = (request.query_params.get('q') or '').strip()
    qs = Supplier.objects.filter(aktif=True)
    if query:
        qs = qs.filter(Q(pk__icontains=query) | Q(nama__icontains=query))
    return Response([
        {'id': row.pk, 'nama': row.nama, 'termin_hari': row.termin_hari}
        for row in qs.order_by('pk')[:30]
    ])


@master_api(['GET'])
def barang_lookup(request):
    """Barang by id, barcode, or name, with the last buy price for the supplier given."""
    query = (request.query_params.get('q') or '').strip()
    supplier = (request.query_params.get('supplier') or '').strip().upper()
    ids = [value for value in (request.query_params.get('ids') or '').split(',') if value]
    qs = Barang.objects.all()
    if ids:
        qs = qs.filter(pk__in=ids)
    else:
        qs = qs.filter(aktif=True)
        if query:
            qs = qs.filter(Q(pk__icontains=query) | Q(barcode=query) | Q(nama__icontains=query))
    rows = []
    for barang in qs.order_by('pk')[:30 if not ids else 100]:
        rows.append({
            'id': barang.pk,
            'nama': barang.nama,
            'barcode': barang.barcode or '',
            'satuan': barang.satuan,
            'aktif': barang.aktif,
            'last_price': format(service.last_buy_price(supplier, barang), 'f'),
        })
    return Response(rows)


@master_api(['GET'])
def gudang_lookup(request):
    """The one gudang and the active rak (every rak is a shelf of that gudang)."""
    gudang = LokasiStock.objects.filter(pk=settings.GUDANG_ID).first()
    rak = LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK, aktif=True).order_by('pk')
    return Response({
        'id': settings.GUDANG_ID,
        'nama': gudang.nama if gudang else '',
        'ready': bool(gudang and gudang.aktif and gudang.tipe == LokasiStock.Tipe.LANTAI),
        'rak': [{'id': row.pk, 'nama': row.nama} for row in rak],
    })


@master_api(['GET'])
def stock_at(request):
    """Stock of one barang on the gudang and every rak, with what is free of claims."""
    barang = (request.query_params.get('barang') or '').strip()
    rak_ids = LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK).order_by('pk').values_list('pk', flat=True)
    lokasi = [settings.GUDANG_ID, *rak_ids]
    qty = dict(Stock.objects.filter(barang_id=barang, lokasi_id__in=lokasi).values_list('lokasi_id', 'qty'))
    sisa = open_sisa_by_row([barang])
    return Response([
        {
            'lokasi': row,
            'qty': qty.get(row, 0),
            'available': qty.get(row, 0) - sisa.get((barang, row), 0),
        }
        for row in lokasi
        if row == settings.GUDANG_ID or qty.get(row, 0)
    ])


@master_api(['GET', 'POST'])
def putaway_collection(request):
    if request.method == 'POST':
        try:
            move = service.putaway(_data(request), request.user)
        except PostError as exc:
            return _error(exc)
        move = BarangPindah.objects.select_related('dokumen__user', 'barang').get(pk=move.pk)
        return Response(service.serialize_move(move), status=status.HTTP_201_CREATED)
    qs = BarangPindah.objects.select_related('dokumen', 'dokumen__user', 'barang')
    barang = (request.query_params.get('barang') or '').strip()
    if barang:
        qs = qs.filter(barang_id=barang)
    paginator = MasterPagination()
    page = paginator.paginate_queryset(qs.order_by('-dokumen__dibuat'), request)
    return paginator.get_paginated_response([service.serialize_move(move) for move in page])


@master_api(['GET'])
def saran_collection(request):
    """Saran Purchase Order rows: ?status=PENDING|DALAM_PROSES|FULFILLED|DISMISSED|ALL, ?supplier=, ?q=."""
    paginator = MasterPagination()
    page = paginator.paginate_queryset(saran.queryset(request.query_params), request)
    response = paginator.get_paginated_response([saran.serialize(row) for row in page])
    response.data['counts'] = saran.counts()
    response.data['can_dismiss'] = saran.can_dismiss(request.user)
    return response


@master_api(['GET'])
def saran_suppliers(request):
    """PENDING saran per supplier."""
    return Response({'results': saran.suppliers(), 'counts': saran.counts(), 'can_dismiss': saran.can_dismiss(request.user)})


@master_api(['GET'])
def saran_for_supplier(request, supplier):
    """Every PENDING saran of one supplier, unpaginated, to prefill a Purchase Order."""
    rows = saran.queryset({'status': saran.PENDING, 'supplier': supplier})
    return Response({'results': [saran.serialize(row) for row in rows]})


@master_api(['POST'])
def saran_dismiss(request):
    """POST {saran: [ids], alasan}: set PENDING saran aside. Only the System Controls dismiss list."""
    data = _data(request)
    try:
        ids = saran.dismiss(data.get('saran'), data.get('alasan'), request.user)
    except PostError as exc:
        return _error(exc)
    return Response({'dismissed': ids, 'counts': saran.counts()})
