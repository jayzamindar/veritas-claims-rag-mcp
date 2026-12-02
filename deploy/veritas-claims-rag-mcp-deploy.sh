#!/usr/bin/env bash
# ==============================================================================
# Veritas Claims RAG MCP — Turnkey Standard Enterprise Cloud Deployment Script
# Targets: AWS (EC2 / ECS), Azure (VM / AKS), Kubernetes / Docker Compose Prod
# Security: Non-root sentinel (UID 10001), read-only rootfs, 2048MB RAM cap
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${REPO_ROOT}/docker-compose.prod.yml"

DRY_RUN=false
VALIDATE_ONLY=false
BUILD_IMAGE=true
DETACH=true

usage() {
  cat <<'EOF'
Usage: veritas-claims-rag-mcp-deploy.sh [OPTIONS]

Options:
  --dry-run       Print resolved deployment steps without executing Docker commands
  --validate      Validate compose configuration and required secrets, then exit
  --no-build      Skip image build and use existing tagged image
  --foreground    Run Docker Compose in foreground (omit -d)
  -h, --help      Show this help message

Required Environment Variables (Fail-Closed in Production):
  PLAN_SIGNING_SECRET
  VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET
  MCP_API_KEY
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --validate)
      VALIDATE_ONLY=true
      shift
      ;;
    --no-build)
      BUILD_IMAGE=false
      shift
      ;;
    --foreground)
      DETACH=false
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

log_info() {
  printf '[INFO] %s\n' "$1"
}

log_error() {
  printf '[ERROR] %s\n' "$1" >&2
}

require_nonempty_secret() {
  local var_name="$1"
  local var_val="${!var_name:-}"
  if [[ -z "${var_val}" ]]; then
    log_error "Fail-closed: required secret '${var_name}' is unset or empty."
    return 1
  fi
}

if [[ ! -f "${COMPOSE_FILE}" ]]; then
  log_error "Missing production compose file: ${COMPOSE_FILE}"
  exit 1
fi

log_info "Verifying fail-closed production secrets..."
missing_secret=0
for secret_var in PLAN_SIGNING_SECRET VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET MCP_API_KEY; do
  if ! require_nonempty_secret "${secret_var}"; then
    missing_secret=1
  fi
done

if [[ "${missing_secret}" -ne 0 ]]; then
  log_error "Aborting deployment: export all required secrets before running."
  exit 1
fi

log_info "Ensuring persistent host directories exist for UID 10001 (sentinel)..."
if [[ "${DRY_RUN}" == "true" ]]; then
  log_info "[DRY-RUN] mkdir -p \"${REPO_ROOT}/data\" \"${REPO_ROOT}/audit_logs\""
else
  mkdir -p "${REPO_ROOT}/data" "${REPO_ROOT}/audit_logs"
fi

if ! command -v docker >/dev/null 2>&1; then
  if [[ "${DRY_RUN}" == "true" ]]; then
    log_info "[DRY-RUN] docker CLI not found; skipping live docker compose invocation."
    log_info "[DRY-RUN] Would run: docker compose -f ${COMPOSE_FILE} config --quiet"
    log_info "[DRY-RUN] Would run: docker compose -f ${COMPOSE_FILE} up -d --build"
    exit 0
  fi
  log_error "docker CLI is required for live deployment."
  exit 1
fi

log_info "Validating docker-compose.prod.yml..."
if [[ "${DRY_RUN}" == "true" ]]; then
  log_info "[DRY-RUN] docker compose -f ${COMPOSE_FILE} config --quiet"
else
  docker compose -f "${COMPOSE_FILE}" config --quiet
fi

if [[ "${VALIDATE_ONLY}" == "true" ]]; then
  log_info "Validation passed (--validate). Exiting without starting containers."
  exit 0
fi

compose_args=(-f "${COMPOSE_FILE}" up)
if [[ "${DETACH}" == "true" ]]; then
  compose_args+=(-d)
fi
if [[ "${BUILD_IMAGE}" == "true" ]]; then
  compose_args+=(--build)
fi

if [[ "${DRY_RUN}" == "true" ]]; then
  log_info "[DRY-RUN] docker compose ${compose_args[*]}"
  exit 0
fi

log_info "Deploying veritas-claims-rag-mcp production stack (2048MB RAM cap, read-only rootfs)..."
docker compose "${compose_args[@]}"

log_info "Waiting for container health probe on http://127.0.0.1:${HOST_PORT:-8080}/health..."
for attempt in $(seq 1 12); do
  if curl -fsS "http://127.0.0.1:${HOST_PORT:-8080}/health" >/dev/null 2>&1; then
    log_info "Health check passed on attempt ${attempt}."
    exit 0
  fi
  sleep 2
done

log_error "Service failed to pass /health probe within 24 seconds."
docker compose -f "${COMPOSE_FILE}" logs --tail=50
exit 1
