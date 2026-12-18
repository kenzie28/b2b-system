import { render } from 'preact'

import { App } from './App.tsx'
import './style.css'

const root = document.getElementById('app')
if (root) {
  root.innerHTML = ''
  render(<App />, root)
}
