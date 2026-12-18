"""Writing master rows: create one record (with its children), save a batch, update one record.

Map: map/processes/master-registration.md. Every write validates first (validation.py) and is all or nothing.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from core.models import Customer, DenahRak, LokasiStock, Stock, Supplier

from .parsing import (
    ADD_MANY_LIMIT,
    ADD_MANY_MAX,
    CONFLICT,
    MAX_DATA_ROWS,
    NOTHING_TO_INSERT,
    ROW_INVALID,
    TOO_MANY_ROWS,
    as_text,
    child_is_empty,
    field_error,
    row_is_blank,
)
from .registry import SPECS, csv_spec
from .validation import MISSING, _usable, validate_batch, validate_rows


class Abort(Exception):
    def __init__(self, errors):
        self.errors = errors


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
                parent_values=parsed[0] if parsed else None,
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
        elif column.kind in ('termin', 'blokir'):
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


def load_for_detail(spec, pk):
    qs = spec.model.objects.all()
    if spec.select_related:
        qs = qs.select_related(*spec.select_related)
    try:
        return qs.filter(pk=pk).first()
    except (ValueError, ValidationError):
        return None  # e.g. a word where a numeric id is expected: not found, not a 500
