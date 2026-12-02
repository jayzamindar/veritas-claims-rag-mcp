"""Multi-model resilience: backoff, FinOps circuit breakers, RAM watchdog, and cascade."""

from __future__ import annotations

import asyncio
import ctypes
import logging
import os
import secrets
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict

from veritas_claims_rag_mcp.config import Settings
from veritas_claims_rag_mcp.heuristics.engine import HeuristicsEngine
from veritas_claims_rag_mcp.models.adjudication import AdjudicationDecision
from veritas_claims_rag_mcp.models.claims import ClaimIntake

if TYPE_CHECKING:
    from veritas_claims_rag_mcp.reasoner.client import GeminiReasonerClient
    from veritas_claims_rag_mcp.reasoner.openrouter import OpenRouterFallbackClient

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 503})
RAM_WATCHDOG_MB: float = 1750.0
DEFAULT_INPUT_RATE_PER_1M_USD: float = 0.30
DEFAULT_OUTPUT_RATE_PER_1M_USD: float = 2.50

_SYS_RANDOM = secrets.SystemRandom()


class CircuitBreakerTrippedError(RuntimeError):
    """Raised when session token budget or daily USD cost ceiling is exceeded."""


class MemoryWatchdogError(MemoryError):
    """Raised when active process RSS approaches the 2048MB container ceiling (>= 1750MB)."""


class _ProcessMemoryCounters(ctypes.Structure):
    """Windows PROCESS_MEMORY_COUNTERS structure for GetProcessMemoryInfo."""

    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("PageFaultCount", ctypes.c_uint32),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_process_memory_mb() -> float:
    """Return current process RSS memory in MiB without requiring external psutil."""
    if sys.platform.startswith("win"):
        try:
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            counters = _ProcessMemoryCounters()
            counters.cb = ctypes.sizeof(_ProcessMemoryCounters)
            ok = ctypes.windll.psapi.GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb
            )
            if ok:
                return float(counters.WorkingSetSize) / (1024.0 * 1024.0)
        except Exception:
            return 0.0
    status_path = Path("/proc/self/status")
    if status_path.exists():
        try:
            for line in status_path.read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return float(parts[1]) / 1024.0
        except Exception:
            return 0.0
    _ = os.getpid()
    return 0.0


def check_ram_watchdog(
    threshold_mb: float = RAM_WATCHDOG_MB,
    memory_mb_provider: Callable[[], float] | None = None,
) -> float:
    """Verify process memory is below threshold_mb; raise MemoryWatchdogError on breach."""
    provider = memory_mb_provider or get_process_memory_mb
    current_mb = provider()
    if current_mb >= threshold_mb:
        raise MemoryWatchdogError(
            f"RAM watchdog triggered: {current_mb:.1f}MB >= {threshold_mb:.1f}MB ceiling."
        )
    return current_mb


class CostCircuitBreaker:
    """Tracks session token consumption and daily API spend against FinOps ceilings."""

    def __init__(
        self,
        max_session_tokens: int = 500_000,
        daily_cost_limit_usd: float = 10.00,
        input_rate_per_1m_usd: float = DEFAULT_INPUT_RATE_PER_1M_USD,
        output_rate_per_1m_usd: float = DEFAULT_OUTPUT_RATE_PER_1M_USD,
    ) -> None:
        self.max_session_tokens = max_session_tokens
        self.daily_cost_limit_usd = daily_cost_limit_usd
        self.input_rate_per_1m_usd = input_rate_per_1m_usd
        self.output_rate_per_1m_usd = output_rate_per_1m_usd
        self.session_tokens_used: int = 0
        self.daily_cost_usd: float = 0.0

    def check_budget(self) -> None:
        """Raise CircuitBreakerTrippedError if token or USD budget is exhausted."""
        if self.session_tokens_used >= self.max_session_tokens:
            raise CircuitBreakerTrippedError(
                f"Session token budget exhausted: {self.session_tokens_used} "
                f">= {self.max_session_tokens}."
            )
        if self.daily_cost_usd >= self.daily_cost_limit_usd:
            raise CircuitBreakerTrippedError(
                f"Daily API cost limit reached: ${self.daily_cost_usd:.4f} "
                f">= ${self.daily_cost_limit_usd:.2f}."
            )

    def record_usage(self, input_tokens: int, output_tokens: int) -> float:
        """Record token usage and return incremental USD cost."""
        safe_in = max(0, input_tokens)
        safe_out = max(0, output_tokens)
        self.session_tokens_used += safe_in + safe_out
        cost = (safe_in / 1_000_000.0) * self.input_rate_per_1m_usd + (
            safe_out / 1_000_000.0
        ) * self.output_rate_per_1m_usd
        self.daily_cost_usd += cost
        return cost


async def retry_with_backoff[T](
    operation: Callable[[], Awaitable[T]],
    *,
    max_attempts: int = 3,
    base_delay_sec: float = 1.0,
    max_delay_sec: float = 8.0,
    retryable_status_codes: frozenset[int] = RETRYABLE_STATUS_CODES,
    sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """Retry async HTTP operations on 429/503 with exponential backoff and full jitter."""
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return await operation()
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            status_code = exc.response.status_code
            if status_code not in retryable_status_codes or attempt >= max_attempts - 1:
                raise
            cap = min(max_delay_sec, base_delay_sec * (2**attempt))
            delay = _SYS_RANDOM.uniform(0.0, cap)
            logger.warning(
                "Transient HTTP %s on attempt %d/%d; retrying in %.3fs.",
                status_code,
                attempt + 1,
                max_attempts,
                delay,
            )
            await sleep_fn(delay)
    if last_exc is not None:  # pragma: no cover
        raise last_exc
    raise RuntimeError("retry_with_backoff exhausted.")  # pragma: no cover


class ReasonerTrace(BaseModel):
    """Structured trace of which reasoning tier produced the final decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    engine_used: Literal["primary_gemini", "secondary_openrouter", "tertiary_heuristics"]
    fallback_reasons: tuple[str, ...] = ()
    decision: AdjudicationDecision


class ResilientReasoner:
    """Total-exception-cascade orchestrator: Primary Gemini -> Secondary OpenRouter -> Tertiary."""

    def __init__(
        self,
        settings: Settings,
        primary_client: GeminiReasonerClient,
        secondary_client: OpenRouterFallbackClient,
        heuristics_engine: HeuristicsEngine | None = None,
        circuit_breaker: CostCircuitBreaker | None = None,
        memory_mb_provider: Callable[[], float] | None = None,
        ram_threshold_mb: float = RAM_WATCHDOG_MB,
    ) -> None:
        self._settings = settings
        self._primary = primary_client
        self._secondary = secondary_client
        self._heuristics = heuristics_engine or HeuristicsEngine()
        self.circuit_breaker = circuit_breaker or CostCircuitBreaker(
            max_session_tokens=settings.MAX_SESSION_TOKEN_BUDGET,
            daily_cost_limit_usd=settings.DAILY_API_COST_LIMIT_USD,
        )
        self._memory_mb_provider = memory_mb_provider
        self._ram_threshold_mb = ram_threshold_mb

    async def adjudicate_with_trace(
        self,
        claim: ClaimIntake,
        primary_transport: httpx.AsyncBaseTransport | None = None,
        secondary_transport: httpx.AsyncBaseTransport | None = None,
    ) -> ReasonerTrace:
        """Execute 3-tier fallback cascade with circuit breakers and RAM watchdog."""
        fallback_reasons: list[str] = []
        evidence_texts = [ev.redacted_text for ev in claim.evidence]

        try:
            self.circuit_breaker.check_budget()
            check_ram_watchdog(self._ram_threshold_mb, self._memory_mb_provider)
        except (CircuitBreakerTrippedError, MemoryWatchdogError) as exc:
            reason = f"preflight_guard:{type(exc).__name__}: {exc}"
            logger.warning("Frontier LLM bypassed (%s); routing to Tertiary heuristics.", reason)
            fallback_reasons.append(reason)
            return ReasonerTrace(
                engine_used="tertiary_heuristics",
                fallback_reasons=tuple(fallback_reasons),
                decision=self._heuristics.evaluate(claim),
            )

        try:
            decision = await self._primary.adjudicate(
                claim.claim_id,
                claim.incident_description,
                evidence_texts,
                transport=primary_transport,
            )
            self._record_client_usage(
                self._primary, claim.incident_description, evidence_texts, decision
            )
            return ReasonerTrace(
                engine_used="primary_gemini",
                fallback_reasons=(),
                decision=decision,
            )
        except Exception as exc:
            reason = f"primary_failed:{type(exc).__name__}: {exc}"
            logger.warning("Primary Gemini failed (%s); cascading to Secondary.", reason)
            fallback_reasons.append(reason)

        try:
            self.circuit_breaker.check_budget()
            check_ram_watchdog(self._ram_threshold_mb, self._memory_mb_provider)
            decision = await self._secondary.adjudicate(
                claim.claim_id,
                claim.incident_description,
                evidence_texts,
                transport=secondary_transport,
            )
            self._record_client_usage(
                self._secondary, claim.incident_description, evidence_texts, decision
            )
            return ReasonerTrace(
                engine_used="secondary_openrouter",
                fallback_reasons=tuple(fallback_reasons),
                decision=decision,
            )
        except Exception as exc:
            reason = f"secondary_failed:{type(exc).__name__}: {exc}"
            logger.warning("Secondary OpenRouter failed (%s); cascading to Tertiary.", reason)
            fallback_reasons.append(reason)

        return ReasonerTrace(
            engine_used="tertiary_heuristics",
            fallback_reasons=tuple(fallback_reasons),
            decision=self._heuristics.evaluate(claim),
        )

    async def adjudicate(
        self,
        claim: ClaimIntake,
        primary_transport: httpx.AsyncBaseTransport | None = None,
        secondary_transport: httpx.AsyncBaseTransport | None = None,
    ) -> AdjudicationDecision:
        """Execute 3-tier fallback cascade and return the AdjudicationDecision."""
        trace = await self.adjudicate_with_trace(
            claim,
            primary_transport=primary_transport,
            secondary_transport=secondary_transport,
        )
        return trace.decision

    def _record_client_usage(
        self,
        client: Any,
        incident_description: str,
        evidence_texts: list[str],
        decision: AdjudicationDecision,
    ) -> None:
        usage = getattr(client, "last_usage", None)
        if isinstance(usage, tuple) and len(usage) == 2:
            self.circuit_breaker.record_usage(int(usage[0]), int(usage[1]))
            return
        est_in = (len(incident_description) + sum(len(t) for t in evidence_texts)) // 4
        est_out = len(decision.model_dump_json()) // 4
        self.circuit_breaker.record_usage(est_in, est_out)
