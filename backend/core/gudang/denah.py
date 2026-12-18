"""Denah Gudang: the floor plan of the gudang, in blok, and where each rak stands on it.

Map: map/objects/gudang/denah-gudang.md. The gudang may have several blok (owner, 2026-12-16: two
floors with different shapes). A blok is a DenahBlok row (its nama and outline) and its DenahRak rows.
Each blok is saved on its own: the editor works on a copy and a save sends that blok's whole plan,
which replaces the old one in one transaction, so nothing is ever half-saved. Its ``versi`` goes up
by one per save; a save made from an older versi is refused with 409, so two people cannot overwrite
each other unseen. A RAK lokasi stands on the plan at most once, across every blok.

Lengths are whole centimetres. x grows to the right, y grows down (seen from above). Only hard
errors are refused here: bad numbers, a broken outline, a lokasi that is not a RAK or is on the plan
twice. Rak that overlap or stand outside the outline are warnings the editor shows; they may be saved.
"""

import math
import re

from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from core.errors import PostError
from core.models import DenahBlok, DenahRak, Kunci, LokasiStock, Stock
from core.registration.parsing import field_error

KUNCI = 'DENAH_GUDANG'
MAX_NAMA = 40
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


def serialize_blok(blok):
    return {
        'id': blok.pk,
        'nama': blok.nama,
        'urutan': blok.urutan,
        'versi': blok.versi,
        'diubah': blok.diubah.isoformat() if blok.diubah else None,
        'diubah_oleh': _user(blok.diubah_oleh),
        'outline': blok.outline,
        'rak': [serialize_rak(rak) for rak in blok.rak.all()],
    }


def get_blok(blok_id):
    blok = DenahBlok.objects.select_related('diubah_oleh').filter(pk=blok_id).first()
    if blok is None:
        raise PostError('Blok denah tidak ditemukan.', status=404)
    return blok


def payload():
    """Every blok in tab order, and every RAK lokasi."""
    bloks = DenahBlok.objects.select_related('diubah_oleh').prefetch_related('rak')
    return {'blok': [serialize_blok(blok) for blok in bloks], 'lokasi': rak_lokasi()}


def blok_payload(blok):
    """One blok, and every RAK lokasi (their stock may have moved since the page loaded)."""
    return {'blok': serialize_blok(blok), 'lokasi': rak_lokasi()}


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


def parse_rak(raw_rak, blok=None):
    """Checked rak dicts in drawing order, or a PostError naming each bad rak by its index.

    A lokasi that stands on another blok is refused: free it there (and save that blok) first.
    """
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
    elsewhere = dict(
        DenahRak.objects.filter(lokasi_id__in=wanted)
        .exclude(blok_id=blok.pk if blok else None)
        .values_list('lokasi_id', 'blok__nama')
    )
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
        elif lokasi in elsewhere:
            errors.append(field_error(
                f'Lokasi {lokasi} sudah ada di blok {elsewhere[lokasi]}. Lepas dan simpan di sana dulu.',
                field='lokasi',
                index=row['index'],
            ))
        seen.add(lokasi)
    if errors:
        errors.sort(key=lambda error: error['index'])  # stable: a rak's own errors keep their order
        raise PostError('Periksa rak yang ditandai.', errors=errors)
    return rows


# Saving -------------------------------------------------------------------------------

def simpan(blok_id, raw, user):
    """Replace one blok's plan with ``raw`` ({versi, outline, rak}) and return blok_payload."""
    raw = raw if isinstance(raw, dict) else {}
    versi = _int(raw.get('versi'))
    if versi is None:
        raise PostError('Versi denah tidak dikirim.')
    with transaction.atomic():
        # One lock for every blok: a lokasi moved between two blok is checked one save at a time.
        Kunci.ambil(KUNCI)
        blok = DenahBlok.objects.select_related('diubah_oleh').filter(pk=blok_id).first()
        if blok is None:
            raise PostError('Blok denah tidak ditemukan.', status=404)
        if versi != blok.versi:
            raise PostError(
                f'Blok {blok.nama} sudah diubah orang lain sejak dibuka. Muat ulang untuk melihat versi terbaru.',
                status=409,
                payload={
                    'versi': blok.versi,
                    'diubah': blok.diubah.isoformat() if blok.diubah else None,
                    'diubah_oleh': _user(blok.diubah_oleh),
                },
            )
        errors = []
        outline = rows = None
        try:
            outline = parse_outline(raw.get('outline'))
        except PostError as exc:
            errors += exc.errors
        try:
            rows = parse_rak(raw.get('rak'), blok)
        except PostError as exc:
            if not exc.errors:
                raise
            errors += exc.errors
        if errors:
            raise PostError('Periksa denah yang ditandai.', errors=errors)
        blok.outline = outline
        blok.versi += 1
        blok.diubah = timezone.now()
        blok.diubah_oleh = user
        blok.save()
        blok.rak.all().delete()
        DenahRak.objects.bulk_create([
            DenahRak(
                blok=blok,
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
    return blok_payload(blok)


def _nama(raw, exclude=None):
    """The blok name from ``raw``, or a PostError on field nama."""
    nama = raw.get('nama') if isinstance(raw, dict) and isinstance(raw.get('nama'), str) else ''
    nama = ' '.join(nama.split())
    message = None
    if not nama:
        message = 'Nama blok wajib diisi.'
    elif len(nama) > MAX_NAMA:
        message = f'Nama blok paling panjang {MAX_NAMA} karakter.'
    elif DenahBlok.objects.filter(nama__iexact=nama).exclude(pk=exclude).exists():
        message = f'Nama blok {nama} sudah dipakai.'
    if message:
        raise PostError(message, errors=[field_error(message, field='nama')])
    return nama


def buat_blok(raw):
    """A new, empty blok at the end of the tabs. Its plan comes with its first save."""
    with transaction.atomic():
        Kunci.ambil(KUNCI)
        nama = _nama(raw)
        last = DenahBlok.objects.order_by('-urutan').values_list('urutan', flat=True).first() or 0
        blok = DenahBlok.objects.create(nama=nama, urutan=last + 1)
    return blok_payload(get_blok(blok.pk))


def ubah_nama(blok_id, raw):
    """Rename a blok. Not part of its plan, so its versi stays."""
    with transaction.atomic():
        Kunci.ambil(KUNCI)
        blok = get_blok(blok_id)
        blok.nama = _nama(raw, exclude=blok.pk)
        blok.save(update_fields=['nama'])
    return blok_payload(blok)


def hapus_blok(blok_id):
    """Delete a blok and its rak; the lokasi tied to them are free again."""
    with transaction.atomic():
        Kunci.ambil(KUNCI)
        get_blok(blok_id).delete()
