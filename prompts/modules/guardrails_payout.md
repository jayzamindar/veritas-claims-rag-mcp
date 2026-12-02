# Guardrails, Payout & MCP Runbooks Module

1. `GuardrailEngine` unconditionally overwrites `execution_payload` (`payout_calculation`, `adjudication_notice`, `pii_redaction_summary`, `clause_citations`, `rollback`).
2. `APPROVE_STANDARD_PAYOUT` is permitted ONLY when `net_payout_usd <= 2500.00`, `citation_confidence >= 0.90`, `policy_active == True`, and `missing_docs == False`.
3. Any invalid `ActionType` or missing rollback for Risk Score >= 3 triggers fail-closed `QUARANTINE_CLAIM` (Risk Score 5, QUARANTINE `#4a0007`).
4. MCP Runbooks (`veritas://` resources and `/sse` / `stdio` tools) enforce timing-safe `MCP_API_KEY` verification and 10MB streaming body caps.
