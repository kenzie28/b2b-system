// Shared pieces of the warehouse app. Big tap targets, plain colours, no animation.
import type { ComponentChildren } from 'preact'

export function TopBar(props: { title: string; onBack?: () => void; backLabel?: string; right?: ComponentChildren }) {
  return (
    <header class="topbar">
      {props.onBack ? (
        <button type="button" class="topbar-back" onClick={props.onBack}>
          ‹ {props.backLabel || 'Menu'}
        </button>
      ) : null}
      <h1 class="topbar-title">{props.title}</h1>
      {props.right ? <div class="topbar-right">{props.right}</div> : null}
    </header>
  )
}

export function Notice(props: { kind?: 'error' | 'ok' | 'info' | 'warn'; children: ComponentChildren }) {
  return (
    <div class={'notice notice-' + (props.kind || 'info')} role={props.kind === 'error' ? 'alert' : 'status'}>
      {props.children}
    </div>
  )
}

export function Loading(props: { text?: string }) {
  return <p class="loading">{props.text || 'Memuat…'}</p>
}

export function Button(props: {
  kind?: 'primary' | 'secondary' | 'danger' | 'plain' | 'huge'
  onClick?: () => void
  disabled?: boolean
  type?: 'button' | 'submit'
  children: ComponentChildren
}) {
  return (
    <button
      type={props.type || 'button'}
      class={'btn btn-' + (props.kind || 'secondary')}
      onClick={props.onClick}
      disabled={props.disabled}
    >
      {props.children}
    </button>
  )
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value))
}

/** A number with big − and + buttons; the middle field takes typing too (number keypad). */
export function Stepper(props: { value: number; min: number; max?: number; onChange: (value: number) => void; label?: string }) {
  const max = props.max === undefined ? 999999 : props.max
  const set = (value: number) => props.onChange(clamp(isNaN(value) ? props.min : value, props.min, max))
  return (
    <div class="stepper">
      <button type="button" class="stepper-btn" onClick={() => set(props.value - 1)} disabled={props.value <= props.min} aria-label="Kurangi">
        −
      </button>
      <input
        class="stepper-input"
        type="text"
        inputMode="numeric"
        pattern="[0-9]*"
        aria-label={props.label || 'Jumlah'}
        value={String(props.value)}
        onFocus={(event) => (event.currentTarget as HTMLInputElement).select()}
        onInput={(event) => {
          const text = (event.currentTarget as HTMLInputElement).value.replace(/[^0-9]/g, '')
          set(text ? parseInt(text, 10) : props.min)
        }}
      />
      <button type="button" class="stepper-btn" onClick={() => set(props.value + 1)} disabled={props.value >= max} aria-label="Tambah">
        +
      </button>
    </div>
  )
}

/** "12 Des, 14.05" for an ISO time. */
export function shortTime(iso: string | null): string {
  if (!iso) {
    return ''
  }
  const date = new Date(iso)
  if (isNaN(date.getTime())) {
    return ''
  }
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
  const pad = (n: number) => (n < 10 ? '0' : '') + n
  return date.getDate() + ' ' + months[date.getMonth()] + ', ' + pad(date.getHours()) + '.' + pad(date.getMinutes())
}

export function messageOf(error: unknown): string {
  return error instanceof Error && error.message ? error.message : 'Terjadi kesalahan. Coba lagi.'
}
