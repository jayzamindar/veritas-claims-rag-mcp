"""Dual-transport MCP protocol servers (stdio JSON-RPC 2.0 and FastAPI SSE)."""

from __future__ import annotations

from veritas_claims_rag_mcp.mcp.server_sse import (
    MaxBodySizeMiddleware,
    SensitiveQueryParamFilter,
    create_app,
)
from veritas_claims_rag_mcp.mcp.server_stdio import (
    MCP_PROTOCOL_VERSION,
    handle_jsonrpc_line,
    run_stdio_server,
)

__all__ = [
    "MCP_PROTOCOL_VERSION",
    "MaxBodySizeMiddleware",
    "SensitiveQueryParamFilter",
    "create_app",
    "handle_jsonrpc_line",
    "run_stdio_server",
]
