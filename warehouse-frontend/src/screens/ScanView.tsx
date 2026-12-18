import { useEffect, useRef, useState } from 'preact/hooks'

import { cameraErrorMessage, cameraProblem, startScanner, type Scanner } from '../scanner.ts'
import { Button, Notice, TopBar } from '../ui.tsx'

/**
 * The camera, full width, with a guide line. Calls ``onCode`` once with the first code read,
 * or with what was typed (a label the camera cannot read; a Bluetooth scanner that types).
 */
export function ScanView(props: { title: string; message?: string; onCode: (code: string) => void; onCancel: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const scannerRef = useRef<Scanner | null>(null)
  const [cameraError, setCameraError] = useState(cameraProblem())
  const [starting, setStarting] = useState(!cameraError)
  const [hasTorch, setHasTorch] = useState(false)
  const [torchOn, setTorchOn] = useState(false)
  const [typed, setTyped] = useState('')
  const onCodeRef = useRef(props.onCode)
  onCodeRef.current = props.onCode

  useEffect(() => {
    if (cameraError || !videoRef.current) {
      return undefined
    }
    let alive = true
    startScanner(videoRef.current, (code) => {
      if (alive) {
        onCodeRef.current(code)
      }
    })
      .then((scanner) => {
        if (!alive) {
          scanner.stop()
          return
        }
        scannerRef.current = scanner
        setHasTorch(scanner.hasTorch)
        setStarting(false)
      })
      .catch((error: unknown) => {
        if (alive) {
          setCameraError(cameraErrorMessage(error))
          setStarting(false)
        }
      })
    return () => {
      alive = false
      if (scannerRef.current) {
        scannerRef.current.stop()
        scannerRef.current = null
      }
    }
  }, [])

  const submitTyped = (event: Event) => {
    event.preventDefault()
    const code = typed.trim()
    if (code) {
      if (scannerRef.current) {
        scannerRef.current.stop()
      }
      props.onCode(code)
    }
  }

  const toggleTorch = async () => {
    if (scannerRef.current && (await scannerRef.current.torch(!torchOn))) {
      setTorchOn(!torchOn)
    }
  }

  return (
    <main class="page page-scan">
      <TopBar title={props.title} onBack={props.onCancel} backLabel="Batal" />
      {props.message ? (
        <div class="pad-x">
          <Notice kind="warn">{props.message}</Notice>
        </div>
      ) : null}
      {cameraError ? (
        <div class="pad-x">
          <Notice kind="error">{cameraError}</Notice>
        </div>
      ) : (
        <div class="viewfinder">
          <video ref={videoRef} class="viewfinder-video" muted playsInline />
          <div class="viewfinder-band" />
          <div class="viewfinder-line" />
          {starting ? <p class="viewfinder-hint">Membuka kamera…</p> : <p class="viewfinder-hint">Arahkan garis merah ke barcode</p>}
        </div>
      )}
      <div class="pad">
        {hasTorch ? (
          <Button onClick={toggleTorch}>{torchOn ? 'Matikan senter' : 'Nyalakan senter'}</Button>
        ) : null}
        <form class="typed" onSubmit={submitTyped}>
          <label class="field">
            <span class="field-label">Atau ketik angka barcode di label</span>
            <input
              class="input mono"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              autoCapitalize="characters"
              value={typed}
              onInput={(event) => setTyped((event.currentTarget as HTMLInputElement).value)}
            />
          </label>
          <Button type="submit" disabled={!typed.trim()}>
            Cari
          </Button>
        </form>
        <Button kind="plain" onClick={props.onCancel}>
          Batal
        </Button>
      </div>
    </main>
  )
}
