import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Button, Input, InputNumber, Popconfirm, Segmented, Select, Tag, Tooltip, Typography } from 'antd'
import { errorsOf } from '../../api/errors.ts'
import type { RowError } from '../../api/errors.ts'
import { Errors } from '../../components/Errors.tsx'
import { createMaster } from '../../masters/api.ts'
import { stockPerLokasi } from '../api.ts'
import type { RakLokasi, StockRow } from '../api.ts'
import { MAX_UKURAN, MIN_UKURAN, boxOf, fmtM, fmtM2, polygonArea } from './geometry.ts'
import type { Doc, Pt, Rak } from './geometry.ts'
import { endDnd, startDnd } from './model.ts'
import type { Checks } from './model.ts'

export type AlignKind = 'kiri' | 'tengahX' | 'kanan' | 'atas' | 'tengahY' | 'bawah'

export interface Actions {
  updateRak: (uid: string, patch: Partial<Rak>, field: string) => void
  updateMany: (uids: string[], patch: Partial<Rak>, field: string) => void
  link: (uid: string, lokasi: string | null) => void
  remove: () => void
  duplicate: () => void
  rotate: (delta: number) => void
  align: (kind: AlignKind) => void
  distribute: (axis: 'x' | 'y') => void
  array: (uid: string, count: number, gap: number, axis: 'x' | 'y') => void
  linkSequential: (startId: string) => void
  focus: (uid: string) => void
  focusLokasi: (lokasiId: string) => void
  place: (lokasiId: string) => void
  addRak: () => void
  lokasiCreated: (row: RakLokasi, linkTo?: string) => void
  rectangle: (panjang: number, lebar: number) => void
  startDrawing: () => void
  moveVertex: (index: number, point: Pt) => void
  deleteVertex: (index: number) => void
}

/** A row the server refused at the last save; `uid` is the rak it names, if any. */
export interface Refused {
  uid: string | null
  field: string | null
  message: string
}

/** Where a RAK lokasi stands: on the blok shown (`here`) or on another blok, named `blok`. */
interface Placed {
  here: boolean
  blok: string
}

/** Lokasi id to where it stands, across every blok. */
export type PlacedMap = Map<string, Placed>

const FIELD_LABEL: Record<string, string> = {
  x: 'X',
  y: 'Y',
  panjang: 'Panjang',
  lebar: 'Lebar',
  rotasi: 'Rotasi',
  lokasi: 'Lokasi',
  label: 'Label',
  outline: 'Bentuk gudang',
}

const rakName = (r: Rak, index: number) => r.lokasi ?? (r.label || `Rak #${index + 1}`)

const toM = (cm: number) => Math.round(cm) / 100
const toCm = (m: number | null) => (m === null ? null : Math.round(m * 100))

function Section({ title, extra, children }: { title: string; extra?: ReactNode; children: ReactNode }) {
  return (
    <section className="denah-section">
      <div className="denah-section-head">
        <Typography.Text strong>{title}</Typography.Text>
        {extra}
      </div>
      {children}
    </section>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="denah-field">
      <span>{label}</span>
      {children}
    </label>
  )
}

function lokasiLabel(row: RakLokasi) {
  return `${row.id} · ${row.nama}${row.aktif ? '' : ' (nonaktif)'}`
}

// Lokasi select -------------------------------------------------------------------------------

function LokasiSelect({
  value,
  lokasi,
  placed,
  onChange,
  placeholder = 'Pilih lokasi RAK',
}: {
  value: string | null
  lokasi: RakLokasi[]
  placed: PlacedMap
  onChange: (id: string | null) => void
  placeholder?: string
}) {
  return (
    <Select
      showSearch
      allowClear
      value={value ?? undefined}
      placeholder={placeholder}
      style={{ width: '100%' }}
      optionFilterProp="label"
      onChange={(id?: string) => onChange(id ?? null)}
      options={lokasi.map((row) => {
        const at = placed.get(row.id)
        const away = !!at && !at.here
        return {
          value: row.id,
          // A lokasi on another blok must be freed there first; one here may move to this rak.
          disabled: away && row.id !== value,
          label: `${lokasiLabel(row)}${away ? ` — di ${at.blok}` : at && row.id !== value ? ' — sudah di denah' : ''}`,
        }
      })}
    />
  )
}

function NewLokasiForm({ onCreated }: { onCreated: (row: RakLokasi) => void }) {
  const [id, setId] = useState('')
  const [nama, setNama] = useState('')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<RowError[]>([])

  async function submit() {
    setBusy(true)
    setErrors([])
    try {
      const created = await createMaster('lokasi-stock', { id: id.trim().toUpperCase(), nama: nama.trim(), tipe: 'RAK', aktif: '1' })
      onCreated({ id: String(created.id), nama: nama.trim(), aktif: true, qty: 0, barang: 0 })
      setId('')
      setNama('')
    } catch (error: unknown) {
      setErrors(errorsOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="denah-new-lokasi">
      <div className="denah-row">
        <Input
          value={id}
          maxLength={5}
          placeholder="Id (5)"
          style={{ width: 92 }}
          onChange={(event) => setId(event.target.value.toUpperCase())}
        />
        <Input value={nama} maxLength={100} placeholder="Nama rak" onChange={(event) => setNama(event.target.value)} onPressEnter={submit} />
        <Button onClick={submit} loading={busy} disabled={!id.trim() || !nama.trim()}>
          Buat
        </Button>
      </div>
      <Errors errors={errors} />
    </div>
  )
}

function IsiRak({ lokasiId }: { lokasiId: string }) {
  const [rows, setRows] = useState<StockRow[] | null>(null)
  useEffect(() => {
    let alive = true
    setRows(null)
    stockPerLokasi({ lokasi: lokasiId })
      .then((data) => alive && setRows(data))
      .catch(() => alive && setRows([]))
    return () => {
      alive = false
    }
  }, [lokasiId])
  if (rows === null) {
    return <Typography.Text type="secondary">Memuat isi…</Typography.Text>
  }
  if (!rows.length) {
    return <Typography.Text type="secondary">Rak kosong.</Typography.Text>
  }
  return (
    <ul className="denah-isi">
      {rows.slice(0, 8).map((row) => (
        <li key={row.barang}>
          <span title={row.nama}>
            {row.barang} · {row.nama}
          </span>
          <b>{row.qty}</b>
        </li>
      ))}
      {rows.length > 8 ? <li className="denah-muted">dan {rows.length - 8} barang lain</li> : null}
    </ul>
  )
}

// One rak ---------------------------------------------------------------------------------------

export function RakPanel({
  rak,
  index,
  lokasi,
  byId,
  placed,
  actions,
}: {
  rak: Rak
  index: number
  lokasi: RakLokasi[]
  byId: Map<string, RakLokasi>
  placed: PlacedMap
  actions: Actions
}) {
  const [count, setCount] = useState(4)
  const [gap, setGap] = useState(0)
  const [axis, setAxis] = useState<'x' | 'y'>('x')
  const info = rak.lokasi ? byId.get(rak.lokasi) : undefined
  const set = (patch: Partial<Rak>, field: string) => actions.updateRak(rak.uid, patch, field)

  return (
    <>
      <Section
        title={rakName(rak, index)}
        extra={
          <span className="denah-row">
            <Tooltip title="Gandakan (Ctrl+D)">
              <Button size="small" onClick={actions.duplicate}>
                Gandakan
              </Button>
            </Tooltip>
            <Tooltip title="Hapus (Delete)">
              <Button size="small" danger onClick={actions.remove}>
                Hapus
              </Button>
            </Tooltip>
          </span>
        }
      >
        <Field label="Lokasi stock">
          <LokasiSelect value={rak.lokasi} lokasi={lokasi} placed={placed} onChange={(id) => actions.link(rak.uid, id)} />
        </Field>
        {info ? (
          <div className="denah-lokasi-info">
            {!info.aktif ? <Tag color="default">nonaktif</Tag> : null}
            <Typography.Text type="secondary">
              {info.qty} pcs · {info.barang} barang
            </Typography.Text>
            <IsiRak lokasiId={info.id} />
          </div>
        ) : rak.lokasi ? (
          <Typography.Text type="danger">Lokasi {rak.lokasi} tidak ada lagi sebagai RAK.</Typography.Text>
        ) : (
          <div className="denah-hint">
            <Typography.Text type="secondary">Belum ditautkan. Pilih di atas, seret lokasi dari tab Lokasi ke rak ini, atau buat lokasi RAK baru:</Typography.Text>
            <NewLokasiForm onCreated={(row) => actions.lokasiCreated(row, rak.uid)} />
          </div>
        )}
        <Field label="Label (catatan denah)">
          <Input value={rak.label} maxLength={40} placeholder="mis. Lorong A" onChange={(event) => set({ label: event.target.value }, 'label')} />
        </Field>
      </Section>

      <Section title="Posisi dan ukuran">
        <div className="denah-grid2">
          <Field label="X (tengah)">
            <InputNumber value={toM(rak.x)} step={0.1} suffix="m" style={{ width: '100%' }} onChange={(v) => v !== null && set({ x: toCm(v)! }, 'x')} />
          </Field>
          <Field label="Y (tengah)">
            <InputNumber value={toM(rak.y)} step={0.1} suffix="m" style={{ width: '100%' }} onChange={(v) => v !== null && set({ y: toCm(v)! }, 'y')} />
          </Field>
          <Field label="Panjang">
            <InputNumber
              value={Math.round(rak.panjang)}
              min={MIN_UKURAN}
              max={MAX_UKURAN}
              step={10}
              suffix="cm"
              style={{ width: '100%' }}
              onChange={(v) => v !== null && set({ panjang: v }, 'panjang')}
            />
          </Field>
          <Field label="Lebar (dalam)">
            <InputNumber
              value={Math.round(rak.lebar)}
              min={MIN_UKURAN}
              max={MAX_UKURAN}
              step={10}
              suffix="cm"
              style={{ width: '100%' }}
              onChange={(v) => v !== null && set({ lebar: v }, 'lebar')}
            />
          </Field>
        </div>
        <Field label="Rotasi (searah jarum jam)">
          <div className="denah-row">
            <InputNumber
              value={rak.rotasi}
              min={0}
              max={359}
              suffix="°"
              style={{ width: 110 }}
              onChange={(v) => v !== null && set({ rotasi: ((Math.round(v) % 360) + 360) % 360 }, 'rotasi')}
            />
            <Tooltip title="Putar 90° ke kiri (Shift+R)">
              <Button onClick={() => actions.rotate(-90)}>⟲ 90°</Button>
            </Tooltip>
            <Tooltip title="Putar 90° ke kanan (R)">
              <Button onClick={() => actions.rotate(90)}>⟳ 90°</Button>
            </Tooltip>
          </div>
        </Field>
        <Typography.Text type="secondary" className="denah-small">
          Garis tebal adalah sisi depan rak (tempat barang diambil).
        </Typography.Text>
      </Section>

      <Section title="Gandakan berderet">
        <div className="denah-grid2">
          <Field label="Jumlah salinan">
            <InputNumber value={count} min={1} max={100} style={{ width: '100%' }} onChange={(v) => setCount(v ?? 1)} />
          </Field>
          <Field label="Jarak antar rak">
            <InputNumber value={gap} min={0} max={MAX_UKURAN} step={10} suffix="cm" style={{ width: '100%' }} onChange={(v) => setGap(v ?? 0)} />
          </Field>
        </div>
        <div className="denah-row">
          <Segmented
            value={axis}
            onChange={(value) => setAxis(value as 'x' | 'y')}
            options={[
              { value: 'x', label: 'Ke samping' },
              { value: 'y', label: 'Ke belakang' },
            ]}
          />
          <Button onClick={() => actions.array(rak.uid, count, gap, axis)}>Buat {count}</Button>
        </div>
      </Section>
    </>
  )
}

// Many rak ------------------------------------------------------------------------------------

export function MultiPanel({
  raks,
  lokasi,
  placed,
  actions,
}: {
  raks: Rak[]
  lokasi: RakLokasi[]
  placed: PlacedMap
  actions: Actions
}) {
  const [start, setStart] = useState<string>()
  const same = (pick: (r: Rak) => number) => (raks.every((r) => pick(r) === pick(raks[0])) ? Math.round(pick(raks[0])) : null)
  const uids = raks.map((r) => r.uid)
  const unlinked = raks.filter((r) => !r.lokasi).length
  const free = lokasi.filter((row) => !placed.has(row.id))

  return (
    <>
      <Section
        title={`${raks.length} rak dipilih`}
        extra={
          <span className="denah-row">
            <Button size="small" onClick={actions.duplicate}>
              Gandakan
            </Button>
            <Button size="small" danger onClick={actions.remove}>
              Hapus
            </Button>
          </span>
        }
      >
        <div className="denah-grid2">
          <Field label="Panjang">
            <InputNumber
              value={same((r) => r.panjang)}
              placeholder="campur"
              min={MIN_UKURAN}
              max={MAX_UKURAN}
              step={10}
              suffix="cm"
              style={{ width: '100%' }}
              onChange={(v) => v !== null && actions.updateMany(uids, { panjang: v }, 'panjang')}
            />
          </Field>
          <Field label="Lebar">
            <InputNumber
              value={same((r) => r.lebar)}
              placeholder="campur"
              min={MIN_UKURAN}
              max={MAX_UKURAN}
              step={10}
              suffix="cm"
              style={{ width: '100%' }}
              onChange={(v) => v !== null && actions.updateMany(uids, { lebar: v }, 'lebar')}
            />
          </Field>
        </div>
        <Field label="Putar bersama">
          <div className="denah-row">
            <Button onClick={() => actions.rotate(-90)}>⟲ 90°</Button>
            <Button onClick={() => actions.rotate(90)}>⟳ 90°</Button>
          </div>
        </Field>
      </Section>
      <Section title="Rapikan">
        <div className="denah-align">
          <Button size="small" onClick={() => actions.align('kiri')}>Kiri</Button>
          <Button size="small" onClick={() => actions.align('tengahX')}>Tengah ↔</Button>
          <Button size="small" onClick={() => actions.align('kanan')}>Kanan</Button>
          <Button size="small" onClick={() => actions.align('atas')}>Atas</Button>
          <Button size="small" onClick={() => actions.align('tengahY')}>Tengah ↕</Button>
          <Button size="small" onClick={() => actions.align('bawah')}>Bawah</Button>
          <Button size="small" disabled={raks.length < 3} onClick={() => actions.distribute('x')}>
            Jarak sama ↔
          </Button>
          <Button size="small" disabled={raks.length < 3} onClick={() => actions.distribute('y')}>
            Jarak sama ↕
          </Button>
        </div>
      </Section>
      <Section title="Tautkan berurutan">
        <Typography.Text type="secondary" className="denah-small">
          {unlinked} rak belum ditautkan. Diurutkan menurut posisinya di denah, lalu diberi lokasi RAK yang belum di denah,
          mulai dari:
        </Typography.Text>
        <div className="denah-row">
          <Select
            showSearch
            value={start}
            placeholder="Lokasi pertama"
            style={{ flex: 1, minWidth: 0 }}
            optionFilterProp="label"
            onChange={setStart}
            options={free.map((row) => ({ value: row.id, label: lokasiLabel(row) }))}
          />
          <Button disabled={!start || !unlinked} onClick={() => start && actions.linkSequential(start)}>
            Tautkan
          </Button>
        </div>
      </Section>
    </>
  )
}

// Nothing selected ------------------------------------------------------------------------------

export function PalettePanel({
  doc,
  newSize,
  onNewSize,
  actions,
}: {
  doc: Doc
  newSize: { panjang: number; lebar: number }
  onNewSize: (size: { panjang: number; lebar: number }) => void
  actions: Actions
}) {
  const area = doc.outline.length >= 3 ? polygonArea(doc.outline) : 0
  const box = doc.outline.length ? boxOf(doc.outline) : null
  return (
    <>
      <Section title="Rak baru">
        <div className="denah-grid2">
          <Field label="Panjang">
            <InputNumber
              value={newSize.panjang}
              min={MIN_UKURAN}
              max={MAX_UKURAN}
              step={10}
              suffix="cm"
              style={{ width: '100%' }}
              onChange={(v) => onNewSize({ ...newSize, panjang: v ?? newSize.panjang })}
            />
          </Field>
          <Field label="Lebar">
            <InputNumber
              value={newSize.lebar}
              min={MIN_UKURAN}
              max={MAX_UKURAN}
              step={10}
              suffix="cm"
              style={{ width: '100%' }}
              onChange={(v) => onNewSize({ ...newSize, lebar: v ?? newSize.lebar })}
            />
          </Field>
        </div>
        <div className="denah-row">
          <div
            className="denah-chip denah-chip-new"
            draggable
            onDragStart={(event) => startDnd(event, { kind: 'rak-baru' })}
            onDragEnd={endDnd}
            title="Seret ke denah"
          >
            ⠿ Rak {newSize.panjang} × {newSize.lebar}
          </div>
          <Button onClick={actions.addRak}>+ Tambah di tengah</Button>
        </div>
        <Typography.Text type="secondary" className="denah-small">
          Seret kotak di atas ke denah, atau seret lokasi dari tab Lokasi: raknya langsung tertaut.
        </Typography.Text>
      </Section>
      <Section title="Blok ini">
        <div className="denah-stats">
          <span>Luas</span>
          <b>{area ? fmtM2(area) : '-'}</b>
          <span>Bentang</span>
          <b>{box ? `${fmtM(box.maxX - box.minX)} × ${fmtM(box.maxY - box.minY)}` : '-'}</b>
          <span>Rak di denah</span>
          <b>{doc.rak.length}</b>
        </div>
      </Section>
      <Section title="Cara pakai">
        <ul className="denah-tips">
          <li>Klik rak untuk memilih; Shift+klik atau tarik kotak di area kosong untuk memilih banyak.</li>
          <li>Tarik rak untuk memindah: menempel ke grid dan ke tepi rak atau dinding lain (Alt: bebas).</li>
          <li>Kotak putih di rak terpilih mengubah ukuran; lingkaran di atasnya memutar (per 15°, Shift: per 1°).</li>
          <li>Scroll untuk zoom; Spasi+tarik, klik tengah, atau alat Geser untuk menggeser denah.</li>
          <li>Delete hapus · Ctrl+D gandakan · Ctrl+C/V salin · panah geser · R putar · Ctrl+Z/Y batal/ulang · Ctrl+S simpan.</li>
        </ul>
      </Section>
    </>
  )
}

// Outline -------------------------------------------------------------------------------------

export function BentukPanel({
  doc,
  vertex,
  drawing,
  actions,
  onFinishDrawing,
  onCancelDrawing,
}: {
  doc: Doc
  vertex: number | null
  drawing: Pt[] | null
  actions: Actions
  onFinishDrawing: () => void
  onCancelDrawing: () => void
}) {
  const [panjang, setPanjang] = useState(30)
  const [lebar, setLebar] = useState(20)
  const area = doc.outline.length >= 3 ? polygonArea(doc.outline) : 0
  const point = vertex !== null ? doc.outline[vertex] : undefined

  if (drawing) {
    return (
      <Section title="Menggambar bentuk gudang">
        <ul className="denah-tips">
          <li>Klik untuk menaruh setiap sudut dinding. Titik menempel ke grid dan sejajar dengan titik sebelumnya.</li>
          <li>Tahan Shift untuk dinding lurus (mendatar atau tegak); Alt untuk bebas tanpa grid.</li>
          <li>Klik titik pertama, klik dua kali, atau tekan Enter untuk menutup. Backspace menghapus titik terakhir.</li>
        </ul>
        <div className="denah-row">
          <Button type="primary" disabled={drawing.length < 3} onClick={onFinishDrawing}>
            Selesai ({drawing.length} titik)
          </Button>
          <Button onClick={onCancelDrawing}>Batal (Esc)</Button>
        </div>
      </Section>
    )
  }

  return (
    <>
      <Section title="Bentuk gudang">
        <div className="denah-stats">
          <span>Sudut</span>
          <b>{doc.outline.length}</b>
          <span>Luas</span>
          <b>{area ? fmtM2(area) : '-'}</b>
        </div>
        <ul className="denah-tips">
          <li>Tarik kotak di sudut untuk memindahnya; tarik lingkaran di tengah dinding untuk menambah sudut.</li>
          <li>Klik dua kali sudut (atau pilih lalu Delete) untuk menghapusnya.</li>
        </ul>
      </Section>
      {point && vertex !== null ? (
        <Section
          title={`Sudut ${vertex + 1}`}
          extra={
            <Button size="small" danger disabled={doc.outline.length <= 3} onClick={() => actions.deleteVertex(vertex)}>
              Hapus sudut
            </Button>
          }
        >
          <div className="denah-grid2">
            <Field label="X">
              <InputNumber
                value={toM(point.x)}
                step={0.5}
                suffix="m"
                style={{ width: '100%' }}
                onChange={(v) => v !== null && actions.moveVertex(vertex, { x: toCm(v)!, y: point.y })}
              />
            </Field>
            <Field label="Y">
              <InputNumber
                value={toM(point.y)}
                step={0.5}
                suffix="m"
                style={{ width: '100%' }}
                onChange={(v) => v !== null && actions.moveVertex(vertex, { x: point.x, y: toCm(v)! })}
              />
            </Field>
          </div>
        </Section>
      ) : null}
      <Section title="Mulai ulang">
        <Field label="Persegi panjang">
          <div className="denah-row">
            <InputNumber value={panjang} min={1} max={1000} suffix="m" style={{ width: 100 }} onChange={(v) => setPanjang(v ?? panjang)} />
            <span>×</span>
            <InputNumber value={lebar} min={1} max={1000} suffix="m" style={{ width: 100 }} onChange={(v) => setLebar(v ?? lebar)} />
            <Popconfirm
              title="Ganti bentuk gudang?"
              description="Bentuk sekarang diganti persegi panjang. Rak tidak berubah."
              disabled={doc.outline.length < 3}
              onConfirm={() => actions.rectangle(panjang * 100, lebar * 100)}
            >
              <Button onClick={() => doc.outline.length < 3 && actions.rectangle(panjang * 100, lebar * 100)}>Pakai</Button>
            </Popconfirm>
          </div>
        </Field>
        <Button block onClick={actions.startDrawing}>
          ✎ Gambar bentuk sendiri
        </Button>
      </Section>
    </>
  )
}

// Lokasi list ------------------------------------------------------------------------------------

export function LokasiPanel({
  lokasi,
  placed,
  actions,
}: {
  lokasi: RakLokasi[]
  placed: PlacedMap
  actions: Actions
}) {
  const [filter, setFilter] = useState<'belum' | 'sudah' | 'semua'>('belum')
  const [search, setSearch] = useState('')
  const [showNew, setShowNew] = useState(false)
  const belum = lokasi.filter((row) => !placed.has(row.id)).length
  const rows = useMemo(() => {
    const text = search.trim().toLowerCase()
    return lokasi.filter(
      (row) =>
        (filter === 'semua' || (filter === 'belum') === !placed.has(row.id)) &&
        (!text || row.id.toLowerCase().includes(text) || row.nama.toLowerCase().includes(text)),
    )
  }, [lokasi, placed, filter, search])

  return (
    <>
      <Section
        title="Lokasi RAK"
        extra={
          <Button size="small" onClick={() => setShowNew((v) => !v)}>
            {showNew ? 'Tutup' : '+ Lokasi baru'}
          </Button>
        }
      >
        {showNew ? <NewLokasiForm onCreated={(row) => actions.lokasiCreated(row)} /> : null}
        <Segmented
          block
          size="small"
          value={filter}
          onChange={(value) => setFilter(value as typeof filter)}
          options={[
            { value: 'belum', label: `Belum (${belum})` },
            { value: 'sudah', label: `Di denah (${lokasi.length - belum})` },
            { value: 'semua', label: `Semua (${lokasi.length})` },
          ]}
        />
        <Input allowClear value={search} placeholder="Cari id atau nama" onChange={(event) => setSearch(event.target.value)} />
        <Typography.Text type="secondary" className="denah-small">
          Seret lokasi ke area kosong untuk menaruh rak baru, atau ke rak yang ada untuk menautkannya.
        </Typography.Text>
      </Section>
      <ul className="denah-lokasi-list">
        {rows.map((row) => {
          const at = placed.get(row.id)
          return (
            <li
              key={row.id}
              draggable={!at || at.here}
              onDragStart={(event) => startDnd(event, { kind: 'lokasi', id: row.id })}
              onDragEnd={endDnd}
              className={at ? 'denah-chip on-plan' : 'denah-chip'}
            >
              <span className="denah-grip" aria-hidden="true">
                ⠿
              </span>
              <span className="denah-chip-text">
                <b>{row.id}</b> {row.nama}
                <small>
                  {row.qty} pcs · {row.barang} barang
                  {row.aktif ? '' : ' · nonaktif'}
                  {at && !at.here ? ` · di ${at.blok}` : ''}
                </small>
              </span>
              {at ? (
                <Button size="small" type="link" onClick={() => actions.focusLokasi(row.id)}>
                  Lihat
                </Button>
              ) : (
                <Button size="small" type="link" onClick={() => actions.place(row.id)}>
                  Taruh
                </Button>
              )}
            </li>
          )
        })}
        {!rows.length ? <li className="denah-muted">Tidak ada lokasi.</li> : null}
      </ul>
    </>
  )
}

// Checks --------------------------------------------------------------------------------------

export function PeriksaPanel({
  doc,
  checks,
  lokasi,
  placed,
  errors,
  actions,
}: {
  doc: Doc
  checks: Checks
  lokasi: RakLokasi[]
  placed: PlacedMap
  errors: Refused[]
  actions: Actions
}) {
  const indexOf = new Map(doc.rak.map((r, i) => [r.uid, i]))
  const name = (uid: string) => {
    const index = indexOf.get(uid) ?? 0
    return rakName(doc.rak[index], index)
  }
  const list = (uids: string[], note?: (uid: string) => string) => (
    <ul className="denah-check-list">
      {uids.map((uid) => (
        <li key={uid}>
          <Button size="small" type="link" onClick={() => actions.focus(uid)}>
            {name(uid)}
          </Button>
          {note ? <span>{note(uid)}</span> : null}
        </li>
      ))}
    </ul>
  )
  const overlap = [...checks.overlap.keys()]
  const outside = [...checks.outside]
  const notPlaced = lokasi.filter((row) => row.aktif && !placed.has(row.id))
  const inactive = doc.rak.filter((r) => r.lokasi && lokasi.some((row) => row.id === r.lokasi && !row.aktif))
  const clean =
    !errors.length && doc.outline.length >= 3 && !checks.crossing && !overlap.length && !outside.length && !checks.unlinked.length && !notPlaced.length

  return (
    <>
      {errors.length ? (
        <Section title="Ditolak saat simpan">
          <ul className="denah-check-list denah-refused">
            {errors.map((item, i) => (
              <li key={i}>
                {item.uid && indexOf.has(item.uid) ? (
                  <Button size="small" type="link" danger onClick={() => actions.focus(item.uid!)}>
                    {name(item.uid)}
                  </Button>
                ) : null}
                <span>
                  {item.field && FIELD_LABEL[item.field] ? `${FIELD_LABEL[item.field]}: ` : ''}
                  {item.message}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {clean ? <Typography.Paragraph type="success">Semua beres: setiap rak di dalam gudang, tidak bertumpuk, dan tertaut.</Typography.Paragraph> : null}
      {doc.outline.length < 3 ? (
        <Section title="Bentuk gudang belum dibuat">
          <Typography.Text type="secondary">Buat di mode Bentuk gudang. Denah baru bisa disimpan setelah bentuknya ada.</Typography.Text>
        </Section>
      ) : null}
      {checks.crossing ? (
        <Section title="Dinding saling berpotongan">
          <Typography.Text type="danger">Perbaiki sudut-sudutnya di mode Bentuk gudang; denah ini tidak bisa disimpan.</Typography.Text>
        </Section>
      ) : null}
      {overlap.length ? (
        <Section title={`Bertumpuk (${overlap.length})`}>
          {list(overlap, (uid) => `dengan ${(checks.overlap.get(uid) ?? []).map(name).join(', ')}`)}
        </Section>
      ) : null}
      {outside.length ? <Section title={`Di luar gudang (${outside.length})`}>{list(outside)}</Section> : null}
      {checks.unlinked.length ? <Section title={`Belum ditautkan (${checks.unlinked.length})`}>{list(checks.unlinked)}</Section> : null}
      {inactive.length ? (
        <Section title={`Lokasi nonaktif (${inactive.length})`}>{list(inactive.map((r) => r.uid))}</Section>
      ) : null}
      {notPlaced.length ? (
        <Section title={`Lokasi RAK aktif belum di denah (${notPlaced.length})`}>
          <ul className="denah-check-list">
            {notPlaced.map((row) => (
              <li key={row.id}>
                <b>{row.id}</b>
                <span>{row.nama}</span>
                <Button size="small" type="link" onClick={() => actions.place(row.id)}>
                  Taruh
                </Button>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
    </>
  )
}
