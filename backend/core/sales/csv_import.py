"""CSV files of many orders, konsinyasi sales, and line grids.

Files follow the master-registration rules: UTF-8, comma, header in the listed
order, a stored file, a preview of the row count, the first 100 rows and every
error, and a confirm that checks the stored file again.
"""

import csv
import io
from collections import OrderedDict
from dataclasses import dataclass

from django.db import IntegrityError, transaction

from core.registration.parsing import (
    NOT_SAVED,
    NOTHING_TO_INSERT,
    PREVIEW_LIMIT,
    TOO_MANY_ROWS,
    as_text,
    field_error,
    parse_csv,
)

from .orders import KINDS, REQUIRED_HEADER, _Errors, insert_order, parse_header, parse_line
from .stock import PostError


@dataclass(frozen=True)
class FileSpec:
    key: str
    columns: tuple
    required: tuple

    def column_names(self):
        return self.columns

    def required_names(self):
        return self.required


def order_file_spec(code):
    kind = KINDS[code]
    return FileSpec(f'order_{code}', kind.csv_columns, REQUIRED_HEADER[kind.customer])


KP_COLUMNS = ('periode', 'lokasi', 'barang', 'qty', 'hrg_jual', 'diskon_persentase')
KP_SPEC = FileSpec('konsinyasi_penjualan', KP_COLUMNS, ('periode', 'lokasi', 'barang', 'qty'))

GRID_SPECS = {
    'order-lines-SO': FileSpec('grid', KINDS['SO'].line_fields, ('barang', 'qty')),
    'order-lines-KO': FileSpec('grid', KINDS['KO'].line_fields, ('barang', 'qty')),
    'order-lines-TO': FileSpec('grid', KINDS['TO'].line_fields, ('barang', 'qty')),
    'order-lines-OO': FileSpec('grid', KINDS['OO'].line_fields, ('barang', 'qty')),
    'checkout': FileSpec('grid', ('id', 'qty'), ('id', 'qty')),
    'agreement': FileSpec('grid', ('barang', 'qty_diterima'), ('barang', 'qty_diterima')),
    'konsinyasi-lines': FileSpec('grid', ('barang', 'qty', 'hrg_jual', 'diskon_persentase'), ('barang', 'qty')),
}


def template_csv(spec):
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator='\n').writerow(list(spec.columns))
    return buffer.getvalue()


def grid_rows(grid, text):
    """Parse a line CSV for a form grid. Writes nothing."""
    spec = GRID_SPECS.get(grid)
    if spec is None:
        raise PostError('Grid tidak dikenal.')
    parsed = parse_csv(spec, text)
    errors = list(parsed.file_errors) + list(parsed.row_errors)
    rows = [{name: as_text(raw.get(name, '')) for name in spec.columns} for raw in parsed.raw_rows]
    return {'rows': rows, 'errors': errors}


# Orders --------------------------------------------------------------------------

HEADER_CELLS = {
    True: ('tanggal', 'customer_lokasi', 'jenis_alamat', 'min_qty_ditunggu'),
    False: ('tanggal', 'online_store'),
}


def _group_orders(code, raw_rows):
    kind = KINDS[code]
    errors = _Errors()
    groups = OrderedDict()
    cache = {}
    for number, raw in enumerate(raw_rows, start=1):
        grup = as_text(raw.get('grup'))
        if grup == '':
            errors.add('Wajib diisi.', 'grup', row=number)
            continue
        if len(grup) > 50:
            errors.add('Maksimal 50 karakter.', 'grup', row=number)
            continue
        groups.setdefault(grup, []).append((number, raw))

    orders = []
    for grup, members in groups.items():
        first_number, first = members[0]
        header_text = {name: as_text(first.get(name)) for name in HEADER_CELLS[kind.customer]}
        header = parse_header(kind, first, errors, row=first_number)
        lines = []
        seen = set()
        for number, raw in members:
            for name, value in header_text.items():
                if as_text(raw.get(name)) != value:
                    errors.add(f'Kolom {name} harus sama dalam satu grup.', name, row=number)
            line = parse_line(kind, raw, errors, row=number, barang_cache=cache)
            if line['barang'] is not None:
                if line['barang'].pk in seen:
                    errors.add('Barang duplikat dalam satu order.', 'barang', row=number)
                seen.add(line['barang'].pk)
            lines.append(line)
        orders.append((grup, header, lines))
    return orders, errors.items


def _preview(spec, parsed, errors):
    return {
        'data_rows': parsed.data_rows,
        'preview_rows': [
            {name: as_text(raw.get(name, '')) for name in spec.columns} for raw in parsed.raw_rows[:PREVIEW_LIMIT]
        ],
        'errors': errors,
        'can_confirm': parsed.data_rows >= 1 and not errors,
    }


def _file_failure(parsed):
    data_rows = parsed.data_rows if parsed.file_errors[0]['message'] == TOO_MANY_ROWS else 0
    return {'data_rows': data_rows, 'preview_rows': [], 'errors': parsed.file_errors, 'can_confirm': False}


def inspect_orders(code, text):
    spec = order_file_spec(code)
    parsed = parse_csv(spec, text)
    if parsed.file_errors:
        return _file_failure(parsed), None
    orders, errors = _group_orders(code, parsed.raw_rows)
    errors = list(parsed.row_errors) + errors
    preview = _preview(spec, parsed, errors)
    preview['orders'] = len(orders)
    return preview, orders


def confirm_orders(code, text, user):
    preview, orders = inspect_orders(code, text)
    if not preview['can_confirm']:
        preview['detail'] = NOTHING_TO_INSERT if preview['data_rows'] == 0 and not preview['errors'] else NOT_SAVED
        return None, preview
    kind = KINDS[code]
    try:
        with transaction.atomic():
            created = [insert_order(kind, header, lines, user).pk for _, header, lines in orders]
    except IntegrityError:
        preview, _ = inspect_orders(code, text)
        preview['detail'] = NOT_SAVED
        preview['can_confirm'] = False
        preview['errors'] = preview['errors'] or [field_error('Data bentrok dengan penyimpanan lain.')]
        return None, preview
    return created, None


# Konsinyasi penjualan ------------------------------------------------------------

def inspect_konsinyasi(text):
    from .konsinyasi import group_rows

    parsed = parse_csv(KP_SPEC, text)
    if parsed.file_errors:
        return _file_failure(parsed), None
    groups, errors = group_rows(parsed.raw_rows)
    errors = list(parsed.row_errors) + errors
    preview = _preview(KP_SPEC, parsed, errors)
    preview['documents'] = len(groups)
    return preview, groups


def confirm_konsinyasi(text, user):
    from .konsinyasi import post_groups

    preview, groups = inspect_konsinyasi(text)
    if not preview['can_confirm']:
        preview['detail'] = NOTHING_TO_INSERT if preview['data_rows'] == 0 and not preview['errors'] else NOT_SAVED
        return None, preview
    try:
        return post_groups(groups, user), None
    except PostError as exc:
        preview, _ = inspect_konsinyasi(text)
        preview['detail'] = NOT_SAVED
        preview['can_confirm'] = False
        preview['errors'] = list(preview['errors']) + (exc.errors or [field_error(exc.message)])
        return None, preview
