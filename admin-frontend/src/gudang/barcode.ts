/**
 * Barcode bars for printing labels. EAN-13 for a 13-digit code with a valid check digit,
 * Code 128 (set B) for everything else. Returns module widths: bars[i] is the width of the
 * i-th stripe, starting with a black bar.
 */

const EAN_L = ['0001101', '0011001', '0010011', '0111101', '0100011', '0110001', '0101111', '0111011', '0110111', '0001011']
const EAN_PARITY = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL']

function invert(bits: string) {
  return bits.replace(/./g, (bit) => (bit === '0' ? '1' : '0'))
}

export function ean13CheckDigit(first12: string) {
  let total = 0
  for (let index = 0; index < 12; index += 1) {
    total += Number(first12[index]) * (index % 2 === 0 ? 1 : 3)
  }
  return String((10 - (total % 10)) % 10)
}

export function isEan13(code: string) {
  return /^\d{13}$/.test(code) && ean13CheckDigit(code.slice(0, 12)) === code[12]
}

function ean13Bits(code: string) {
  const parity = EAN_PARITY[Number(code[0])]
  let bits = '101'
  for (let index = 1; index <= 6; index += 1) {
    const left = EAN_L[Number(code[index])]
    bits += parity[index - 1] === 'L' ? left : invert(left).split('').reverse().join('')
  }
  bits += '01010'
  for (let index = 7; index <= 12; index += 1) {
    bits += invert(EAN_L[Number(code[index])])
  }
  return bits + '101'
}

// Code 128 patterns as bar/space widths, values 0..106 (106 is STOP, 7 elements).
const C128 = [
  '212222', '222122', '222221', '121223', '121322', '131222', '122213', '122312', '132212', '221213',
  '221312', '231212', '112232', '122132', '122231', '113222', '123122', '123221', '223211', '221132',
  '221231', '213212', '223112', '312131', '311222', '321122', '321221', '312212', '322112', '322211',
  '212123', '212321', '232121', '111323', '131123', '131321', '112313', '132113', '132311', '211313',
  '231113', '231311', '112133', '112331', '132131', '113123', '113321', '133121', '313121', '211331',
  '231131', '213113', '213311', '213131', '311123', '311321', '331121', '312113', '312311', '332111',
  '314111', '221411', '431111', '111224', '111422', '121124', '121421', '141122', '141221', '112214',
  '112412', '122114', '122411', '142112', '142211', '241211', '221114', '413111', '241112', '134111',
  '111242', '121142', '121241', '114212', '124112', '124211', '411212', '421112', '421211', '212141',
  '214121', '412121', '111143', '111341', '131141', '114113', '114311', '411113', '411311', '113141',
  '114131', '311141', '411131', '211412', '211214', '211232', '2331112',
]
const START_B = 104
const STOP = 106

function code128Bits(code: string) {
  const values = [START_B]
  for (const ch of code) {
    const value = ch.charCodeAt(0) - 32
    values.push(value >= 0 && value < 95 ? value : 0)
  }
  let checksum = START_B
  for (let index = 1; index < values.length; index += 1) {
    checksum += values[index] * index
  }
  values.push(checksum % 103, STOP)
  let bits = ''
  for (const value of values) {
    const widths = C128[value]
    for (let index = 0; index < widths.length; index += 1) {
      bits += (index % 2 === 0 ? '1' : '0').repeat(Number(widths[index]))
    }
  }
  return bits
}

/** The bars of ``code`` as a string of 1 (black) and 0 (white) modules, with the symbology used. */
export function barcodeBits(code: string): { bits: string; kind: 'EAN-13' | 'Code 128' } {
  if (isEan13(code)) {
    return { bits: ean13Bits(code), kind: 'EAN-13' }
  }
  return { bits: code128Bits(code), kind: 'Code 128' }
}
