import type { MouseEvent } from 'react'

/** Table `onRow` props that make the whole row open something.
 *  Clicks on links, buttons and inputs inside the row keep their own action.
 *  Ctrl/Cmd-click opens a path in a new tab. */
export function rowClick<T>(open: (row: T, event: MouseEvent) => void) {
  return (row: T) => ({
    className: 'clickable-row',
    onClick: (event: MouseEvent) => {
      const target = event.target as HTMLElement
      if (target.closest('a, button, input, textarea, .ant-select, .ant-checkbox-wrapper, .ant-table-selection-column')) {
        return
      }
      if (window.getSelection()?.toString()) {
        return // the user was selecting text to copy
      }
      open(row, event)
    },
  })
}

export function rowLink<T>(navigate: (to: string) => void, to: (row: T) => string) {
  return rowClick<T>((row, event) => {
    if (event.ctrlKey || event.metaKey) {
      window.open(to(row), '_blank')
    } else {
      navigate(to(row))
    }
  })
}
