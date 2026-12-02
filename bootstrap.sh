#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${1:?Usage: ./bootstrap.sh <project-id> [deploy-target] [orchestrator]}"
DEPLOY_TARGET="${2:-standard-cloud}"
ORCHESTRATOR="${3:-orchestrated}"
RETROFIT_FLAG="${4:-}"

echo "=== Bootstrapping Enterprise AI Project: ${PROJECT_ID} ==="

ARGS=(
  "init_project.py"
  "--project-id" "${PROJECT_ID}"
  "--target-dir" "."
  "--deploy-target" "${DEPLOY_TARGET}"
  "--orchestrator" "${ORCHESTRATOR}"
  "--force"
  "--scaffold-dirs"
  "--domain-brief"
  "--git-init"
)
if [[ "${RETROFIT_FLAG}" == "--retrofit" ]]; then
  ARGS+=("--retrofit")
fi

python3 "${ARGS[@]}"

if [[ ! -d ".venv" ]]; then
  echo "[+] Creating Python virtual environment (.venv)..."
  python3 -m venv .venv
fi

echo "[+] Upgrading pip and installing baseline quality/dev tools..."
.venv/bin/python -m pip install --upgrade pip --quiet
if [[ -f "pyproject.toml" ]]; then
  .venv/bin/python -m pip install -e ".[dev]" --quiet
else
  .venv/bin/python -m pip install ruff mypy pytest pytest-asyncio pytest-cov pytest-timeout pre-commit --quiet
fi

if [[ -d ".git" && -f ".pre-commit-config.yaml" && -x ".venv/bin/pre-commit" ]]; then
  echo "[+] Installing local pre-commit hooks (.pre-commit-config.yaml)..."
  .venv/bin/pre-commit install
fi

if [[ "${RETROFIT_FLAG}" != "--retrofit" ]]; then
  rm -f \
    init_project.py \
    QUICKSTART_INSTRUCTIONS.md \
    INTERVIEW.md \
    README_TEMPLATE.md \
    CHEATSHEET_TEMPLATE.md \
    bootstrap.ps1
  rm -f "$0"
  echo "[+] Cleaned up template bootstrap files. Workspace is ready for Phase -1!"
fi

echo "[+] Bootstrap complete!"
if command -v code >/dev/null 2>&1; then
  code .
fi
