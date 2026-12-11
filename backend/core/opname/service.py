"""Opname module: the module password and Tugas Opname. Follows docs/gudang-flow.md."""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from core.hrd import UNKNOWN_NAME, display_name
from core.models import LokasiStock, OpnameAkses, TugasOpname
from core.registration.parsing import (
    NOT_SAVED,
    NOTHING_TO_INSERT,
    PREVIEW_LIMIT,
    TOO_MANY_ROWS,
    as_text,
    field_error,
    parse_csv,
)
from core.sales.stock import PostError

# Password ------------------------------------------------------------------------------

SESSION_UNLOCKED_UNTIL = 'opname_unlocked_until'
IDLE = timedelta(minutes=30)
MAX_FAILS = 5
LOCKOUT = timedelta(minutes=15)


def set_password(raw):
    if not raw:
        raise ValueError('Password tidak boleh kosong.')
    row = OpnameAkses.objects.order_by('pk').first() or OpnameAkses()
    row.password_hash = make_password(raw)
    row.diubah = timezone.now()
    row.save()
    return row


def password_is_set():
    return OpnameAkses.objects.exists()


def _fail_key(user):
    return f'opname-fail:{user.pk}'


def _lock_key(user):
    return f'opname-lock:{user.pk}'


def unlock(request, raw_password):
    """Check the password and unlock the module for this session. Raises PostError on failure."""
    user = request.user
    locked_until = cache.get(_lock_key(user))
    now = timezone.now()
    if locked_until and locked_until > now:
        minutes = max(1, int((locked_until - now).total_seconds() // 60) + 1)
        raise PostError(f'Terlalu banyak percobaan. Coba lagi dalam {minutes} menit.', status=429)
    row = OpnameAkses.objects.order_by('pk').first()
    if row is None:
        raise PostError('Password opname belum diatur. Jalankan manage.py set_opname_password.', status=409)
    if not check_password(raw_password or '', row.password_hash):
        fails = (cache.get(_fail_key(user)) or 0) + 1
        if fails >= MAX_FAILS:
            cache.set(_lock_key(user), now + LOCKOUT, int(LOCKOUT.total_seconds()))
            cache.delete(_fail_key(user))
        else:
            cache.set(_fail_key(user), fails, int(LOCKOUT.total_seconds()))
        message = 'Password opname salah.'
        raise PostError(message, errors=[field_error(message, field='password')], status=403)
    cache.delete(_fail_key(user))
    touch(request)


def touch(request):
    request.session[SESSION_UNLOCKED_UNTIL] = (timezone.now() + IDLE).timestamp()


def is_unlocked(request):
    until = request.session.get(SESSION_UNLOCKED_UNTIL)
    return bool(until) and until > timezone.now().timestamp()


def lock(request):
    request.session.pop(SESSION_UNLOCKED_UNTIL, None)


# Tugas Opname ------------------------------------------------------------------------------

KARYAWAN_RE = re.compile(r'\d{1,7}')
PERIODE_RE = re.compile(r'(\d{4})-(\d{2})(?:-01)?')


def parse_periode(text):
    match = PERIODE_RE.fullmatch(as_text(text))
    if not match:
        raise PostError('Pilih bulan (YYYY-MM).', errors=[field_error('Pilih bulan.', field='periode')])
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise PostError('Bulan tidak valid.', errors=[field_error('Bulan tidak valid.', field='periode')])
    return date(year, month, 1)


def current_periode():
    today = timezone.localdate()
    return date(today.year, today.month, 1)


def previous_periode(periode):
    last_day = periode - timedelta(days=1)
    return date(last_day.year, last_day.month, 1)


def is_editable(periode):
    """A month before the current one is read only: it is the record of who was responsible."""
    return periode >= current_periode()


def eligible(lokasi):
    """A lokasi that can be given a Tugas Opname: the gudang or an active rak."""
    if lokasi is None or not lokasi.aktif:
        return False
    if lokasi.pk == settings.GUDANG_ID:
        return lokasi.tipe == LokasiStock.Tipe.GUDANG
    return lokasi.tipe == LokasiStock.Tipe.RAK


def karyawan_names(ids):
    user_model = get_user_model()
    rows = user_model.objects.filter(username__in=list(ids)).values_list('username', 'first_name')
    return {username: display_name(nama) for username, nama in rows}


def karyawan_options():
    """People known locally (everyone who has signed in). HRD has no list endpoint yet."""
    user_model = get_user_model()
    return [
        {'karyawan_id': username, 'nama': display_name(nama)}
        for username, nama in user_model.objects.order_by('username').values_list('username', 'first_name')
        if KARYAWAN_RE.fullmatch(username or '')
    ]


def tugas_list(periode):
    assigned = {
        row.lokasi_id: row
        for row in TugasOpname.objects.filter(periode=periode).select_related('diubah_oleh')
    }
    lokasi = [
        row for row in LokasiStock.objects.filter(
            pk__in=[settings.GUDANG_ID, *assigned],
        ).order_by('pk')
    ] + [
        row for row in LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK, aktif=True).exclude(
            pk__in=[settings.GUDANG_ID, *assigned],
        ).order_by('pk')
    ]
    lokasi.sort(key=lambda row: (row.pk != settings.GUDANG_ID, row.pk))
    names = karyawan_names(row.karyawan_id for row in assigned.values())
    rows = []
    for item in lokasi:
        tugas = assigned.get(item.pk)
        rows.append({
            'lokasi': item.pk,
            'lokasi_nama': item.nama,
            'tipe': item.tipe,
            'aktif': eligible(item),
            'karyawan_id': tugas.karyawan_id if tugas else '',
            'karyawan_nama': names.get(tugas.karyawan_id, UNKNOWN_NAME) if tugas else '',
            'diubah_oleh': tugas.diubah_oleh.username if tugas else '',
            'diubah': tugas.diubah.isoformat() if tugas else None,
        })
    return {'periode': periode.isoformat(), 'editable': is_editable(periode), 'rows': rows}


def _validate_rows(periode, raw_rows, *, row_numbers=False):
    """Parse [{lokasi, karyawan_id}] into [(lokasi_id, karyawan_id or '')] and errors."""
    if not isinstance(raw_rows, list):
        raise PostError('Baris tidak valid.')
    ids = {as_text((raw or {}).get('lokasi')).upper() for raw in raw_rows if isinstance(raw, dict)}
    lokasi = {row.pk: row for row in LokasiStock.objects.filter(pk__in=ids)}
    assigned = set(TugasOpname.objects.filter(periode=periode, lokasi_id__in=ids).values_list('lokasi_id', flat=True))
    parsed = []
    errors = []
    seen = set()
    for index, raw in enumerate(raw_rows):
        where = {'row': index + 1} if row_numbers else {'index': index}
        raw = raw if isinstance(raw, dict) else {}
        lokasi_id = as_text(raw.get('lokasi')).upper()
        karyawan_id = as_text(raw.get('karyawan_id'))
        if not lokasi_id:
            errors.append(field_error('Lokasi wajib diisi.', field='lokasi', **where))
            continue
        if lokasi_id in seen:
            errors.append(field_error(f'Lokasi {lokasi_id} berulang.', field='lokasi', **where))
            continue
        seen.add(lokasi_id)
        row = lokasi.get(lokasi_id)
        if karyawan_id:
            if not eligible(row):
                errors.append(field_error(
                    f'{lokasi_id} harus gudang {settings.GUDANG_ID} atau rak yang aktif.', field='lokasi', **where,
                ))
            if not KARYAWAN_RE.fullmatch(karyawan_id):
                errors.append(field_error('ID karyawan harus angka, paling banyak 7 digit.', field='karyawan_id', **where))
        elif row is None or (not eligible(row) and lokasi_id not in assigned):
            errors.append(field_error(f'Lokasi {lokasi_id} tidak dikenal.', field='lokasi', **where))
        parsed.append((lokasi_id, karyawan_id))
    return parsed, errors


def _write(periode, parsed, user):
    now = timezone.now()
    for lokasi_id, karyawan_id in parsed:
        if not karyawan_id:
            TugasOpname.objects.filter(periode=periode, lokasi_id=lokasi_id).delete()
            continue
        row = TugasOpname.objects.select_for_update().filter(periode=periode, lokasi_id=lokasi_id).first()
        if row is not None and row.karyawan_id == karyawan_id:
            continue
        if row is None:
            row = TugasOpname(periode=periode, lokasi_id=lokasi_id)
        row.karyawan_id = karyawan_id
        row.diubah_oleh = user
        row.diubah = now
        row.save()


def _require_editable(periode):
    if not is_editable(periode):
        raise PostError('Bulan yang sudah lewat tidak dapat diubah.', status=409)


def save_tugas(periode, raw_rows, user):
    _require_editable(periode)
    parsed, errors = _validate_rows(periode, raw_rows)
    if errors:
        raise PostError('Periksa isian yang ditandai.', errors=errors)
    with transaction.atomic():
        _write(periode, parsed, user)
    return tugas_list(periode)


def copy_previous(periode, user):
    """Copy last month's assignments onto every lokasi that is still empty this month."""
    _require_editable(periode)
    taken = set(TugasOpname.objects.filter(periode=periode).values_list('lokasi_id', flat=True))
    source = TugasOpname.objects.filter(periode=previous_periode(periode)).select_related('lokasi')
    parsed = [(row.lokasi_id, row.karyawan_id) for row in source if row.lokasi_id not in taken and eligible(row.lokasi)]
    with transaction.atomic():
        _write(periode, parsed, user)
    return tugas_list(periode), len(parsed)


# CSV --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Spec:
    key: str = 'tugas_opname'
    columns: tuple = ('lokasi', 'karyawan_id')

    def column_names(self):
        return self.columns

    def required_names(self):
        return self.columns


CSV_SPEC = _Spec()


def template_csv():
    return 'lokasi,karyawan_id\n'


def download_csv(periode):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(CSV_SPEC.columns)
    for row in TugasOpname.objects.filter(periode=periode).order_by('lokasi_id'):
        writer.writerow([row.lokasi_id, row.karyawan_id])
    return f'tugas-opname-{periode:%Y-%m}.csv', buffer.getvalue()


def inspect_csv(periode, text):
    parsed_file = parse_csv(CSV_SPEC, text)
    if parsed_file.file_errors:
        data_rows = parsed_file.data_rows if parsed_file.file_errors[0]['message'] == TOO_MANY_ROWS else 0
        return {'data_rows': data_rows, 'preview_rows': [], 'errors': parsed_file.file_errors, 'can_confirm': False}, None
    parsed, errors = _validate_rows(periode, parsed_file.raw_rows, row_numbers=True)
    errors = list(parsed_file.row_errors) + errors
    if not is_editable(periode):
        errors.insert(0, field_error('Bulan yang sudah lewat tidak dapat diubah.'))
    preview = {
        'data_rows': parsed_file.data_rows,
        'preview_rows': [
            {name: as_text(raw.get(name, '')) for name in CSV_SPEC.columns}
            for raw in parsed_file.raw_rows[:PREVIEW_LIMIT]
        ],
        'errors': errors,
        'can_confirm': parsed_file.data_rows >= 1 and not errors,
    }
    return preview, parsed


def confirm_csv(periode, text, user):
    preview, parsed = inspect_csv(periode, text)
    if not preview['can_confirm']:
        preview['detail'] = NOTHING_TO_INSERT if preview['data_rows'] == 0 and not preview['errors'] else NOT_SAVED
        return None, preview
    with transaction.atomic():
        _write(periode, parsed, user)
    return [lokasi_id for lokasi_id, _ in parsed], None
