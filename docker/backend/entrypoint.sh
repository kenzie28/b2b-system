#!/bin/bash
set -e

cd /app/backend

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-b2b_system.settings}"
export PYTHONUNBUFFERED=1

echo "==> Waiting for MySQL at ${DB_HOST:-mysql}:${DB_PORT:-3306}..."
python <<'PY'
import os
import sys
import time

import pymysql

host = os.environ.get("DB_HOST", "mysql")
port = int(os.environ.get("DB_PORT", "3306"))
user = os.environ.get("DB_USER", "admin")
password = os.environ.get("DB_PASSWORD", "")
name = os.environ.get("DB_NAME", "b2b_system")

for attempt in range(60):
    try:
        conn = pymysql.connect(
            host=host, port=port, user=user, password=password, database=name
        )
        conn.close()
        print("MySQL is ready.")
        break
    except Exception as exc:
        print(f"MySQL not ready yet ({exc}); retrying ({attempt + 1}/60)...")
        time.sleep(2)
else:
    sys.exit("MySQL did not become ready in time.")
PY

if [ "${CONTAINER_ROLE:-web}" != "web" ]; then
    echo "==> Waiting for Redis at ${REDIS_HOST:-redis}:${REDIS_PORT:-6379}..."
    python <<'PY'
import os
import socket
import sys
import time

host = os.environ.get("REDIS_HOST", "redis")
port = int(os.environ.get("REDIS_PORT", "6379"))

for attempt in range(60):
    try:
        with socket.create_connection((host, port), timeout=2):
            print("Redis is ready.")
            break
    except OSError as exc:
        print(f"Redis not ready yet ({exc}); retrying ({attempt + 1}/60)...")
        time.sleep(2)
else:
    sys.exit("Redis did not become ready in time.")
PY
fi

if [ "${CONTAINER_ROLE:-web}" = "web" ]; then
    echo "==> Applying migrations..."
    python manage.py migrate --noinput

    echo "==> Collecting static files..."
    python manage.py collectstatic --noinput
fi

if [ "$#" -eq 0 ]; then
    set -- gunicorn b2b_system.wsgi:application \
        --bind 0.0.0.0:8000 \
        --workers 3 \
        --timeout 120 \
        --access-logfile - \
        --error-logfile -
fi

echo "==> Starting: $*"
exec "$@"
