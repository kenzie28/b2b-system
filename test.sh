#!/usr/bin/env bash
# Run the B2B checks and load sample master data into the local database.
#
# Usage:
#   ./test.sh            Django tests, admin and warehouse typecheck, then sample data
#   ./test.sh --check    tests and typecheck only
#   ./test.sh --seed     sample data only
#   ./test.sh --reset    same as ./test.sh, replacing any previous sample ids
#
# Sample data is written to the local SQLite database (backend/db.sqlite3),
# which is what `manage.py runserver` uses. The Docker app on port 5138 uses
# MySQL and does not see these rows.
#
# --reset deletes only the sample ids (SUP1, SUP2, OFF1, CUST01, CUST02,
# 0001001-0001003, GDG01, RAK01, RAK02, PCK01, DLV01, OUT01, konsinyasi
# lokasi KNS01, 01, 02), their PIC and lokasi rows, and the sample barang stock rows.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${ROOT}"

mode="all"
reset=0

usage() {
    sed -n '2,16p' "$0"
}

for arg in "$@"; do
    case "${arg}" in
        --check) mode="check" ;;
        --seed) mode="seed" ;;
        --reset) reset=1 ;;
        -h|--help) usage; exit 0 ;;
        *)
            echo "Unknown option: ${arg}" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [ "${mode}" = "check" ] && [ "${reset}" -eq 1 ]; then
    echo "--reset loads sample data, so it cannot be combined with --check." >&2
    exit 2
fi

if [ "${mode}" != "seed" ]; then
    echo "==> Django tests"
    (cd backend && python3 manage.py test core --verbosity=1)
    echo "==> Admin frontend typecheck"
    if [ ! -d admin-frontend/node_modules ]; then
        npm install --prefix admin-frontend
    fi
    (cd admin-frontend && npx tsc -b)
    echo "==> Warehouse app typecheck"
    if [ ! -d warehouse-frontend/node_modules ]; then
        npm install --prefix warehouse-frontend
    fi
    (cd warehouse-frontend && npx tsc -b)
fi

if [ "${mode}" != "check" ]; then
    echo "==> Database migrations"
    (cd backend && python3 manage.py migrate --noinput)
    echo "==> Sample master data"
    seed_args=()
    if [ "${reset}" -eq 1 ]; then
        seed_args+=(--reset)
    fi
    (cd backend && python3 manage.py seed_test_data "${seed_args[@]}")
    echo
    echo "Sample rows are in backend/db.sqlite3."
    echo "Supplier SUP1 and SUP2, inactive OFF1."
    echo "Customer CUST01 (with a PIC and two lokasi) and inactive CUST02."
    echo "Barang 0001001, 0001002, and inactive 0001003."
    echo "Stock lokasi GDG01 (LANTAI), RAK01, RAK02, PCK01, DLV01, OUT01. Konsinyasi lokasi KNS01."
    echo "Online store 01 (SHOPEE) and 02 (TIKTOK)."
    echo
    echo "Browse them with ./dev.sh. Port 5138 is the Docker app and uses a different database."
fi
