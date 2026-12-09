#!/usr/bin/env bash
# Convert Markdown to Roboto PDFs in the repository root.
#
#   ./md-to-pdf.sh
#   ./md-to-pdf.sh docs/domain-model.md
#
# Arguments are forwarded to scripts/md-to-pdf.mjs. With no files, every
# docs/*.md file is converted.

set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  if [[ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]]; then
    # shellcheck disable=SC1091
    . "${NVM_DIR:-$HOME/.nvm}/nvm.sh"
  fi
fi

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "node and npm are required" >&2
  exit 1
fi

npm install --prefix "$root/scripts" --no-fund --no-audit
exec node "$root/scripts/md-to-pdf.mjs" "$@"
