// Barcode scanning with the phone camera (owner, 2026-12-17: always the phone camera).
//
// The phone's own BarcodeDetector is used when it has one (recent Chrome on Android): fast and
// nothing to download. Otherwise ZXing (zxing.ts) is downloaded the first time the camera opens
// and reads a narrow band across the middle of the picture, a few times a second, so an old
// phone stays responsive. The camera only opens on HTTPS (or localhost).

export interface Scanner {
  stop(): void
  /** Turn the flash on or off; false when the phone cannot. */
  torch(on: boolean): Promise<boolean>
  hasTorch: boolean
}

interface DetectedBarcode {
  rawValue: string
}

interface BarcodeDetectorLike {
  detect(source: HTMLVideoElement): Promise<DetectedBarcode[]>
}

interface BarcodeDetectorClass {
  new (options: { formats: string[] }): BarcodeDetectorLike
  getSupportedFormats(): Promise<string[]>
}

const FORMATS = ['ean_13', 'code_128']
// Band of the picture that is decoded by ZXing, as a share of the video: the guide line sits in its middle.
const BAND_HEIGHT = 0.3
const BAND_WIDTH = 640
const ZXING_EVERY_MS = 220
const NATIVE_EVERY_MS = 120

/** Why the camera cannot open on this phone or page, or '' when it can. */
export function cameraProblem(): string {
  if (!window.isSecureContext) {
    return 'Kamera hanya bisa dipakai lewat alamat https://. Ketik kodenya di bawah, atau minta admin memasang HTTPS.'
  }
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function') {
    return 'Browser HP ini tidak bisa membuka kamera. Ketik kodenya di bawah.'
  }
  return ''
}

/** A readable message for a camera that failed to open. */
export function cameraErrorMessage(error: unknown): string {
  const name = error && typeof error === 'object' && 'name' in error ? String((error as { name: unknown }).name) : ''
  if (name === 'NotAllowedError' || name === 'SecurityError') {
    return 'Izin kamera ditolak. Buka pengaturan browser, izinkan kamera untuk situs ini, lalu coba lagi.'
  }
  if (name === 'NotFoundError' || name === 'OverconstrainedError') {
    return 'Kamera tidak ditemukan di HP ini.'
  }
  if (name === 'NotReadableError') {
    return 'Kamera sedang dipakai aplikasi lain. Tutup aplikasi itu lalu coba lagi.'
  }
  return 'Kamera tidak bisa dibuka. Ketik kodenya di bawah.'
}

async function nativeDetector(): Promise<BarcodeDetectorLike | null> {
  const Detector = (window as unknown as { BarcodeDetector?: BarcodeDetectorClass }).BarcodeDetector
  if (!Detector) {
    return null
  }
  try {
    const supported = await Detector.getSupportedFormats()
    const formats = FORMATS.filter((format) => supported.indexOf(format) >= 0)
    return formats.length === FORMATS.length ? new Detector({ formats: formats }) : null
  } catch {
    return null
  }
}

/** A function that reads one frame of the video into a code ('' for none). */
async function frameReader(video: HTMLVideoElement): Promise<{ read: () => Promise<string>; every: number }> {
  const native = await nativeDetector()
  if (native) {
    return {
      every: NATIVE_EVERY_MS,
      read: async () => {
        const found = await native.detect(video)
        return found.length ? found[0].rawValue : ''
      },
    }
  }
  const zxing = await import('./zxing.ts')
  const canvas = document.createElement('canvas')
  const context = canvas.getContext('2d')
  if (!context) {
    throw new Error('canvas')
  }
  return {
    every: ZXING_EVERY_MS,
    read: async () => {
      const videoWidth = video.videoWidth
      const videoHeight = video.videoHeight
      if (!videoWidth || !videoHeight) {
        return ''
      }
      const bandHeight = Math.round(videoHeight * BAND_HEIGHT)
      const width = Math.min(BAND_WIDTH, videoWidth)
      const height = Math.max(1, Math.round((bandHeight * width) / videoWidth))
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width
        canvas.height = height
      }
      context.drawImage(video, 0, Math.round((videoHeight - bandHeight) / 2), videoWidth, bandHeight, 0, 0, width, height)
      const rgba = context.getImageData(0, 0, width, height).data
      const grey = new Uint8ClampedArray(width * height)
      for (let i = 0, j = 0; j < grey.length; i += 4, j++) {
        grey[j] = (rgba[i] + rgba[i + 1] * 2 + rgba[i + 2]) >> 2
      }
      return zxing.decodeGrey(grey, width, height)
    },
  }
}

/**
 * Open the back camera in ``video`` and call ``onCode`` once with the first code read. ZXing
 * must read the same code twice in a row, so a blurred frame cannot give a wrong code.
 */
export async function startScanner(video: HTMLVideoElement, onCode: (code: string) => void): Promise<Scanner> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
  })
  let stopped = false
  let timer = 0
  const track = stream.getVideoTracks()[0]

  const stop = () => {
    stopped = true
    window.clearTimeout(timer)
    stream.getTracks().forEach((each) => each.stop())
    video.srcObject = null
  }

  try {
    video.setAttribute('playsinline', 'true')
    video.muted = true
    video.srcObject = stream
    await video.play()
  } catch (error) {
    stop()
    throw error
  }

  let reader: { read: () => Promise<string>; every: number }
  try {
    reader = await frameReader(video)
  } catch (error) {
    stop()
    throw error
  }

  const native = reader.every === NATIVE_EVERY_MS
  let previous = ''
  const tick = async () => {
    if (stopped) {
      return
    }
    let code = ''
    try {
      code = (await reader.read()).trim()
    } catch {
      code = ''
    }
    if (stopped) {
      return
    }
    if (code && (native || code === previous)) {
      if (navigator.vibrate) {
        navigator.vibrate(80)
      }
      stop()
      onCode(code)
      return
    }
    previous = code
    timer = window.setTimeout(tick, reader.every)
  }
  timer = window.setTimeout(tick, reader.every)

  const capabilities = track && typeof track.getCapabilities === 'function' ? track.getCapabilities() : {}
  const hasTorch = !!(capabilities as { torch?: boolean }).torch
  return {
    stop: stop,
    hasTorch: hasTorch,
    torch: async (on: boolean) => {
      if (!hasTorch || stopped) {
        return false
      }
      try {
        await track.applyConstraints({ advanced: [{ torch: on } as MediaTrackConstraintSet] })
        return true
      } catch {
        return false
      }
    },
  }
}
