"""Admin API for retur. Map: map/processes/retur-customer.md, map/processes/retur-pembelian.md.

The warehouse app's Retur screen is in core/warehouse/views.py (counting.py here).
"""

from rest_framework import status
from rest_framework.response import Response

from core.api import Pagination, admin_api, csv_response, error_response, request_data
from core.errors import PostError

from . import customer, pembelian


def _call(func, *args, created=False):
    try:
        result = func(*args)
    except PostError as exc:
        return error_response(exc)
    return Response(result, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


# Customer retur (SR / OR / KR / TR) ------------------------------------------------------

@admin_api(['GET', 'POST'])
def customer_collection(request):
    """GET: retur, newest first; ``type`` and ``state`` take one value or a comma list, ``q`` searches.
    POST {type, header: {sumber, tanggal, alasan, keterangan}, lines: [{barang, qty}]}: enter one."""
    if request.method == 'POST':
        data = request_data(request)

        def enter():
            doc_id = customer.create(data.get('type'), data.get('header'), data.get('lines'), request.user)
            return customer.serialize(*customer.load(doc_id), detail=True)

        return _call(enter, created=True)
    codes = [code.strip() for code in (request.query_params.get('type') or '').upper().split(',') if code.strip()]
    wanted = {c.strip() for c in (request.query_params.get('state') or '').upper().split(',')} & set(customer.STATES)
    ids = customer.list_ids(codes or None, request.query_params.get('q'))
    paginator = Pagination()
    if wanted:
        # State is derived, so filter in Python.
        items = [item for item in (customer.serialize(*customer.load(doc_id)) for doc_id in ids) if item['state'] in wanted]
        return paginator.get_paginated_response(paginator.paginate_queryset(items, request))
    page = paginator.paginate_queryset(ids, request)
    return paginator.get_paginated_response([customer.serialize(*customer.load(doc_id)) for doc_id in page])


@admin_api(['POST'])
def customer_preview(request):
    data = request_data(request)
    return _call(customer.preview, data.get('type'), data.get('header'), data.get('lines'))


@admin_api(['GET'])
def customer_sumber(request):
    """Sumber a new retur of ``type`` can still take from (``q`` searches)."""
    return _call(lambda: {'results': customer.sumber_options(request.query_params.get('type'), request.query_params.get('q'))})


@admin_api(['GET'])
def customer_sumber_detail(request, code, pk):
    return _call(customer.sumber_detail, code, pk)


@admin_api(['GET'])
def customer_detail(request, pk):
    return _call(lambda: customer.serialize(*customer.load(pk), detail=True))


@admin_api(['POST'])
def customer_cancel(request, pk):
    def batal():
        customer.cancel(pk, request.user)
        return customer.serialize(*customer.load(pk), detail=True)

    return _call(batal)


@admin_api(['GET'])
def customer_nota(request, pk):
    try:
        result = customer.nota_csv(pk)
    except PostError as exc:
        return error_response(exc)
    if result is None:
        return Response({'detail': 'Tidak ada Nota Retur untuk retur ini.'}, status=404)
    return csv_response(*result)


# Purchase retur (PR) ------------------------------------------------------------------------

@admin_api(['GET', 'POST'])
def pembelian_collection(request):
    """GET: PR, newest first (``q`` searches). POST {header: {supplier, tanggal, alasan, keterangan},
    lines: [{barang, qty, dpp, ppn}]}: post one; stock leaves the gudang at once."""
    if request.method == 'POST':
        data = request_data(request)

        def post():
            doc_id = pembelian.create(data.get('header'), data.get('lines'), request.user)
            return pembelian.serialize(pembelian.load(doc_id), detail=True)

        return _call(post, created=True)
    paginator = Pagination()
    page = paginator.paginate_queryset(pembelian.list_queryset(request.query_params.get('q')), request)
    return paginator.get_paginated_response([pembelian.serialize(item) for item in page])


@admin_api(['POST'])
def pembelian_preview(request):
    data = request_data(request)
    return _call(pembelian.preview, data.get('header'), data.get('lines'))


@admin_api(['GET'])
def pembelian_detail(request, pk):
    return _call(lambda: pembelian.serialize(pembelian.load(pk), detail=True))


@admin_api(['GET'])
def pembelian_nota(request, pk):
    try:
        return csv_response(*pembelian.nota_csv(pk))
    except PostError as exc:
        return error_response(exc)
