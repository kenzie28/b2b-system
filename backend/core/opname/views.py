from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from core.authentication import SessionAuthentication
from core.models import PendingMasterFile
from core.permissions import HasChangedPassword
from core.registration.parsing import decode_csv, field_error
from core.registration.views import master_api
from core.sales.stock import PostError

from . import service

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


class OpnameUnlocked(BasePermission):
    """The Opname password was entered in this session within the idle window."""

    message = 'Modul opname terkunci. Masukkan password opname.'

    def has_permission(self, request, view):
        if not service.is_unlocked(request):
            return False
        service.touch(request)
        return True


def opname_api(methods):
    def decorator(view):
        view = permission_classes([IsAuthenticated, HasChangedPassword, OpnameUnlocked])(view)
        view = authentication_classes([SessionAuthentication])(view)
        return api_view(methods)(view)

    return decorator


def _error(exc):
    return Response(exc.body(), status=exc.status)


def _data(request):
    return request.data if isinstance(request.data, dict) else {}


def _periode(request):
    return service.parse_periode(request.query_params.get('periode') or '')


def _csv_response(filename, text):
    response = HttpResponse(text, content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@master_api(['GET'])
def akses(request):
    return Response({'unlocked': service.is_unlocked(request), 'password_set': service.password_is_set()})


@master_api(['POST'])
def unlock(request):
    try:
        service.unlock(request, str(_data(request).get('password') or ''))
    except PostError as exc:
        return _error(exc)
    return Response({'unlocked': True})


@master_api(['POST'])
def lock(request):
    service.lock(request)
    return Response({'unlocked': False})


@opname_api(['GET', 'PUT'])
def tugas(request):
    try:
        periode = _periode(request)
        if request.method == 'PUT':
            return Response(service.save_tugas(periode, _data(request).get('rows'), request.user))
        return Response(service.tugas_list(periode))
    except PostError as exc:
        return _error(exc)


@opname_api(['POST'])
def tugas_salin(request):
    try:
        data, copied = service.copy_previous(_periode(request), request.user)
    except PostError as exc:
        return _error(exc)
    data['disalin'] = copied
    return Response(data)


@opname_api(['GET'])
def karyawan(request):
    return Response(service.karyawan_options())


@opname_api(['GET'])
def tugas_template(request):
    return _csv_response('tugas-opname.csv', service.template_csv())


@opname_api(['GET'])
def tugas_download(request):
    try:
        return _csv_response(*service.download_csv(_periode(request)))
    except PostError as exc:
        return _error(exc)


@opname_api(['POST', 'DELETE'])
def tugas_import(request):
    key = service.CSV_SPEC.key
    if request.method == 'DELETE':
        PendingMasterFile.objects.filter(user=request.user, model_key=key).delete()
        return Response({'detail': 'File dibatalkan.'})
    try:
        periode = _periode(request)
    except PostError as exc:
        return _error(exc)
    upload = request.FILES.get('file')
    if upload is None:
        return Response({'detail': 'File wajib diisi.', 'errors': [field_error('File wajib diisi.', field='file')]}, status=400)
    raw = upload.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        return Response({'detail': 'File terlalu besar.', 'errors': [field_error('File terlalu besar.')]}, status=400)
    text, errors = decode_csv(raw)
    if errors:
        return Response({'detail': errors[0]['message'], 'errors': errors}, status=400)
    PendingMasterFile.objects.update_or_create(
        user=request.user, model_key=key, defaults={'body': text, 'created_at': timezone.now()}
    )
    preview, _ = service.inspect_csv(periode, text)
    return Response(preview)


@opname_api(['POST'])
def tugas_import_confirm(request):
    try:
        periode = _periode(request)
    except PostError as exc:
        return _error(exc)
    pending = PendingMasterFile.objects.filter(user=request.user, model_key=service.CSV_SPEC.key).first()
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=404)
    created, failure = service.confirm_csv(periode, pending.body, request.user)
    if failure:
        return Response(failure, status=400)
    pending.delete()
    return Response({'created': created}, status=status.HTTP_201_CREATED)
