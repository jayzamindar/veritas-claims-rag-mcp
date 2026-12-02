"""Primary Google Gemini 3.8 Flash High reasoning client."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from veritas_claims_rag_mcp.config import Settings
from veritas_claims_rag_mcp.models.adjudication import AdjudicationDecision
from veritas_claims_rag_mcp.reasoner.prompt_compiler import (
    clean_gemini_schema,
    compile_adjudication_prompt,
)
from veritas_claims_rag_mcp.reasoner.resilience import retry_with_backoff

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiReasonerClient:
    """Async Gemini client with dynamic model ID, thinkingBudget, and 8192 output cap."""

    def __init__(
        self,
        settings: Settings,
        timeout_sec: float = 15.0,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._model_name = settings.GEMINI_MODEL_NAME
        self._api_key = settings.GEMINI_API_KEY
        self._thinking_budget = settings.GEMINI_THINKING_BUDGET
        self._max_output_tokens = min(8192, settings.MAX_OUTPUT_TOKENS)
        self._timeout_sec = timeout_sec
        self._sleep_fn = sleep_fn
        self.last_usage: tuple[int, int] | None = None

    def build_request_payload(
        self,
        claim_id: str,
        incident_description: str,
        evidence_texts: list[str],
    ) -> dict[str, Any]:
        """Construct the Gemini generateContent payload with constrained decoding."""
        prompt = compile_adjudication_prompt(claim_id, incident_description, evidence_texts)
        response_schema = clean_gemini_schema(AdjudicationDecision.model_json_schema())
        return {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": response_schema,
                "maxOutputTokens": self._max_output_tokens,
                "thinkingConfig": {"thinkingBudget": self._thinking_budget},
            },
        }

    async def adjudicate(
        self,
        claim_id: str,
        incident_description: str,
        evidence_texts: list[str],
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> AdjudicationDecision:
        """Call Gemini generateContent and parse structured AdjudicationDecision."""
        if not self._api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")

        url = f"{GEMINI_API_BASE}/{self._model_name}:generateContent"
        payload = self.build_request_payload(claim_id, incident_description, evidence_texts)

        async with httpx.AsyncClient(timeout=self._timeout_sec, transport=transport) as client:

            async def _post_once() -> dict[str, Any]:
                response = await client.post(
                    url,
                    headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                    json=payload,
                )
                response.raise_for_status()
                result: dict[str, Any] = response.json()
                return result

            data = await retry_with_backoff(_post_once, sleep_fn=self._sleep_fn)

        usage_meta = data.get("usageMetadata", {})
        if isinstance(usage_meta, dict) and (
            "promptTokenCount" in usage_meta or "candidatesTokenCount" in usage_meta
        ):
            self.last_usage = (
                int(usage_meta.get("promptTokenCount", 0)),
                int(usage_meta.get("candidatesTokenCount", 0)),
            )
        else:
            self.last_usage = None

        candidates = data.get("candidates", [])
        if not candidates:
            raise ValueError("Gemini response contained no candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        if not text:
            raise ValueError("Gemini response text was empty.")
        parsed = json.loads(text)
        return AdjudicationDecision.model_validate(parsed)
