"""Master CSV files: the template, the preview of an upload, confirm, and the errors file.

Map: map/objects/platform/pending-master-file.md, map/processes/master-registration.md.
"""

import csv
import io
from collections import defaultdict

from .parsing import (
    NOTHING_TO_INSERT,
    NOT_SAVED,
    PREVIEW_LIMIT,
    TOO_MANY_ROWS,
    as_text,
    parse_csv,
    template_csv as _template_csv,
)
from .records import save_rows
from .registry import CsvSpec, csv_spec
from .validation import validate_rows


# A child CSV can be scoped to one parent (``parent`` = its pk), e.g. Lokasi Customer uploaded from one
# customer's page: the file has no parent column and every row gets that parent (owner, 2026-12-13).

def _file_spec(spec, parent=None):
    if parent is None:
        return csv_spec(spec)
    return CsvSpec(tuple(column for column in spec.columns if column.name != spec.parent_field))


def _scoped(spec, raw_rows, parent=None):
    """(rows to validate, extra validate kwargs): the parent filled in when the file is scoped."""
    if parent is None:
        return raw_rows, {}
    return [{**raw, spec.parent_field: parent} for raw in raw_rows], {'trusted_parents': {parent}}


def template_csv(spec, parent=None):
    return _template_csv(_file_spec(spec, parent))


def _preview_rows(spec, raw_rows, parent=None):
    rows = []
    for raw in raw_rows[:PREVIEW_LIMIT]:
        rows.append({
            column.name: as_text(raw.get(column.name, ''))
            for column in _file_spec(spec, parent).columns
        })
    return rows


def inspect_csv(spec, text, parent=None):
    parsed = parse_csv(_file_spec(spec, parent), text)
    if parsed.file_errors:
        data_rows = parsed.data_rows if parsed.file_errors[0]['message'] == TOO_MANY_ROWS else 0
        return {
            'data_rows': data_rows,
            'preview_rows': [],
            'errors': parsed.file_errors,
            'can_confirm': False,
        }
    rows, extra = _scoped(spec, parsed.raw_rows, parent)
    _, _, errors = validate_rows(spec, rows, **extra)
    errors = list(parsed.row_errors) + errors
    return {
        'data_rows': parsed.data_rows,
        'preview_rows': _preview_rows(spec, parsed.raw_rows, parent),
        'errors': errors,
        'can_confirm': parsed.data_rows >= 1 and not errors,
    }


def confirm_csv(spec, text, parent=None):
    parsed = parse_csv(_file_spec(spec, parent), text)
    preview = inspect_csv(spec, text, parent)
    if not preview['can_confirm']:
        if preview['data_rows'] == 0 and not preview['errors']:
            preview['detail'] = NOTHING_TO_INSERT
        else:
            preview['detail'] = NOT_SAVED
        return None, preview
    rows, extra = _scoped(spec, parsed.raw_rows, parent)
    created, errors = save_rows(spec, rows, **extra)
    if errors:
        preview = inspect_csv(spec, text, parent)
        preview['detail'] = NOT_SAVED
        preview['errors'] = errors
        preview['can_confirm'] = False
        return None, preview
    return created, None


def errors_csv(spec, text, parent=None):
    parsed = parse_csv(_file_spec(spec, parent), text)
    if parsed.file_errors or not parsed.raw_rows:
        return None
    rows, extra = _scoped(spec, parsed.raw_rows, parent)
    _, _, errors = validate_rows(spec, rows, **extra)
    grouped = defaultdict(list)
    for item in list(parsed.row_errors) + errors:
        if item['row']:
            grouped[item['row']].append(item['message'])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(list(parsed.header) + ['kesalahan'])
    width = len(parsed.header)
    for index, cells in enumerate(parsed.original_cells, start=1):
        aligned = list(cells[:width])
        if len(aligned) < width:
            aligned.extend([''] * (width - len(aligned)))
        writer.writerow(aligned + ['; '.join(grouped.get(index, []))])
    return buffer.getvalue()
