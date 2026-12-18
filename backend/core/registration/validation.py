"""Checking master rows before they are saved: one batch of rows (form, Add Many, CSV), with Kemasan rules.

Map: map/processes/master-registration.md. Nothing here writes.
"""

from collections import defaultdict

from django.conf import settings
from django.db import transaction

from core.models import Barang, BarangKemasan, Customer, LokasiCustomer, LokasiStock, Supplier

from .parsing import ROW_INVALID, field_error, parse_column
from .registry import PIC_PREFIX, SPECS

MISSING = object()


def _meta(index, row_meta):
    if row_meta is not None:
        return row_meta[index]
    return {'row': index + 1, 'child': None, 'index': None}


def _locate(index, row_meta, field, message):
    meta = _meta(index, row_meta)
    return field_error(message, field=field, **meta)


def _check_kemasan(parsed, add, *, exclude_pk=None, parent_values=None):
    """BarangKemasan rules that span rows (map: barang.md). Per barang: a tier's satuan is not the
    base unit and is used once; its isi is used once; and in isi order every tier's isi is a
    multiple of the next smaller one's (the base unit is isi 1), so the tiers nest. Only pairs
    with a new tier can break, and divisibility carries along the chain, so each new tier is
    checked against its neighbours. A broken pair is reported once: on its larger tier when that
    one is new, else on the new smaller one."""
    by_barang = defaultdict(list)
    for index, values in enumerate(parsed):
        barang = values.get('barang')
        if barang not in (MISSING, None, ''):
            by_barang[barang].append(index)
    if not by_barang:
        return
    ids = sorted(by_barang)
    if transaction.get_connection().in_atomic_block:
        # The Barang row is the mutex (map: barang.md): two saves cannot each pass alone.
        list(Barang.objects.select_for_update().filter(pk__in=ids).order_by('pk').values_list('pk', flat=True))
    base = dict(Barang.objects.filter(pk__in=ids).values_list('pk', 'satuan'))
    if parent_values is not None and parent_values.get('id') not in (MISSING, None):
        # The barang is being created in the same request.
        base.setdefault(parent_values['id'], parent_values.get('satuan'))
    existing = defaultdict(list)
    found = BarangKemasan.objects.filter(barang_id__in=ids)
    if exclude_pk is not None:
        found = found.exclude(pk=exclude_pk)
    for barang_id, satuan, isi in found.values_list('barang_id', 'satuan', 'isi'):
        existing[barang_id].append((isi, satuan))

    for barang_id, indexes in by_barang.items():
        base_satuan = base.get(barang_id)
        base_satuan = None if base_satuan in (MISSING, None) else str(base_satuan).upper()
        satuan_taken = {satuan for _, satuan in existing[barang_id]}
        ladder = {1: base_satuan or 'satuan dasar'}
        ladder.update(dict(existing[barang_id]))
        added = []
        for index in indexes:
            satuan = parsed[index].get('satuan')
            isi = parsed[index].get('isi')
            if satuan not in (MISSING, None):
                if satuan == base_satuan:
                    add(index, 'satuan', f'{satuan} adalah satuan dasar barang ini.')
                elif satuan in satuan_taken:
                    add(index, 'satuan', f'Satuan {satuan} sudah ada di barang ini.')
                satuan_taken.add(satuan)
            if isi in (MISSING, None):
                continue
            if isi in ladder:
                add(index, 'isi', f'Isi {isi} sudah dipakai {ladder[isi]}.')
                continue
            ladder[isi] = satuan if satuan not in (MISSING, None) else f'isi {isi}'
            added.append((index, isi))
        steps = sorted(ladder)
        new_isi = {isi for _, isi in added}
        for index, isi in added:
            at = steps.index(isi)
            below = steps[at - 1]
            above = steps[at + 1] if at + 1 < len(steps) else None
            if isi % below:
                add(index, 'isi', f'Isi harus kelipatan {below} ({ladder[below]}).')
            elif above is not None and above not in new_isi and above % isi:
                add(index, 'isi', f'Isi harus membagi habis {above} ({ladder[above]}).')


def validate_batch(
    spec, raw_rows, *, row_meta=None, trusted_parents=(), exclude_pk=None, parent_values=None,
):
    """``parent_values``: the parsed parent row when it is created in the same request."""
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
        if column.kind not in ('supplier', 'customer', 'lokasi_customer', 'barang'):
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
        elif column.kind == 'barang':
            found = set(Barang.objects.filter(pk__in=wanted).values_list('pk', flat=True))
            label = 'Barang'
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

    if spec.key == 'barang_kemasan':
        _check_kemasan(parsed, add, exclude_pk=exclude_pk, parent_values=parent_values)

    if spec.key == 'barang' and exclude_pk is not None:
        # A barang's base unit cannot become one of its own kemasan tiers.
        for index, values in enumerate(parsed):
            satuan = values.get('satuan')
            if satuan in (MISSING, None, ''):
                continue
            if BarangKemasan.objects.filter(barang_id=exclude_pk, satuan=satuan.upper()).exists():
                add(index, 'satuan', f'{satuan.upper()} sudah dipakai sebagai kemasan barang ini.')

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
