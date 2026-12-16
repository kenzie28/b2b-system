import csv
import io
from collections import defaultdict

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import Customer, DenahRak, LokasiCustomer, LokasiStock, Stock, Supplier

from .parsing import (
    ADD_MANY_LIMIT,
    ADD_MANY_MAX,
    CONFLICT,
    EXTRA_CELLS,
    MAX_DATA_ROWS,
    NOTHING_TO_INSERT,
    NOT_SAVED,
    PREVIEW_LIMIT,
    ROW_INVALID,
    TOO_MANY_ROWS,
    as_text,
    child_is_empty,
    field_error,
    parse_column,
    parse_csv,
    row_is_blank,
    template_csv as _template_csv,
)
from .registry import MASTER_KEYS, PIC_PREFIX, SPECS, CsvSpec, csv_spec

MISSING = object()


class Abort(Exception):
    def __init__(self, errors):
        self.errors = errors


def _meta(index, row_meta):
    if row_meta is not None:
        return row_meta[index]
    return {'row': index + 1, 'child': None, 'index': None}


def _locate(index, row_meta, field, message):
    meta = _meta(index, row_meta)
    return field_error(message, field=field, **meta)


def validate_batch(spec, raw_rows, *, row_meta=None, trusted_parents=(), exclude_pk=None):
    parsed = []
    errors = []
    row_field_errors = [[] for _ in raw_rows]

    def add(index, field, message):
        item = _locate(index, row_meta, field, message)
        errors.append(item)
        row_field_errors[index].append(item)

    for index, raw in enumerate(raw_rows):
        values = {}
        if not isinstance(raw, dict):
            add(index, None, ROW_INVALID)
            parsed.append({column.name: MISSING for column in spec.columns})
            continue
        for column in spec.columns:
            value, message = parse_column(column, raw.get(column.name, ''))
            if message:
                add(index, column.name, message)
                values[column.name] = MISSING
            else:
                values[column.name] = value
        parsed.append(values)

    if spec.business_id:
        seen = {}
        idents = []
        for index, values in enumerate(parsed):
            ident = values.get('id')
            if ident is MISSING or not ident:
                continue
            idents.append(ident)
            if ident in seen:
                add(index, 'id', f'Id {ident} sudah ada di file.')
            else:
                seen[ident] = index
        existing = set(spec.model.objects.filter(pk__in=idents).values_list('pk', flat=True))
        if exclude_pk is not None:
            existing.discard(exclude_pk)
        for index, values in enumerate(parsed):
            ident = values.get('id')
            if ident in existing:
                add(index, 'id', f'Id {ident} sudah terdaftar.')

    if any(column.name == 'barcode' for column in spec.columns):
        seen = {}
        codes = []
        for index, values in enumerate(parsed):
            barcode = values.get('barcode')
            if barcode is MISSING or barcode is None:
                continue
            codes.append(barcode)
            if barcode in seen:
                add(index, 'barcode', f'Barcode {barcode} sudah ada di file.')
            else:
                seen[barcode] = index
        found = spec.model.objects.filter(barcode__in=codes)
        if exclude_pk is not None:
            found = found.exclude(pk=exclude_pk)
        existing = set(found.values_list('barcode', flat=True))
        for index, values in enumerate(parsed):
            barcode = values.get('barcode')
            if barcode in existing:
                add(index, 'barcode', f'Barcode {barcode} sudah terdaftar.')

    trusted = set(trusted_parents)
    for column in spec.columns:
        if column.kind not in ('supplier', 'customer', 'lokasi_customer'):
            continue
        wanted = []
        for values in parsed:
            value = values.get(column.name)
            if value is MISSING or value in (None, ''):
                continue
            wanted.append(value)
        if column.kind == 'supplier':
            found = set(Supplier.objects.filter(pk__in=wanted).values_list('pk', flat=True))
            label = 'Supplier'
        elif column.kind == 'customer':
            found = set(Customer.objects.filter(pk__in=wanted).values_list('pk', flat=True))
            label = 'Customer'
        else:
            found = set(LokasiCustomer.objects.filter(pk__in=wanted).values_list('pk', flat=True))
            label = 'Lokasi customer'
        if column.name == spec.parent_field:
            found |= trusted
        for index, values in enumerate(parsed):
            value = values.get(column.name)
            if value is MISSING or value in (None, ''):
                continue
            if value not in found:
                add(index, column.name, f'{label} {value} tidak ditemukan.')

    if any(column.name == 'tanggal_terakhir_datang' for column in spec.columns):
        for index, values in enumerate(parsed):
            first = values.get('tanggal_pertama_datang')
            last = values.get('tanggal_terakhir_datang')
            if first in (None, MISSING) or last in (None, MISSING):
                continue
            if last < first:
                add(
                    index,
                    'tanggal_terakhir_datang',
                    'Tanggal terakhir datang harus sama atau setelah tanggal pertama datang.',
                )

    if spec.key == 'lokasi_stock':
        # One gudang: its floor is the only LANTAI (map/objects/masters/lokasi-stock.md).
        for index, values in enumerate(parsed):
            pk = values.get('id', MISSING)
            if pk is MISSING:
                pk = exclude_pk
            if values.get('tipe') == LokasiStock.Tipe.LANTAI and pk != settings.GUDANG_ID:
                add(index, 'tipe', f'LANTAI hanya untuk lantai gudang {settings.GUDANG_ID}.')

    if spec.duplicate_fields:
        parent_name = spec.duplicate_fields[0]
        parents = {
            values.get(parent_name)
            for values in parsed
            if values.get(parent_name) not in (None, MISSING, '')
        }
        value_fields = []
        for name in spec.duplicate_fields:
            column = next(item for item in spec.columns if item.name == name)
            value_fields.append(column.field_name)
        existing_rows = spec.model.objects.filter(**{f'{spec.parent_field}_id__in': parents})
        if exclude_pk is not None:
            existing_rows = existing_rows.exclude(pk=exclude_pk)
        existing_keys = set(existing_rows.values_list(*value_fields))
        seen = set()
        duplicate_message = (
            'Lokasi dengan alamat dan nama PIC yang sama sudah ada.'
            if spec.key == 'customer_lokasi'
            else 'PIC dengan nama dan no_hp yang sama sudah ada.'
        )
        for index, values in enumerate(parsed):
            if any(values.get(name) is MISSING for name in spec.duplicate_fields):
                continue
            key = tuple(values.get(name) for name in spec.duplicate_fields)
            if key in seen or key in existing_keys:
                add(index, spec.duplicate_fields[-1], duplicate_message)
            else:
                seen.add(key)

    return parsed, errors


def _kwargs(spec, values):
    return {column.field_name: values[column.name] for column in spec.columns}


def _insert(spec, rows):
    instances = []
    sequential = spec.model is LokasiStock or len(rows) <= ADD_MANY_MAX
    if sequential:
        for values in rows:
            instances.append(spec.model.objects.create(**_kwargs(spec, values)))
        return instances
    return spec.model.objects.bulk_create(
        [spec.model(**_kwargs(spec, values)) for values in rows],
        batch_size=500,
    )


def _usable(parsed):
    cleaned = []
    for values in parsed:
        if any(value is MISSING for value in values.values()):
            return None
        cleaned.append(values)
    return cleaned


def _split_pic(spec, raw_rows):
    """Each combined row -> (master row, PIC row with pic_ taken off)."""
    masters, pics = [], []
    for raw in raw_rows:
        if not isinstance(raw, dict):
            masters.append(raw)
            pics.append({})
            continue
        masters.append({key: value for key, value in raw.items() if not key.startswith(PIC_PREFIX)})
        pics.append({key[len(PIC_PREFIX):]: value for key, value in raw.items() if key.startswith(PIC_PREFIX)})
    return masters, pics


def validate_rows(spec, raw_rows, *, row_meta=None, trusted_parents=()):
    """Validate CSV / Add Many rows. For a master with a PIC child each row also carries exactly one
    PIC (pic_nama required), so no supplier or customer is ever saved without one (owner, 2026-12-13).
    Returns (parsed masters, parsed PICs or None, errors)."""
    if not spec.pic_child:
        parsed, errors = validate_batch(spec, raw_rows, row_meta=row_meta, trusted_parents=trusted_parents)
        return parsed, None, errors
    child = SPECS[spec.pic_child]
    master_rows, pic_rows = _split_pic(spec, raw_rows)
    parsed, errors = validate_batch(spec, master_rows, row_meta=row_meta)
    ids = [values.get('id', MISSING) for values in parsed]
    for row, ident in zip(pic_rows, ids):
        row[child.parent_field] = '' if ident in (MISSING, None) else ident
    trusted = {ident for ident in ids if ident not in (MISSING, None, '')}
    pic_parsed, pic_errors = validate_batch(child, pic_rows, row_meta=row_meta, trusted_parents=trusted)
    for item in pic_errors:
        if item['field'] == child.parent_field:
            continue  # the row's id is already reported
        if item['field']:
            item['field'] = PIC_PREFIX + item['field']
        errors.append(item)
    errors.sort(key=lambda item: item['row'] or 0)
    return parsed, pic_parsed, errors


def _save_with_pic(spec, raw_rows, **kwargs):
    child = SPECS[spec.pic_child]
    parsed, pic_parsed, errors = validate_rows(spec, raw_rows, row_meta=kwargs.get('row_meta'))
    if errors:
        raise Abort(errors)
    masters = _insert(spec, _usable(parsed))
    _insert(child, _usable(pic_parsed))
    # Each new master's default PIC is the one from its row. bulk_create may not return PIC pks
    # (MySQL), so read them back.
    parent_attr = f'{child.parent_field}_id'
    first = {}
    for parent_id, pic_id in (
        child.model.objects.filter(**{f'{parent_attr}__in': [item.pk for item in masters]})
        .order_by('pk').values_list(parent_attr, 'pk')
    ):
        first.setdefault(parent_id, pic_id)
    for item in masters:
        item.default_pic_id = first[item.pk]
    spec.model.objects.bulk_update(masters, ['default_pic'], batch_size=500)
    return len(parsed)


def save_rows(spec, raw_rows, **kwargs):
    if spec.pic_child:
        try:
            with transaction.atomic():
                return _save_with_pic(spec, raw_rows, **kwargs), None
        except Abort as exc:
            return None, exc.errors
        except (IntegrityError, ValidationError):
            _, _, errors = validate_rows(spec, raw_rows, row_meta=kwargs.get('row_meta'))
            return None, errors or [field_error(CONFLICT)]
    try:
        with transaction.atomic():
            parsed, errors = validate_batch(spec, raw_rows, **kwargs)
            if errors:
                raise Abort(errors)
            created = _insert(spec, _usable(parsed))
            if spec.key in ('supplier_pic', 'customer_pic') and created:
                parent_model = Supplier if spec.key == 'supplier_pic' else Customer
                parent_attr = f'{spec.parent_field}_id'
                first_by_parent = {}
                for item in created:
                    pid = getattr(item, parent_attr)
                    if pid not in first_by_parent:
                        first_by_parent[pid] = item.pk
                for parent in parent_model.objects.filter(
                    pk__in=first_by_parent.keys(),
                    default_pic__isnull=True,
                ):
                    parent.default_pic_id = first_by_parent[parent.pk]
                    parent.save(update_fields=['default_pic'])
            return len(parsed), None
    except Abort as exc:
        return None, exc.errors
    except (IntegrityError, ValidationError):
        _, errors = validate_batch(spec, raw_rows, **kwargs)
        if not errors:
            errors = [field_error(CONFLICT)]
        return None, errors


def _split_children(spec, raw):
    errors = []
    nested = {}
    allowed = set(spec.column_names())
    child_by_form = {}
    for child_key in spec.children:
        child = SPECS[child_key]
        allowed.add(child.form_key)
        child_by_form[child.form_key] = child
    if not isinstance(raw, dict):
        return None, {}, [field_error(ROW_INVALID)]
    for key in raw:
        if key not in allowed:
            errors.append(field_error(f'Kolom tidak dikenal: {key}.', field=key))
    if errors:
        return None, {}, errors
    parent_raw = {key: value for key, value in raw.items() if key not in child_by_form}
    for form_key, child in child_by_form.items():
        if form_key not in raw:
            nested[child.key] = []
            continue
        incoming = raw[form_key]
        if not isinstance(incoming, list):
            errors.append(field_error(f'{form_key} harus berupa daftar.', field=form_key))
            continue
        kept = []
        for index, item in enumerate(incoming):
            if not isinstance(item, dict):
                errors.append(field_error(ROW_INVALID, child=form_key, index=index))
                continue
            if child_is_empty(child, item):
                continue
            kept.append((index, item))
        if len(kept) > MAX_DATA_ROWS:
            errors.append(field_error(TOO_MANY_ROWS, field=form_key))
        nested[child.key] = kept
    if errors:
        return None, {}, errors
    return parent_raw, nested, []


def create_record(spec, raw):
    parent_raw, nested, errors = _split_children(spec, raw)
    if errors:
        return None, errors
    single = [{'row': None, 'child': None, 'index': None}]
    pic_child_key = (
        'supplier_pic'
        if spec.key == 'supplier'
        else 'customer_pic'
        if spec.key == 'customer'
        else None
    )

    def validate_all():
        found = []
        parsed, parent_errors = validate_batch(spec, [parent_raw], row_meta=single)
        found.extend(parent_errors)
        parent_id = parsed[0].get('id') if parsed else None
        if parent_id is MISSING:
            parent_id = None
        trusted = {parent_id} if parent_id else set()
        if pic_child_key and not nested.get(pic_child_key):
            found.append(field_error('Minimal 1 PIC wajib diisi.', field='pics'))
        child_values = {}
        for child_key, indexed in nested.items():
            child = SPECS[child_key]
            rows = []
            meta = []
            for index, item in indexed:
                row = dict(item)
                if parent_id:
                    row[child.parent_field] = parent_id
                rows.append(row)
                meta.append({'row': None, 'child': child.form_key, 'index': index})
            if not rows:
                child_values[child_key] = []
                continue
            child_parsed, child_errors = validate_batch(
                child,
                rows,
                row_meta=meta,
                trusted_parents=trusted,
            )
            found.extend(child_errors)
            child_values[child_key] = child_parsed
        return parsed, child_values, found

    try:
        with transaction.atomic():
            parsed, child_values, found = validate_all()
            if found:
                raise Abort(found)
            parents = _insert(spec, _usable(parsed))
            for child_key, values in child_values.items():
                usable = _usable(values)
                if usable:
                    created_children = _insert(SPECS[child_key], usable)
                    if child_key == pic_child_key and created_children:
                        parents[0].default_pic = created_children[0]
                        parents[0].save(update_fields=['default_pic'])
            return parsed[0]['id'], None
    except Abort as exc:
        return None, exc.errors
    except (IntegrityError, ValidationError):
        _, _, found = validate_all()
        if not found:
            found = [field_error(CONFLICT)]
        return None, found


def prepare_bulk(spec, rows, *, inject=None):
    if not isinstance(rows, list):
        return None, [field_error('rows wajib diisi.', field='rows')]
    kept = []
    meta = []
    for item in rows:
        if not isinstance(item, dict):
            return None, [field_error(ROW_INVALID)]
        if row_is_blank(csv_spec(spec), item):
            continue
        if inject:
            item = {**item, **inject}
        kept.append(item)
        meta.append({'row': len(kept), 'child': None, 'index': None})
        if len(kept) > ADD_MANY_MAX:
            return None, [field_error(ADD_MANY_LIMIT)]
    if not kept:
        return None, [field_error(NOTHING_TO_INSERT)]
    return (kept, meta), None


def instance_to_raw(spec, instance):
    raw = {}
    for column in spec.columns:
        value = getattr(instance, column.field_name)
        if column.kind == 'boolean':
            raw[column.name] = '1' if value else '0'
        elif column.kind == 'money':
            raw[column.name] = f'{value:.2f}'
        elif column.kind == 'date':
            raw[column.name] = value.isoformat() if value else ''
        elif column.kind == 'termin':
            raw[column.name] = str(value)
        elif value is None:
            raw[column.name] = ''
        else:
            raw[column.name] = value
    return raw


def update_record(spec, instance, raw):
    if not isinstance(raw, dict):
        return None, [field_error(ROW_INVALID)]
    errors = []
    names = set(spec.column_names())
    has_default_pic = spec.key in ('supplier', 'customer')
    if has_default_pic:
        names.add('default_pic')
    for key in raw:
        if key not in names:
            errors.append(field_error(f'Kolom tidak dikenal: {key}.', field=key))
    for column in spec.columns:
        if column.locked_after_create and column.name in raw:
            current = getattr(instance, column.field_name)
            if as_text(raw.get(column.name)).upper() != str(current).upper():
                errors.append(field_error(f'{column.name} tidak dapat diubah.', field=column.name))
    if 'id' in raw and 'id' in names:
        text = as_text(raw.get('id'))
        column = next(item for item in spec.columns if item.name == 'id')
        if column.kind == 'alnum_id':
            text = text.upper()
        if text != str(instance.pk):
            errors.append(field_error('Id tidak dapat diubah.', field='id'))

    next_default_pic = MISSING
    if has_default_pic and 'default_pic' in raw:
        raw_pic = raw.get('default_pic')
        if raw_pic in (None, ''):
            if instance.pics.exists():
                errors.append(field_error('Default PIC wajib diisi.', field='default_pic'))
            else:
                next_default_pic = None
        else:
            try:
                pic_id = int(raw_pic)
            except (TypeError, ValueError):
                errors.append(field_error('Default PIC tidak valid.', field='default_pic'))
            else:
                if not instance.pics.filter(pk=pic_id).exists():
                    errors.append(
                        field_error(
                            f'Default PIC harus milik {spec.key} ini.',
                            field='default_pic',
                        )
                    )
                else:
                    next_default_pic = pic_id

    if errors:
        return None, errors

    merged = instance_to_raw(spec, instance)
    for key, value in raw.items():
        if key in ('id', 'default_pic'):
            continue
        merged[key] = value
    single = [{'row': None, 'child': None, 'index': None}]

    def validate():
        return validate_batch(
            spec,
            [merged],
            row_meta=single,
            exclude_pk=instance.pk,
        )

    try:
        with transaction.atomic():
            parsed, found = validate()
            if found:
                raise Abort(found)
            values = parsed[0]
            if (
                spec.key == 'lokasi_stock'
                and instance.aktif
                and values.get('aktif') is False
                and instance.tipe == LokasiStock.Tipe.RAK
                and Stock.objects.filter(lokasi_id=instance.pk, qty__gt=0).exists()
            ):
                # Map: lokasi-stock / pindah-barang. Empty a rak with Pindah barang before retiring it.
                raise Abort([field_error(
                    'Rak masih berisi stock. Kosongkan dengan Pindah barang sebelum dinonaktifkan.',
                    field='aktif',
                )])
            if (
                spec.key == 'lokasi_stock'
                and instance.tipe == LokasiStock.Tipe.RAK
                and values.get('tipe') != LokasiStock.Tipe.RAK
                and DenahRak.objects.filter(lokasi_id=instance.pk).exists()
            ):
                # Map: denah-gudang. The plan links only RAK lokasi.
                raise Abort([field_error(
                    'Rak ini ada di Denah Gudang. Lepas dari denahnya sebelum mengganti tipe.',
                    field='tipe',
                )])
            for column in spec.columns:
                if column.immutable or column.locked_after_create:
                    continue
                setattr(instance, column.field_name, values[column.name])
            if next_default_pic is not MISSING:
                instance.default_pic_id = next_default_pic
            instance.save()
            return instance, None
    except Abort as exc:
        return None, exc.errors
    except (IntegrityError, ValidationError):
        _, found = validate()
        if not found:
            found = [field_error(CONFLICT)]
        return None, found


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


def json_value(column, value):
    if column.kind == 'boolean':
        return bool(value)
    if column.kind == 'money':
        return f'{value:.2f}'
    if column.kind == 'date':
        return value.isoformat() if value else None
    if column.kind == 'termin':
        return int(value)
    return value


def serialize(spec, instance, *, detail=False):
    data = {}
    for column in spec.columns:
        data[column.name] = json_value(column, getattr(instance, column.field_name))
    if not spec.business_id:
        data['id'] = instance.pk
    if spec.key in ('supplier', 'customer'):
        data['default_pic'] = instance.default_pic_id
    if spec.key == 'customer_lokasi' and getattr(instance, 'customer_id', None):
        data['customer_nama'] = instance.customer.nama
    if not detail:
        return data
    if spec.key == 'supplier':
        data['pics'] = [
            serialize(SPECS['supplier_pic'], pic)
            for pic in instance.pics.order_by('id')
        ]
    elif spec.key == 'customer':
        data['pics'] = [
            serialize(SPECS['customer_pic'], pic)
            for pic in instance.pics.order_by('id')
        ]
        data['lokasi'] = [
            serialize(SPECS['customer_lokasi'], lokasi)
            for lokasi in instance.lokasi.select_related('customer').order_by('id')
        ]
    elif spec.key == 'barang':
        data['supplier_terakhir'] = instance.supplier_terakhir_id
        data['supplier_history'] = [
            {
                'supplier': link.supplier_id,
                'tanggal_pertama': link.tanggal_pertama.isoformat() if link.tanggal_pertama else None,
                'tanggal_terakhir': (
                    link.tanggal_terakhir.isoformat() if link.tanggal_terakhir else None
                ),
                'hrg_beli_terakhir': f'{link.hrg_beli_terakhir:.2f}',
            }
            for link in instance.supplier_links.order_by('supplier_id')
        ]
    return data


def column_json(column):
    return {
        'name': column.name,
        'kind': column.kind,
        'required': column.required,
        'max_length': column.max_length,
        'length': column.length,
        'default': column.default,
        'choices': list(column.choices),
        'long_text': column.long_text,
        'nullable': column.nullable,
        'immutable': column.immutable,
        'locked_after_create': column.locked_after_create,
    }


def schema_payload():
    masters = []
    for key in MASTER_KEYS:
        spec = SPECS[key]
        masters.append({
            'key': spec.key,
            'label': spec.label,
            'path': spec.path,
            'business_id': spec.business_id,
            'columns': [column_json(column) for column in spec.columns],
            # The CSV file's columns: the master's own plus pic_<name> when it has a PIC child.
            'csv_columns': [column_json(column) for column in csv_spec(spec).columns],
            'list_columns': list(spec.list_columns),
            'filters': list(spec.filters),
            'read_only': list(spec.read_only),
            'children': [
                {
                    'key': SPECS[child_key].key,
                    'label': SPECS[child_key].label,
                    'path': SPECS[child_key].path,
                    'parent_field': SPECS[child_key].parent_field,
                    'form_key': SPECS[child_key].form_key,
                    'columns': [column_json(column) for column in SPECS[child_key].columns],
                    'tab_label': SPECS[child_key].tab_label or SPECS[child_key].label,
                }
                for child_key in spec.children
            ],
        })
    return {'today': timezone.localdate().isoformat(), 'masters': masters}



def failure_body(errors):
    return {'detail': NOT_SAVED, 'errors': errors}


def load_for_detail(spec, pk):
    qs = spec.model.objects.all()
    if spec.select_related:
        qs = qs.select_related(*spec.select_related)
    try:
        return qs.filter(pk=pk).first()
    except (ValueError, ValidationError):
        return None  # e.g. a word where a numeric id is expected: not found, not a 500


__all__ = [
    'EXTRA_CELLS',
    'confirm_csv',
    'create_record',
    'errors_csv',
    'failure_body',
    'inspect_csv',
    'load_for_detail',
    'prepare_bulk',
    'save_rows',
    'schema_payload',
    'serialize',
    'template_csv',
    'update_record',
]
