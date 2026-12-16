"""Customer and online orders: kinds, validation, insert, serialise.

An order is never edited or deleted once saved: it is allocated or PENDING (reserve.py).
"""

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from core.models import (
    Barang,
    KonsinyasiOrder,
    KonsinyasiOrderDetail,
    LokasiCustomer,
    OnlineOrder,
    OnlineOrderDetail,
    ReferenceDocument,
    SalesOrder,
    SalesOrderDetail,
    TransferOrder,
    TransferOrderDetail,
    WorkOrder,
)
from core.models.base import JenisAlamat
from core.registration.parsing import MONEY_RE, as_text, field_error

from .stock import PostError, konsinyasi_lokasi_for

MAX_FORM_LINES = 100
PERCENT_RE = re.compile(r'\d{1,3}(\.\d{1,2})?')
INT_RE = re.compile(r'\d+')


@dataclass(frozen=True)
class OrderKind:
    code: str
    header_model: type
    detail_model: type
    detail_fk: str
    header_related: str  # ReferenceDocument reverse accessor
    customer: bool
    line_fields: tuple
    price_fields: tuple

    @property
    def header_fields(self):
        if self.customer:
            return ('tanggal', 'customer_lokasi', 'jenis_alamat', 'min_qty_ditunggu')
        return ('tanggal', 'online_store')

    @property
    def file_fields(self):
        """Header cells in the CSV. customer_lokasi and jenis_alamat are not in it: they are chosen once
        in the upload window and apply to every order of the file (owner, 2026-12-13)."""
        if self.customer:
            return ('tanggal', 'min_qty_ditunggu')
        return self.header_fields

    @property
    def csv_columns(self):
        return ('grup',) + self.file_fields + self.line_fields


KINDS = {
    'SO': OrderKind(
        'SO', SalesOrder, SalesOrderDetail, 'sales_order', 'sales_order', True,
        ('barang', 'qty_diminta', 'min_qty_diminta', 'msrp', 'diskon'), ('msrp', 'diskon'),
    ),
    'KO': OrderKind(
        'KO', KonsinyasiOrder, KonsinyasiOrderDetail, 'konsinyasi_order', 'konsinyasi_order', True,
        ('barang', 'qty_diminta', 'min_qty_diminta'), (),
    ),
    'TO': OrderKind(
        'TO', TransferOrder, TransferOrderDetail, 'transfer_order', 'transfer_order', True,
        ('barang', 'qty_diminta', 'min_qty_diminta'), (),
    ),
    'OO': OrderKind(
        'OO', OnlineOrder, OnlineOrderDetail, 'online_order', 'online_order', False,
        ('barang', 'qty_diminta', 'hrg_jual', 'diskon_nominal'), ('hrg_jual', 'diskon_nominal'),
    ),
}
CUSTOMER_KINDS = ('SO', 'KO', 'TO')
REQUIRED_HEADER = {
    True: ('grup', 'tanggal', 'barang', 'qty_diminta'),
    False: ('grup', 'tanggal', 'online_store', 'barang', 'qty_diminta'),
}


# Loading ----------------------------------------------------------------------

def kind_of(doc_id):
    code = (doc_id or '')[3:5]
    return KINDS.get(code)


def load_order(doc_id, *, lock=False):
    """(kind, header) or (None, None)."""
    kind = kind_of(doc_id)
    if kind is None:
        return None, None
    qs = kind.header_model.objects.select_related('dokumen', 'dokumen__user')
    if kind.customer:
        qs = qs.select_related('customer_lokasi', 'customer_lokasi__customer')
    else:
        qs = qs.select_related('online_store')
    if lock:
        qs = qs.select_for_update(of=('self',))
    header = qs.filter(pk=doc_id).first()
    if header is None:
        return None, None
    return kind, header


def details_of(kind, header):
    return list(header.details.select_related('barang', 'barang__supplier_default').order_by('barang_id'))


def work_order_for(doc_id):
    return WorkOrder.objects.filter(order_id=doc_id).order_by('pk').first()


def touch(doc_id):
    ReferenceDocument.objects.filter(pk=doc_id).update(update_terakhir=timezone.now())


# Parsing ----------------------------------------------------------------------

def _parse_int(text, *, minimum, maximum=None):
    if INT_RE.fullmatch(text) is None:
        return None
    value = int(text)
    if value < minimum or (maximum is not None and value > maximum):
        return None
    return value


def parse_money(text):
    if MONEY_RE.fullmatch(text) is None:
        return None, 'Harus angka dari 0 dengan paling banyak 13 digit sebelum titik dan 2 digit sesudahnya.'
    return Decimal(text).quantize(Decimal('0.01')), None


def parse_percent(text):
    if PERCENT_RE.fullmatch(text) is None or Decimal(text) > 100:
        return None, 'Harus persen dari 0 sampai 100 dengan paling banyak 2 desimal.'
    return Decimal(text).quantize(Decimal('0.01')), None


def parse_date(text):
    try:
        return datetime.strptime(text, '%Y-%m-%d').date(), None
    except ValueError:
        return None, 'Tanggal harus YYYY-MM-DD.'


def parse_bool(text, default=False):
    if text == '':
        return default, None
    if text in ('1', '0'):
        return text == '1', None
    return None, 'Harus 1 atau 0.'


class _Errors:
    def __init__(self, row=None):
        self.items = []
        self.row = row

    def add(self, message, field=None, index=None, row=None):
        self.items.append(field_error(message, row=row or self.row, field=field, index=index))


def parse_header(kind, raw, errors, *, row=None):
    raw = raw or {}
    values = {}
    text = {name: as_text(raw.get(name)) for name in kind.header_fields}

    if text['tanggal'] == '':
        values['tanggal'] = timezone.localdate()
    else:
        values['tanggal'], message = parse_date(text['tanggal'])
        if message:
            errors.add(message, 'tanggal', row=row)

    if kind.customer:
        lokasi = None
        if text['customer_lokasi'] == '':
            errors.add('Wajib diisi.', 'customer_lokasi', row=row)
        elif re.fullmatch(r'[1-9]\d*', text['customer_lokasi']) is None:
            errors.add('Id lokasi customer tidak valid.', 'customer_lokasi', row=row)
        else:
            lokasi = (
                LokasiCustomer.objects.select_related('customer')
                .filter(pk=int(text['customer_lokasi']))
                .first()
            )
            if lokasi is None:
                errors.add('Lokasi customer tidak ditemukan.', 'customer_lokasi', row=row)
            elif not lokasi.customer.aktif:
                errors.add('Customer tidak aktif.', 'customer_lokasi', row=row)
                lokasi = None
            elif kind.code == 'KO' and konsinyasi_lokasi_for(lokasi.pk) is None:
                errors.add(
                    'Lokasi customer harus memiliki tepat satu konsinyasi lokasi yang aktif.',
                    'customer_lokasi',
                    row=row,
                )
        values['customer_lokasi'] = lokasi

        if text['jenis_alamat'] == '':
            errors.add('Wajib diisi.', 'jenis_alamat', row=row)
        elif text['jenis_alamat'] not in JenisAlamat.values:
            errors.add('Nilai harus ALAMAT_KIRIM, ALAMAT_TOKO, atau ALAMAT_PT.', 'jenis_alamat', row=row)
        values['jenis_alamat'] = text['jenis_alamat']

        values['min_qty_ditunggu'], message = parse_bool(text['min_qty_ditunggu'])
        if message:
            errors.add(message, 'min_qty_ditunggu', row=row)
    else:
        from core.models import OnlineStore

        store = None
        if text['online_store'] == '':
            errors.add('Wajib diisi.', 'online_store', row=row)
        elif re.fullmatch(r'\d{2}', text['online_store']) is None:
            errors.add('Id online store harus 2 digit.', 'online_store', row=row)
        else:
            store = OnlineStore.objects.filter(pk=text['online_store']).first()
            if store is None:
                errors.add('Online store tidak ditemukan.', 'online_store', row=row)
        values['online_store'] = store
    return values


def parse_line(kind, raw, errors, *, row=None, index=None, barang_cache=None):
    raw = raw or {}
    text = {name: as_text(raw.get(name)) for name in kind.line_fields}
    values = {}

    def add(message, field):
        errors.add(message, field, index=index, row=row)

    barang = None
    if text['barang'] == '':
        add('Wajib diisi.', 'barang')
    elif re.fullmatch(r'\d{7}', text['barang']) is None:
        add('Barang harus 7 digit.', 'barang')
    else:
        if barang_cache is not None and text['barang'] in barang_cache:
            barang = barang_cache[text['barang']]
        else:
            barang = Barang.objects.filter(pk=text['barang']).first()
            if barang_cache is not None:
                barang_cache[text['barang']] = barang
        if barang is None:
            add('Barang tidak ditemukan.', 'barang')
        elif not barang.aktif:
            add('Barang tidak aktif.', 'barang')
            barang = None
    values['barang'] = barang

    qty = None
    if text['qty_diminta'] == '':
        add('Wajib diisi.', 'qty_diminta')
    else:
        qty = _parse_int(text['qty_diminta'], minimum=1)
        if qty is None:
            add('Harus bilangan bulat 1 atau lebih.', 'qty_diminta')
    values['qty_diminta'] = qty

    if kind.customer:
        if text['min_qty_diminta'] == '':
            values['min_qty_diminta'] = 0
        else:
            values['min_qty_diminta'] = _parse_int(text['min_qty_diminta'], minimum=0, maximum=qty)
            if values['min_qty_diminta'] is None:
                if qty is None and INT_RE.fullmatch(text['min_qty_diminta']):
                    values['min_qty_diminta'] = int(text['min_qty_diminta'])
                else:
                    add('Harus bilangan bulat dari 0 sampai qty_diminta.', 'min_qty_diminta')

    if kind.code == 'SO':
        if text['msrp'] == '':
            values['msrp'] = barang.hrg_retail if barang else None
        else:
            values['msrp'], message = parse_money(text['msrp'])
            if message:
                add(message, 'msrp')
        if text['diskon'] == '':
            values['diskon'] = Decimal('0.00')
        else:
            values['diskon'], message = parse_percent(text['diskon'])
            if message:
                add(message, 'diskon')

    if kind.code == 'OO':
        if text['hrg_jual'] == '':
            values['hrg_jual'] = barang.hrg_retail if barang else None
        else:
            values['hrg_jual'], message = parse_money(text['hrg_jual'])
            if message:
                add(message, 'hrg_jual')
        if text['diskon_nominal'] == '':
            values['diskon_nominal'] = Decimal('0.00')
        else:
            values['diskon_nominal'], message = parse_money(text['diskon_nominal'])
            if message:
                add(message, 'diskon_nominal')
            elif values.get('hrg_jual') is not None and qty is not None:
                if values['diskon_nominal'] > values['hrg_jual'] * qty:
                    add('Diskon nominal paling banyak hrg_jual * qty_diminta.', 'diskon_nominal')
    return values


def line_is_blank(kind, raw):
    return all(as_text((raw or {}).get(name)) == '' for name in kind.line_fields)


def validate_order(kind, header_raw, lines_raw):
    """Parse one order from the form. Returns (header, lines, errors)."""
    errors = _Errors()
    header = parse_header(kind, header_raw, errors)
    if not isinstance(lines_raw, list):
        lines_raw = []
    if len(lines_raw) > MAX_FORM_LINES:
        errors.add(f'Paling banyak {MAX_FORM_LINES} baris.', 'lines')
    lines = []
    seen = {}
    cache = {}
    for index, raw in enumerate(lines_raw):
        if line_is_blank(kind, raw):
            continue
        values = parse_line(kind, raw, errors, index=index, barang_cache=cache)
        barang = values['barang']
        if barang is not None:
            if barang.pk in seen:
                errors.add('Barang duplikat dalam satu order.', 'barang', index=index)
            seen[barang.pk] = index
        lines.append(values)
    if not lines and not any(item['field'] == 'lines' for item in errors.items):
        errors.add('Order wajib memiliki minimal satu baris.', 'lines')
    return header, lines, errors.items


# Writes -----------------------------------------------------------------------

def _header_kwargs(kind, header):
    if kind.customer:
        return {
            'tanggal': header['tanggal'],
            'customer_lokasi': header['customer_lokasi'],
            'jenis_alamat': header['jenis_alamat'],
            'min_qty_ditunggu': header['min_qty_ditunggu'],
        }
    return {'tanggal': header['tanggal'], 'online_store': header['online_store']}


def _line_kwargs(kind, line):
    kwargs = {'barang': line['barang'], 'qty_diminta': line['qty_diminta']}
    if kind.customer:
        kwargs['min_qty_diminta'] = line['min_qty_diminta']
    for name in kind.price_fields:
        kwargs[name] = line[name]
    return kwargs


def insert_order(kind, header, lines, user):
    """Insert the reference document, header, and details. Caller holds atomic()."""
    doc = ReferenceDocument.buat(kind.code, user)
    order = kind.header_model.objects.create(dokumen=doc, **_header_kwargs(kind, header))
    kind.detail_model.objects.bulk_create([
        kind.detail_model(**{kind.detail_fk: order}, **_line_kwargs(kind, line)) for line in lines
    ])
    return order


def create_order(kind, header_raw, lines_raw, user):
    """Validate, insert, and allocate one order (or leave it PENDING), as a CSV confirm does.

    The API has no form for new orders; this is for tests and scripts.
    """
    from .reserve import place_order
    from .stock import lock_barang, lokasi_available_stock

    header, lines, errors = validate_order(kind, header_raw, lines_raw)
    if errors:
        raise PostError('Order tidak valid.', errors=errors)
    with transaction.atomic():
        lock_barang([line['barang'].pk for line in lines])
        order = insert_order(kind, header, lines, user)
        place_order(kind, order, user, lokasi_available_stock())
        return order


def update_jenis_alamat(doc_id, value):
    from .state import is_loaded

    with transaction.atomic():
        kind, order = load_order(doc_id, lock=True)
        if order is None:
            raise PostError('Order tidak ditemukan.', status=404)
        if not kind.customer:
            raise PostError('Online order tidak memiliki jenis alamat.')
        if value not in JenisAlamat.values:
            raise PostError(
                'Jenis alamat tidak valid.',
                errors=[field_error('Nilai harus ALAMAT_KIRIM, ALAMAT_TOKO, atau ALAMAT_PT.', field='jenis_alamat')],
            )
        work_order = work_order_for(doc_id)
        # No work order: PENDING (even holding stock), BATAL, or every line rejected.
        if work_order is None:
            raise PostError('Jenis alamat hanya dapat diubah pada order yang sudah di Proses Gudang.', status=409)
        if is_loaded(work_order):
            raise PostError('Jenis alamat tidak dapat diubah setelah load.', status=409)
        order.jenis_alamat = value
        order.save()
        return order


# Display helpers -------------------------------------------------------------

def resolve_address(kind, order):
    if not kind.customer:
        return order.online_store.name
    lokasi = order.customer_lokasi
    if order.jenis_alamat == JenisAlamat.ALAMAT_KIRIM:
        return lokasi.alamat_kirim
    if order.jenis_alamat == JenisAlamat.ALAMAT_TOKO:
        return lokasi.alamat_toko
    return lokasi.customer.alamat


def money_text(value):
    return None if value is None else format(value, 'f')


def serialize_line(kind, line):
    data = {
        'barang': line.barang_id,
        'nama': line.barang.nama,
        'satuan': line.barang.satuan,
        'qty_diminta': line.qty_diminta,
        'qty_komputer': line.qty_komputer,
        'qty_alokasi': line.qty_alokasi,
    }
    if kind.customer:
        data['min_qty_diminta'] = line.min_qty_diminta
    for name in kind.price_fields:
        data[name] = money_text(getattr(line, name))
    return data


def serialize_header(kind, order):
    doc = order.dokumen
    data = {
        'id': doc.pk,
        'type': kind.code,
        'tanggal': order.tanggal.isoformat(),
        'user': doc.user.username,
        'dibuat': doc.dibuat.isoformat(),
        'update_terakhir': doc.update_terakhir.isoformat(),
    }
    if kind.customer:
        lokasi = order.customer_lokasi
        data.update({
            'customer_lokasi': lokasi.pk,
            'customer': lokasi.customer_id,
            'customer_nama': lokasi.customer.nama,
            'customer_aktif': lokasi.customer.aktif,
            'jenis_alamat': order.jenis_alamat,
            'min_qty_ditunggu': order.min_qty_ditunggu,
            'batal': order.batal,
            'nama_pic': lokasi.nama_pic,
            'no_hp': lokasi.no_hp,
        })
    else:
        store = order.online_store
        data.update({
            'online_store': store.pk,
            'online_store_name': store.name,
            'platform': store.platform,
        })
    data['alamat'] = resolve_address(kind, order)
    return data
