#!/usr/bin/env bash
# Start the local B2B app against backend/db.sqlite3.
#
# Usage:
#   ./dev.sh           migrate, load sample masters, then start the servers
#   ./dev.sh --reset   replace the sample ids, then start the servers
#   ./dev.sh --no-seed start the servers without loading sample masters
#
# For documents in every state (POs, orders, work orders, Delivery Edits, Opname),
# run ./seed-test.py first (it always rebuilds backend/db.sqlite3), then ./dev.sh.
#
# The admin UI is http://127.0.0.1:5140, the warehouse app (phones) http://127.0.0.1:5141.
# The API is http://127.0.0.1:8040. Ports 5138/5139 are left for the Docker app (MySQL).
#
# If HRD is not reachable on 127.0.0.1:8028, this starts a local sign-in
# stand-in. Any password works for an id in B2B_LOGIN_ALLOWLIST.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${ROOT}"

API_PORT=8040
UI_PORT=5140
WAREHOUSE_UI_PORT=5141
export HRD_PORT=8029
reset=0
seed=1
pids=()

usage() {
    sed -n '2,16p' "$0"
}

for arg in "$@"; do
    case "${arg}" in
        --reset) reset=1 ;;
        --no-seed) seed=0 ;;
        -h|--help) usage; exit 0 ;;
        *)
            echo "Unknown option: ${arg}" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [ "${reset}" -eq 1 ] && [ "${seed}" -eq 0 ]; then
    echo "--reset loads sample data, so it cannot be combined with --no-seed." >&2
    exit 2
fi

cleanup() {
    local pid
    for pid in "${pids[@]:-}"; do
        kill "${pid}" 2>/dev/null || true
    done
    for pid in "${pids[@]:-}"; do
        wait "${pid}" 2>/dev/null || true
    done
}
trap cleanup EXIT INT TERM

port_busy() {
    ss -ltn | awk '{print $4}' | grep -Eq "(^|[.:])${1}$"
}

env_file_value() {
    local key="$1"
    if [ ! -f docker/.env ]; then
        return 0
    fi
    grep -E "^${key}=" docker/.env | head -n 1 | cut -d= -f2- | tr -d '"' || true
}

for port in "${API_PORT}" "${UI_PORT}" "${WAREHOUSE_UI_PORT}"; do
    if port_busy "${port}"; then
        echo "Port ${port} is already in use. Stop that process and run ./dev.sh again." >&2
        exit 1
    fi
done

allowlist="$(env_file_value B2B_LOGIN_ALLOWLIST)"
if [ -z "${allowlist}" ]; then
    allowlist="0000003"
fi

# Keep this process on SQLite even if the shell inherited Docker database settings.
unset API_KEY DB_ENGINE DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD || true
export B2B_LOGIN_ALLOWLIST="${allowlist}"
export CSRF_TRUSTED_ORIGINS="http://127.0.0.1:${UI_PORT},http://localhost:${UI_PORT},http://127.0.0.1:${WAREHOUSE_UI_PORT},http://localhost:${WAREHOUSE_UI_PORT}"

echo "==> Database migrations"
(cd backend && python3 manage.py migrate --noinput)

if [ "${seed}" -eq 1 ]; then
    echo "==> Sample master data"
    seed_args=()
    if [ "${reset}" -eq 1 ]; then
        seed_args+=(--reset)
    fi
    (cd backend && python3 manage.py seed_test_data "${seed_args[@]}")
fi

hrd_code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 http://127.0.0.1:8028/api/portal/me/ || true)"
use_stand_in=0
if [ "${hrd_code}" = "000" ]; then
    use_stand_in=1
fi

if [ "${use_stand_in}" -eq 1 ]; then
    if port_busy "${HRD_PORT}"; then
        echo "Port ${HRD_PORT} is already in use, and HRD is not reachable on port 8028." >&2
        exit 1
    fi
    echo "==> Local sign-in stand-in on port ${HRD_PORT}"
    python3 -u - <<'PY' &
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from datetime import date

# Real names from the sibling hrd-system database (read only), so the stand-in shows
# the same names HRD would. Falls back to a few sample names without that file.
HRD_DB = os.environ.get('HRD_STAND_IN_DB', '../hrd-system/backend/db.sqlite3')
SAMPLE = {
    '0000003': ('Local Tester', True), '0000011': ('Picker Gudang', True), '0000012': ('Admin Gudang', True),
    '0000013': ('Admin Penjualan', True), '0000014': ('Mantan Karyawan', False),
}


def hrd_people(ids=None):
    """{karyawan_id: (nama, aktif)} from hrd-system's SQLite, or the samples."""
    try:
        con = sqlite3.connect(f'file:{HRD_DB}?mode=ro', uri=True)
        try:
            columns = {row[1] for row in con.execute('PRAGMA table_info(karyawan_karyawan)')}
            keluar = 'tanggal_keluar' if 'tanggal_keluar' in columns else 'NULL'
            sql = f'SELECT karyawan_id, nama, {keluar} FROM karyawan_karyawan'
            rows = con.execute(sql).fetchall()
        finally:
            con.close()
        today = date.today().isoformat()
        people = {pk: (nama, keluar is None or keluar >= today) for pk, nama, keluar in rows}
    except sqlite3.Error:
        people = dict(SAMPLE)
    if ids is not None:
        return {pk: people[pk] for pk in ids if pk in people}
    return {pk: row for pk, row in people.items() if row[1]}


def karyawan_for(karyawan_id):
    nama = hrd_people([karyawan_id]).get(karyawan_id, ('Local Tester', True))[0]
    return {'karyawan_id': karyawan_id, 'nama': nama, 'level': 3, 'must_change_password': False}


# One token per karyawan, so the admin and the warehouse app (or two browsers) can be signed in
# as different people at once: me() answers for the token it is given.
sessions = {}


def sign_in(karyawan_id):
    token = 'local-dev-' + karyawan_id
    sessions[token] = karyawan_for(karyawan_id)
    return token, sessions[token]


def from_token(headers):
    token = (headers.get('Authorization') or '').replace('Token ', '', 1).strip()
    return token, sessions.get(token)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.rstrip('/').endswith('portal/me'):
            _, karyawan = from_token(self.headers)
            if karyawan is None:
                self._send(401, {'detail': 'Invalid token.'})
                return
            self._send(200, karyawan)
            return
        if '/system/karyawan' in self.path:
            # Stands in for HRD /api/system/karyawan/ (System Controls, Tugas Opname).
            query = self.path.split('?ids=', 1)
            people = hrd_people(query[1].split(',') if len(query) == 2 else None)
            self._send(200, {'karyawan': [
                {'karyawan_id': pk, 'nama': nama, 'aktif': aktif} for pk, (nama, aktif) in sorted(people.items())
            ]})
            return
        self._send(404, {'detail': 'not found'})

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length) if length else b'{}'
        body = json.loads(raw.decode() or '{}')
        path = self.path.rstrip('/')
        if path.endswith('portal/login'):
            token, karyawan = sign_in(str(body.get('karyawan_id') or '0000003'))
            self._send(200, {'token': token, 'must_change_password': False, 'karyawan': karyawan})
            return
        if path.endswith('portal/change-password'):
            token, karyawan = from_token(self.headers)
            if karyawan is None:
                self._send(401, {'detail': 'Invalid token.'})
                return
            karyawan['must_change_password'] = False
            self._send(200, {'token': token, 'karyawan': karyawan})
            return
        self._send(404, {'detail': 'not found'})

    def _send(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        return


ThreadingHTTPServer(('127.0.0.1', int(os.environ['HRD_PORT'])), Handler).serve_forever()
PY
    pids+=("$!")
    ready=0
    for _ in $(seq 1 25); do
        if port_busy "${HRD_PORT}"; then
            ready=1
            break
        fi
        sleep 0.2
    done
    if [ "${ready}" -ne 1 ]; then
        echo "The local sign-in stand-in did not start on port ${HRD_PORT}." >&2
        exit 1
    fi
    export HRD_API_URL="http://127.0.0.1:${HRD_PORT}/api"
    export HRD_API_KEY=""
    export HRD_SYSTEM_KEY="local-dev-system-key"
else
    echo "==> Using HRD at http://127.0.0.1:8028/api"
    export HRD_API_URL="http://127.0.0.1:8028/api"
    export HRD_API_KEY="$(env_file_value HRD_API_KEY)"
    # Employee names: docker/.env, else the sibling hrd-system Docker key, else hrd dev/dev.sh's default.
    system_key="$(env_file_value HRD_SYSTEM_KEY)"
    if [ -z "${system_key}" ] && [ -f ../hrd-system/docker/.env ]; then
        system_key="$(grep -E '^SYSTEM_API_KEY=' ../hrd-system/docker/.env | head -n 1 | cut -d= -f2- | tr -d '"' || true)"
    fi
    export HRD_SYSTEM_KEY="${system_key:-local-dev-system-key}"
fi

if [ ! -d admin-frontend/node_modules ]; then
    echo "==> Installing admin frontend packages"
    npm install --prefix admin-frontend
fi
if [ ! -d warehouse-frontend/node_modules ]; then
    echo "==> Installing warehouse app packages"
    npm install --prefix warehouse-frontend
fi

echo "==> API on http://127.0.0.1:${API_PORT}"
(
    cd backend
    python3 manage.py runserver "127.0.0.1:${API_PORT}" --noreload
) &
django_pid="$!"
pids+=("${django_pid}")

ready=0
for _ in $(seq 1 50); do
    if curl -sf -o /dev/null "http://127.0.0.1:${API_PORT}/api/health/"; then
        ready=1
        break
    fi
    if ! kill -0 "${django_pid}" 2>/dev/null; then
        echo "The API process exited before it could serve requests." >&2
        exit 1
    fi
    sleep 0.2
done
if [ "${ready}" -ne 1 ]; then
    echo "The API did not become ready on port ${API_PORT}." >&2
    exit 1
fi

(
    cd warehouse-frontend
    VITE_API_PROXY="http://127.0.0.1:${API_PORT}" npx vite --host 127.0.0.1 --port "${WAREHOUSE_UI_PORT}" --strictPort --clearScreen false --logLevel warn
) &
pids+=("$!")

login_id="${allowlist%%,*}"
echo
echo "Admin UI: http://127.0.0.1:${UI_PORT}"
# localhost, not 127.0.0.1: its own cookies, so the warehouse app can be signed in as another
# person than the admin UI in the same browser.
echo "Warehouse app: http://localhost:${WAREHOUSE_UI_PORT} (phone-sized; after ./seed-test.py sign in as 0000011 or 0000012)"
echo "Sign in as ${login_id}."
if [ "${use_stand_in}" -eq 1 ]; then
    echo "HRD is not running, so any password is accepted for an allowlisted id."
else
    echo "Use that employee's HRD password."
fi
echo "Press Ctrl+C to stop the local servers."
echo

cd admin-frontend
VITE_API_PROXY="http://127.0.0.1:${API_PORT}" npx vite --host 127.0.0.1 --port "${UI_PORT}" --strictPort
