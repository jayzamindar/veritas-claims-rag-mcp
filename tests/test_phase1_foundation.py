"""Phase 1 foundation, packaging, and environment hygiene tests."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from veritas_claims_rag_mcp import __version__
from veritas_claims_rag_mcp.cli import main

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_metadata_and_constraints() -> None:
    """Verify Python 3.13+, pytest-timeout, entrypoint, and zero bloat deps."""
    pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    data = tomllib.loads(pyproject_text)

    project = data["project"]
    assert project["name"] == "veritas-claims-rag-mcp"
    assert project["requires-python"] == ">=3.13"
    assert project["scripts"]["veritas-claims-rag-mcp"] == "veritas_claims_rag_mcp.cli:main"

    deps_joined = "\n".join(project["dependencies"]).lower()
    assert "numpy" in deps_joined
    assert "pypdf" in deps_joined
    assert "torch" not in deps_joined
    assert "chromadb" not in deps_joined

    pytest_cfg = data["tool"]["pytest"]["ini_options"]
    assert pytest_cfg["timeout"] == 15
    assert pytest_cfg["timeout_method"] == "thread"


def test_env_example_contains_required_keys() -> None:
    """Verify .env.example documents all required Phase 1.2 environment variables."""
    env_text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    required_keys = [
        "GEMINI_API_KEY",
        "GEMINI_MODEL_NAME",
        "GEMINI_THINKING_BUDGET",
        "MAX_OUTPUT_TOKENS",
        "MAX_PAYLOAD_SIZE_BYTES",
        "MAX_SESSION_TOKEN_BUDGET",
        "DAILY_API_COST_LIMIT_USD",
        "OPENROUTER_API_KEY",
        "MCP_API_KEY",
        "PLAN_SIGNING_SECRET",
        "VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET",
        "ENVIRONMENT",
        "REQUIRE_AUTH",
        "DB_PATH",
        "AUDIT_LOG_DIR",
        "FILELOCK_TIMEOUT_SEC",
        "PORT",
    ]
    for key in required_keys:
        assert f"{key}=" in env_text


def test_cli_main_version_and_default() -> None:
    """Verify CLI entrypoint runs cleanly."""
    assert __version__ == "0.1.0"
    assert main([]) == 0
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
