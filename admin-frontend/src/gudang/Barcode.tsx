import { barcodeBits } from './barcode.ts'

/** An SVG barcode. ``module`` is the width of one bar module in px. */
export default function Barcode({ code, height = 50, module = 2 }: { code: string; height?: number; module?: number }) {
  if (!code) {
    return null
  }
  const { bits } = barcodeBits(code)
  const quiet = 10
  const width = (bits.length + quiet * 2) * module
  const bars: { x: number; w: number }[] = []
  let start = -1
  for (let index = 0; index <= bits.length; index += 1) {
    if (bits[index] === '1' && start < 0) {
      start = index
    } else if (bits[index] !== '1' && start >= 0) {
      bars.push({ x: (start + quiet) * module, w: (index - start) * module })
      start = -1
    }
  }
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={code}>
      <rect x={0} y={0} width={width} height={height} fill="#fff" />
      {bars.map((bar) => (
        <rect key={bar.x} x={bar.x} y={0} width={bar.w} height={height} fill="#000" />
      ))}
    </svg>
  )
}
