from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response

from core.api import (
    Pagination,
    admin_api,
    csv_response,
    discard_pending,
    error_response,
    pending_file,
    read_csv_upload,
    request_data,
    store_pending,
)
from core.errors import PostError
from core.models import KonsinyasiPenjualan, LokasiCustomer, ReferenceDocument
from core.stock import computer_stock, konsinyasi_lokasi_for

from . import csv_import, ditolak, fulfillment, konsinyasi, orders, reserve
from .state import PENDING, STATES


# Orders ------------------------------------------------------------------------------

def _order_summary(kind, order, stock_cache):
    lines = orders.details_of(kind, order)
    state, work_order = reserve.order_overview(kind, order, lines)
    data = orders.serialize_header(kind, order)
    wo_lines = {}
    held = {}
    if work_order is not None:
        wo_lines = {d.barang_id: d for d in work_order.details.all()}
    if state == PENDING:
        # Stock this PENDING order holds (Reserve stock); it has no work order yet.
        held = reserve.held_by_barang(order.pk)
        # Live, not stored: what a PENDING order is waiting for.
        missing = [line.barang_id for line in lines if line.barang_id not in stock_cache]
        if missing:
            stock_cache.update(computer_stock(missing))

    def line_json(line):
        item = orders.serialize_line(kind, line)
        if state == PENDING:
            item['computer_stock'] = stock_cache.get(line.barang_id, 0)
            item['qty_reserved'] = held.get(line.barang_id, 0)
        elif work_order is not None:
            detail = wo_lines.get(line.barang_id)
            item['qty_order'] = detail.qty_order if detail else 0
            item['qty_ketemu'] = detail.qty_ketemu if detail else 0
        return item

    data.update({
        'state': state,
        'work_order': work_order.pk if work_order else None,
        'order_ditolak': ditolak.for_order(order.pk),
        'can_cancel': state == PENDING and kind.customer,
        'can_reserve': state == PENDING and kind.customer,
        'qty_reserved': sum(held.values()),
        'can_delivery_edit': bool(work_order and state == 'CLOSED' and fulfillment.can_delivery_edit(work_order, state)),
        'lines': [line_json(line) for line in lines],
    })
    return data


@admin_api(['GET'])
def order_collection(request):
    # New orders come only from the CSV import.
    qs = ReferenceDocument.objects.filter(document_type__in=('SO', 'KO', 'TO', 'OO'))
    # type and state take one value or a comma-separated list.
    codes = {c.strip() for c in (request.query_params.get('type') or '').upper().split(',')} & set(orders.KINDS)
    if codes:
        qs = qs.filter(document_type__in=codes)
    query = (request.query_params.get('q') or '').strip()
    if query:
        qs = qs.filter(
            Q(pk__icontains=query)
            | Q(sales_order__customer_lokasi__customer__nama__icontains=query)
            | Q(konsinyasi_order__customer_lokasi__customer__nama__icontains=query)
            | Q(transfer_order__customer_lokasi__customer__nama__icontains=query)
            | Q(online_order__online_store__name__icontains=query)
        )
    wanted_states = {c.strip() for c in (request.query_params.get('state') or '').upper().split(',')} & set(STATES)
    stock_cache = {}
    if wanted_states:
        # State is derived, so filter in Python.
        items = []
        for doc_id in qs.order_by('-dibuat').values_list('pk', flat=True):
            kind, order = orders.load_order(doc_id)
            summary = _order_summary(kind, order, stock_cache)
            if summary['state'] in wanted_states:
                items.append(summary)
        paginator = Pagination()
        page = paginator.paginate_queryset(items, request)
        return paginator.get_paginated_response(page)
    paginator = Pagination()
    page = paginator.paginate_queryset(list(qs.order_by('-dibuat').values_list('pk', flat=True)), request)
    items = []
    for doc_id in page:
        kind, order = orders.load_order(doc_id)
        items.append(_order_summary(kind, order, stock_cache))
    return paginator.get_paginated_response(items)


def _with_retur(kind, order, data):
    """An SO / OO page also lists its retur (SR / OR) and whether a new one can be entered."""
    from core.retur import customer as retur

    data['retur'] = retur.for_order(order.pk)
    data['can_retur'] = False
    if kind.code in ('SO', 'OO') and data['state'] == 'CLOSED':
        code = 'SR' if kind.code == 'SO' else 'OR'
        data['can_retur'] = bool(retur.bisa_diretur(retur.KINDS[code], order))
    return data


@admin_api(['GET'])
def order_detail(request, pk):
    kind, order = orders.load_order(pk)
    if order is None:
        return Response({'detail': 'Order tidak ditemukan.'}, status=404)
    return Response(_with_retur(kind, order, _order_summary(kind, order, {})))


@admin_api(['PATCH'])
def order_alamat(request, pk):
    try:
        orders.update_jenis_alamat(pk, str(request_data(request).get('jenis_alamat') or ''))
    except PostError as exc:
        return error_response(exc)
    kind, order = orders.load_order(pk)
    return Response(_order_summary(kind, order, {}))


@admin_api(['POST'])
def order_cancel(request, pk):
    try:
        released = reserve.cancel_order(pk, request.user)
    except PostError as exc:
        return error_response(exc)
    kind, order = orders.load_order(pk)
    return Response({**_order_summary(kind, order, {}), 'released_work_orders': released})


def _order_ids(request):
    raw = request_data(request).get('orders')
    return raw if isinstance(raw, list) else []


@admin_api(['POST'])
def order_reserve_preview(request):
    try:
        return Response(reserve.preview_reserve(_order_ids(request)))
    except PostError as exc:
        return error_response(exc)


@admin_api(['POST'])
def order_reserve(request):
    try:
        return Response(reserve.post_reserve(_order_ids(request), request.user), status=status.HTTP_201_CREATED)
    except PostError as exc:
        return error_response(exc)


# Order Ditolak ------------------------------------------------------------------------

@admin_api(['GET'])
def order_ditolak_collection(request):
    paginator = Pagination()
    page = paginator.paginate_queryset(ditolak.queryset(request.query_params), request)
    return paginator.get_paginated_response([ditolak.serialize(item) for item in page])


@admin_api(['GET'])
def order_ditolak_detail(request, pk):
    try:
        return Response(ditolak.serialize(ditolak.load(pk), detail=True))
    except PostError as exc:
        return error_response(exc)


# Order CSV ----------------------------------------------------------------------------

def _file_kind(request):
    code = (request.query_params.get('type') or '').upper()
    return code if code in orders.KINDS else None


def _chosen(request):
    """customer_lokasi and jenis_alamat picked in the upload window (query string of import and confirm)."""
    return {name: request.query_params.get(name, '') for name in csv_import.CHOSEN}


@admin_api(['GET'])
def order_lokasi(request):
    """Lokasi customer to pick in the order upload window, with the address each jenis alamat gives.
    Active customers only; for KO only lokasi with exactly one active konsinyasi lokasi."""
    code = _file_kind(request)
    rows = []
    for lokasi in LokasiCustomer.objects.select_related('customer').filter(customer__aktif=True).order_by('customer_id', 'pk'):
        konsinyasi = konsinyasi_lokasi_for(lokasi.pk) if code == 'KO' else None
        if code == 'KO' and konsinyasi is None:
            continue
        rows.append({
            'id': lokasi.pk,
            'customer': lokasi.customer_id,
            'customer_nama': lokasi.customer.nama,
            'nama_pic': lokasi.nama_pic,
            'no_hp': lokasi.no_hp,
            'konsinyasi_lokasi': konsinyasi.pk if konsinyasi else None,
            'alamat': {
                'ALAMAT_KIRIM': lokasi.alamat_kirim,
                'ALAMAT_TOKO': lokasi.alamat_toko,
                'ALAMAT_PT': lokasi.customer.alamat,
            },
        })
    return Response({'results': rows})


@admin_api(['GET'])
def order_template(request):
    code = _file_kind(request)
    if code is None:
        return Response({'detail': 'Tipe order harus SO, KO, TO, atau OO.'}, status=400)
    return csv_response(f'order-{code}.csv', csv_import.template_csv(csv_import.order_file_spec(code)))


@admin_api(['POST', 'DELETE'])
def order_import(request):
    code = _file_kind(request)
    if code is None:
        return Response({'detail': 'Tipe order harus SO, KO, TO, atau OO.'}, status=400)
    key = csv_import.order_file_spec(code).key
    if request.method == 'DELETE':
        discard_pending(request.user, key)
        return Response({'detail': 'File dibatalkan.'})
    text, failure = read_csv_upload(request)
    if failure:
        return failure
    store_pending(request.user, key, text)
    preview, _ = csv_import.inspect_orders(code, text, _chosen(request))
    return Response(preview)


@admin_api(['POST'])
def order_import_confirm(request):
    code = _file_kind(request)
    if code is None:
        return Response({'detail': 'Tipe order harus SO, KO, TO, atau OO.'}, status=400)
    pending = pending_file(request.user, csv_import.order_file_spec(code).key)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=404)
    result, failure = csv_import.confirm_orders(code, pending.body, request.user, _chosen(request))
    if failure:
        return Response(failure, status=400)
    pending.delete()
    return Response(result, status=status.HTTP_201_CREATED)


@admin_api(['POST'])
def grid_csv(request):
    grid = str(request.query_params.get('grid') or '')
    text, failure = read_csv_upload(request)
    if failure:
        return failure
    try:
        return Response(csv_import.grid_rows(grid, text))
    except PostError as exc:
        return error_response(exc)


# Work orders ---------------------------------------------------------------------

def _wo_call(func, *args, created=False, **kwargs):
    try:
        result = func(*args, **kwargs)
    except PostError as exc:
        return error_response(exc)
    return Response(result, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@admin_api(['GET'])
def work_order_detail(request, pk):
    return _wo_call(fulfillment.work_order_detail, pk)


@admin_api(['GET'])
def print_view(request, pk):
    return _wo_call(fulfillment.print_data, pk)


@admin_api(['GET', 'POST'])
def load_view(request, pk):
    if request.method == 'GET':
        return _wo_call(fulfillment.preview_load, pk)
    return _wo_call(fulfillment.post_load, pk, request.user, created=True)


@admin_api(['POST'])
def agreement_preview(request, pk):
    data = request_data(request)
    return _wo_call(fulfillment.preview_agreement, pk, data.get('entries'), data.get('alasan'), data.get('tanggal'))


@admin_api(['POST'])
def agreement_post(request, pk):
    data = request_data(request)
    return _wo_call(
        fulfillment.post_agreement, pk, request.user, data.get('entries'), data.get('alasan'), data.get('tanggal'),
        created=True,
    )


@admin_api(['POST'])
def delivery_edit_preview(request, pk):
    data = request_data(request)
    return _wo_call(fulfillment.preview_delivery_edit, pk, data.get('entries'), data.get('alasan'), data.get('tanggal'))


@admin_api(['POST'])
def delivery_edit_post(request, pk):
    data = request_data(request)
    return _wo_call(
        fulfillment.post_delivery_edit, pk, request.user, data.get('entries'), data.get('alasan'), data.get('tanggal'),
        created=True,
    )


@admin_api(['GET'])
def faktur_view(request, pk):
    try:
        result = fulfillment.faktur_csv(pk)
    except PostError as exc:
        return error_response(exc)
    if result is None:
        return Response({'detail': 'Tidak ada file faktur untuk work order ini.'}, status=404)
    return csv_response(*result)


# Konsinyasi penjualan ---------------------------------------------------------------

@admin_api(['GET', 'POST'])
def kp_collection(request):
    if request.method == 'POST':
        data = request_data(request)
        try:
            doc_id = konsinyasi.create_from_form(data.get('header'), data.get('lines'), request.user)
        except PostError as exc:
            return error_response(exc)
        return Response(konsinyasi.serialize(konsinyasi.load(doc_id), detail=True), status=201)
    qs = KonsinyasiPenjualan.objects.select_related('dokumen__user', 'lokasi', 'lokasi__customer_lokasi')
    lokasi = (request.query_params.get('lokasi') or '').strip().upper()
    if lokasi:
        qs = qs.filter(lokasi_id=lokasi)
    paginator = Pagination()
    page = paginator.paginate_queryset(qs.order_by('-periode', '-pk'), request)
    return paginator.get_paginated_response([konsinyasi.serialize(item) for item in page])


@admin_api(['POST'])
def kp_preview(request):
    data = request_data(request)
    group, errors = konsinyasi.validate_form(data.get('header'), data.get('lines'))
    return Response({
        'lines': konsinyasi.preview_lines(group),
        'errors': errors,
        'can_post': not errors,
    })


@admin_api(['GET'])
def kp_detail(request, pk):
    try:
        return Response(konsinyasi.serialize(konsinyasi.load(pk), detail=True))
    except PostError as exc:
        return error_response(exc)


@admin_api(['GET'])
def kp_download(request, pk):
    try:
        return csv_response(*konsinyasi.download_csv(pk))
    except PostError as exc:
        return error_response(exc)


@admin_api(['GET'])
def kp_template(request):
    return csv_response('konsinyasi-penjualan.csv', csv_import.template_csv(csv_import.KP_SPEC))


@admin_api(['POST', 'DELETE'])
def kp_import(request):
    key = csv_import.KP_SPEC.key
    if request.method == 'DELETE':
        discard_pending(request.user, key)
        return Response({'detail': 'File dibatalkan.'})
    text, failure = read_csv_upload(request)
    if failure:
        return failure
    store_pending(request.user, key, text)
    preview, _ = csv_import.inspect_konsinyasi(text)
    return Response(preview)


@admin_api(['POST'])
def kp_import_confirm(request):
    pending = pending_file(request.user, csv_import.KP_SPEC.key)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=404)
    created, failure = csv_import.confirm_konsinyasi(pending.body, request.user)
    if failure:
        return Response(failure, status=400)
    pending.delete()
    return Response({'created': created}, status=status.HTTP_201_CREATED)
