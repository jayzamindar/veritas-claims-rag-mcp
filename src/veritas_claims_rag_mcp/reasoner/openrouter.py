"""Secondary OpenRouter/OpenAI-compatible fallback reasoning client."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from veritas_claims_rag_mcp.config import Settings
from veritas_claims_rag_mcp.models.adjudication import AdjudicationDecision
from veritas_claims_rag_mcp.reasoner.prompt_compiler import compile_adjudication_prompt
from veritas_claims_rag_mcp.reasoner.resilience import retry_with_backoff

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def strip_reasoning_wrappers(raw_text: str) -> str:
    """Strip <think>...</think> blocks and markdown code fences before JSON parsing."""
    without_think = _THINK_BLOCK_RE.sub("", raw_text).strip()
    return _CODE_FENCE_RE.sub("", without_think).strip()


class OpenRouterFallbackClient:
    """Secondary fallback client targeting OpenRouter/OpenAI-compatible chat completions."""

    def __init__(
        self,
        settings: Settings,
        timeout_sec: float = 15.0,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._api_key = settings.OPENROUTER_API_KEY
        self._model_name = settings.OPENROUTER_MODEL_NAME
        self._max_tokens = min(8192, settings.MAX_OUTPUT_TOKENS)
        self._timeout_sec = timeout_sec
        self._sleep_fn = sleep_fn
        self.last_usage: tuple[int, int] | None = None

    def build_request_payload(
        self,
        claim_id: str,
        incident_description: str,
        evidence_texts: list[str],
    ) -> dict[str, Any]:
        """Construct OpenAI-compatible chat completion payload."""
        prompt = compile_adjudication_prompt(claim_id, incident_description, evidence_texts)
        return {
            "model": self._model_name,
            "max_tokens": self._max_tokens,
            "messages": [
                {
                    "role": "system",
                    "content": "Return strictly valid JSON matching AdjudicationDecision.",
                },
                {"role": "user", "content": prompt},
            ],
        }

    async def adjudicate(
        self,
        claim_id: str,
        incident_description: str,
        evidence_texts: list[str],
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> AdjudicationDecision:
        """Call OpenRouter and validate AdjudicationDecision after stripping wrappers."""
        if not self._api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured.")

        payload = self.build_request_payload(claim_id, incident_description, evidence_texts)
        async with httpx.AsyncClient(timeout=self._timeout_sec, transport=transport) as client:

            async def _post_once() -> dict[str, Any]:
                response = await client.post(
                    OPENROUTER_CHAT_URL,
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
                result: dict[str, Any] = response.json()
                return result

            data = await retry_with_backoff(_post_once, sleep_fn=self._sleep_fn)

        usage_meta = data.get("usage", {})
        if isinstance(usage_meta, dict) and (
            "prompt_tokens" in usage_meta or "completion_tokens" in usage_meta
        ):
            self.last_usage = (
                int(usage_meta.get("prompt_tokens", 0)),
                int(usage_meta.get("completion_tokens", 0)),
            )
        else:
            self.last_usage = None

        choices = data.get("choices", [])
        if not choices:
            raise ValueError("OpenRouter response contained no choices.")
        raw_content = str(choices[0].get("message", {}).get("content", ""))
        cleaned = strip_reasoning_wrappers(raw_content)
        if not cleaned:
            raise ValueError("OpenRouter response content was empty after sanitization.")
        return AdjudicationDecision.model_validate(json.loads(cleaned))
