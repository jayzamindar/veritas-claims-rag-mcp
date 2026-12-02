"""Click CLI runner for Veritas Claims RAG & MCP Adjudication Engine."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import click
import uvicorn

from veritas_claims_rag_mcp import __version__
from veritas_claims_rag_mcp.config import get_settings
from veritas_claims_rag_mcp.guardrails.quarantine import GuardrailEngine
from veritas_claims_rag_mcp.heuristics.engine import HeuristicsEngine
from veritas_claims_rag_mcp.ledger.store import AuditLedgerStore
from veritas_claims_rag_mcp.mcp.server_sse import create_app
from veritas_claims_rag_mcp.mcp.server_stdio import run_stdio_server
from veritas_claims_rag_mcp.models.claims import ClaimIntake
from veritas_claims_rag_mcp.rag.ingestor import PolicyIngestor
from veritas_claims_rag_mcp.rag.pii_redactor import redact_claim_intake
from veritas_claims_rag_mcp.rag.retriever import HybridRetriever


@click.group(invoke_without_command=True)
@click.version_option(version=__version__, prog_name="veritas-claims-rag-mcp")
@click.pass_context
def cli(ctx: click.Context) -> None:
    """Veritas Claims RAG & MCP Adjudication Engine CLI."""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@cli.command("adjudicate")
@click.option(
    "--claim-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="Path to JSON ClaimIntake file.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Evaluate claim without persisting to the SQLite audit ledger.",
)
def adjudicate_cmd(claim_file: Path, dry_run: bool) -> None:
    """Adjudicate a claim JSON payload using deterministic heuristics and guardrails."""
    raw_json = claim_file.read_text(encoding="utf-8")
    claim = redact_claim_intake(ClaimIntake.model_validate_json(raw_json))
    decision = HeuristicsEngine().evaluate(claim)
    plan = GuardrailEngine().enforce_decision(claim, decision)

    if not dry_run:
        settings = get_settings()
        store = AuditLedgerStore(
            db_path=settings.DB_PATH,
            audit_log_dir=settings.AUDIT_LOG_DIR,
            signing_secret=settings.PLAN_SIGNING_SECRET or "local-dev-ephemeral-secret",
            filelock_timeout_sec=settings.FILELOCK_TIMEOUT_SEC,
        )
        plan = store.record_plan(plan, engine_used="tertiary")

    click.echo(json.dumps(plan.model_dump(mode="json"), indent=2, ensure_ascii=False))


@cli.command("ingest")
@click.option(
    "--policy-file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="Path to UTF-8 Markdown/text or PDF policy file.",
)
@click.option(
    "--section",
    default="policy",
    show_default=True,
    help="Policy section label.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Chunk and validate policy without writing to SQLite FTS5.",
)
def ingest_cmd(policy_file: Path, section: str, dry_run: bool) -> None:
    """Ingest a policy document into bounded chunks (< 4,000 tokens/batch)."""
    ingestor = PolicyIngestor()
    batches = ingestor.ingest_file(policy_file, section=section)
    chunks = [chunk for batch in batches for chunk in batch]

    if not dry_run and chunks:
        settings = get_settings()
        retriever = HybridRetriever(db_path=settings.DB_PATH)
        try:
            retriever.index_chunks(chunks)
        finally:
            retriever.close()

    click.echo(
        json.dumps(
            {
                "policy_file": str(policy_file),
                "batches": len(batches),
                "chunks": len(chunks),
                "dry_run": dry_run,
            },
            ensure_ascii=False,
        )
    )


@cli.command("run-mcp")
@click.option(
    "--transport",
    type=click.Choice(["stdio", "sse"], case_sensitive=False),
    default="stdio",
    show_default=True,
    help="MCP transport mode.",
)
@click.option(
    "--port",
    type=int,
    default=None,
    help="Port for SSE HTTP server (defaults to Settings.PORT).",
)
def run_mcp_cmd(transport: str, port: int | None) -> None:
    """Run the Veritas Claims MCP server over stdio or SSE."""
    settings = get_settings()
    if transport.lower() == "stdio":
        raise SystemExit(run_stdio_server(max_payload_bytes=settings.MAX_PAYLOAD_SIZE_BYTES))
    app = create_app(settings)
    uvicorn.run(app, host="127.0.0.1", port=port or settings.PORT)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the Veritas Claims RAG MCP CLI entrypoint."""
    args = list(argv) if argv is not None else None
    if args is not None and "--version" in args:
        click.echo(f"veritas-claims-rag-mcp {__version__}")
        raise SystemExit(0)
    try:
        cli.main(args=args, prog_name="veritas-claims-rag-mcp", standalone_mode=False)
        return 0
    except click.exceptions.Exit as exc:
        raise SystemExit(exc.exit_code) from exc


if __name__ == "__main__":
    raise SystemExit(main())
