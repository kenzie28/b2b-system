"""Denah Gudang: the floor plan of the one gudang and where each rak stands on it.

Map: map/objects/gudang/denah-gudang.md. The plan is the DenahGudang row (pk 1, its outline) and its
DenahRak rows. The editor works on a copy and a save sends the whole plan, which replaces the old
one in one transaction, so nothing is ever half-saved. ``versi`` goes up by one per save; a save made
from an older versi is refused with 409, so two people cannot overwrite each other unseen.

Lengths are whole centimetres. x grows to the right, y grows down (seen from above). Only hard
errors are refused here: bad numbers, a broken outline, a lokasi that is not a RAK or is on the plan
twice. Rak that overlap or stand outside the outline are warnings the editor shows; they may be saved.
"""

import math
import re

from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from core.models import DenahGudang, DenahRak, Kunci, LokasiStock, Stock
from core.registration.parsing import field_error
from core.sales.stock import PostError

DENAH_PK = 1
MAX_TITIK = 200
MAX_RAK = 2000
BATAS = 100_000  # |x| and |y| at most 1 km from the origin
MIN_UKURAN = 10  # cm
MAX_UKURAN = 10_000  # 100 m
MIN_LUAS = 10_000  # 1 m2
MAX_LABEL = 40
LOKASI_RE = re.compile(r'[A-Z0-9]{1,5}')


# Reading ------------------------------------------------------------------------------

def _user(user):
    if user is None:
        return None
    return {'id': user.username, 'nama': user.first_name}


def serialize_rak(rak):
    return {
        'label': rak.label,
        'x': rak.x,
        'y': rak.y,
        'panjang': rak.panjang,
        'lebar': rak.lebar,
        'rotasi': rak.rotasi,
        'lokasi': rak.lokasi_id,
    }


def rak_lokasi():
    """Every LokasiStock of tipe RAK, with what sits on it now (qty and how many barang)."""
    isi = {
        row['lokasi_id']: row
        for row in Stock.objects.filter(lokasi__tipe=LokasiStock.Tipe.RAK, qty__gt=0)
        .values('lokasi_id')
        .annotate(qty=Sum('qty'), barang=Count('barang_id'))
    }
    return [
        {
            'id': row.pk,
            'nama': row.nama,
            'aktif': row.aktif,
            'qty': isi.get(row.pk, {}).get('qty', 0),
            'barang': isi.get(row.pk, {}).get('barang', 0),
        }
        for row in LokasiStock.objects.filter(tipe=LokasiStock.Tipe.RAK).order_by('pk')
    ]


def payload():
    plan = DenahGudang.objects.select_related('diubah_oleh').filter(pk=DENAH_PK).first()
    raks = list(plan.rak.all()) if plan else []
    return {
        'versi': plan.versi if plan else 0,
        'diubah': plan.diubah.isoformat() if plan and plan.diubah else None,
        'diubah_oleh': _user(plan.diubah_oleh) if plan else None,
        'outline': plan.outline if plan else [],
        'rak': [serialize_rak(rak) for rak in raks],
        'lokasi': rak_lokasi(),
    }


# Checking -----------------------------------------------------------------------------

def _int(value):
    """A whole number from JSON (a float is rounded), or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return round(value)
    if isinstance(value, str) and re.fullmatch(r'-?\d+', value.strip()):
        return int(value.strip())
    return None


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _on_segment(p, q, r):
    """q lies on segment pr (given the three are collinear)."""
    return min(p[0], r[0]) <= q[0] <= max(p[0], r[0]) and min(p[1], r[1]) <= q[1] <= max(p[1], r[1])


def segments_touch(p1, p2, p3, p4):
    """Segments p1p2 and p3p4 cross or touch."""
    d1, d2 = _cross(p3, p4, p1), _cross(p3, p4, p2)
    d3, d4 = _cross(p1, p2, p3), _cross(p1, p2, p4)
    if ((d1 > 0 > d2) or (d1 < 0 < d2)) and ((d3 > 0 > d4) or (d3 < 0 < d4)):
        return True
    return (
        (d1 == 0 and _on_segment(p3, p1, p4))
        or (d2 == 0 and _on_segment(p3, p2, p4))
        or (d3 == 0 and _on_segment(p1, p3, p2))
        or (d4 == 0 and _on_segment(p1, p4, p2))
    )


def luas(points):
    """Area of a polygon, in cm2 (shoelace)."""
    total = 0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2


def parse_outline(raw):
    """[[x, y], ...] as ints, or a PostError. The outline is a simple polygon: no edge crosses another."""
    message = None
    points = []
    if not isinstance(raw, list) or len(raw) < 3:
        message = 'Bentuk gudang harus punya paling sedikit 3 titik.'
    elif len(raw) > MAX_TITIK:
        message = f'Bentuk gudang paling banyak {MAX_TITIK} titik.'
    else:
        for item in raw:
            pair = [_int(value) for value in item] if isinstance(item, (list, tuple)) and len(item) == 2 else []
            if len(pair) != 2 or None in pair or any(abs(value) > BATAS for value in pair):
                message = 'Titik bentuk gudang tidak valid.'
                break
            points.append(pair)
    if message is None:
        count = len(points)
        if any(points[index] == points[(index + 1) % count] for index in range(count)):
            message = 'Bentuk gudang punya titik ganda berurutan.'
        else:
            for i in range(count):
                for j in range(i + 1, count):
                    if j == i + 1 or (i == 0 and j == count - 1):
                        continue  # neighbours share a corner
                    if segments_touch(points[i], points[(i + 1) % count], points[j], points[(j + 1) % count]):
                        message = 'Sisi bentuk gudang saling berpotongan.'
                        break
                if message:
                    break
        if message is None and luas(points) < MIN_LUAS:
            message = 'Bentuk gudang terlalu kecil (kurang dari 1 m²).'
    if message:
        raise PostError(message, errors=[field_error(message, field='outline')])
    return points


def parse_rak(raw_rak):
    """Checked rak dicts in drawing order, or a PostError naming each bad rak by its index."""
    if not isinstance(raw_rak, list):
        raise PostError('Daftar rak tidak valid.')
    if len(raw_rak) > MAX_RAK:
        raise PostError(f'Paling banyak {MAX_RAK} rak.')
    errors = []
    rows = []
    for index, raw in enumerate(raw_rak):
        raw = raw if isinstance(raw, dict) else {}
        label = raw.get('label') if isinstance(raw.get('label'), str) else ''
        label = label.strip()
        if len(label) > MAX_LABEL:
            errors.append(field_error(f'Label paling panjang {MAX_LABEL} karakter.', field='label', index=index))
        values = {name: _int(raw.get(name)) for name in ('x', 'y', 'panjang', 'lebar', 'rotasi')}
        for name in ('x', 'y'):
            if values[name] is None or abs(values[name]) > BATAS:
                errors.append(field_error('Posisi tidak valid.', field=name, index=index))
        for name in ('panjang', 'lebar'):
            if values[name] is None or not MIN_UKURAN <= values[name] <= MAX_UKURAN:
                errors.append(field_error(
                    f'Ukuran harus {MIN_UKURAN} sampai {MAX_UKURAN} cm.', field=name, index=index,
                ))
        if values['rotasi'] is None:
            errors.append(field_error('Rotasi harus bilangan bulat derajat.', field='rotasi', index=index))
        lokasi = raw.get('lokasi')
        lokasi = lokasi.strip().upper() if isinstance(lokasi, str) else ''
        rows.append({
            'index': index,
            'label': label,
            **values,
            'rotasi': (values['rotasi'] or 0) % 360,
            'lokasi': lokasi or None,
        })
    wanted = {row['lokasi'] for row in rows if row['lokasi']}
    tipe = dict(LokasiStock.objects.filter(pk__in=wanted).values_list('pk', 'tipe'))
    seen = set()
    for row in rows:
        lokasi = row['lokasi']
        if lokasi is None:
            continue
        if not LOKASI_RE.fullmatch(lokasi) or lokasi not in tipe:
            errors.append(field_error(f'Lokasi {lokasi} tidak ditemukan.', field='lokasi', index=row['index']))
        elif tipe[lokasi] != LokasiStock.Tipe.RAK:
            errors.append(field_error(f'Lokasi {lokasi} bukan tipe RAK.', field='lokasi', index=row['index']))
        elif lokasi in seen:
            errors.append(field_error(f'Lokasi {lokasi} sudah ada di rak lain.', field='lokasi', index=row['index']))
        seen.add(lokasi)
    if errors:
        errors.sort(key=lambda error: error['index'])  # stable: a rak's own errors keep their order
        raise PostError('Periksa rak yang ditandai.', errors=errors)
    return rows


# Saving -------------------------------------------------------------------------------

def simpan(raw, user):
    """Replace the whole plan with ``raw`` ({versi, outline, rak}) and return the new payload."""
    raw = raw if isinstance(raw, dict) else {}
    versi = _int(raw.get('versi'))
    if versi is None:
        raise PostError('Versi denah tidak dikirim.')
    errors = []
    outline = rows = None
    try:
        outline = parse_outline(raw.get('outline'))
    except PostError as exc:
        errors += exc.errors
    try:
        rows = parse_rak(raw.get('rak'))
    except PostError as exc:
        if not exc.errors:
            raise
        errors += exc.errors
    if errors:
        raise PostError('Periksa denah yang ditandai.', errors=errors)
    with transaction.atomic():
        Kunci.ambil('DENAH_GUDANG')
        plan, _ = DenahGudang.objects.select_related('diubah_oleh').get_or_create(pk=DENAH_PK)
        if versi != plan.versi:
            raise PostError(
                'Denah sudah diubah orang lain sejak dibuka. Muat ulang untuk melihat versi terbaru.',
                status=409,
                payload={
                    'versi': plan.versi,
                    'diubah': plan.diubah.isoformat() if plan.diubah else None,
                    'diubah_oleh': _user(plan.diubah_oleh),
                },
            )
        plan.outline = outline
        plan.versi += 1
        plan.diubah = timezone.now()
        plan.diubah_oleh = user
        plan.save()
        plan.rak.all().delete()
        DenahRak.objects.bulk_create([
            DenahRak(
                denah=plan,
                urutan=row['index'],
                label=row['label'],
                x=row['x'],
                y=row['y'],
                panjang=row['panjang'],
                lebar=row['lebar'],
                rotasi=row['rotasi'],
                lokasi_id=row['lokasi'],
            )
            for row in rows
        ], batch_size=500)
    return payload()
