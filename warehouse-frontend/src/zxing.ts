// The barcode decoder for phones without a built-in one. Loaded only the first time the camera
// opens on such a phone (scanner.ts imports it lazily). Only the two formats our labels use:
// EAN-13 and Code 128 (admin-frontend/src/gudang/barcode.ts). Deep imports keep the other
// ZXing readers out of the download.
import BinaryBitmap from '@zxing/library/esm/core/BinaryBitmap'
import GlobalHistogramBinarizer from '@zxing/library/esm/core/common/GlobalHistogramBinarizer'
import RGBLuminanceSource from '@zxing/library/esm/core/RGBLuminanceSource'
import Code128Reader from '@zxing/library/esm/core/oned/Code128Reader'
import EAN13Reader from '@zxing/library/esm/core/oned/EAN13Reader'

const readers = [new EAN13Reader(), new Code128Reader()]

/** The code in a grey image (one byte per pixel), or '' when none is found. */
export function decodeGrey(grey: Uint8ClampedArray, width: number, height: number): string {
  // A 1D barcode is read row by row; the global binarizer is the cheap one, made for 1D on slow phones.
  const bitmap = new BinaryBitmap(new GlobalHistogramBinarizer(new RGBLuminanceSource(grey, width, height)))
  for (let i = 0; i < readers.length; i++) {
    try {
      return readers[i].decode(bitmap).getText()
    } catch {
      // Not this format, or no barcode in this frame.
    }
  }
  return ''
}
