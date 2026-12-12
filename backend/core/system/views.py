"""System Controls API. Only the system admin (settings.SYSTEM_ADMIN_ID) may call it."""

import re

from django.db import transaction
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from django.conf import settings

from core import karyawan
from core.authentication import SessionAuthentication
from core.models import AksesB2B, OpnameAkses, SaranDismissAkses
from core.opname.service import set_password
from core.permissions import HasChangedPassword
from core.registration.parsing import field_error
from core.views import is_system_admin_id

KARYAWAN_RE = re.compile(r'\d{7}')
MAX_ROWS = 1000


class IsSystemAdmin(BasePermission):
    message = 'Hanya system admin yang dapat membuka System Controls.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and is_system_admin_id(request.user.username))


def system_api(methods):
    def decorator(view):
        view = permission_classes([IsAuthenticated, HasChangedPassword, IsSystemAdmin])(view)
        view = authentication_classes([SessionAuthentication])(view)
        return api_view(methods)(view)

    return decorator


def _data(request):
    return request.data if isinstance(request.data, dict) else {}


def _person(pk, info):
    row = info.get(pk) or {}
    return {'karyawan_id': pk, 'nama': row.get('nama', ''), 'aktif': row.get('aktif'), 'di_hrd': row.get('di_hrd')}


def _akses_payload():
    rows = list(AksesB2B.objects.select_related('ditambah_oleh'))
    ids = {row.karyawan_id for row in rows} | set(settings.B2B_LOGIN_ALLOWLIST) | {settings.SYSTEM_ADMIN_ID}
    info = karyawan.lookup(ids)
    return {
        'system_admin': _person(settings.SYSTEM_ADMIN_ID, info),
        'env': [_person(pk, info) for pk in settings.B2B_LOGIN_ALLOWLIST],
        'rows': [
            {
                **_person(row.karyawan_id, info),
                'keterangan': row.keterangan,
                'ditambah': row.ditambah.isoformat(),
                'ditambah_oleh': row.ditambah_oleh.username,
            }
            for row in rows
        ],
    }


@system_api(['GET'])
def karyawan_lookup(request):
    """GET ?ids=a,b → names from HRD for ids typed on System Controls before saving."""
    ids = [part.strip() for part in request.query_params.get('ids', '').split(',') if part.strip()][:MAX_ROWS]
    info = karyawan.lookup(ids)
    return Response({'karyawan': [_person(pk, info) for pk in ids]})


def _rows_payload(model):
    rows = list(model.objects.select_related('ditambah_oleh'))
    info = karyawan.lookup({row.karyawan_id for row in rows})
    return [
        {
            **_person(row.karyawan_id, info),
            'keterangan': row.keterangan,
            'ditambah': row.ditambah.isoformat(),
            'ditambah_oleh': row.ditambah_oleh.username,
        }
        for row in rows
    ]


@system_api(['GET', 'PUT'])
def akses(request):
    """GET the allowed list; PUT {rows: [{karyawan_id, keterangan}]} replaces the System Controls list."""
    if request.method == 'GET':
        return Response(_akses_payload())
    failure = _replace_rows(AksesB2B, _data(request).get('rows'), request.user)
    return failure or Response(_akses_payload())


@system_api(['GET', 'PUT'])
def saran_dismiss_akses(request):
    """Who may dismiss a Saran Purchase Order. GET the list; PUT {rows: [{karyawan_id, keterangan}]} replaces it.

    The system admin may always dismiss and is not on the list.
    """
    if request.method == 'PUT':
        failure = _replace_rows(SaranDismissAkses, _data(request).get('rows'), request.user)
        if failure:
            return failure
    return Response({'system_admin': _person(settings.SYSTEM_ADMIN_ID, karyawan.lookup({settings.SYSTEM_ADMIN_ID})),
                     'rows': _rows_payload(SaranDismissAkses)})


def _replace_rows(model, raw_rows, user):
    """Replace a karyawan list (AksesB2B, SaranDismissAkses) with ``raw_rows``. A Response on error, else None."""
    if not isinstance(raw_rows, list):
        return Response({'detail': 'rows wajib berupa daftar.'}, status=400)
    if len(raw_rows) > MAX_ROWS:
        return Response({'detail': f'Maksimal {MAX_ROWS} karyawan.'}, status=400)
    errors, parsed, seen = [], [], set()
    for index, raw in enumerate(raw_rows):
        raw = raw if isinstance(raw, dict) else {}
        karyawan_id = str(raw.get('karyawan_id') or '').strip()
        keterangan = str(raw.get('keterangan') or '').strip()
        if not karyawan_id and not keterangan:
            continue
        if not KARYAWAN_RE.fullmatch(karyawan_id):
            errors.append(field_error('Id karyawan harus 7 angka.', field='karyawan_id', index=index))
            continue
        if karyawan_id in seen:
            errors.append(field_error('Id karyawan duplikat.', field='karyawan_id', index=index))
            continue
        if len(keterangan) > 150:
            errors.append(field_error('Maksimal 150 karakter.', field='keterangan', index=index))
            continue
        seen.add(karyawan_id)
        parsed.append((karyawan_id, keterangan))
    if errors:
        return Response({'detail': 'Periksa baris yang ditandai.', 'errors': errors}, status=400)
    with transaction.atomic():
        existing = {row.pk: row for row in model.objects.select_for_update()}
        model.objects.exclude(pk__in=seen).delete()
        for karyawan_id, keterangan in parsed:
            row = existing.get(karyawan_id)
            if row is None:
                model.objects.create(karyawan_id=karyawan_id, keterangan=keterangan, ditambah_oleh=user)
            elif row.keterangan != keterangan:
                row.keterangan = keterangan
                row.save(update_fields=['keterangan'])
    return None


@system_api(['GET', 'POST'])
def opname_password(request):
    """GET whether it is set; POST {password, ulangi} sets the Opname module password."""
    row = OpnameAkses.objects.order_by('pk').first()
    if request.method == 'POST':
        data = _data(request)
        password = str(data.get('password') or '')
        if len(password) < 6:
            return Response({'detail': 'Password minimal 6 karakter.', 'errors': [field_error('Password minimal 6 karakter.', field='password')]}, status=400)
        if password != str(data.get('ulangi') or ''):
            return Response({'detail': 'Password tidak sama.', 'errors': [field_error('Password tidak sama.', field='ulangi')]}, status=400)
        row = set_password(password)
    return Response({'password_set': row is not None, 'diubah': row.diubah.isoformat() if row else None})
