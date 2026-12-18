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

from core.errors import PostError
from core.registration.parsing import (
    NOT_SAVED,
    NOTHING_TO_INSERT,
    PREVIEW_LIMIT,
    TOO_MANY_ROWS,
    as_text,
    field_error,
    parse_csv,
)
from core.stock import computer_stock, lock_barang, lokasi_available_stock

from .orders import KINDS, REQUIRED_HEADER, _Errors, insert_order, parse_header, parse_line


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
    'agreement': FileSpec('grid', ('barang', 'qty_diterima'), ('barang', 'qty_diterima')),
    'konsinyasi-lines': FileSpec('grid', ('barang', 'qty', 'hrg_jual', 'diskon_persentase'), ('barang', 'qty')),
    # Retur forms (map/processes/retur-customer.md, retur-pembelian.md).
    'retur-lines': FileSpec('grid', ('barang', 'qty'), ('barang', 'qty')),
    'purchase-retur-lines': FileSpec('grid', ('barang', 'qty', 'dpp', 'ppn'), ('barang', 'qty')),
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

CHOSEN = ('customer_lokasi', 'jenis_alamat')


def _chosen(chosen):
    chosen = chosen or {}
    return {name: as_text(chosen.get(name)) for name in CHOSEN}


def check_chosen(code, chosen):
    """Errors (no row) for the customer lokasi and jenis alamat picked in the upload window."""
    kind = KINDS[code]
    if not kind.customer:
        return []
    errors = _Errors()
    parse_header(kind, {**_chosen(chosen), 'tanggal': '', 'min_qty_ditunggu': ''}, errors)
    return [item for item in errors.items if item['field'] in CHOSEN]


def _group_orders(code, raw_rows, chosen=None):
    kind = KINDS[code]
    if kind.customer:
        # Every order of the file goes to the chosen lokasi and alamat.
        picked = _chosen(chosen)
        raw_rows = [{**raw, **picked} for raw in raw_rows]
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
        header_text = {name: as_text(first.get(name)) for name in kind.file_fields}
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


def allocation_preview(code, orders, stock=None):
    """The allocation rule, read-only, for every order in file order (reserve.py).

    An allocated order draws the simulated stock down for the orders after it; a PENDING
    order does not. Confirm reads stock again under lock, so it may differ.
    """
    from .reserve import line_allocation, waits

    kind = KINDS[code]
    barang_ids = {line['barang'].pk for _, _, lines in orders for line in lines}
    stock = dict(computer_stock(barang_ids) if stock is None else stock)
    result = []
    for grup, header, lines in orders:
        ditunggu = bool(kind.customer and header.get('min_qty_ditunggu'))
        mins = [line.get('min_qty_diminta', 0) if kind.customer else 0 for line in lines]
        pending = waits(kind.customer, ditunggu, [
            (min_qty, stock.get(line['barang'].pk, 0)) for min_qty, line in zip(mins, lines)
        ])
        rows = []
        for min_qty, line in zip(mins, lines):
            barang_id = line['barang'].pk
            komputer = max(stock.get(barang_id, 0), 0)
            row = {
                'barang': barang_id,
                'nama': line['barang'].nama,
                'qty_diminta': line['qty_diminta'],
                'min_qty_diminta': min_qty if kind.customer else None,
                'qty_komputer': komputer,
                'qty_alokasi': None,
                'qty_ditolak': None,
                'alasan': None,
            }
            if not pending:
                alokasi, alasan = line_allocation(kind.customer, line['qty_diminta'], min_qty, komputer)
                row.update({'qty_alokasi': alokasi, 'qty_ditolak': line['qty_diminta'] - alokasi, 'alasan': alasan})
            rows.append(row)
        if not pending:
            for row in rows:
                stock[row['barang']] = stock.get(row['barang'], 0) - row['qty_alokasi']
        result.append({'grup': grup, 'result': 'PENDING' if pending else 'ALLOCATE', 'lines': rows})
    return result


def inspect_orders(code, text, chosen=None):
    """``chosen``: {customer_lokasi, jenis_alamat} from the upload window (SO, KO, TO)."""
    spec = order_file_spec(code)
    parsed = parse_csv(spec, text)
    if parsed.file_errors:
        return _file_failure(parsed), None
    chosen_errors = check_chosen(code, chosen)
    if chosen_errors:
        preview = _preview(spec, parsed, chosen_errors)
        preview['orders'] = 0
        return preview, []
    orders, errors = _group_orders(code, parsed.raw_rows, chosen)
    errors = list(parsed.row_errors) + errors
    preview = _preview(spec, parsed, errors)
    preview['orders'] = len(orders)
    if preview['can_confirm']:
        preview['allocation'] = allocation_preview(code, orders)
        preview['allocation_note'] = 'Confirm menghitung ulang stock. Hasilnya bisa berbeda jika stock berubah.'
    return preview, orders


def confirm_orders(code, text, user, chosen=None):
    """Insert every order in the file, then allocate it or leave it PENDING, in file order.

    Returns (result, None) or (None, preview with errors). ``result`` is
    {'created': ids, 'pending': ids, 'order_ditolak': ids, 'work_orders': ids}.
    """
    from .reserve import place_order

    preview, orders = inspect_orders(code, text, chosen)
    if not preview['can_confirm']:
        preview['detail'] = NOTHING_TO_INSERT if preview['data_rows'] == 0 and not preview['errors'] else NOT_SAVED
        return None, preview
    kind = KINDS[code]
    result = {'created': [], 'pending': [], 'order_ditolak': [], 'work_orders': []}
    try:
        with transaction.atomic():
            lock_barang({line['barang'].pk for _, _, lines in orders for line in lines})
            walk = lokasi_available_stock()
            for _, header, lines in orders:
                order = insert_order(kind, header, lines, user)
                placed = place_order(kind, order, user, walk)
                result['created'].append(order.pk)
                if placed['pending']:
                    result['pending'].append(order.pk)
                if placed['order_ditolak']:
                    result['order_ditolak'].append(placed['order_ditolak'])
                if placed['work_order']:
                    result['work_orders'].append(placed['work_order'])
    except (IntegrityError, PostError) as exc:
        preview, _ = inspect_orders(code, text, chosen)
        preview['detail'] = NOT_SAVED
        preview['can_confirm'] = False
        message = exc.message if isinstance(exc, PostError) else 'Data bentrok dengan penyimpanan lain.'
        preview['errors'] = preview['errors'] or [field_error(message)]
        return None, preview
    return result, None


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
