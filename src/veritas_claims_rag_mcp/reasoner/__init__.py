"""AI reasoning clients, prompt/schema sanitization, and multi-model resilience."""

from __future__ import annotations

from veritas_claims_rag_mcp.reasoner.client import GeminiReasonerClient
from veritas_claims_rag_mcp.reasoner.openrouter import (
    OpenRouterFallbackClient,
    strip_reasoning_wrappers,
)
from veritas_claims_rag_mcp.reasoner.prompt_compiler import (
    ALLOWED_GEMINI_FIELDS,
    MAX_PROMPT_BYTES,
    MAX_PROMPT_LINES,
    clean_gemini_schema,
    compact_evidence_context,
    compile_adjudication_prompt,
    load_prompt_file,
    wrap_untrusted_telemetry,
)
from veritas_claims_rag_mcp.reasoner.resilience import (
    RAM_WATCHDOG_MB,
    RETRYABLE_STATUS_CODES,
    CircuitBreakerTrippedError,
    CostCircuitBreaker,
    MemoryWatchdogError,
    ReasonerTrace,
    ResilientReasoner,
    check_ram_watchdog,
    get_process_memory_mb,
    retry_with_backoff,
)

__all__ = [
    "ALLOWED_GEMINI_FIELDS",
    "MAX_PROMPT_BYTES",
    "MAX_PROMPT_LINES",
    "RAM_WATCHDOG_MB",
    "RETRYABLE_STATUS_CODES",
    "CircuitBreakerTrippedError",
    "CostCircuitBreaker",
    "GeminiReasonerClient",
    "MemoryWatchdogError",
    "OpenRouterFallbackClient",
    "ReasonerTrace",
    "ResilientReasoner",
    "check_ram_watchdog",
    "clean_gemini_schema",
    "compact_evidence_context",
    "compile_adjudication_prompt",
    "get_process_memory_mb",
    "load_prompt_file",
    "retry_with_backoff",
    "strip_reasoning_wrappers",
    "wrap_untrusted_telemetry",
]
