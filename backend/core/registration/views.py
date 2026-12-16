from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.authentication import SessionAuthentication
from core.models import PendingMasterFile
from core.permissions import HasChangedPassword

from .parsing import field_error
from .registry import SPECS
from .services import (
    confirm_csv,
    create_record,
    errors_csv,
    failure_body,
    inspect_csv,
    load_for_detail,
    prepare_bulk,
    save_rows,
    schema_payload,
    serialize,
    template_csv,
    update_record,
)

MAX_UPLOAD_BYTES = 32 * 1024 * 1024


class MasterPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def master_api(methods):
    def decorator(view):
        view = permission_classes([IsAuthenticated, HasChangedPassword])(view)
        view = authentication_classes([SessionAuthentication])(view)
        return api_view(methods)(view)

    return decorator


def _spec_or_404(model_key):
    spec = SPECS.get(model_key)
    if spec is None:
        return None
    return spec


def _csv_response(text, filename):
    response = HttpResponse(text, content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@master_api(['GET'])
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


@master_api(['GET'])
def template_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    return _csv_response(template_csv(target.spec, target.parent), f'{target.filename}.csv')


@master_api(['GET', 'POST'])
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
        paginator = MasterPagination()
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


@master_api(['GET', 'PATCH'])
def detail_view(request, model_key, pk):
    spec = _spec_or_404(model_key)
    instance = load_for_detail(spec, pk)
    if instance is None:
        return Response({'detail': 'Tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
    if request.method == 'GET':
        return Response(serialize(spec, instance, detail=True))
    instance, errors = update_record(spec, instance, request.data)
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    instance = load_for_detail(spec, instance.pk)
    return Response(serialize(spec, instance, detail=True))


@master_api(['POST'])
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


@master_api(['POST'])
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


def _pending(user, target):
    return PendingMasterFile.objects.filter(user=user, model_key=target.key).first()


@master_api(['POST', 'DELETE'])
def import_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    if request.method == 'DELETE':
        deleted, _ = PendingMasterFile.objects.filter(user=request.user, model_key=target.key).delete()
        if not deleted:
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
    from .parsing import decode_csv

    text, errors = decode_csv(raw)
    if errors:
        return Response(failure_body(errors), status=status.HTTP_400_BAD_REQUEST)
    PendingMasterFile.objects.update_or_create(
        user=request.user,
        model_key=target.key,
        defaults={'body': text, 'created_at': timezone.now()},
    )
    return Response(inspect_csv(target.spec, text, target.parent))


@master_api(['POST'])
def confirm_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    pending = _pending(request.user, target)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
    created, errors = confirm_csv(target.spec, pending.body, target.parent)
    if errors:
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)
    pending.delete()
    return Response({'created': created}, status=status.HTTP_201_CREATED)


@master_api(['GET'])
def errors_view(request, model_key, pk=None, child_key=None):
    target = _target(model_key, pk, child_key)
    if target is None:
        return _not_found()
    pending = _pending(request.user, target)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)
    text = errors_csv(target.spec, pending.body, target.parent)
    if text is None:
        return Response(
            {'detail': 'Tidak ada baris data untuk diunduh.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return _csv_response(text, f'{target.filename}-kesalahan.csv')
