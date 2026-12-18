// Screens and the phone's Back button, without a router.
//
// A module is a hash (#picker, #checker, #retur, #opname), so a reload stays in it. A layer over a
// module (the camera, a qty entry) adds a history entry while it is open, so Back closes the
// layer first instead of leaving the module.
import { useLayoutEffect, useRef } from 'preact/hooks'

export type Screen = '' | 'picker' | 'checker' | 'retur' | 'opname'

const SCREENS: Screen[] = ['picker', 'checker', 'retur', 'opname']

interface Layer {
  close: () => void
}

const layers: Layer[] = []
let ignorePops = 0
let listener: (screen: Screen) => void = () => undefined

export function currentScreen(): Screen {
  const hash = window.location.hash.replace('#', '') as Screen
  return SCREENS.indexOf(hash) >= 0 ? hash : ''
}

window.addEventListener('popstate', () => {
  if (ignorePops > 0) {
    ignorePops--
    return
  }
  const layer = layers.pop()
  if (layer) {
    layer.close()
    return
  }
  listener(currentScreen())
})

export function onScreenChange(next: (screen: Screen) => void): void {
  listener = next
}

export function goTo(screen: Screen): void {
  window.history.pushState({ gudang: 'screen' }, '', '#' + screen)
  listener(screen)
}

export function goHome(): void {
  const state = window.history.state as { gudang?: string } | null
  if (state && state.gudang === 'screen') {
    window.history.back()
    return
  }
  window.history.replaceState(null, '', window.location.pathname + window.location.search)
  listener('')
}

/** While ``open``, the phone's Back button calls ``close`` instead of leaving the screen. */
export function useLayer(open: boolean, close: () => void): void {
  const closeRef = useRef(close)
  closeRef.current = close
  // A layout effect: the history entry exists before the layer is painted, so a quick Back
  // on a slow phone cannot slip past it and leave the module.
  useLayoutEffect(() => {
    if (!open) {
      return undefined
    }
    const layer: Layer = { close: () => closeRef.current() }
    layers.push(layer)
    window.history.pushState({ gudang: 'layer' }, '')
    return () => {
      const index = layers.indexOf(layer)
      if (index >= 0) {
        // Closed by a button, not by Back: drop its history entry too.
        layers.splice(index, 1)
        ignorePops++
        window.history.back()
      }
    }
  }, [open])
}
