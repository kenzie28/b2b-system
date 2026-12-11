const ACRONYMS = new Set(['pic', 'dpp', 'ppn', 'po', 'pb', 'pe', 'wo', 'csv', 'npwp', 'msrp'])

/** Display label for a field or menu name: `min_qty_ditunggu` -> `Min Qty Ditunggu`, `default_pic` -> `Default PIC`.
 * Words that already hold a capital (PO, DPP, CSV) are kept as they are. */
export function titleCase(text: string): string {
  return text
    .replace(/_/g, ' ')
    .split(/(\s+|\/)/)
    .map((word) => {
      if (ACRONYMS.has(word)) {
        return word.toUpperCase()
      }
      return /[A-Z]/.test(word) ? word : word.charAt(0).toUpperCase() + word.slice(1)
    })
    .join('')
}
