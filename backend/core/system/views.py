"""System Controls API. Only the system admin (settings.SYSTEM_ADMIN_ID) may call it."""

import re
from dataclasses import dataclass

from django.conf import settings
from django.db import transaction
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from core import karyawan
from core.access import WAREHOUSE_MODUL, is_system_admin_id
from core.api import api, csv_response, read_csv_upload, request_data
from core.models import AksesB2B, AksesGudang, OpnameAkses, SaranDismissAkses
from core.opname.service import set_password
from core.permissions import HasChangedPassword
from core.registration.parsing import as_text, field_error, parse_csv

KARYAWAN_RE = re.compile(r'\d{7}')
MAX_ROWS = 1000


@dataclass(frozen=True)
class _GudangCsv:
    """The warehouse app list as CSV: id_karyawan (7 digits), picker, checker and retur (TRUE / FALSE).

    retur came later (2026-12-18), so a file without it, or with it blank, reads as FALSE.
    """

    columns: tuple = ('id_karyawan', *WAREHOUSE_MODUL)
    required: tuple = ('id_karyawan', 'picker', 'checker')

    def column_names(self):
        return self.columns

    def required_names(self):
        return self.required


GUDANG_CSV = _GudangCsv()
BOOLEANS = {'TRUE': True, 'FALSE': False}


class IsSystemAdmin(BasePermission):
    message = 'Hanya system admin yang dapat membuka System Controls.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and is_system_admin_id(request.user.username))


def system_api(methods):
    return api(methods, [IsAuthenticated, HasChangedPassword, IsSystemAdmin])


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


def _rows_payload(model, flags=()):
    rows = list(model.objects.select_related('ditambah_oleh'))
    info = karyawan.lookup({row.karyawan_id for row in rows})
    return [
        {
            **_person(row.karyawan_id, info),
            'keterangan': row.keterangan,
            **{flag: getattr(row, flag) for flag in flags},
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
    failure = _replace_rows(AksesB2B, request_data(request).get('rows'), request.user)
    return failure or Response(_akses_payload())


@system_api(['GET', 'PUT'])
def saran_dismiss_akses(request):
    """Who may dismiss a Saran Purchase Order. GET the list; PUT {rows: [{karyawan_id, keterangan}]} replaces it.

    The system admin may always dismiss and is not on the list.
    """
    if request.method == 'PUT':
        failure = _replace_rows(SaranDismissAkses, request_data(request).get('rows'), request.user)
        if failure:
            return failure
    return Response({'system_admin': _person(settings.SYSTEM_ADMIN_ID, karyawan.lookup({settings.SYSTEM_ADMIN_ID})),
                     'rows': _rows_payload(SaranDismissAkses)})


@system_api(['GET', 'PUT'])
def akses_gudang(request):
    """Who may sign in to the warehouse app, and which of Picker, Checker and Retur each may use.
    GET the list; PUT {rows: [{karyawan_id, keterangan, picker, checker, retur}]} replaces it.

    Only the system admin edits it (owner, 2026-12-17), and may always sign in and use every
    module; not on the list. Picker / Checker / Retur ticks: owner, 2026-12-18.
    """
    if request.method == 'PUT':
        failure = _replace_rows(AksesGudang, request_data(request).get('rows'), request.user, flags=WAREHOUSE_MODUL)
        if failure:
            return failure
    return Response({'system_admin': _person(settings.SYSTEM_ADMIN_ID, karyawan.lookup({settings.SYSTEM_ADMIN_ID})),
                     'rows': _rows_payload(AksesGudang, flags=WAREHOUSE_MODUL)})


@system_api(['GET'])
def akses_gudang_template(request):
    return csv_response('akses-gudang.csv', ','.join(GUDANG_CSV.columns) + '\n')


@system_api(['POST'])
def akses_gudang_csv(request):
    """Read an uploaded CSV of the warehouse app list into rows {karyawan_id, picker, checker, retur}.

    Writes nothing (owner, 2026-12-18): the page adds the rows to the list, and Save List saves it.
    Any error refuses the whole file.
    """
    text, failure = read_csv_upload(request)
    if failure:
        return failure
    rows, errors = _gudang_csv_rows(text)
    if errors:
        return Response({'detail': 'Periksa file CSV.', 'errors': errors}, status=400)
    return Response({'rows': rows})


def _gudang_csv_rows(text):
    """(rows, errors) for a warehouse app list CSV. Rows are numbered from the first data row."""
    parsed = parse_csv(GUDANG_CSV, text)
    if parsed.file_errors:
        return [], list(parsed.file_errors)
    if parsed.data_rows == 0:
        return [], [field_error('File tidak berisi baris data.')]
    if parsed.data_rows > MAX_ROWS:
        return [], [field_error(f'Maksimal {MAX_ROWS} karyawan.')]
    errors, rows, seen = list(parsed.row_errors), [], set()
    for number, raw in enumerate(parsed.raw_rows, start=1):
        karyawan_id = as_text(raw.get('id_karyawan'))
        if not KARYAWAN_RE.fullmatch(karyawan_id):
            errors.append(field_error('Id karyawan harus 7 angka.', field='id_karyawan', row=number))
        elif karyawan_id in seen:
            errors.append(field_error('Id karyawan duplikat.', field='id_karyawan', row=number))
        seen.add(karyawan_id)
        ticks = {}
        for flag in WAREHOUSE_MODUL:
            text = as_text(raw.get(flag)).upper()
            if not text and flag not in GUDANG_CSV.required:
                text = 'FALSE'
            ticks[flag] = BOOLEANS.get(text)
            if ticks[flag] is None:
                errors.append(field_error('Isi TRUE atau FALSE.', field=flag, row=number))
        rows.append({'karyawan_id': karyawan_id, **ticks})
    return ([], errors) if errors else (rows, [])


def _replace_rows(model, raw_rows, user, flags=()):
    """Replace a karyawan list (AksesB2B, AksesGudang, SaranDismissAkses) with ``raw_rows``. A Response on error, else None.

    ``flags``: boolean fields of ``model`` taken from each row; only ``true`` ticks one.
    """
    if not isinstance(raw_rows, list):
        return Response({'detail': 'rows wajib berupa daftar.'}, status=400)
    if len(raw_rows) > MAX_ROWS:
        return Response({'detail': f'Maksimal {MAX_ROWS} karyawan.'}, status=400)
    errors, parsed, seen = [], [], set()
    for index, raw in enumerate(raw_rows):
        raw = raw if isinstance(raw, dict) else {}
        karyawan_id = str(raw.get('karyawan_id') or '').strip()
        keterangan = str(raw.get('keterangan') or '').strip()
        ticks = {flag: raw.get(flag) is True for flag in flags}
        if not karyawan_id and not keterangan and not any(ticks.values()):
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
        parsed.append((karyawan_id, keterangan, ticks))
    if errors:
        return Response({'detail': 'Periksa baris yang ditandai.', 'errors': errors}, status=400)
    with transaction.atomic():
        existing = {row.pk: row for row in model.objects.select_for_update()}
        model.objects.exclude(pk__in=seen).delete()
        for karyawan_id, keterangan, ticks in parsed:
            row = existing.get(karyawan_id)
            if row is None:
                model.objects.create(karyawan_id=karyawan_id, keterangan=keterangan, ditambah_oleh=user, **ticks)
                continue
            changes = {'keterangan': keterangan, **ticks}
            changed = [field for field, value in changes.items() if getattr(row, field) != value]
            if changed:
                for field in changed:
                    setattr(row, field, changes[field])
                row.save(update_fields=changed)
    return None


@system_api(['GET', 'POST'])
def opname_password(request):
    """GET whether it is set; POST {password, ulangi} sets the Opname module password.

    Any password that is not empty, typed the same twice: no minimum length (owner, 2026-12-18).
    """
    row = OpnameAkses.objects.order_by('pk').first()
    if request.method == 'POST':
        data = request_data(request)
        password = str(data.get('password') or '')
        if not password:
            return Response({'detail': 'Password wajib diisi.', 'errors': [field_error('Password wajib diisi.', field='password')]}, status=400)
        if password != str(data.get('ulangi') or ''):
            return Response({'detail': 'Password tidak sama.', 'errors': [field_error('Password tidak sama.', field='ulangi')]}, status=400)
        row = set_password(password)
    return Response({'password_set': row is not None, 'diubah': row.diubah.isoformat() if row else None})
