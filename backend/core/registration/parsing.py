import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

from core.validators import alnum_id, npwp_validator, numeric_id

MAX_DATA_ROWS = 50_000
ADD_MANY_MAX = 100
PREVIEW_LIMIT = 100
MONEY_RE = re.compile(r'\d{1,13}(\.\d{1,2})?')
LOKASI_ID_RE = re.compile(r'[A-Z0-9]{6}')
BLOKIR_MAX = 99
# Base units in one packaging tier (BarangKemasan.isi): 1 is the base unit itself.
ISI_MIN = 2
ISI_MAX = 2_147_483_647

NOT_SAVED = 'Tidak ada data yang disimpan.'
NOTHING_TO_INSERT = 'Tidak ada baris untuk disimpan.'
ADD_MANY_LIMIT = 'Add many paling banyak 100 baris.'
TOO_MANY_ROWS = 'File melebihi 50000 baris data.'
WRONG_SEPARATOR = 'Pemisah file harus koma.'
BAD_ENCODING = 'File harus UTF-8.'
BAD_ORDER = 'Urutan kolom tidak sesuai template.'
EXTRA_CELLS = 'Jumlah kolom tidak sesuai.'
ROW_INVALID = 'Baris tidak valid.'
CONFLICT = 'Data bentrok dengan penyimpanan lain.'


class CsvFile:
    def __init__(self, file_errors, raw_rows, original_cells, header, data_rows, row_errors):
        self.file_errors = file_errors
        self.raw_rows = raw_rows
        self.original_cells = original_cells
        self.header = header
        self.data_rows = data_rows
        self.row_errors = row_errors


def field_error(message, *, row=None, field=None, child=None, index=None):
    return {
        'row': row,
        'field': field,
        'message': message,
        'child': child,
        'index': index,
    }


def as_text(raw):
    if raw is None:
        return ''
    if isinstance(raw, bool):
        return '1' if raw else '0'
    if isinstance(raw, datetime):
        return raw.date().isoformat()
    if isinstance(raw, date):
        return raw.isoformat()
    if isinstance(raw, Decimal):
        return format(raw, 'f')
    if isinstance(raw, float):
        return format(Decimal(str(raw)), 'f')
    if isinstance(raw, int):
        return str(raw)
    return str(raw).strip()


def choice_message(choices):
    labels = list(choices)
    if len(labels) == 1:
        return f'Nilai harus {labels[0]}.'
    if len(labels) == 2:
        return f'Nilai harus {labels[0]} atau {labels[1]}.'
    return 'Nilai harus ' + ', '.join(labels[:-1]) + f', atau {labels[-1]}.'


def _validator_message(validator, value):
    try:
        validator(value)
    except ValidationError as exc:
        return exc.messages[0]
    return None


def default_value(column):
    if column.kind == 'boolean':
        return (column.default or '0') == '1'
    if column.kind == 'money':
        return Decimal('0.00')
    if column.kind in ('termin', 'blokir'):
        return 0
    if column.kind == 'date':
        if column.default == 'TODAY':
            return timezone.localdate()
        return None
    if column.kind == 'lokasi_customer':
        return None
    if column.nullable:
        return None
    if column.default is not None:
        return column.default
    return ''


def parse_column(column, raw):
    text = as_text(raw)
    if text == '':
        if column.required:
            return None, 'Wajib diisi.'
        return default_value(column), None

    if column.kind == 'alnum_id':
        value = text.upper()
        message = _validator_message(alnum_id(column.length), value)
        return (None, message) if message else (value, None)
    if column.kind == 'numeric_id':
        message = _validator_message(numeric_id(column.length), text)
        return (None, message) if message else (text, None)
    if column.kind in ('supplier', 'customer'):
        value = text.upper()
        message = _validator_message(alnum_id(column.length), value)
        return (None, message) if message else (value, None)
    if column.kind == 'barang':
        message = _validator_message(numeric_id(column.length), text)
        return (None, message) if message else (text, None)
    if column.kind == 'lokasi_customer':
        value = text.upper()
        if LOKASI_ID_RE.fullmatch(value) is None:
            return None, 'Id lokasi customer tidak valid.'
        return value, None
    if column.kind == 'blokir':
        if re.fullmatch(r'\d+', text) is None or int(text) > BLOKIR_MAX:
            return None, f'Harus bilangan bulat dari 0 sampai {BLOKIR_MAX}.'
        return int(text), None
    if column.kind == 'text':
        if column.max_length is not None and len(text) > column.max_length:
            return None, f'Maksimal {column.max_length} karakter.'
        return text, None
    if column.kind == 'satuan':
        if column.max_length is not None and len(text) > column.max_length:
            return None, f'Maksimal {column.max_length} karakter.'
        return text.upper(), None
    if column.kind == 'isi':
        if re.fullmatch(r'\d+', text) is None or not ISI_MIN <= int(text) <= ISI_MAX:
            return None, f'Harus bilangan bulat dari {ISI_MIN} sampai {ISI_MAX}.'
        return int(text), None
    if column.kind == 'date':
        try:
            return datetime.strptime(text, '%Y-%m-%d').date(), None
        except ValueError:
            return None, 'Tanggal harus YYYY-MM-DD.'
    if column.kind == 'money':
        if MONEY_RE.fullmatch(text) is None:
            return None, (
                'Harus angka dari 0 dengan paling banyak 13 digit sebelum titik '
                'dan 2 digit sesudahnya.'
            )
        return Decimal(text).quantize(Decimal('0.01')), None
    if column.kind == 'termin':
        if re.fullmatch(r'\d+', text) is None or int(text) > 32767:
            return None, 'Harus bilangan bulat dari 0 sampai 32767.'
        return int(text), None
    if column.kind == 'boolean':
        if text == '1':
            return True, None
        if text == '0':
            return False, None
        return None, 'Harus 1 atau 0.'
    if column.kind == 'npwp':
        cleaned = re.sub(r'[ .\-]', '', text)
        if cleaned == '':
            return '', None
        message = _validator_message(npwp_validator, cleaned)
        return (None, message) if message else (cleaned, None)
    if column.kind == 'email':
        try:
            validate_email(text)
        except ValidationError:
            return None, 'Email tidak valid.'
        return text, None
    if column.kind == 'choice':
        if text not in column.choices:
            return None, choice_message(column.choices)
        return text, None
    raise ValueError(f'Unknown column kind {column.kind}')


def child_is_empty(spec, raw):
    if not isinstance(raw, dict):
        return False
    for column in spec.columns:
        if column.name == spec.parent_field:
            continue
        text = as_text(raw.get(column.name, ''))
        if text == '':
            continue
        if column.default is not None and text == column.default:
            continue
        return False
    return True


def row_is_blank(spec, raw):
    if not isinstance(raw, dict):
        return False
    for column in spec.columns:
        if as_text(raw.get(column.name, '')) != '':
            return False
    return True


def decode_csv(raw_bytes):
    try:
        text = raw_bytes.decode('utf-8-sig')
    except UnicodeDecodeError:
        return None, [field_error(BAD_ENCODING)]
    return text.replace('\r\n', '\n').replace('\r', '\n'), None


def parse_csv(spec, text):
    text = text or ''
    first = text.split('\n', 1)[0]
    if ';' in first and ',' not in first:
        return CsvFile([field_error(WRONG_SEPARATOR)], [], [], [], 0, [])

    reader = csv.reader(io.StringIO(text))
    try:
        header = [cell.strip() for cell in next(reader)]
    except StopIteration:
        header = []

    drop_kesalahan = bool(header) and header[-1] == 'kesalahan'
    if drop_kesalahan:
        header = header[:-1]

    canonical = list(spec.column_names())
    canonical_set = set(canonical)
    file_errors = []
    seen = set()
    for name in header:
        if name in seen:
            file_errors.append(field_error(f'Kolom berulang: {name}.'))
        seen.add(name)
        if name not in canonical_set:
            file_errors.append(field_error(f'Kolom tidak dikenal: {name}.'))
    for name in spec.required_names():
        if name not in seen:
            file_errors.append(field_error(f'Kolom wajib tidak ada: {name}.'))
    known_header = [name for name in header if name in canonical_set]
    expected = [name for name in canonical if name in set(known_header)]
    if known_header != expected:
        file_errors.append(field_error(BAD_ORDER))
    if file_errors:
        return CsvFile(file_errors, [], [], header, 0, [])

    raw_rows = []
    original_cells = []
    row_errors = []
    data_rows = 0
    width = len(header)
    for cells in reader:
        if drop_kesalahan and len(cells) > width:
            cells = cells[:-1]
        if not cells or all(not (cell or '').strip() for cell in cells):
            continue
        data_rows += 1
        if data_rows > MAX_DATA_ROWS:
            return CsvFile([field_error(TOO_MANY_ROWS)], [], [], header, data_rows, [])
        extra = len(cells) > width
        aligned = list(cells[:width])
        if len(aligned) < width:
            aligned.extend([''] * (width - len(aligned)))
        raw_rows.append({header[index]: aligned[index] for index in range(width)})
        original_cells.append(aligned)
        if extra:
            row_errors.append(field_error(EXTRA_CELLS, row=data_rows))
    return CsvFile(file_errors, raw_rows, original_cells, header, data_rows, row_errors)


def template_csv(spec):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(list(spec.column_names()))
    return buffer.getvalue()
