from django.conf import settings
from django.db.models import Exists, OuterRef, Q
from rest_framework import status
from rest_framework.response import Response

from core.api import Pagination, admin_api, error_response, request_data
from core.errors import PostError
from core.models import Barang, LokasiStock, PenerimaanBarang, PurchaseOrder, Supplier

from . import saran, service


@admin_api(['GET', 'POST'])
def po_collection(request):
    if request.method == 'POST':
        data = request_data(request)
        try:
            po = service.create_po(data.get('header'), data.get('lines'), request.user)
        except PostError as exc:
            return error_response(exc)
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
    paginator = Pagination()
    page = paginator.paginate_queryset(qs.order_by('-tanggal', '-pk'), request)
    return paginator.get_paginated_response([service.serialize_po(po) for po in page])


@admin_api(['GET', 'PUT'])
def po_detail(request, pk):
    try:
        if request.method == 'PUT':
            data = request_data(request)
            service.edit_po(pk, data.get('header'), data.get('lines'), request.user)
        return Response(service.serialize_po(service.load_po(pk), detail=True))
    except PostError as exc:
        return error_response(exc)


@admin_api(['POST'])
def po_cancel(request, pk):
    try:
        service.cancel_po(pk, request.user)
        return Response(service.serialize_po(service.load_po(pk), detail=True))
    except PostError as exc:
        return error_response(exc)


@admin_api(['POST'])
def po_receive(request, pk):
    try:
        pb, released = service.receive(pk, request_data(request), request.user)
    except PostError as exc:
        return error_response(exc)
    body = service.serialize_po(service.load_po(pk), detail=True)
    body['released_work_orders'] = released
    return Response(body, status=status.HTTP_201_CREATED)


@admin_api(['POST'])
def po_correct(request, pk):
    try:
        edit, released = service.correct(pk, request_data(request), request.user)
    except PostError as exc:
        return error_response(exc)
    body = service.serialize_po(service.load_po(pk), detail=True)
    body['created_edit'] = edit.pk
    body['released_work_orders'] = released
    return Response(body, status=status.HTTP_201_CREATED)


@admin_api(['GET'])
def supplier_lookup(request):
    query = (request.query_params.get('q') or '').strip()
    qs = Supplier.objects.filter(aktif=True)
    if query:
        qs = qs.filter(Q(pk__icontains=query) | Q(nama__icontains=query))
    return Response([
        {'id': row.pk, 'nama': row.nama, 'termin_hari': row.termin_hari}
        for row in qs.order_by('pk')[:30]
    ])


@admin_api(['GET'])
def barang_lookup(request):
    """Active barang by id, barcode, or name, with the last buy price for the supplier given."""
    query = (request.query_params.get('q') or '').strip()
    supplier = (request.query_params.get('supplier') or '').strip().upper()
    qs = Barang.objects.filter(aktif=True)
    if query:
        qs = qs.filter(Q(pk__icontains=query) | Q(barcode=query) | Q(nama__icontains=query))
    rows = []
    for barang in qs.order_by('pk')[:30]:
        rows.append({
            'id': barang.pk,
            'nama': barang.nama,
            'barcode': barang.barcode or '',
            'satuan': barang.satuan,
            'aktif': barang.aktif,
            'last_price': format(service.last_buy_price(supplier, barang), 'f'),
        })
    return Response(rows)


@admin_api(['GET'])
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


@admin_api(['GET'])
def saran_collection(request):
    """Saran Purchase Order rows: ?status=PENDING|DALAM_PROSES|FULFILLED|DISMISSED|ALL, ?supplier=, ?q=."""
    paginator = Pagination()
    page = paginator.paginate_queryset(saran.queryset(request.query_params), request)
    response = paginator.get_paginated_response([saran.serialize(row) for row in page])
    response.data['counts'] = saran.counts()
    response.data['can_dismiss'] = saran.can_dismiss(request.user)
    return response


@admin_api(['GET'])
def saran_suppliers(request):
    """PENDING saran per supplier."""
    return Response({'results': saran.suppliers(), 'counts': saran.counts(), 'can_dismiss': saran.can_dismiss(request.user)})


@admin_api(['GET'])
def saran_for_supplier(request, supplier):
    """Every PENDING saran of one supplier, unpaginated, to prefill a Purchase Order."""
    rows = saran.queryset({'status': saran.PENDING, 'supplier': supplier})
    return Response({'results': [saran.serialize(row) for row in rows]})


@admin_api(['POST'])
def saran_dismiss(request):
    """POST {saran: [ids], alasan}: set PENDING saran aside. Only the System Controls dismiss list."""
    data = request_data(request)
    try:
        ids = saran.dismiss(data.get('saran'), data.get('alasan'), request.user)
    except PostError as exc:
        return error_response(exc)
    return Response({'dismissed': ids, 'counts': saran.counts()})
