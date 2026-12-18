from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from core.api import (
    admin_api,
    api,
    csv_response,
    discard_pending,
    error_response,
    pending_file,
    read_csv_upload,
    request_data,
    store_pending,
)
from core.errors import PostError
from core.permissions import HasChangedPassword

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
    return api(methods, [IsAuthenticated, HasChangedPassword, OpnameUnlocked])


def _periode(request):
    return service.parse_periode(request.query_params.get('periode') or '')


@admin_api(['GET'])
def akses(request):
    return Response({'unlocked': service.is_unlocked(request), 'password_set': service.password_is_set()})


@admin_api(['POST'])
def unlock(request):
    try:
        service.unlock(request, str(request_data(request).get('password') or ''))
    except PostError as exc:
        return error_response(exc)
    return Response({'unlocked': True})


@admin_api(['POST'])
def lock(request):
    service.lock(request)
    return Response({'unlocked': False})


@opname_api(['GET', 'PUT'])
def tugas(request):
    try:
        periode = _periode(request)
        if request.method == 'PUT':
            return Response(service.save_tugas(periode, request_data(request).get('rows'), request.user))
        return Response(service.tugas_list(periode))
    except PostError as exc:
        return error_response(exc)


@opname_api(['POST'])
def tugas_salin(request):
    try:
        data, copied = service.copy_previous(_periode(request), request.user)
    except PostError as exc:
        return error_response(exc)
    data['disalin'] = copied
    return Response(data)


@opname_api(['GET'])
def karyawan(request):
    return Response(service.karyawan_options())


@opname_api(['GET'])
def tugas_template(request):
    return csv_response('tugas-opname.csv', service.template_csv())


@opname_api(['GET'])
def tugas_download(request):
    try:
        return csv_response(*service.download_csv(_periode(request)))
    except PostError as exc:
        return error_response(exc)


@opname_api(['POST', 'DELETE'])
def tugas_import(request):
    key = service.CSV_SPEC.key
    if request.method == 'DELETE':
        discard_pending(request.user, key)
        return Response({'detail': 'File dibatalkan.'})
    try:
        periode = _periode(request)
    except PostError as exc:
        return error_response(exc)
    text, failure = read_csv_upload(request, MAX_UPLOAD_BYTES)
    if failure:
        return failure
    store_pending(request.user, key, text)
    preview, _ = service.inspect_csv(periode, text)
    return Response(preview)


@opname_api(['POST'])
def tugas_import_confirm(request):
    try:
        periode = _periode(request)
    except PostError as exc:
        return error_response(exc)
    pending = pending_file(request.user, service.CSV_SPEC.key)
    if pending is None:
        return Response({'detail': 'File unggahan tidak ditemukan.'}, status=404)
    created, failure = service.confirm_csv(periode, pending.body, request.user)
    if failure:
        return Response(failure, status=400)
    pending.delete()
    return Response({'created': created}, status=status.HTTP_201_CREATED)
