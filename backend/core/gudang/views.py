from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response

from core.api import Pagination, admin_api, error_response, request_data
from core.errors import PostError
from core.models import Barang, BarangPindah

from . import barcode, denah, service, writeoff


@admin_api(['GET'])
def ringkasan(request):
    """Counts for the menu badges."""
    return Response({'belum_di_rak_merah': service.jumlah_merah(), 'barcode_ganda': barcode.jumlah_ganda()})


@admin_api(['GET'])
def lokasi(request):
    return Response(service.lokasi_options())


@admin_api(['GET', 'POST'])
def pindah(request):
    if request.method == 'POST':
        try:
            moves, work_orders = service.pindah(request_data(request).get('lines'), request.user)
        except PostError as exc:
            return error_response(exc)
        loaded = BarangPindah.objects.select_related('dokumen__user', 'barang').filter(
            pk__in=[move.pk for move in moves]
        ).order_by('pk')
        return Response(
            {'moves': [service.serialize_move(move) for move in loaded], 'work_orders': work_orders},
            status=status.HTTP_201_CREATED,
        )
    qs = BarangPindah.objects.select_related('dokumen', 'dokumen__user', 'barang')
    params = request.query_params
    barang = (params.get('barang') or '').strip()
    if barang:
        qs = qs.filter(barang_id=barang)
    lokasi_id = (params.get('lokasi') or '').strip().upper()
    if lokasi_id:
        qs = qs.filter(Q(dari_id=lokasi_id) | Q(ke_id=lokasi_id))
    user = (params.get('user') or '').strip()
    if user:
        qs = qs.filter(dokumen__user__username=user)
    for name, lookup in (('dari_tanggal', 'dokumen__dibuat__date__gte'), ('sampai_tanggal', 'dokumen__dibuat__date__lte')):
        value = (params.get(name) or '').strip()
        if value:
            qs = qs.filter(**{lookup: value})
    paginator = Pagination()
    page = paginator.paginate_queryset(qs.order_by('-dokumen__dibuat', '-pk'), request)
    return paginator.get_paginated_response([service.serialize_move(move) for move in page])


@admin_api(['GET'])
def available(request):
    """Qty, claims, and available for one barang on every warehouse lokasi, plus the suggested rak."""
    barang = (request.query_params.get('barang') or '').strip()
    rows = service.stock_per_lokasi(barang_id=barang) if barang else []
    return Response({'rows': rows, 'saran_rak': service.last_rak([barang]).get(barang)})


@admin_api(['GET'])
def belum_di_rak(request):
    rows = service.belum_di_rak()
    if request.query_params.get('merah') in ('1', 'true'):
        rows = [row for row in rows if row['merah']]
    return Response(rows)


@admin_api(['GET'])
def stock_per_lokasi(request):
    barang = (request.query_params.get('barang') or '').strip()
    lokasi_id = (request.query_params.get('lokasi') or '').strip().upper()
    return Response(service.stock_per_lokasi(barang_id=barang or None, lokasi_id=lokasi_id or None))


@admin_api(['GET'])
def barcode_barang(request, pk):
    barang = Barang.objects.filter(pk=pk).first()
    if barang is None:
        return Response({'detail': 'Barang tidak ditemukan.'}, status=404)
    return Response(barcode.barang_barcode_detail(barang))


@admin_api(['GET'])
def barcode_cek(request):
    """Live check while typing: shape problem and any barang that already has the code."""
    code = (request.query_params.get('barcode') or '').strip()
    exclude = (request.query_params.get('barang') or '').strip() or None
    return Response({
        'barcode': code,
        'masalah': barcode.barcode_problem(code),
        'dipakai': barcode.holders(code, exclude=exclude) if code else [],
    })


@admin_api(['GET'])
def barcode_saran(request, pk):
    if not Barang.objects.filter(pk=pk).exists():
        return Response({'detail': 'Barang tidak ditemukan.'}, status=404)
    try:
        return Response({'barcode': barcode.generate_barcode(pk)})
    except PostError as exc:
        return error_response(exc)


@admin_api(['POST'])
def cetak_barcode(request, pk):
    try:
        barang = barcode.cetak_barcode(pk, request_data(request), request.user)
    except PostError as exc:
        return error_response(exc)
    return Response(barcode.barang_barcode_detail(barang))


@admin_api(['GET'])
def barcode_ganda(request):
    return Response(barcode.barcode_ganda())


@admin_api(['GET', 'POST'])
def write_off(request, jenis):
    """Rusak or hilang: GET the open balance and the documents, POST marks qty (BR / BH)."""
    try:
        model = writeoff.model_for(jenis)
        if request.method == 'POST':
            rows = writeoff.catat(jenis, request_data(request).get('lines'), request.user)
            return Response({'rows': [writeoff.serialize(row) for row in rows]}, status=status.HTTP_201_CREATED)
    except PostError as exc:
        return error_response(exc)
    qs = model.objects.select_related('dokumen', 'dokumen__user', 'barang')
    barang = (request.query_params.get('barang') or '').strip()
    if barang:
        qs = qs.filter(barang_id=barang)
    paginator = Pagination()
    page = paginator.paginate_queryset(qs.order_by('-dokumen__dibuat', '-pk'), request)
    response = paginator.get_paginated_response([writeoff.serialize(row) for row in page])
    response.data['saldo'] = writeoff.saldo(jenis)
    return response


@admin_api(['POST'])
def write_off_kembali(request, jenis):
    """Put rusak or hilang qty back on the lantai or a rak."""
    try:
        rows, work_orders = writeoff.kembali(jenis, request_data(request).get('lines'), request.user)
    except PostError as exc:
        return error_response(exc)
    return Response(
        {'rows': [writeoff.serialize(row) for row in rows], 'work_orders': work_orders},
        status=status.HTTP_201_CREATED,
    )


@admin_api(['GET', 'POST'])
def denah_gudang(request):
    """The gudang floor plan: GET every blok, POST {nama} adds an empty blok."""
    if request.method == 'POST':
        try:
            return Response(denah.buat_blok(request_data(request)), status=status.HTTP_201_CREATED)
        except PostError as exc:
            return error_response(exc)
    return Response(denah.payload())


@admin_api(['GET', 'PUT', 'PATCH', 'DELETE'])
def denah_blok(request, pk):
    """One blok. PUT replaces its plan (send the versi you loaded), PATCH {nama} renames it."""
    try:
        if request.method == 'PUT':
            return Response(denah.simpan(pk, request_data(request), request.user))
        if request.method == 'PATCH':
            return Response(denah.ubah_nama(pk, request_data(request)))
        if request.method == 'DELETE':
            denah.hapus_blok(pk)
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(denah.blok_payload(denah.get_blok(pk)))
    except PostError as exc:
        return error_response(exc)
