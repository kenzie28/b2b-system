"""Checking on the warehouse app (owner, 2026-12-17). Map: map/processes/checker.md.

A checker takes the oldest picked work order (Check Work Order): the picker has finished and
put something on the checker area, and no checker has taken it. Never one they picked
themselves: the count is a check on the picker. The checker sees who picked it (the picker's
name) and the barang on it, never a qty: they scan each barang and type how many they count.
It is a blind count.

Selesai compares the count with the work order's qty (qty_order). If a barang differs and the
checker has not accepted the difference, nothing is written: the answer names those barang,
with no qty and no direction (more or less would let a checker find the qty by resubmitting),
and the checker chooses Cari Barang (count again) or Barang Tidak Ketemu (accept the count).
A count above the work order's qty is never accepted: the answer then says only that Barang
Tidak Ketemu cannot be chosen. An accepted count, per line with c counted and p picked:

- c < p: p - c went missing on the checker area: a StockOpname and a Barang Hilang there;
- c > p: units the picker did not find turned up after all: the Barang Hilang the picker wrote
  is put back (kembali) on the reservasi's lokasi and moved to the checker area, and the
  reservasi's qty_dibatal goes down and qty_dipakai up by the same qty;
- qty_ketemu = c: the work order's final qty.

Then the Surat Jalan (its lines are every c > 0) and checker_selesai, in the same transaction.
The admin prints the Surat Jalan.
"""

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from core import karyawan
from core.errors import PostError
from core.models import (
    BarangHilang,
    ReferenceDocument,
    StockOpname,
    StockReservasi,
    SuratJalan,
    SuratJalanDetail,
    WorkOrder,
    WorkOrderDetail,
)
from core.stock import lock_barang, lokasi_available_stock, post_log, stock_qty, write_off

from .orders import load_order, touch
from .state import is_dicek, is_selesai

MAX_QTY = 1_000_000


def _active(user):
    """The work order this checker took and has not finished, or None."""
    return (
        WorkOrder.objects.select_related('dokumen', 'picker')
        .filter(checker=user, checker_selesai__isnull=True)
        .order_by('checker_diterima', 'pk')
        .first()
    )


def _waiting(user):
    """Picked work orders with something on the checker area and no checker yet, oldest pick
    first, leaving out those ``user`` picked."""
    picked = WorkOrderDetail.objects.filter(work_order=OuterRef('pk'), qty_dipick__gt=0)
    return (
        WorkOrder.objects.filter(selesai__isnull=False, checker__isnull=True)
        .exclude(picker=user)
        .filter(Exists(picked))
        .order_by('selesai', 'pk')
    )


def _picker_nama(work_order):
    """The picker's karyawan name (HRD, else the name stored at sign-in)."""
    picker = work_order.picker
    if picker is None:
        return ''
    return karyawan.names([picker.username]).get(picker.username) or picker.first_name or picker.username


def _tujuan(kind, order):
    if kind.customer:
        return order.customer_lokasi.customer.nama
    return order.online_store.name


def _work_order_json(work_order):
    """What the checker sees: who picked it and the barang on it. Never a qty (blind count)."""
    kind, order = load_order(work_order.order_id)
    lines = work_order.details.select_related('barang').order_by('barang__nama', 'barang_id')
    return {
        'id': work_order.pk,
        'order': work_order.order_id,
        'type': kind.code,
        'tujuan': _tujuan(kind, order),
        'picker': work_order.picker.username if work_order.picker else None,
        'picker_nama': _picker_nama(work_order),
        'area': work_order.packing_id,
        'barang': [
            {
                'barang': line.barang_id,
                'nama': line.barang.nama,
                'satuan': line.barang.satuan,
                'barcode': line.barang.barcode or '',
            }
            for line in lines
        ],
    }


def current(user):
    """What the checker screen shows: their work order (or None) and how many wait."""
    work_order = _active(user)
    return {
        'work_order': _work_order_json(work_order) if work_order else None,
        'antrian': _waiting(user).count(),
    }


def terima(user):
    """Check Work Order: take the oldest picked work order. A checker who already has one keeps it.

    A guarded update (only while it has no checker), so two checkers never get the same one.
    """
    with transaction.atomic():
        work_order = _active(user)
        if work_order is None:
            now = timezone.now()
            for wo_id in _waiting(user).values_list('pk', flat=True)[:50]:
                taken = WorkOrder.objects.filter(pk=wo_id, checker__isnull=True, selesai__isnull=False).update(
                    checker=user, checker_diterima=now,
                )
                if taken:
                    work_order = _active(user)
                    touch(wo_id)
                    break
        if work_order is None:
            raise PostError('Belum ada work order yang siap dicek.', status=404)
        return current(user)


def _parse_counts(raw, by_barang):
    """{barang_id: qty counted} from [{barang, qty}]. A barang not listed counts as 0."""
    if not isinstance(raw, list):
        return {}, ['Hitungan tidak terbaca.']
    counts, errors = {}, []
    for item in raw:
        item = item if isinstance(item, dict) else {}
        barang_id = str(item.get('barang') or '').strip()
        text = str(item.get('qty') if item.get('qty') is not None else '').strip()
        if not barang_id:
            continue
        if barang_id not in by_barang:
            errors.append(f'Barang {barang_id} tidak ada di work order ini.')
        elif barang_id in counts:
            errors.append(f'Barang {barang_id} dikirim dua kali.')
        elif not text.isdigit() or int(text) > MAX_QTY:
            errors.append(f'Jumlah {by_barang[barang_id].barang.nama} harus angka 0 atau lebih.')
        else:
            counts[barang_id] = int(text)
    return counts, errors


def _found_again(work_order, line, extra, user, when):
    """The checker counted ``extra`` more than the picker brought: put back the picker's Barang
    Hilang on the reservasi lokasi and move it to the checker area."""
    walk = {lokasi_id: index for index, lokasi_id in enumerate(lokasi_available_stock())}
    claims = sorted(
        StockReservasi.objects.select_for_update().filter(work_order_detail=line, qty_dibatal__gt=0),
        key=lambda claim: (walk.get(claim.lokasi_id, len(walk)), claim.lokasi_id),
    )
    keterangan = f'Checker {work_order.pk}: ketemu di area checker'
    for claim in claims:
        if extra <= 0:
            break
        take = min(extra, claim.qty_dibatal)
        write_off(
            BarangHilang, barang_id=line.barang_id, lokasi_id=claim.lokasi_id, qty=-take, user=user,
            sumber=work_order.dokumen, keterangan=keterangan, when=when,
        )
        post_log(
            barang_id=line.barang_id, dari_id=claim.lokasi_id, ke_id=work_order.packing_id, qty=take,
            reference_doc=work_order.dokumen, user=user, when=when,
        )
        claim.qty_dibatal -= take
        claim.qty_dipakai += take
        claim.save(update_fields=['qty_dipakai', 'qty_dibatal'])
        extra -= take
    if extra > 0:
        raise PostError(f'{line.barang.nama}: jumlah lebih dari reservasi.', status=409)


def _lost_on_area(work_order, line, missing, user, when):
    """``missing`` of what the picker brought is not on the checker area: opname + Barang Hilang there."""
    keterangan = f'Checker {work_order.pk}: tidak ada di area checker'
    komputer = stock_qty(line.barang_id, work_order.packing_id)
    hilang = write_off(
        BarangHilang, barang_id=line.barang_id, lokasi_id=work_order.packing_id, qty=missing, user=user,
        sumber=work_order.dokumen, keterangan=keterangan, when=when,
    )
    StockOpname.objects.create(
        barang_id=line.barang_id, lokasi_id=work_order.packing_id, tanggal=timezone.localdate(when),
        qty_komputer=komputer, qty_fisik=komputer - missing, user=user, keterangan=keterangan,
        dokumen_selisih=hilang.dokumen,
    )


def selesai(user, wo_id, raw_counts, terima_selisih=False):
    """Finish the checker's count. One transaction; nothing is written while a barang differs
    and ``terima_selisih`` (Barang Tidak Ketemu) is not given."""
    with transaction.atomic():
        work_order = (
            WorkOrder.objects.select_for_update(of=('self',))
            .select_related('dokumen')
            .filter(pk=str(wo_id or '').strip())
            .first()
        )
        if work_order is None:
            raise PostError('Work order tidak ditemukan.', status=404)
        if work_order.checker_id != user.pk:
            raise PostError('Work order ini tidak sedang Anda cek.', status=403)
        if not is_selesai(work_order) or is_dicek(work_order):
            raise PostError('Work order ini sudah selesai dicek.', status=409)
        lines = list(work_order.details.select_related('barang').order_by('barang_id'))
        lock_barang([line.barang_id for line in lines])
        by_barang = {line.barang_id: line for line in lines}
        counts, errors = _parse_counts(raw_counts, by_barang)
        if errors:
            raise PostError('Hitungan belum dapat disimpan.', errors=[{'message': e} for e in errors])

        selisih = [
            {'barang': line.barang_id, 'nama': line.barang.nama, 'satuan': line.barang.satuan}
            for line in lines if counts.get(line.barang_id, 0) != line.qty_order
        ]
        lebih = any(counts.get(line.barang_id, 0) > line.qty_order for line in lines)
        if selisih and (lebih or not terima_selisih):
            raise PostError(
                'Jumlah belum sesuai dengan work order.',
                payload={'selisih': selisih, 'bisa_terima': not lebih},
                status=409,
            )

        now = timezone.now()
        for line in lines:
            counted = counts.get(line.barang_id, 0)
            if counted > line.qty_dipick:
                _found_again(work_order, line, counted - line.qty_dipick, user, now)
            elif counted < line.qty_dipick:
                _lost_on_area(work_order, line, line.qty_dipick - counted, user, now)
            line.qty_ketemu = counted
            line.save(update_fields=['qty_ketemu'])

        surat_jalan = None
        shipped = [line for line in lines if line.qty_ketemu > 0]
        if shipped:
            surat_jalan = SuratJalan.objects.create(
                dokumen=ReferenceDocument.buat('SJ', user), work_order=work_order, tanggal=timezone.localdate(now),
            )
            SuratJalanDetail.objects.bulk_create([
                SuratJalanDetail(surat_jalan=surat_jalan, barang_id=line.barang_id, qty=line.qty_ketemu)
                for line in shipped
            ])
        work_order.checker_selesai = now
        work_order.save(update_fields=['checker_selesai'])
        touch(work_order.pk)
        return {
            'work_order': work_order.pk,
            'surat_jalan': surat_jalan.pk if surat_jalan else None,
            'dihitung': sum(line.qty_ketemu for line in lines),
        }
