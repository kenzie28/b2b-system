// Calls to the B2B API (same origin /api). Sign-in works like the admin app (HRD id and password)
// but uses the warehouse endpoints, which check the warehouse list (System Controls).

export interface User {
  karyawan_id: string
  nama: string
  must_change_password: boolean
  /** May use Picker / Checker / Retur (ticked on System Controls). Opname has no tick. */
  picker: boolean
  checker: boolean
  retur: boolean
}

export interface Item {
  id: number
  barang: string
  nama: string
  satuan: string
  lokasi: string
  lokasi_nama: string
  qty: number
}

export interface PickWorkOrder {
  id: string
  order: string
  type: string
  tujuan: string
  diterima: string | null
  items: Item[]
}

export interface Packing {
  id: string
  nama: string
}

export interface PickerState {
  work_order: PickWorkOrder | null
  antrian: number
  packing: Packing[]
}

export interface SelesaiResult {
  work_order: string
  diambil: number
  kurang: number
  packing: string | null
}

/** A barang the checker counts: never its qty on the work order (blind count). */
export interface CheckBarang {
  barang: string
  nama: string
  satuan: string
  barcode: string
}

export interface CheckWorkOrder {
  id: string
  order: string
  type: string
  tujuan: string
  picker: string | null
  picker_nama: string
  area: string | null
  barang: CheckBarang[]
}

export interface CheckerState {
  work_order: CheckWorkOrder | null
  antrian: number
}

export interface CheckerResult {
  work_order: string
  surat_jalan: string | null
  dihitung: number
}

/** A barang whose count does not match the work order: named, with no qty. */
export interface Selisih {
  barang: string
  nama: string
  satuan: string
}

/** A retur waiting to be counted: who it comes back from and how many barang, never a qty. */
export interface ReturWaiting {
  id: string
  type: string
  type_label: string
  tujuan: string
  tanggal: string
  barang: number
}

/** The retur this worker is counting: its barang, never the qty the admin entered (blind count). */
export interface ReturCount {
  id: string
  type: string
  type_label: string
  tujuan: string
  tanggal: string
  barang: CheckBarang[]
}

export interface ReturState {
  retur: ReturCount | null
  antrian: ReturWaiting[]
}

export interface ReturResult {
  retur: string
  dihitung: number
}

/** One of the worker's rak this month (Tugas Opname), by rak code. */
export interface OpnameRakRow {
  rak: string
  total: number
  dihitung: number
}

export interface OpnameList {
  periode: string
  rak: OpnameRakRow[]
}

/** The barang to count next: never its qty (owner, 2026-12-17). */
export interface OpnameBarang {
  barang: string
  nama: string
  satuan: string
  barcode: string
}

export interface OpnameRak {
  rak: string
  total: number
  dihitung: number
  barang: OpnameBarang | null
  sisa_percobaan: number
}

export interface OpnameHasil {
  hasil: 'TERCATAT' | 'TIDAK_SESUAI'
  sisa_percobaan: number
  rak: OpnameRak
}

export class ApiError extends Error {
  status: number
  field: string | undefined
  /** The JSON body of the error, when there was one. */
  body: { [key: string]: unknown }

  constructor(status: number, message: string, field?: string, body?: { [key: string]: unknown }) {
    super(message)
    this.status = status
    this.field = field
    this.body = body || {}
  }
}

const TIMEOUT_MS = 25000
const OFFLINE = 'Tidak tersambung ke server. Periksa sinyal atau Wi-Fi, lalu coba lagi.'

function readCookie(name: string): string {
  const prefix = name + '='
  const parts = document.cookie.split(';')
  for (let i = 0; i < parts.length; i++) {
    const part = parts[i].trim()
    if (part.indexOf(prefix) === 0) {
      return decodeURIComponent(part.slice(prefix.length))
    }
  }
  return ''
}

async function send(path: string, init: RequestInit): Promise<Response> {
  // Old phones may lack AbortController; then the request simply has no timeout.
  const controller = typeof AbortController === 'function' ? new AbortController() : null
  const timer = controller ? window.setTimeout(() => controller.abort(), TIMEOUT_MS) : 0
  try {
    return await fetch(path, {
      credentials: 'same-origin',
      ...init,
      signal: controller ? controller.signal : undefined,
    })
  } catch {
    throw new ApiError(0, OFFLINE)
  } finally {
    if (timer) {
      window.clearTimeout(timer)
    }
  }
}

async function errorFrom(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as {
      detail?: string
      field?: string
      code?: string
      errors?: { message?: string }[]
      [key: string]: unknown
    }
    const lines = (body.errors || []).map((error) => error.message).filter(Boolean)
    const message = lines.length ? lines.join('\n') : body.detail
    if (message) {
      let field = body.field
      if (body.code === 'invalid_username' || body.code === 'missing_username') {
        field = 'karyawan_id'
      } else if (body.code === 'invalid_password' || body.code === 'missing_password') {
        field = 'password'
      }
      return new ApiError(response.status, message, field, body)
    }
  } catch {
    // Not JSON.
  }
  if (response.status >= 500) {
    return new ApiError(response.status, 'Server sedang bermasalah. Coba lagi sebentar.')
  }
  return new ApiError(response.status, 'Permintaan gagal (HTTP ' + response.status + ').')
}

async function csrfToken(): Promise<string> {
  const existing = readCookie('csrftoken')
  if (existing) {
    return existing
  }
  const response = await send('/api/auth/csrf/', {})
  if (!response.ok) {
    throw await errorFrom(response)
  }
  return readCookie('csrftoken')
}

async function getJson<T>(path: string): Promise<T> {
  const response = await send(path, {})
  if (!response.ok) {
    throw await errorFrom(response)
  }
  return (await response.json()) as T
}

async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const response = await send(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': await csrfToken() },
    body: JSON.stringify(body || {}),
  })
  if (!response.ok) {
    throw await errorFrom(response)
  }
  return (await response.json()) as T
}

const AUTH = '/api/warehouse/auth'

/** The signed-in user, or null when not signed in to the warehouse app. */
export async function currentUser(): Promise<User | null> {
  try {
    return await getJson<User>(AUTH + '/me/')
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      return null
    }
    throw error
  }
}

export const login = (karyawanId: string, password: string) =>
  postJson<User>(AUTH + '/login/', { karyawan_id: karyawanId, password: password })

export const changePassword = (newPassword: string) =>
  postJson<User>(AUTH + '/change-password/', { new_password: newPassword })

export async function logout(): Promise<void> {
  try {
    await postJson(AUTH + '/logout/')
  } catch (error) {
    if (!(error instanceof ApiError) || (error.status !== 401 && error.status !== 403)) {
      throw error
    }
  }
}

const PICKER = '/api/warehouse/picker'

export const pickerState = () => getJson<PickerState>(PICKER + '/')
export const terimaWorkOrder = () => postJson<PickerState>(PICKER + '/terima/')
export const selesaiWorkOrder = (workOrder: string, packing: string, items: { id: number; qty: number }[]) =>
  postJson<SelesaiResult>(PICKER + '/selesai/', { work_order: workOrder, packing: packing, items: items })

const CHECKER = '/api/warehouse/checker'

export const checkerState = () => getJson<CheckerState>(CHECKER + '/')
export const checkWorkOrder = () => postJson<CheckerState>(CHECKER + '/terima/')
export const selesaiCheck = (workOrder: string, items: { barang: string; qty: number }[], terimaSelisih: boolean) =>
  postJson<CheckerResult>(CHECKER + '/selesai/', { work_order: workOrder, items: items, terima_selisih: terimaSelisih })

const RETUR = '/api/warehouse/retur'

export const returState = () => getJson<ReturState>(RETUR + '/')
export const terimaRetur = (retur: string) => postJson<ReturState>(RETUR + '/terima/', { retur: retur })
export const selesaiRetur = (retur: string, items: { barang: string; qty: number }[], terimaSelisih: boolean) =>
  postJson<ReturResult>(RETUR + '/selesai/', { retur: retur, items: items, terima_selisih: terimaSelisih })

const OPNAME = '/api/warehouse/opname'
const rakPath = (rak: string) => OPNAME + '/' + encodeURIComponent(rak) + '/'

export const opnameList = () => getJson<OpnameList>(OPNAME + '/')
export const opnameRak = (rak: string) => getJson<OpnameRak>(rakPath(rak))
export const opnameKirim = (rak: string, barang: string, qty: number) =>
  postJson<OpnameHasil>(rakPath(rak) + 'kirim/', { barang: barang, qty: qty })

/** The barang that do not match, from a 409 of selesaiCheck or selesaiRetur, or null for any other error. */
export function selisihOf(error: unknown): { selisih: Selisih[]; bisaTerima: boolean } | null {
  if (!(error instanceof ApiError) || error.status !== 409 || !Array.isArray(error.body.selisih)) {
    return null
  }
  return { selisih: error.body.selisih as Selisih[], bisaTerima: error.body.bisa_terima === true }
}

/** A 401 / 403: the session ended or the user was taken off the warehouse list. A 403 for a
 * module that is not ticked for the user (code no_module_access) is not: it is shown as a message. */
export function isSignedOut(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.status === 401 || error.status === 403) &&
    !error.field &&
    error.body.code !== 'no_module_access'
  )
}
