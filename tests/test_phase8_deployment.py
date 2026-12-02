"""Phase 8 deployment artifact & security posture verification tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load YAML file using explicit UTF-8 encoding."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_docker_compose_prod_security_and_persistence() -> None:
    """Verify docker-compose.prod.yml enforces 2048m cap, non-root, and persistent volumes."""
    compose_path = REPO_ROOT / "docker-compose.prod.yml"
    assert compose_path.exists()

    data = _load_yaml(compose_path)
    service = data["services"]["veritas-mcp"]

    assert service["user"] == "10001:10001"
    assert service["read_only"] is True
    assert service["mem_limit"] == "2048m"
    assert "no-new-privileges:true" in service["security_opt"]
    assert "ALL" in service["cap_drop"]
    assert any(v.startswith("/tmp:") for v in service["tmpfs"])  # noqa: S108

    volumes = service["volumes"]
    assert "./data:/app/data:rw" in volumes
    assert "./audit_logs:/app/audit_logs:rw" in volumes

    env = service["environment"]
    assert env["ENVIRONMENT"] == "production"
    assert env["REQUIRE_AUTH"] == "true"
    assert env["DB_PATH"] == "/app/data/veritas_ledger.db"
    assert env["AUDIT_LOG_DIR"] == "/app/audit_logs"

    # Fail-closed required secrets must use parameter expansion, never hardcoded values
    for secret_key in (
        "PLAN_SIGNING_SECRET",
        "VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET",
        "MCP_API_KEY",
    ):
        assert f"${{{secret_key}:?" in str(env[secret_key])


def test_deploy_script_structure_and_dry_run_support() -> None:
    """Verify deploy script enforces fail-closed secrets and dry-run mode."""
    script_path = REPO_ROOT / "deploy" / "veritas-claims-rag-mcp-deploy.sh"
    assert script_path.exists()

    content = script_path.read_text(encoding="utf-8")
    assert "set -euo pipefail" in content
    assert "docker-compose.prod.yml" in content
    assert "--dry-run" in content
    assert "--validate" in content
    for secret_key in (
        "PLAN_SIGNING_SECRET",
        "VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET",
        "MCP_API_KEY",
    ):
        assert secret_key in content


def test_serverless_dockerfile_and_manifest() -> None:
    """Verify Dockerfile.serverless and serverless-container.yaml enforce UID 10001 and 2048Mi."""
    dockerfile_path = REPO_ROOT / "Dockerfile.serverless"
    assert dockerfile_path.exists()
    df_content = dockerfile_path.read_text(encoding="utf-8")
    assert "python:3.13-slim" in df_content
    assert "sentinel" in df_content
    assert "10001" in df_content
    assert "USER 10001:10001" in df_content
    assert "PYTHONUTF8=1" in df_content
    assert 'DB_PATH="/app/data/veritas_ledger.db"' in df_content
    assert 'AUDIT_LOG_DIR="/app/audit_logs"' in df_content
    assert "${PORT:-8080}" in df_content

    manifest_path = REPO_ROOT / "deploy" / "serverless-container.yaml"
    assert manifest_path.exists()
    manifest = _load_yaml(manifest_path)
    assert manifest["kind"] == "Service"

    template = manifest["spec"]["template"]
    assert template["metadata"]["annotations"]["autoscaling.knative.dev/minScale"] == "0"

    container = template["spec"]["containers"][0]
    assert container["resources"]["limits"]["memory"] == "2048Mi"

    sec = container["securityContext"]
    assert sec["runAsNonRoot"] is True
    assert sec["runAsUser"] == 10001
    assert sec["readOnlyRootFilesystem"] is True
    assert sec["allowPrivilegeEscalation"] is False
    assert "ALL" in sec["capabilities"]["drop"]

    mounts = {m["mountPath"] for m in container["volumeMounts"]}
    assert {"/app/data", "/app/audit_logs", "/tmp"}.issubset(mounts)  # noqa: S108

    env_map = {item["name"]: item for item in container["env"]}
    assert env_map["ENVIRONMENT"]["value"] == "production"
    assert env_map["REQUIRE_AUTH"]["value"] == "true"
    for secret_key in (
        "PLAN_SIGNING_SECRET",
        "VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET",
        "MCP_API_KEY",
    ):
        assert env_map[secret_key]["valueFrom"]["secretKeyRef"]["key"] == secret_key


def test_ephemeral_ledger_architecture_guide() -> None:
    """Verify docs/EPHEMERAL_LEDGER_ARCHITECTURE.md covers WAL, ephemeral storage, and quotas."""
    guide_path = REPO_ROOT / "docs" / "EPHEMERAL_LEDGER_ARCHITECTURE.md"
    assert guide_path.exists()
    content = guide_path.read_text(encoding="utf-8")
    assert "PRAGMA journal_mode=WAL;" in content
    assert "PRAGMA wal_checkpoint(TRUNCATE);" in content
    assert "/app/data/veritas_ledger.db" in content
    assert "/app/audit_logs" in content
    assert "AUDIT_LOG_MAX_SIZE_MB=500" in content
    assert 'encoding="utf-8"' in content
