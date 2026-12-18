from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response

from core.api import (
    MAX_UPLOAD_BYTES,
    Pagination,
    admin_api,
    csv_response,
    discard_pending,
    pending_file,
    store_pending,
)

from .csv_files import confirm_csv, errors_csv, inspect_csv, template_csv
from .parsing import decode_csv, field_error
from .records import create_record, load_for_detail, prepare_bulk, save_rows, update_record
from .registry import SPECS
from .serialize import failure_body, schema_payload, serialize


def _spec_or_404(model_key):
    spec = SPECS.get(model_key)
    if spec is None:
        return None
    return spec


@admin_api(['GET'])
def schema_view(request):
    return Response(schema_payload())


class _Target:
    """What a CSV route works on: a master or child (``spec``), or a child scoped to one parent
    (``parent`` = its pk; the file then has no parent column). ``key`` keeps their pending files apart."""

    def __init__(self, spec, parent=None):
        self.spec = spec
        self.parent = parent
        self.key = spec.key if parent is None else f'{spec.key}@{parent}'
        self.filename = spec.path if parent is None else f'{spec.path}-{parent}'


def _target(model_key, pk=None, child_key=None):
    """The _Target, or None when the scoped parent does not exist."""
    spec = _spec_or_404(model_key)
    if child_key is None:
        return _Target(spec)
    parent = spec.model.objects.filter(pk=pk).first()
    return None if parent is None else _Target(SPECS[child_key], parent.pk)


def _not_found():
    return Response({'detail': 'Tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)


@admin_api(['GET'])
def template_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    return csv_response(f'{target.filename}.csv', template_csv(target.spec, target.parent))


@admin_api(['GET', 'POST'])
def collection_view(request, model_key):
    spec = _spec_or_404(model_key)
    if request.method == 'GET':
        qs = spec.model.objects.all()
        if spec.select_related:
            qs = qs.select_related(*spec.select_related)
        query = (request.GET.get('q') or '').strip()
        if query and spec.search_fields:
            condition = Q()
            for field in spec.search_fields:
                condition |= Q(**{f'{field}__icontains': query})
            qs = qs.filter(condition)
        if 'aktif' in spec.filters and request.GET.get('aktif') in ('0', '1'):
            qs = qs.filter(aktif=request.GET.get('aktif') == '1')
        if 'tipe' in spec.filters and request.GET.get('tipe'):
            qs = qs.filter(tipe=request.GET.get('tipe'))
        paginator = Pagination()
        page = paginator.paginate_queryset(qs.order_by('id'), request)
        return paginator.get_paginated_response([serialize(spec, item) for item in page])

    if spec.parent_field:
        created, errors = save_rows(spec, [request.data])
        if errors:
            return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
        return Response({'created': created}, status=status.HTTP_201_CREATED)

    pk, errors = create_record(spec, request.data)
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    instance = load_for_detail(spec, pk)
    return Response(serialize(spec, instance, detail=True), status=status.HTTP_201_CREATED)


@admin_api(['GET', 'PATCH', 'DELETE'])
def detail_view(request, model_key, pk):
    spec = _spec_or_404(model_key)
    if request.method == 'DELETE' and not spec.deletable:
        return Response({'detail': 'Tidak dapat dihapus.'}, status=status.HTTP_405_METHOD_NOT_ALLOWED)
    instance = load_for_detail(spec, pk)
    if instance is None:
        return Response({'detail': 'Tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
    if request.method == 'GET':
        return Response(serialize(spec, instance, detail=True))
    if request.method == 'DELETE':
        # Only a row nothing points at (a Kemasan tier). Removing a tier keeps the rest nested.
        instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    instance, errors = update_record(spec, instance, request.data)
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    instance = load_for_detail(spec, instance.pk)
    return Response(serialize(spec, instance, detail=True))


@admin_api(['POST'])
def bulk_view(request, model_key):
    spec = _spec_or_404(model_key)
    prepared, errors = prepare_bulk(spec, request.data.get('rows') if isinstance(request.data, dict) else None)
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    rows, meta = prepared
    created, errors = save_rows(spec, rows, row_meta=meta)
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    return Response({'created': created}, status=status.HTTP_201_CREATED)


@admin_api(['POST'])
def parent_children_view(request, model_key, pk, child_key):
    spec = _spec_or_404(model_key)
    child = SPECS[child_key]
    parent = spec.model.objects.filter(pk=pk).first()
    if parent is None:
        return Response({'detail': 'Tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
    prepared, errors = prepare_bulk(
        child,
        request.data.get('rows') if isinstance(request.data, dict) else None,
        inject={child.parent_field: parent.pk},
    )
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    rows, meta = prepared
    created, errors = save_rows(child, rows, row_meta=meta, trusted_parents={parent.pk})
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    return Response({'created': created}, status=status.HTTP_201_CREATED)


@admin_api(['POST', 'DELETE'])
def import_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    if request.method == 'DELETE':
        if not discard_pending(request.user, target.key):
            return Response({'detail': 'File unggahan tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'detail': 'File dibatalkan.'})

    upload = request.FILES.get('file')
    if upload is None:
        return Response(
            failure_body([field_error('File wajib diisi.', field='file')]),
            status=status.HTTP_400_BAD_REQUEST,
        )
    raw = upload.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        return Response(
            failure_body([field_error('File terlalu besar.')]),
            status=status.HTTP_400_BAD_REQUEST,
        )
    text, errors = decode_csv(raw)
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    store_pending(request.user, target.key, text)
    return Response(inspect_csv(target.spec, text, target.parent))


@admin_api(['POST'])
def confirm_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    pending = pending_file(request.user, target.key)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
    created, errors = confirm_csv(target.spec, pending.body, target.parent)
    if errors:
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)
    pending.delete()
    return Response({'created': created}, status=status.HTTP_201_CREATED)


@admin_api(['GET'])
def errors_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    pending = pending_file(request.user, target.key)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
    text = errors_csv(target.spec, pending.body, target.parent)
    if text is None:
        return Response(
            {'detail': 'Tidak ada baris data untuk diunduh.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return csv_response(f'{target.filename}-kesalahan.csv', text)
