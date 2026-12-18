#!/bin/bash
# =============================================================================
# Deploy (start) the B2B System Docker Compose stack.
# =============================================================================
# Brings up the stack with restart=always so a terminated container comes back.
# Ensures docker/.env exists and has API_KEY and DJANGO_SECRET_KEY, plus the
# HRD login settings (HRD_API_URL, HRD_API_KEY) and CORS/CSRF origins.
# A blank HRD_API_KEY is copied from ../../hrd-system/docker/.env
# (override with HRD_ENV_FILE=/path/to/hrd-system/docker/.env).
#
# Usage:
#   ./deploy.sh              # start the stack (build images if they are missing)
#   ./deploy.sh --build      # rebuild images, then start
#   ./deploy.sh --down       # stop and remove containers (keeps mysql volume)
#   ./deploy.sh --restart    # restart running containers
#   ./deploy.sh --status     # show container status
#   ./deploy.sh --logs       # follow logs (Ctrl+C to stop)
#   ./deploy.sh --help
#
# Prerequisites: Docker with Compose plugin available.
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

ENV_FILE="${SCRIPT_DIR}/.env"
ENV_EXAMPLE="${SCRIPT_DIR}/.env.example"
COMPOSE_FILE="${SCRIPT_DIR}/docker-compose.yml"
COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-docker-b2b-system}"

DO_BUILD=false
DO_DOWN=false
DO_RESTART=false
DO_STATUS=false
DO_LOGS=false

usage() {
    sed -n '2,21p' "$0" | sed 's/^# \?//'
    exit 0
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --build|-b)
            DO_BUILD=true
            shift
            ;;
        --down|-d)
            DO_DOWN=true
            shift
            ;;
        --restart|-r)
            DO_RESTART=true
            shift
            ;;
        --status|-s)
            DO_STATUS=true
            shift
            ;;
        --logs|-l)
            DO_LOGS=true
            shift
            ;;
        --help|-h)
            usage
            ;;
        -*)
            echo "Unknown option: $1"
            echo "Use --help for usage."
            exit 1
            ;;
        *)
            echo "Error: unexpected argument: $1"
            echo "Use --help for usage."
            exit 1
            ;;
    esac
done

if ! command -v docker &>/dev/null; then
    echo "Error: docker is not installed."
    exit 1
fi

if ! docker info &>/dev/null; then
    echo "Error: Docker daemon is not running."
    exit 1
fi

if ! docker compose version &>/dev/null; then
    echo "Error: Docker Compose plugin is not available."
    echo "Install it or upgrade Docker Desktop / docker-compose-plugin."
    exit 1
fi

compose() {
    docker compose -p "${COMPOSE_PROJECT_NAME}" --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" "$@"
}

# Compose only applies restart policy when it creates or recreates a
# container. Update whatever is already there so a long-running stack picks
# up restart=always without a recreate.
enforce_restart_always() {
    local ids
    ids="$(compose ps -aq)"
    if [ -z "${ids}" ]; then
        echo "WARNING: no containers found to set restart=always."
        return
    fi
    # shellcheck disable=SC2086
    docker update --restart=always ${ids} >/dev/null
    echo "==> Restart policy:"
    # shellcheck disable=SC2086
    docker inspect --format '  {{slice .Name 1}} {{.HostConfig.RestartPolicy.Name}}' ${ids}
}

env_value() {
    local key="$1"
    local default="${2:-}"
    local value=""
    if [ -f "${ENV_FILE}" ]; then
        value="$(grep -E "^${key}=" "${ENV_FILE}" | head -n1 | cut -d'=' -f2-)"
    fi
    echo "${value:-${default}}"
}

print_urls() {
    local backend_port frontend_port warehouse_port
    backend_port="$(env_value BACKEND_PORT 8038)"
    frontend_port="$(env_value FRONTEND_PORT 5138)"
    warehouse_port="$(env_value WAREHOUSE_PORT 5139)"

    echo ""
    echo "=============================================="
    echo "Deploy complete!"
    echo "=============================================="
    echo ""
    echo "Open these URLs from this machine (or use this host's IP/domain):"
    echo "  Admin frontend: http://localhost:${frontend_port}"
    echo "  Warehouse app:  http://localhost:${warehouse_port}"
    echo "  Backend API:   http://localhost:${backend_port}/api/health/"
    echo ""
    echo "The warehouse app scans barcodes with the phone camera, which browsers allow"
    echo "only on HTTPS: serve port ${warehouse_port} through a TLS proxy and add that"
    echo "https:// origin to CSRF_TRUSTED_ORIGINS. Who may sign in: System Controls (0000003)."
    echo ""
    echo "Employee login is checked against hrd-system:"
    echo "  HRD_API_URL:          $(env_value HRD_API_URL)"
    echo "  B2B_LOGIN_ALLOWLIST:  $(env_value B2B_LOGIN_ALLOWLIST '(empty)')"
    echo "  SYSTEM_ADMIN_ID:      $(env_value SYSTEM_ADMIN_ID '0000003 (default)'), adds others on System Controls"
    echo ""
    echo "Browsers call same-origin /api on the admin frontend port;"
    echo "nginx proxies to the backend and injects API_KEY automatically."
    echo ""
    echo "MySQL data volume: b2b-system-db (kept by ./deploy.sh --down)"
    echo "Secrets: docker/.env (API_KEY, DB)"
    echo ""
    echo "Useful commands:"
    echo "  ./deploy.sh --status"
    echo "  ./deploy.sh --logs"
    echo "  ./deploy.sh --down"
    echo "=============================================="
}

if [ "${DO_STATUS}" = true ]; then
    if [ ! -f "${ENV_FILE}" ]; then
        echo "Error: docker/.env not found. Run ./deploy.sh or ./build.sh first."
        exit 1
    fi
    compose ps
    echo ""
    ids="$(compose ps -aq)"
    if [ -n "${ids}" ]; then
        echo "Restart policies:"
        # shellcheck disable=SC2086
        docker inspect --format '  {{slice .Name 1}} {{.HostConfig.RestartPolicy.Name}}' ${ids}
    fi
    exit 0
fi

if [ "${DO_LOGS}" = true ]; then
    if [ ! -f "${ENV_FILE}" ]; then
        echo "Error: docker/.env not found. Run ./deploy.sh or ./build.sh first."
        exit 1
    fi
    compose logs -f
    exit 0
fi

if [ "${DO_DOWN}" = true ]; then
    if [ ! -f "${ENV_FILE}" ]; then
        echo "Error: docker/.env not found. Nothing to stop."
        exit 1
    fi
    echo "==> Stopping B2B System containers..."
    # Stop the restarter first so it cannot start containers down is removing.
    compose stop ensure-running >/dev/null 2>&1 || true
    compose down
    echo "Containers stopped. MySQL data volume was kept."
    exit 0
fi

if [ "${DO_RESTART}" = true ]; then
    if [ ! -f "${ENV_FILE}" ]; then
        echo "Error: docker/.env not found. Run ./deploy.sh or ./build.sh first."
        exit 1
    fi
    echo "==> Restarting B2B System containers..."
    # up starts anything that was exited (restart alone skips those).
    compose up -d --no-build --remove-orphans
    compose restart
    enforce_restart_always
    compose ps
    print_urls
    exit 0
fi

if [ ! -f "${ENV_FILE}" ]; then
    if [ ! -f "${ENV_EXAMPLE}" ]; then
        echo "Error: neither docker/.env nor docker/.env.example found."
        exit 1
    fi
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

ensure_env_var() {
    local key="$1"
    local generated_value="$2"
    local current
    current="$(grep -E "^${key}=" "${ENV_FILE}" | head -n1 | cut -d'=' -f2-)"

    if [ -n "${current}" ]; then
        return
    fi

    set_env_var "${key}" "${generated_value}"
    echo "==> Generated a random value for ${key} in docker/.env"
}

set_env_var() {
    local key="$1"
    local value="$2"
    if grep -qE "^${key}=" "${ENV_FILE}"; then
        sed -i.bak "s|^${key}=.*|${key}=${value}|" "${ENV_FILE}" && rm -f "${ENV_FILE}.bak"
    else
        echo "${key}=${value}" >> "${ENV_FILE}"
    fi
}

# Sets KEY to DEFAULT in .env only if KEY is missing or blank.
ensure_env_default() {
    local key="$1"
    local default_value="$2"
    if [ -n "$(env_value "${key}")" ]; then
        return
    fi
    set_env_var "${key}" "${default_value}"
    echo "==> Set ${key}=${default_value} in docker/.env"
}

ensure_env_var "API_KEY" "$(random_hex)"
ensure_env_var "DJANGO_SECRET_KEY" "$(random_hex)"

ensure_env_default "HRD_API_URL" "http://host.docker.internal:8028/api"
ensure_env_default "HRD_API_TIMEOUT" "10"
ensure_env_default "CORS_ALLOWED_ORIGINS" "http://localhost:5138,http://127.0.0.1:5138,http://localhost:5139,http://127.0.0.1:5139"
ensure_env_default "CSRF_TRUSTED_ORIGINS" "http://localhost:5138,http://127.0.0.1:5138,http://localhost:5139,http://127.0.0.1:5139"
if ! grep -qE "^B2B_LOGIN_ALLOWLIST=" "${ENV_FILE}"; then
    echo "B2B_LOGIN_ALLOWLIST=" >> "${ENV_FILE}"
fi

# HRD_API_KEY must equal hrd-system's API_KEY. Copy it from a sibling checkout
# when it is blank here.
if [ -z "$(env_value HRD_API_KEY)" ]; then
    HRD_ENV_FILE="${HRD_ENV_FILE:-${SCRIPT_DIR}/../../hrd-system/docker/.env}"
    hrd_key=""
    if [ -f "${HRD_ENV_FILE}" ]; then
        hrd_key="$(grep -E '^API_KEY=' "${HRD_ENV_FILE}" | head -n1 | cut -d'=' -f2-)"
    fi
    if [ -z "${hrd_key}" ]; then
        echo "Error: HRD_API_KEY is blank in docker/.env and no API_KEY was found in"
        echo "  ${HRD_ENV_FILE}"
        echo "Set HRD_API_KEY in docker/.env to the API_KEY from hrd-system/docker/.env,"
        echo "or rerun with HRD_ENV_FILE=/path/to/hrd-system/docker/.env ./deploy.sh"
        exit 1
    fi
    set_env_var "HRD_API_KEY" "${hrd_key}"
    echo "==> Copied HRD_API_KEY from ${HRD_ENV_FILE}"
fi

# HRD_SYSTEM_KEY must equal hrd-system's SYSTEM_API_KEY (employee names). Optional:
# without it, names come only from people who have signed in here.
if [ -z "$(env_value HRD_SYSTEM_KEY)" ]; then
    HRD_ENV_FILE="${HRD_ENV_FILE:-${SCRIPT_DIR}/../../hrd-system/docker/.env}"
    hrd_system_key=""
    if [ -f "${HRD_ENV_FILE}" ]; then
        hrd_system_key="$(grep -E '^SYSTEM_API_KEY=' "${HRD_ENV_FILE}" | head -n1 | cut -d'=' -f2-)"
    fi
    if [ -n "${hrd_system_key}" ]; then
        set_env_var "HRD_SYSTEM_KEY" "${hrd_system_key}"
        echo "==> Copied HRD_SYSTEM_KEY from ${HRD_ENV_FILE}"
    else
        echo "NOTE: HRD_SYSTEM_KEY is blank and hrd-system has no SYSTEM_API_KEY yet."
        echo "      Rebuild hrd-system (its build.sh generates one), then rerun this deploy"
        echo "      to show employee names from HRD."
    fi
fi

if [ -z "$(env_value B2B_LOGIN_ALLOWLIST)" ]; then
    echo "NOTE: B2B_LOGIN_ALLOWLIST is empty in docker/.env. Only the system admin"
    echo "      (SYSTEM_ADMIN_ID, default 0000003) can sign in until they add people on System Controls."
fi

if [ "${DO_BUILD}" = true ]; then
    echo "==> Rebuilding images..."
    "${SCRIPT_DIR}/build.sh"
    echo ""
else
    NEED_BUILD=false
    for img in \
        "${COMPOSE_PROJECT_NAME}-backend" \
        "${COMPOSE_PROJECT_NAME}-admin-frontend" \
        "${COMPOSE_PROJECT_NAME}-warehouse-frontend"
    do
        if ! docker image inspect "${img}" &>/dev/null; then
            NEED_BUILD=true
            break
        fi
    done

    if [ "${NEED_BUILD}" = true ]; then
        echo "==> Local images not found; building once via ./build.sh..."
        "${SCRIPT_DIR}/build.sh"
        echo ""
    fi
fi

echo "=============================================="
echo "Deploying B2B System"
echo "=============================================="
echo ""

echo "==> Building images and starting containers..."
compose up -d --build --remove-orphans
enforce_restart_always

frontend_port="$(env_value FRONTEND_PORT 5138)"
echo ""
echo "==> Waiting for http://127.0.0.1:${frontend_port}/healthz"
health_ok=false
api_ok=false
if ! command -v curl &>/dev/null; then
    echo "    WARNING: curl is not installed; skipped HTTP checks."
else
    for _attempt in $(seq 1 60); do
        if curl -fsS "http://127.0.0.1:${frontend_port}/healthz" >/dev/null 2>&1; then
            health_ok=true
            break
        fi
        sleep 2
    done
    if [ "${health_ok}" = true ]; then
        echo "    healthz OK"
    else
        echo "    FAIL: admin-frontend /healthz did not become ready."
        compose logs --tail=80 admin-frontend backend || true
        exit 1
    fi

    echo "==> Smoke-test: GET /api/health/ through the admin-frontend proxy"
    for _attempt in $(seq 1 30); do
        code="$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:${frontend_port}/api/health/" 2>/dev/null || echo '000')"
        if [ "${code}" = "200" ]; then
            api_ok=true
            break
        fi
        sleep 2
    done
    if [ "${api_ok}" = true ]; then
        echo "    OK: proxy reached backend (HTTP 200)."
    else
        echo "    FAIL: /api/health/ returned HTTP ${code:-000}."
        compose logs --tail=80 admin-frontend backend || true
        exit 1
    fi

    warehouse_port="$(env_value WAREHOUSE_PORT 5139)"
    echo "==> Smoke-test: GET /api/health/ through the warehouse app proxy (port ${warehouse_port})"
    warehouse_ok=false
    for _attempt in $(seq 1 30); do
        code="$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:${warehouse_port}/api/health/" 2>/dev/null || echo '000')"
        if [ "${code}" = "200" ]; then
            warehouse_ok=true
            break
        fi
        sleep 2
    done
    if [ "${warehouse_ok}" = true ]; then
        echo "    OK: warehouse app reached backend (HTTP 200)."
    else
        echo "    FAIL: warehouse app /api/health/ returned HTTP ${code:-000}."
        compose logs --tail=80 warehouse-frontend backend || true
        exit 1
    fi
fi

echo "==> Checking the HRD connection used for login ($(env_value HRD_API_URL))"
if compose exec -T backend python manage.py check_hrd; then
    echo "    OK: employee login can reach hrd-system."
else
    echo "    WARNING: the b2b backend cannot use hrd-system, so nobody can sign in."
    echo "             Check HRD_API_URL and HRD_API_KEY in docker/.env and that hrd-system"
    echo "             is running, then run ./deploy.sh --restart."
fi

echo ""
echo "==> Service status:"
compose ps

print_urls
