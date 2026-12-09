"""Konsinyasi penjualan: a month of sales from stock already at a konsinyasi lokasi."""

import csv
import io
import re
from collections import OrderedDict
from decimal import Decimal

from django.db import transaction

from core.models import (
    Barang,
    KonsinyasiPenjualan,
    KonsinyasiPenjualanDetail,
    LokasiStock,
    ReferenceDocument,
)
from core.registration.parsing import as_text

from .orders import MAX_FORM_LINES, _Errors, parse_date, parse_money, parse_percent
from .stock import OUT01, PostError, lock_barang, post_log, require_lokasi, round_money, stock_qty

KP_LINE_FIELDS = ('barang', 'qty', 'hrg_jual', 'diskon_persentase')


def _parse_periode(text, errors, row=None):
    if text == '':
        errors.add('Wajib diisi.', 'periode', row=row)
        return None
    if re.fullmatch(r'\d{4}-\d{2}', text):
        text = f'{text}-01'
    value, message = parse_date(text)
    if message:
        errors.add(message, 'periode', row=row)
        return None
    if value.day != 1:
        errors.add('Periode harus tanggal 01.', 'periode', row=row)
        return None
    return value


def _parse_lokasi(text, errors, row=None):
    text = text.upper()
    if text == '':
        errors.add('Wajib diisi.', 'lokasi', row=row)
        return None
    lokasi = LokasiStock.objects.select_related('customer_lokasi').filter(pk=text).first()
    if lokasi is None or not lokasi.aktif or lokasi.tipe != LokasiStock.Tipe.KONSINYASI:
        errors.add('Lokasi harus stock lokasi KONSINYASI yang aktif.', 'lokasi', row=row)
        return None
    return lokasi


def _parse_line(raw, errors, row=None, index=None, cache=None):
    text = {name: as_text((raw or {}).get(name)) for name in KP_LINE_FIELDS}
    values = {}

    def add(message, field):
        errors.add(message, field, row=row, index=index)

    barang = None
    if text['barang'] == '':
        add('Wajib diisi.', 'barang')
    elif re.fullmatch(r'\d{7}', text['barang']) is None:
        add('Barang harus 7 digit.', 'barang')
    else:
        barang = cache.get(text['barang']) if cache is not None and text['barang'] in cache else None
        if barang is None:
            barang = Barang.objects.filter(pk=text['barang']).first()
            if cache is not None:
                cache[text['barang']] = barang
        if barang is None:
            add('Barang tidak ditemukan.', 'barang')
        elif not barang.aktif:
            add('Barang tidak aktif.', 'barang')
            barang = None
    values['barang'] = barang

    qty = None
    if text['qty'] == '':
        add('Wajib diisi.', 'qty')
    elif not text['qty'].isdigit() or int(text['qty']) < 1:
        add('Harus bilangan bulat 1 atau lebih.', 'qty')
    else:
        qty = int(text['qty'])
    values['qty'] = qty

    if text['hrg_jual'] == '':
        values['hrg_jual'] = barang.hrg_retail if barang else None
    else:
        values['hrg_jual'], message = parse_money(text['hrg_jual'])
        if message:
            add(message, 'hrg_jual')
    if text['diskon_persentase'] == '':
        values['diskon_persentase'] = Decimal('0.00')
    else:
        values['diskon_persentase'], message = parse_percent(text['diskon_persentase'])
        if message:
            add(message, 'diskon_persentase')
    return values


def _check_group(periode, lokasi, lines, errors, rows=None):
    """Pair not yet posted, barang unique, qty within Stock.qty at the lokasi."""
    rows = rows or [None] * len(lines)
    if KonsinyasiPenjualan.objects.filter(periode=periode, lokasi=lokasi).exists():
        errors.add(
            f'Konsinyasi penjualan {periode:%Y-%m} untuk {lokasi.pk} sudah ada.',
            'periode',
            row=rows[0],
        )
    seen = set()
    for index, (line, row) in enumerate(zip(lines, rows)):
        barang = line['barang']
        if barang is None:
            continue
        if barang.pk in seen:
            errors.add('Barang duplikat dalam satu periode dan lokasi.', 'barang', row=row, index=None if row else index)
            continue
        seen.add(barang.pk)
        if line['qty'] is not None:
            available = stock_qty(barang.pk, lokasi.pk)
            if line['qty'] > available:
                errors.add(
                    f'Qty melebihi stock {available} di {lokasi.pk}.',
                    'qty',
                    row=row,
                    index=None if row else index,
                )


def group_rows(raw_rows):
    errors = _Errors()
    groups = OrderedDict()
    cache = {}
    for number, raw in enumerate(raw_rows, start=1):
        periode = _parse_periode(as_text(raw.get('periode')), errors, row=number)
        lokasi = _parse_lokasi(as_text(raw.get('lokasi')), errors, row=number)
        line = _parse_line(raw, errors, row=number, cache=cache)
        if periode is None or lokasi is None:
            continue
        group = groups.setdefault((periode, lokasi.pk), {'periode': periode, 'lokasi': lokasi, 'lines': [], 'rows': []})
        group['lines'].append(line)
        group['rows'].append(number)
    for group in groups.values():
        _check_group(group['periode'], group['lokasi'], group['lines'], errors, group['rows'])
    return list(groups.values()), errors.items


def validate_form(header_raw, lines_raw):
    errors = _Errors()
    header_raw = header_raw or {}
    periode = _parse_periode(as_text(header_raw.get('periode')), errors)
    lokasi = _parse_lokasi(as_text(header_raw.get('lokasi')), errors)
    lines = []
    if not isinstance(lines_raw, list):
        lines_raw = []
    if len(lines_raw) > MAX_FORM_LINES:
        errors.add(f'Paling banyak {MAX_FORM_LINES} baris.', 'lines')
    cache = {}
    for index, raw in enumerate(lines_raw):
        if all(as_text((raw or {}).get(name)) == '' for name in KP_LINE_FIELDS):
            continue
        lines.append(_parse_line(raw, errors, index=index, cache=cache))
    if not lines:
        errors.add('Minimal satu baris.', 'lines')
    if periode and lokasi and lines:
        _check_group(periode, lokasi, lines, errors)
    return {'periode': periode, 'lokasi': lokasi, 'lines': lines}, errors.items


def preview_lines(group):
    result = []
    for line in group['lines']:
        nilai = None
        if line['barang'] and line['qty'] and line['hrg_jual'] is not None and line['diskon_persentase'] is not None:
            nilai = format(_nilai(line['qty'], line['hrg_jual'], line['diskon_persentase']), 'f')
        result.append({
            'barang': line['barang'].pk if line['barang'] else None,
            'nama': line['barang'].nama if line['barang'] else None,
            'qty': line['qty'],
            'hrg_jual': format(line['hrg_jual'], 'f') if line['hrg_jual'] is not None else None,
            'diskon_persentase': format(line['diskon_persentase'], 'f') if line['diskon_persentase'] is not None else None,
            'nilai': nilai,
            'log': {'dari': group['lokasi'].pk if group['lokasi'] else None, 'ke': OUT01, 'qty': line['qty']},
        })
    return result


def _nilai(qty, hrg_jual, diskon):
    return round_money(Decimal(qty) * hrg_jual * (100 - diskon) / 100)


def post_groups(groups, user):
    """Insert one document per (periode, lokasi). One transaction for all groups."""
    with transaction.atomic():
        require_lokasi(OUT01, LokasiStock.Tipe.DELIVERY)
        lokasi_ids = sorted({group['lokasi'].pk for group in groups})
        # Serialize posts per konsinyasi lokasi so the one-per-month check holds.
        list(LokasiStock.objects.select_for_update().filter(pk__in=lokasi_ids).order_by('pk'))
        lock_barang([line['barang'].pk for group in groups for line in group['lines']])
        errors = _Errors()
        for group in groups:
            _check_group(group['periode'], group['lokasi'], group['lines'], errors, group.get('rows'))
        if errors.items:
            raise PostError('Konsinyasi penjualan tidak dapat disimpan.', errors=errors.items, status=409)
        created = []
        for group in groups:
            doc = ReferenceDocument.buat('KP', user)
            header = KonsinyasiPenjualan.objects.create(dokumen=doc, periode=group['periode'], lokasi=group['lokasi'])
            for line in group['lines']:
                KonsinyasiPenjualanDetail.objects.create(
                    konsinyasi_penjualan=header,
                    barang=line['barang'],
                    qty=line['qty'],
                    hrg_jual=line['hrg_jual'],
                    diskon_persentase=line['diskon_persentase'],
                )
                post_log(
                    barang_id=line['barang'].pk,
                    dari_id=group['lokasi'].pk,
                    ke_id=OUT01,
                    qty=line['qty'],
                    reference_doc=doc,
                    user=user,
                )
            created.append(doc.pk)
        return created


def create_from_form(header_raw, lines_raw, user):
    group, errors = validate_form(header_raw, lines_raw)
    if errors:
        raise PostError('Konsinyasi penjualan tidak valid.', errors=errors)
    return post_groups([group], user)[0]


def load(doc_id):
    header = (
        KonsinyasiPenjualan.objects.select_related('dokumen__user', 'lokasi', 'lokasi__customer_lokasi')
        .filter(pk=doc_id)
        .first()
    )
    if header is None:
        raise PostError('Konsinyasi penjualan tidak ditemukan.', status=404)
    return header


def serialize(header, *, detail=False):
    data = {
        'id': header.pk,
        'periode': header.periode.isoformat(),
        'lokasi': header.lokasi_id,
        'lokasi_nama': header.lokasi.nama,
        'customer': header.lokasi.customer_lokasi.customer_id if header.lokasi.customer_lokasi_id else None,
        'user': header.dokumen.user.username,
        'dibuat': header.dokumen.dibuat.isoformat(),
    }
    if detail:
        data['lines'] = [
            {
                'barang': line.barang_id,
                'nama': line.barang.nama,
                'qty': line.qty,
                'hrg_jual': format(line.hrg_jual, 'f'),
                'diskon_persentase': format(line.diskon_persentase, 'f'),
                'nilai': format(_nilai(line.qty, line.hrg_jual, line.diskon_persentase), 'f'),
            }
            for line in header.details.select_related('barang').order_by('barang_id')
        ]
    return data


def download_csv(doc_id):
    header = load(doc_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(['periode', 'lokasi', 'customer', 'barang', 'nama', 'qty', 'hrg_jual', 'diskon_persentase', 'nilai'])
    customer = header.lokasi.customer_lokasi.customer_id if header.lokasi.customer_lokasi_id else ''
    for line in header.details.select_related('barang').order_by('barang_id'):
        writer.writerow([
            header.periode.isoformat(),
            header.lokasi_id,
            customer,
            line.barang_id,
            line.barang.nama,
            line.qty,
            format(line.hrg_jual, 'f'),
            format(line.diskon_persentase, 'f'),
            format(_nilai(line.qty, line.hrg_jual, line.diskon_persentase), 'f'),
        ])
    return f'penjualan-{header.pk}.csv', buffer.getvalue()

