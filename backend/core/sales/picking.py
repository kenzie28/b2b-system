"""Picking on the warehouse app (owner, 2026-12-17). Map: map/processes/picker.md.

A picker has at most one work order at a time. With none, Terima Work Order gives them the
oldest work order no one has taken. They take every reservasi off its lokasi and put it on the
checker area (a PACKING lokasi); Selesai then closes the picking in one post:

- per reservasi, what was found moves claim lokasi -> checker area (a StockLog referencing the
  work order) and is ``qty_dipakai``; the rest is ``qty_dibatal``, plus a StockOpname and a
  Barang Hilang that take it off the lokasi;
- per work-order line, ``qty_dipick`` is what was found;
- the work order gets ``selesai`` and its ``packing`` (checker) area.

Then a checker counts it (checking.py). There is no admin checkout: only the picker who took a
work order can finish its picking.
"""

from django.db import transaction
from django.utils import timezone

from core.errors import PostError
from core.models import BarangHilang, LokasiStock, StockOpname, WorkOrder
from core.stock import claims_with_sisa, lock_barang, lokasi_available_stock, post_log, stock_qty, write_off

from .orders import load_order, touch
from .state import is_selesai

MAX_QTY = 1_000_000


def _active(user):
    """The work order this picker took and has not finished, or None."""
    return (
        WorkOrder.objects.select_related('dokumen', 'order')
        .filter(picker=user, selesai__isnull=True)
        .order_by('diterima', 'pk')
        .first()
    )


def _waiting():
    """Work orders no picker has taken yet, oldest first."""
    # A work order the transformer copied in is already done in app80 / konsinyasi: never picked.
    return WorkOrder.objects.filter(
        picker__isnull=True, selesai__isnull=True, dokumen__no_sumber__isnull=True,
    ).order_by('dokumen__dibuat', 'pk')


def packing_areas():
    return [
        {'id': row.pk, 'nama': row.nama}
        for row in LokasiStock.objects.filter(tipe=LokasiStock.Tipe.PACKING, aktif=True).order_by('pk')
    ]


def _claims(work_order):
    """Open reservasi of the work order, in walking order: rak by id, then the lantai."""
    walk = {lokasi_id: index for index, lokasi_id in enumerate(lokasi_available_stock())}
    claims = list(
        claims_with_sisa()
        .filter(work_order_detail__work_order=work_order, sisa_db__gt=0)
        .select_related('lokasi', 'barang')
    )
    claims.sort(key=lambda claim: (walk.get(claim.lokasi_id, len(walk)), claim.lokasi_id, claim.barang_id))
    return claims


def _tujuan(kind, order):
    if kind.customer:
        return order.customer_lokasi.customer.nama
    return order.online_store.name


def _work_order_json(work_order):
    kind, order = load_order(work_order.order_id)
    return {
        'id': work_order.pk,
        'order': work_order.order_id,
        'type': kind.code,
        'tujuan': _tujuan(kind, order),
        'diterima': work_order.diterima.isoformat() if work_order.diterima else None,
        'items': [
            {
                'id': claim.pk,
                'barang': claim.barang_id,
                'nama': claim.barang.nama,
                'satuan': claim.barang.satuan,
                'lokasi': claim.lokasi_id,
                'lokasi_nama': claim.lokasi.nama,
                'qty': claim.sisa_db,
            }
            for claim in _claims(work_order)
        ],
    }


def current(user):
    """What the picker screen shows: their work order (or None), how many wait, the packing areas."""
    work_order = _active(user)
    return {
        'work_order': _work_order_json(work_order) if work_order else None,
        'antrian': _waiting().count(),
        'packing': packing_areas(),
    }


def terima(user):
    """Give the picker the oldest work order no one has taken. A picker who already has one keeps it.

    The take is a guarded update (only while the work order has no picker), so two pickers
    pressing at once never get the same work order.
    """
    with transaction.atomic():
        work_order = _active(user)
        if work_order is None:
            now = timezone.now()
            for wo_id in _waiting().values_list('pk', flat=True)[:50]:
                taken = WorkOrder.objects.filter(pk=wo_id, picker__isnull=True, selesai__isnull=True).update(
                    picker=user, diterima=now,
                )
                if taken:
                    work_order = _active(user)
                    touch(wo_id)
                    break
        if work_order is None:
            raise PostError('Belum ada work order yang menunggu.', status=404)
        return current(user)


def _parse_items(raw):
    """{claim id (str): qty found} from [{id, qty}]. Errors as messages."""
    if not isinstance(raw, list):
        return {}, ['Daftar barang tidak terbaca.']
    found, errors = {}, []
    for item in raw:
        item = item if isinstance(item, dict) else {}
        ident = str(item.get('id') or '').strip()
        text = str(item.get('qty') if item.get('qty') is not None else '').strip()
        if not ident:
            continue
        if ident in found:
            errors.append(f'Barang {ident} dikirim dua kali.')
        elif not text.isdigit() or int(text) > MAX_QTY:
            errors.append(f'Qty untuk {ident} harus angka 0 atau lebih.')
        else:
            found[ident] = int(text)
    return found, errors


def selesai(user, wo_id, packing_id, raw_items):
    """Finish the picker's work order: everything found is on ``packing_id``. One transaction."""
    with transaction.atomic():
        work_order = (
            WorkOrder.objects.select_for_update(of=('self',))
            .select_related('dokumen')
            .filter(pk=str(wo_id or '').strip())
            .first()
        )
        if work_order is None:
            raise PostError('Work order tidak ditemukan.', status=404)
        if work_order.picker_id != user.pk:
            raise PostError('Work order ini tidak sedang Anda kerjakan.', status=403)
        if is_selesai(work_order):
            raise PostError('Work order ini sudah selesai.', status=409)
        lines = list(work_order.details.order_by('barang_id'))
        lock_barang([line.barang_id for line in lines])
        claims = _claims(work_order)
        found, errors = _parse_items(raw_items)
        by_id = {str(claim.pk): claim for claim in claims}
        for ident in found:
            if ident not in by_id:
                errors.append(f'Barang {ident} bukan bagian dari work order ini.')
        for claim in claims:
            qty = found.get(str(claim.pk))
            if qty is None:
                errors.append(f'{claim.barang.nama} di {claim.lokasi_id}: isi jumlah yang diambil.')
            elif qty > claim.sisa_db:
                errors.append(f'{claim.barang.nama} di {claim.lokasi_id}: paling banyak {claim.sisa_db}.')
        packing = None
        if any(found.get(str(claim.pk), 0) > 0 for claim in claims):
            packing = LokasiStock.objects.filter(
                pk=str(packing_id or '').strip().upper(), tipe=LokasiStock.Tipe.PACKING, aktif=True,
            ).first()
            if packing is None:
                errors.append('Pilih area checker.')
        if errors:
            raise PostError('Work order belum dapat diselesaikan.', errors=[{'message': e} for e in errors])

        now = timezone.now()
        found_by_line = {}
        kurang = 0
        for claim in claims:
            barang_id = claim.barang_id
            taken = found[str(claim.pk)]
            missing = claim.sisa_db - taken
            claim.qty_dipakai += taken
            claim.qty_dibatal += missing
            claim.save(update_fields=['qty_dipakai', 'qty_dibatal'])
            if taken > 0:
                post_log(
                    barang_id=barang_id, dari_id=claim.lokasi_id, ke_id=packing.pk, qty=taken,
                    reference_doc=work_order.dokumen, user=user, when=now,
                )
            if missing > 0:
                kurang += missing
                keterangan = f'Picking {work_order.pk}, reservasi {claim.pk}'
                komputer = stock_qty(barang_id, claim.lokasi_id)
                # Not found is hilang, not gone: a Barang Hilang keeps it until it is found (kembali).
                hilang = write_off(
                    BarangHilang, barang_id=barang_id, lokasi_id=claim.lokasi_id, qty=missing, user=user,
                    sumber=work_order.dokumen, keterangan=keterangan, when=now,
                )
                StockOpname.objects.create(
                    barang_id=barang_id, lokasi_id=claim.lokasi_id, tanggal=timezone.localdate(now),
                    qty_komputer=komputer, qty_fisik=komputer - missing, user=user, keterangan=keterangan,
                    dokumen_selisih=hilang.dokumen,
                )
            line_id = claim.work_order_detail_id
            found_by_line[line_id] = found_by_line.get(line_id, 0) + taken
        for line in lines:
            line.qty_dipick = found_by_line.get(line.pk, 0)
            line.save(update_fields=['qty_dipick'])
        work_order.selesai = now
        work_order.packing = packing
        work_order.save(update_fields=['selesai', 'packing'])
        touch(work_order.pk)
        return {
            'work_order': work_order.pk,
            'diambil': sum(found_by_line.values()),
            'kurang': kurang,
            'packing': packing.pk if packing else None,
        }
