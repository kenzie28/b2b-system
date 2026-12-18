"""Customer retur: SR (one Sales Order), OR (one Online Order), KR (a konsinyasi lokasi), TR (a
lokasi customer, pooled over its Transfer Orders). Map: map/processes/retur-customer.md.

Owner decisions, 2026-12-18: undamaged goods only (no Barang Rusak); the admin enters every retur;
the warehouse app counts it blind (counting.py) and the count is final; Delivery Edit after close
stays, and it and the retur share one cap.

The shared cap. A retur claims its ``qty_diajukan`` from the moment it is entered; once counted
it holds its ``qty_diterima``; a cancelled one holds nothing. So:

- SR / OR: per barang, what the customer has now (``current_delivered``: the work order's count
  after every Delivery Edit) minus every SR / OR on that order. A Delivery Edit after close may
  not take an order below what is retur'd (``delivery_edit_floor``).
- TR: the same, pooled over every delivered TO of the lokasi customer.
- KR: the KonsinyasiStock at the lokasi minus the KR not counted yet (``konsinyasi_tersedia``).
  A counted KR has already left KonsinyasiStock. A KP and a Delivery Edit on a KO use the same
  number, so a count is never refused for want of konsinyasi stock.
- Every kind: the units come back from OUT01, so OUT01 must still hold them, after every
  retur not counted yet.
"""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.errors import PostError
from core.models import (
    AlasanRetur,
    Barang,
    KonsinyasiLokasi,
    KonsinyasiRetur,
    KonsinyasiReturDetail,
    KonsinyasiStock,
    LokasiCustomer,
    OnlineOrder,
    OnlineRetur,
    OnlineReturDetail,
    ReferenceDocument,
    SalesOrder,
    SalesRetur,
    SalesReturDetail,
    TransferOrder,
    TransferRetur,
    TransferReturDetail,
)
from core.registration.parsing import as_text, field_error
from core.stock import DLV01, OUT01, konsinyasi_qty, lock_barang, round_money, stock_qty

MAX_LINES = 100
MAX_QTY = 1_000_000

DIAJUKAN = 'DIAJUKAN'
SEDANG_DIHITUNG = 'SEDANG_DIHITUNG'
SELESAI = 'SELESAI'
BATAL = 'BATAL'
STATES = (DIAJUKAN, SEDANG_DIHITUNG, SELESAI, BATAL)


@dataclass(frozen=True)
class ReturKind:
    code: str
    label: str
    header_model: type
    detail_model: type
    sumber: str  # the header's FK to what the goods come back from
    related: str  # ReferenceDocument reverse accessor
    nota: bool  # a Nota Retur CSV: only what was invoiced (SR, OR)


KINDS = {
    'SR': ReturKind('SR', 'Sales Retur', SalesRetur, SalesReturDetail, 'sales_order', 'sales_retur', True),
    'OR': ReturKind('OR', 'Online Retur', OnlineRetur, OnlineReturDetail, 'online_order', 'online_retur', True),
    'KR': ReturKind('KR', 'Konsinyasi Retur', KonsinyasiRetur, KonsinyasiReturDetail, 'lokasi', 'konsinyasi_retur', False),
    'TR': ReturKind('TR', 'Transfer Retur', TransferRetur, TransferReturDetail, 'customer_lokasi', 'transfer_retur', False),
}
# The order kind each retur kind comes back from.
ORDER_CODE = {'SR': 'SO', 'OR': 'OO', 'KR': 'KO', 'TR': 'TO'}


def kind_of(doc_id):
    return KINDS.get((doc_id or '')[3:5])


def _kind(code):
    kind = KINDS.get(str(code or '').strip().upper())
    if kind is None:
        raise PostError('Tipe retur harus SR, OR, KR, atau TR.', errors=[field_error('Tipe retur tidak dikenal.', field='type')])
    return kind


def retur_state(header):
    if header.batal:
        return BATAL
    if header.dihitung is not None:
        return SELESAI
    if header.penghitung_id is not None:
        return SEDANG_DIHITUNG
    return DIAJUKAN


# What a retur may take ------------------------------------------------------------------

def _delivered_now(order_doc_id):
    """{barang_id: qty} the customer has now from one order, or {} when it was never handed over.

    A copied order (transformer) never posted stock, so nothing of it can come back here.
    """
    from core.sales import fulfillment
    from core.sales.orders import work_order_for

    work_order = work_order_for(order_doc_id)
    if work_order is None or work_order.dokumen.no_sumber:
        return {}
    if not fulfillment.can_delivery_edit(work_order):
        return {}
    return fulfillment.current_delivered(work_order)


def _retur_qty(kind, sumber_id, *, open_only=False, exclude=None):
    """{barang_id: qty} that kind's retur hold on one sumber: qty_diterima once counted, else
    qty_diajukan; cancelled ones hold nothing. ``open_only``: only those not counted yet."""
    qs = kind.detail_model.objects.filter(retur__batal=False, **{f'retur__{kind.sumber}_id': sumber_id})
    if open_only:
        qs = qs.filter(retur__dihitung__isnull=True)
    if exclude:
        qs = qs.exclude(retur_id=exclude)
    totals = defaultdict(int)
    for barang_id, diajukan, diterima in qs.values_list('barang_id', 'qty_diajukan', 'qty_diterima'):
        totals[barang_id] += diajukan if diterima is None else diterima
    return totals


def _transfer_delivered(customer_lokasi_id):
    """{barang_id: qty} delivered by every handed-over TO of this lokasi customer, after DEs."""
    totals = defaultdict(int)
    order_ids = (
        TransferOrder.objects.filter(customer_lokasi_id=customer_lokasi_id, dokumen__work_orders__isnull=False)
        .values_list('pk', flat=True)
        .distinct()
    )
    for order_id in order_ids:
        for barang_id, qty in _delivered_now(order_id).items():
            totals[barang_id] += qty
    return totals


def open_out01(barang_ids=None):
    """{barang_id: qty} every customer retur not counted yet will take from OUT01."""
    totals = defaultdict(int)
    for kind in KINDS.values():
        qs = kind.detail_model.objects.filter(retur__batal=False, retur__dihitung__isnull=True)
        if barang_ids is not None:
            qs = qs.filter(barang_id__in=list(barang_ids))
        for barang_id, qty in qs.values_list('barang_id', 'qty_diajukan'):
            totals[barang_id] += qty
    return totals


def konsinyasi_tersedia(barang_id, lokasi_id):
    """KonsinyasiStock at a konsinyasi lokasi minus what its KR not counted yet will take.

    KP and a Delivery Edit on a KO check this, not the bare KonsinyasiStock (owner, 2026-12-18:
    one cap), so a KR that was entered can always be counted.
    """
    held = _retur_qty(KINDS['KR'], lokasi_id, open_only=True).get(barang_id, 0)
    return konsinyasi_qty(barang_id, lokasi_id) - held


def bisa_diretur(kind, sumber):
    """{barang_id: qty} a new retur of ``kind`` may still take from ``sumber`` (before OUT01)."""
    if kind.code in ('SR', 'OR'):
        base = _delivered_now(sumber.pk)
        held = _retur_qty(kind, sumber.pk)
    elif kind.code == 'TR':
        base = _transfer_delivered(sumber.pk)
        held = _retur_qty(kind, sumber.pk)
    else:
        base = dict(KonsinyasiStock.objects.filter(lokasi_id=sumber.pk, qty__gt=0).values_list('barang_id', 'qty'))
        held = _retur_qty(kind, sumber.pk, open_only=True)
    result = {}
    for barang_id, qty in base.items():
        left = qty - held.get(barang_id, 0)
        if left > 0:
            result[barang_id] = left
    return result


def delivery_edit_floor(order_code, order):
    """{barang_id: lowest qty a Delivery Edit after close may leave delivered on this order}.

    SO / OO: what its SR / OR hold. TO: what the lokasi's TR hold beyond what its other TOs
    delivered. KO: nothing here; its Delivery Edit checks ``konsinyasi_tersedia`` instead.
    """
    if order_code in ('SO', 'OO'):
        kind = KINDS['SR' if order_code == 'SO' else 'OR']
        return dict(_retur_qty(kind, order.pk))
    if order_code == 'TO':
        held = _retur_qty(KINDS['TR'], order.customer_lokasi_id)
        if not held:
            return {}
        pooled = _transfer_delivered(order.customer_lokasi_id)
        own = _delivered_now(order.pk)
        floor = {}
        for barang_id, qty in held.items():
            others = pooled.get(barang_id, 0) - own.get(barang_id, 0)
            if qty - others > 0:
                floor[barang_id] = qty - others
        return floor
    return {}


# Sumber: what the goods come back from -------------------------------------------------

def load_sumber(kind, sumber_id, *, lock=False):
    sumber_id = str(sumber_id or '').strip()
    if kind.code == 'SR':
        qs = SalesOrder.objects.select_related('dokumen', 'customer_lokasi', 'customer_lokasi__customer')
    elif kind.code == 'OR':
        qs = OnlineOrder.objects.select_related('dokumen', 'online_store')
    elif kind.code == 'KR':
        sumber_id = sumber_id.upper()
        qs = KonsinyasiLokasi.objects.select_related('customer_lokasi', 'customer_lokasi__customer')
    else:
        sumber_id = sumber_id.upper()
        qs = LokasiCustomer.objects.select_related('customer')
    if lock:
        qs = qs.select_for_update(of=('self',))
    return qs.filter(pk=sumber_id).first() if sumber_id else None


def tujuan(kind, sumber):
    """Who the goods come back from, for lists and the warehouse app."""
    if kind.code == 'SR':
        return f'{sumber.customer_lokasi.customer.nama} · {sumber.customer_lokasi.nama}'
    if kind.code == 'OR':
        return sumber.online_store.name
    if kind.code == 'KR':
        return f'{sumber.nama} ({sumber.pk})'
    return f'{sumber.customer.nama} · {sumber.nama}'


def sumber_json(kind, sumber):
    data = {'id': sumber.pk, 'tujuan': tujuan(kind, sumber)}
    if kind.code in ('SR', 'OR'):
        data['tanggal'] = sumber.tanggal.isoformat()
    if kind.code == 'SR':
        data['customer'] = sumber.customer_lokasi.customer_id
    if kind.code == 'KR':
        data['customer'] = sumber.customer_lokasi.customer_id
    if kind.code == 'TR':
        data['customer'] = sumber.customer_id
    return data


def _handed_over(model):
    """Orders of ``model`` that reached the customer, as core/sales/state.py is_handed_off reads it:
    a StockLog out of DLV01 under the work order, or any Delivery Edit (an agreement below the load
    posts its DLV01 move under the DE, not the work order)."""
    return model.objects.filter(
        Q(dokumen__work_orders__dokumen__stock_logs__dari_id=DLV01) | Q(dokumen__delivery_edits__isnull=False)
    ).distinct()


def sumber_options(code, query=''):
    """Up to 20 sumber a new retur of ``code`` can still take from, newest first, for the form."""
    kind = _kind(code)
    query = (query or '').strip()
    if kind.code == 'SR':
        qs = _handed_over(SalesOrder)
        if query:
            qs = qs.filter(
                Q(dokumen__id__icontains=query) | Q(customer_lokasi__customer__nama__icontains=query)
                | Q(customer_lokasi__nama__icontains=query)
            )
        candidates = qs.order_by('-dokumen__dibuat')
    elif kind.code == 'OR':
        qs = _handed_over(OnlineOrder)
        if query:
            qs = qs.filter(Q(dokumen__id__icontains=query) | Q(online_store__name__icontains=query))
        candidates = qs.order_by('-dokumen__dibuat')
    elif kind.code == 'KR':
        qs = KonsinyasiLokasi.objects.filter(stock_rows__qty__gt=0).distinct()
        if query:
            qs = qs.filter(Q(pk__icontains=query) | Q(nama__icontains=query))
        candidates = qs.order_by('pk')
    else:
        lokasi_ids = _handed_over(TransferOrder).values_list('customer_lokasi_id', flat=True)
        qs = LokasiCustomer.objects.filter(pk__in=lokasi_ids)
        if query:
            qs = qs.filter(Q(pk__icontains=query) | Q(nama__icontains=query) | Q(customer__nama__icontains=query))
        candidates = qs.order_by('pk')
    result = []
    for candidate in candidates[:100]:
        sumber = load_sumber(kind, candidate.pk)
        if bisa_diretur(kind, sumber):
            result.append(sumber_json(kind, sumber))
        if len(result) >= 20:
            break
    return result


def sumber_detail(code, sumber_id):
    """The sumber and every barang a new retur may take from it, with the cap and OUT01."""
    kind = _kind(code)
    sumber = load_sumber(kind, sumber_id)
    if sumber is None:
        raise PostError('Sumber retur tidak ditemukan.', status=404)
    caps = bisa_diretur(kind, sumber)
    out01 = _out01_free(caps)
    names = Barang.objects.in_bulk(list(caps))
    return {
        'type': kind.code,
        'sumber': sumber_json(kind, sumber),
        'lines': [
            {
                'barang': barang_id,
                'nama': names[barang_id].nama,
                'satuan': names[barang_id].satuan,
                'bisa_diretur': qty,
                'stock_out01': out01.get(barang_id, 0),
            }
            for barang_id, qty in sorted(caps.items())
        ],
    }


def _out01_free(barang_ids):
    held = open_out01(barang_ids)
    return {barang_id: stock_qty(barang_id, OUT01) - held.get(barang_id, 0) for barang_id in barang_ids}


# Entry ------------------------------------------------------------------------------------

def _parse_header(kind, raw, errors):
    raw = raw if isinstance(raw, dict) else {}
    text = {name: as_text(raw.get(name)) for name in ('sumber', 'tanggal', 'alasan', 'keterangan')}
    values = {'sumber': None, 'tanggal': None, 'alasan': None, 'keterangan': text['keterangan']}
    if not text['sumber']:
        errors.append(field_error('Wajib diisi.', field='sumber'))
    if text['tanggal']:
        from core.sales.orders import parse_date

        values['tanggal'], message = parse_date(text['tanggal'])
        if message:
            errors.append(field_error(message, field='tanggal'))
    else:
        values['tanggal'] = timezone.localdate()
    if text['alasan'] not in AlasanRetur.values:
        errors.append(field_error('Pilih alasan SALAH_KIRIM, TIDAK_LAKU, atau LAINNYA.', field='alasan'))
    else:
        values['alasan'] = text['alasan']
    if len(text['keterangan']) > 200:
        errors.append(field_error('Paling banyak 200 karakter.', field='keterangan'))
    return values, text['sumber']


def _parse_lines(raw_lines, errors):
    """[(index, barang_id, qty)] for the non-blank lines."""
    if raw_lines is None:
        raw_lines = []
    if not isinstance(raw_lines, list):
        raise PostError('Lines harus berupa daftar.')
    lines = []
    for index, raw in enumerate(raw_lines):
        raw = raw if isinstance(raw, dict) else {}
        barang_id = as_text(raw.get('barang'))
        qty_text = as_text(raw.get('qty'))
        if not barang_id and not qty_text:
            continue
        if not qty_text.isdigit() or not 1 <= int(qty_text) <= MAX_QTY:
            errors.append(field_error('Qty harus bilangan bulat dari 1.', index=index, field='qty'))
            continue
        lines.append((index, barang_id, int(qty_text)))
    if len(lines) > MAX_LINES:
        errors.append(field_error(f'Paling banyak {MAX_LINES} baris.', field='lines'))
    return lines


def validate(code, header_raw, lines_raw, *, lock=False):
    """(kind, sumber, header values, lines, errors). ``lock``: lock the sumber row (create)."""
    kind = _kind(code)
    errors = []
    header, sumber_id = _parse_header(kind, header_raw, errors)
    parsed = _parse_lines(lines_raw, errors)
    sumber = load_sumber(kind, sumber_id, lock=lock) if sumber_id else None
    if sumber_id and sumber is None:
        errors.append(field_error('Sumber retur tidak ditemukan.', field='sumber'))
    if lock:
        lock_barang([barang_id for _, barang_id, _ in parsed])
    caps = bisa_diretur(kind, sumber) if sumber is not None else {}
    out01 = _out01_free({barang_id for _, barang_id, _ in parsed})
    names = Barang.objects.in_bulk([barang_id for _, barang_id, _ in parsed])
    lines, seen = [], set()
    for index, barang_id, qty in parsed:
        if barang_id in seen:
            errors.append(field_error('Barang yang sama hanya satu baris.', index=index, field='barang'))
            continue
        seen.add(barang_id)
        if barang_id not in names:
            errors.append(field_error('Barang tidak dikenal.', index=index, field='barang'))
            continue
        cap = caps.get(barang_id, 0)
        if sumber is not None and qty > cap:
            errors.append(field_error(f'Hanya {cap} yang bisa diretur dari {sumber.pk}.', index=index, field='qty'))
        elif qty > out01.get(barang_id, 0):
            errors.append(field_error(
                f'Stock {OUT01} hanya {max(out01.get(barang_id, 0), 0)} setelah retur yang belum dihitung.',
                index=index, field='qty',
            ))
        lines.append({'barang': names[barang_id], 'qty': qty, 'bisa_diretur': cap})
    if not parsed and not any(error['field'] == 'lines' for error in errors):
        errors.append(field_error('Retur harus punya paling sedikit satu baris.', field='lines'))
    return kind, sumber, header, lines, errors


def preview(code, header_raw, lines_raw):
    kind, sumber, header, lines, errors = validate(code, header_raw, lines_raw)
    return {
        'type': kind.code,
        'sumber': sumber_json(kind, sumber) if sumber is not None else None,
        'lines': [
            {
                'barang': line['barang'].pk,
                'nama': line['barang'].nama,
                'satuan': line['barang'].satuan,
                'qty': line['qty'],
                'bisa_diretur': line['bisa_diretur'],
            }
            for line in lines
        ],
        'errors': errors,
        'can_post': not errors,
    }


def create(code, header_raw, lines_raw, user):
    """Enter a retur (DIAJUKAN). It moves nothing: the warehouse count does."""
    with transaction.atomic():
        kind, sumber, header, lines, errors = validate(code, header_raw, lines_raw, lock=True)
        if errors:
            raise PostError('Retur tidak dapat disimpan.', errors=errors)
        doc = ReferenceDocument.buat(kind.code, user)
        retur = kind.header_model.objects.create(
            dokumen=doc,
            tanggal=header['tanggal'],
            alasan=header['alasan'],
            keterangan=header['keterangan'],
            **{kind.sumber: sumber},
        )
        kind.detail_model.objects.bulk_create([
            kind.detail_model(retur=retur, barang=line['barang'], qty_diajukan=line['qty']) for line in lines
        ])
        return doc.pk


def load(doc_id, *, lock=False):
    kind = kind_of(doc_id)
    if kind is None:
        raise PostError('Retur tidak ditemukan.', status=404)
    qs = kind.header_model.objects.select_related('dokumen', 'dokumen__user', 'penghitung')
    if lock:
        qs = qs.select_for_update(of=('self',))
    header = qs.filter(pk=doc_id).first()
    if header is None:
        raise PostError('Retur tidak ditemukan.', status=404)
    return kind, header


def cancel(doc_id, user):
    """Batal: only before the count. A worker who took it sees it gone at their next tap."""
    with transaction.atomic():
        kind, header = load(doc_id, lock=True)
        state = retur_state(header)
        if state == BATAL:
            raise PostError('Retur sudah dibatalkan.', status=409)
        if state == SELESAI:
            raise PostError('Retur sudah dihitung gudang; tidak bisa dibatalkan.', status=409)
        header.batal = True
        header.save(update_fields=['batal'])
        return doc_id


# Reading ------------------------------------------------------------------------------------

def _sumber_of(kind, header):
    return load_sumber(kind, getattr(header, f'{kind.sumber}_id'))


def serialize(kind, header, *, detail=False):
    from core import karyawan

    sumber = _sumber_of(kind, header)
    lines = list(header.details.select_related('barang').order_by('barang_id'))
    state = retur_state(header)
    penghitung = header.penghitung.username if header.penghitung else None
    data = {
        'id': header.pk,
        'type': kind.code,
        'type_label': kind.label,
        'tanggal': header.tanggal.isoformat(),
        'alasan': header.alasan,
        'keterangan': header.keterangan,
        'state': state,
        'sumber': sumber.pk,
        'tujuan': tujuan(kind, sumber),
        'user': header.dokumen.user.username,
        'dibuat': header.dokumen.dibuat.isoformat(),
        'penghitung': penghitung,
        'diterima': header.diterima.isoformat() if header.diterima else None,
        'dihitung': header.dihitung.isoformat() if header.dihitung else None,
        'qty_diajukan': sum(line.qty_diajukan for line in lines),
        'qty_diterima': sum(line.qty_diterima or 0 for line in lines) if state == SELESAI else None,
        'can_cancel': state in (DIAJUKAN, SEDANG_DIHITUNG),
        'nota': kind.nota and state == SELESAI and any(line.qty_diterima for line in lines),
    }
    if detail:
        data['penghitung_nama'] = (
            karyawan.names([penghitung]).get(penghitung) or header.penghitung.first_name or penghitung
        ) if penghitung else None
        data['lines'] = [
            {
                'barang': line.barang_id,
                'nama': line.barang.nama,
                'satuan': line.barang.satuan,
                'qty_diajukan': line.qty_diajukan,
                'qty_diterima': line.qty_diterima,
            }
            for line in lines
        ]
    return data


def list_ids(codes=None, query=''):
    """Retur document ids, newest first, of ``codes`` (default all), matching ``query``."""
    codes = [code for code in (codes or KINDS) if code in KINDS]
    qs = ReferenceDocument.objects.filter(document_type__in=codes)
    query = (query or '').strip()
    if query:
        qs = qs.filter(
            Q(pk__icontains=query)
            | Q(sales_retur__sales_order__dokumen__id__icontains=query)
            | Q(sales_retur__sales_order__customer_lokasi__customer__nama__icontains=query)
            | Q(online_retur__online_order__dokumen__id__icontains=query)
            | Q(online_retur__online_order__online_store__name__icontains=query)
            | Q(konsinyasi_retur__lokasi__id__icontains=query)
            | Q(konsinyasi_retur__lokasi__nama__icontains=query)
            | Q(transfer_retur__customer_lokasi__id__icontains=query)
            | Q(transfer_retur__customer_lokasi__customer__nama__icontains=query)
        )
    return list(qs.order_by('-dibuat').values_list('pk', flat=True))


def for_order(order_doc_id):
    """[{id, state}] of the SR / OR on one order, oldest first (the order page links them)."""
    code = (order_doc_id or '')[3:5]
    kind = KINDS['SR'] if code == 'SO' else KINDS['OR'] if code == 'OO' else None
    if kind is None:
        return []
    rows = kind.header_model.objects.filter(**{f'{kind.sumber}_id': order_doc_id}).order_by('dokumen__dibuat', 'pk')
    return [{'id': row.pk, 'state': retur_state(row)} for row in rows]


# Nota Retur ---------------------------------------------------------------------------------

NOTA_COLUMNS = (
    'retur_id', 'retur_type', 'order_id', 'tanggal', 'customer', 'customer_nama', 'online_store',
    'online_store_name', 'barang', 'nama', 'qty', 'msrp', 'diskon', 'hrg_jual', 'diskon_nominal', 'nilai',
)


def nota_csv(doc_id):
    """(filename, text): the counted units of an SR / OR, priced from the order lines like the
    faktur (an order line never changes). None for KR / TR, or before the count."""
    kind, header = load(doc_id)
    if not kind.nota or retur_state(header) != SELESAI:
        return None
    order = _sumber_of(kind, header)
    order_lines = {line.barang_id: line for line in order.details.all()}
    lines = [line for line in header.details.select_related('barang').order_by('barang_id') if line.qty_diterima]
    if not lines:
        return None
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(NOTA_COLUMNS)
    tanggal = timezone.localdate(header.dihitung).isoformat()
    for line in lines:
        order_line = order_lines.get(line.barang_id)
        qty = line.qty_diterima
        row = {name: '' for name in NOTA_COLUMNS}
        row.update({
            'retur_id': header.pk,
            'retur_type': kind.code,
            'order_id': order.pk,
            'tanggal': tanggal,
            'barang': line.barang_id,
            'nama': line.barang.nama,
            'qty': qty,
        })
        if kind.code == 'SR':
            row.update({
                'customer': order.customer_lokasi.customer_id,
                'customer_nama': order.customer_lokasi.customer.nama,
            })
            if order_line is not None:
                row['msrp'] = format(order_line.msrp, 'f')
                row['diskon'] = format(order_line.diskon, 'f')
                row['nilai'] = format(round_money(Decimal(qty) * order_line.msrp * (100 - order_line.diskon) / 100), 'f')
        else:
            row.update({'online_store': order.online_store_id, 'online_store_name': order.online_store.name})
            if order_line is not None:
                # The order's nominal discount, by unit: its share for the units coming back.
                share = order_line.diskon_nominal * Decimal(qty) / Decimal(order_line.qty_diminta)
                row['hrg_jual'] = format(order_line.hrg_jual, 'f')
                row['diskon_nominal'] = format(round_money(share), 'f')
                row['nilai'] = format(round_money(Decimal(qty) * order_line.hrg_jual - share), 'f')
        writer.writerow([row[name] for name in NOTA_COLUMNS])
    return f'nota-retur-{header.pk}.csv', buffer.getvalue()
