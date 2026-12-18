#!/bin/bash
# =============================================================================
# Build the Docker images for the B2B System:
#   backend (also used by celery and celery-beat), admin-frontend and warehouse-frontend
# =============================================================================
# Usage: ./build.sh
#
# On first run this creates docker/.env (from .env.example) and generates
# random values for API_KEY and DJANGO_SECRET_KEY if they are left blank.
# nginx injects API_KEY when proxying /api, so the key is not baked into
# the admin frontend bundle. It still has to exist before compose interpolates
# the admin-frontend service environment.
#
# After building, start the stack with:
#   ./deploy.sh
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

ENV_FILE="${SCRIPT_DIR}/.env"
ENV_EXAMPLE="${SCRIPT_DIR}/.env.example"
COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-docker-b2b-system}"

if [ ! -f "${ENV_FILE}" ]; then
    echo "==> Creating docker/.env from .env.example..."
    cp "${ENV_EXAMPLE}" "${ENV_FILE}"
fi

random_hex() {
    if command -v openssl &>/dev/null; then
        openssl rand -hex 32
    else
        head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'
    fi
}

# Sets KEY to VALUE in .env only if KEY is missing or blank.
ensure_env_var() {
    local key="$1"
    local generated_value="$2"
    local current
    current="$(grep -E "^${key}=" "${ENV_FILE}" | head -n1 | cut -d'=' -f2-)"

    if [ -n "${current}" ]; then
        return
    fi

    if grep -qE "^${key}=" "${ENV_FILE}"; then
        sed -i.bak "s|^${key}=.*|${key}=${generated_value}|" "${ENV_FILE}" && rm -f "${ENV_FILE}.bak"
    else
        echo "${key}=${generated_value}" >> "${ENV_FILE}"
    fi
    echo "==> Generated a random value for ${key} in docker/.env"
}

ensure_env_var "API_KEY" "$(random_hex)"
ensure_env_var "DJANGO_SECRET_KEY" "$(random_hex)"

echo ""
echo "==> Building Docker images..."
docker compose -p "${COMPOSE_PROJECT_NAME}" --env-file "${ENV_FILE}" -f "${SCRIPT_DIR}/docker-compose.yml" build

echo ""
echo "=============================================="
echo "Build complete!"
echo "=============================================="
echo ""
echo "Start the stack with:"
echo "  ./deploy.sh"
echo ""
BACKEND_PORT="$(grep -E '^BACKEND_PORT=' "${ENV_FILE}" | cut -d'=' -f2-)"
FRONTEND_PORT="$(grep -E '^FRONTEND_PORT=' "${ENV_FILE}" | cut -d'=' -f2-)"
WAREHOUSE_PORT="$(grep -E '^WAREHOUSE_PORT=' "${ENV_FILE}" | cut -d'=' -f2-)"
echo "  Admin frontend: http://localhost:${FRONTEND_PORT:-5138}"
echo "  Warehouse app:  http://localhost:${WAREHOUSE_PORT:-5139} (phones; the camera needs HTTPS)"
echo "  Backend API:  http://localhost:${BACKEND_PORT:-8038}/api/"
echo ""
echo "The admin frontend uses same-origin /api; nginx injects API_KEY from docker/.env."
echo "=============================================="
