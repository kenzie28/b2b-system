from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

from core.models import KonsinyasiPenjualan, PendingMasterFile, ReferenceDocument
from core.registration.parsing import decode_csv, field_error
from core.registration.views import MAX_UPLOAD_BYTES, MasterPagination, master_api

from . import csv_import, ditolak, fulfillment, konsinyasi, orders, reserve
from .state import PENDING, STATES
from .stock import PostError, computer_stock


def _csv_response(filename, text):
    response = HttpResponse(text, content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _error(exc):
    return Response(exc.body(), status=exc.status)


def _data(request):
    return request.data if isinstance(request.data, dict) else {}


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


@master_api(['GET'])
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
        paginator = MasterPagination()
        page = paginator.paginate_queryset(items, request)
        return paginator.get_paginated_response(page)
    paginator = MasterPagination()
    page = paginator.paginate_queryset(list(qs.order_by('-dibuat').values_list('pk', flat=True)), request)
    items = []
    for doc_id in page:
        kind, order = orders.load_order(doc_id)
        items.append(_order_summary(kind, order, stock_cache))
    return paginator.get_paginated_response(items)


@master_api(['GET'])
def order_detail(request, pk):
    kind, order = orders.load_order(pk)
    if order is None:
        return Response({'detail': 'Order tidak ditemukan.'}, status=404)
    return Response(_order_summary(kind, order, {}))


@master_api(['PATCH'])
def order_alamat(request, pk):
    try:
        orders.update_jenis_alamat(pk, str(_data(request).get('jenis_alamat') or ''))
    except PostError as exc:
        return _error(exc)
    kind, order = orders.load_order(pk)
    return Response(_order_summary(kind, order, {}))


@master_api(['POST'])
def order_cancel(request, pk):
    try:
        released = reserve.cancel_order(pk, request.user)
    except PostError as exc:
        return _error(exc)
    kind, order = orders.load_order(pk)
    return Response({**_order_summary(kind, order, {}), 'released_work_orders': released})


def _order_ids(request):
    raw = _data(request).get('orders')
    return raw if isinstance(raw, list) else []


@master_api(['POST'])
def order_reserve_preview(request):
    try:
        return Response(reserve.preview_reserve(_order_ids(request)))
    except PostError as exc:
        return _error(exc)


@master_api(['POST'])
def order_reserve(request):
    try:
        return Response(reserve.post_reserve(_order_ids(request), request.user), status=status.HTTP_201_CREATED)
    except PostError as exc:
        return _error(exc)


# Order Ditolak ------------------------------------------------------------------------

@master_api(['GET'])
def order_ditolak_collection(request):
    paginator = MasterPagination()
    page = paginator.paginate_queryset(ditolak.queryset(request.query_params), request)
    return paginator.get_paginated_response([ditolak.serialize(item) for item in page])


@master_api(['GET'])
def order_ditolak_detail(request, pk):
    try:
        return Response(ditolak.serialize(ditolak.load(pk), detail=True))
    except PostError as exc:
        return _error(exc)


# Order CSV ----------------------------------------------------------------------------

def _file_kind(request):
    code = (request.query_params.get('type') or '').upper()
    return code if code in orders.KINDS else None


def _chosen(request):
    """customer_lokasi and jenis_alamat picked in the upload window (query string of import and confirm)."""
    return {name: request.query_params.get(name, '') for name in csv_import.CHOSEN}


@master_api(['GET'])
def order_lokasi(request):
    """Lokasi customer to pick in the order upload window, with the address each jenis alamat gives.
    Active customers only; for KO only lokasi with exactly one active konsinyasi lokasi."""
    from core.models import LokasiCustomer

    from .stock import konsinyasi_lokasi_for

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


@master_api(['GET'])
def order_template(request):
    code = _file_kind(request)
    if code is None:
        return Response({'detail': 'Tipe order harus SO, KO, TO, atau OO.'}, status=400)
    return _csv_response(f'order-{code}.csv', csv_import.template_csv(csv_import.order_file_spec(code)))


def _read_upload(request):
    upload = request.FILES.get('file')
    if upload is None:
        return None, Response({'detail': 'File wajib diisi.', 'errors': [field_error('File wajib diisi.', field='file')]}, status=400)
    raw = upload.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        return None, Response({'detail': 'File terlalu besar.', 'errors': [field_error('File terlalu besar.')]}, status=400)
    text, errors = decode_csv(raw)
    if errors:
        return None, Response({'detail': errors[0]['message'], 'errors': errors}, status=400)
    return text, None


def _store(user, key, text):
    PendingMasterFile.objects.update_or_create(
        user=user, model_key=key, defaults={'body': text, 'created_at': timezone.now()}
    )


def _pending(user, key):
    return PendingMasterFile.objects.filter(user=user, model_key=key).first()


@master_api(['POST', 'DELETE'])
def order_import(request):
    code = _file_kind(request)
    if code is None:
        return Response({'detail': 'Tipe order harus SO, KO, TO, atau OO.'}, status=400)
    key = csv_import.order_file_spec(code).key
    if request.method == 'DELETE':
        PendingMasterFile.objects.filter(user=request.user, model_key=key).delete()
        return Response({'detail': 'File dibatalkan.'})
    text, failure = _read_upload(request)
    if failure:
        return failure
    _store(request.user, key, text)
    preview, _ = csv_import.inspect_orders(code, text, _chosen(request))
    return Response(preview)


@master_api(['POST'])
def order_import_confirm(request):
    code = _file_kind(request)
    if code is None:
        return Response({'detail': 'Tipe order harus SO, KO, TO, atau OO.'}, status=400)
    pending = _pending(request.user, csv_import.order_file_spec(code).key)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=404)
    result, failure = csv_import.confirm_orders(code, pending.body, request.user, _chosen(request))
    if failure:
        return Response(failure, status=400)
    pending.delete()
    return Response(result, status=status.HTTP_201_CREATED)


@master_api(['POST'])
def grid_csv(request):
    grid = str(request.query_params.get('grid') or '')
    text, failure = _read_upload(request)
    if failure:
        return failure
    try:
        return Response(csv_import.grid_rows(grid, text))
    except PostError as exc:
        return _error(exc)


# Work orders ---------------------------------------------------------------------

def _wo_call(func, *args, created=False, **kwargs):
    try:
        result = func(*args, **kwargs)
    except PostError as exc:
        return _error(exc)
    return Response(result, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@master_api(['GET'])
def work_order_detail(request, pk):
    return _wo_call(fulfillment.work_order_detail, pk)


@master_api(['POST'])
def checkout_preview(request, pk):
    data = _data(request)
    return _wo_call(fulfillment.preview_checkout, pk, data.get('lokasi'), data.get('entries'))


@master_api(['POST'])
def checkout_post(request, pk):
    data = _data(request)
    return _wo_call(fulfillment.post_checkout, pk, request.user, data.get('lokasi'), data.get('entries'), created=True)


@master_api(['GET'])
def print_view(request, pk):
    return _wo_call(fulfillment.print_data, pk)


@master_api(['GET', 'POST'])
def load_view(request, pk):
    if request.method == 'GET':
        return _wo_call(fulfillment.preview_load, pk)
    return _wo_call(fulfillment.post_load, pk, request.user, created=True)


@master_api(['POST'])
def agreement_preview(request, pk):
    data = _data(request)
    return _wo_call(fulfillment.preview_agreement, pk, data.get('entries'), data.get('alasan'), data.get('tanggal'))


@master_api(['POST'])
def agreement_post(request, pk):
    data = _data(request)
    return _wo_call(
        fulfillment.post_agreement, pk, request.user, data.get('entries'), data.get('alasan'), data.get('tanggal'),
        created=True,
    )


@master_api(['POST'])
def delivery_edit_preview(request, pk):
    data = _data(request)
    return _wo_call(fulfillment.preview_delivery_edit, pk, data.get('entries'), data.get('alasan'), data.get('tanggal'))


@master_api(['POST'])
def delivery_edit_post(request, pk):
    data = _data(request)
    return _wo_call(
        fulfillment.post_delivery_edit, pk, request.user, data.get('entries'), data.get('alasan'), data.get('tanggal'),
        created=True,
    )


@master_api(['GET'])
def faktur_view(request, pk):
    try:
        result = fulfillment.faktur_csv(pk)
    except PostError as exc:
        return _error(exc)
    if result is None:
        return Response({'detail': 'Tidak ada file faktur untuk work order ini.'}, status=404)
    return _csv_response(*result)


# Konsinyasi penjualan ---------------------------------------------------------------

@master_api(['GET', 'POST'])
def kp_collection(request):
    if request.method == 'POST':
        data = _data(request)
        try:
            doc_id = konsinyasi.create_from_form(data.get('header'), data.get('lines'), request.user)
        except PostError as exc:
            return _error(exc)
        return Response(konsinyasi.serialize(konsinyasi.load(doc_id), detail=True), status=201)
    qs = KonsinyasiPenjualan.objects.select_related('dokumen__user', 'lokasi', 'lokasi__customer_lokasi')
    lokasi = (request.query_params.get('lokasi') or '').strip().upper()
    if lokasi:
        qs = qs.filter(lokasi_id=lokasi)
    paginator = MasterPagination()
    page = paginator.paginate_queryset(qs.order_by('-periode', '-pk'), request)
    return paginator.get_paginated_response([konsinyasi.serialize(item) for item in page])


@master_api(['POST'])
def kp_preview(request):
    data = _data(request)
    group, errors = konsinyasi.validate_form(data.get('header'), data.get('lines'))
    return Response({
        'lines': konsinyasi.preview_lines(group),
        'errors': errors,
        'can_post': not errors,
    })


@master_api(['GET'])
def kp_detail(request, pk):
    try:
        return Response(konsinyasi.serialize(konsinyasi.load(pk), detail=True))
    except PostError as exc:
        return _error(exc)


@master_api(['GET'])
def kp_download(request, pk):
    try:
        return _csv_response(*konsinyasi.download_csv(pk))
    except PostError as exc:
        return _error(exc)


@master_api(['GET'])
def kp_template(request):
    return _csv_response('konsinyasi-penjualan.csv', csv_import.template_csv(csv_import.KP_SPEC))


@master_api(['POST', 'DELETE'])
def kp_import(request):
    key = csv_import.KP_SPEC.key
    if request.method == 'DELETE':
        PendingMasterFile.objects.filter(user=request.user, model_key=key).delete()
        return Response({'detail': 'File dibatalkan.'})
    text, failure = _read_upload(request)
    if failure:
        return failure
    _store(request.user, key, text)
    preview, _ = csv_import.inspect_konsinyasi(text)
    return Response(preview)


@master_api(['POST'])
def kp_import_confirm(request):
    pending = _pending(request.user, csv_import.KP_SPEC.key)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=404)
    created, failure = csv_import.confirm_konsinyasi(pending.body, request.user)
    if failure:
        return Response(failure, status=400)
    pending.delete()
    return Response({'created': created}, status=status.HTTP_201_CREATED)
