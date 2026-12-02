# Coverage & Exclusion RAG Grounding Module

1. Ground every coverage or exclusion decision in verbatim `ClauseCitation` records retrieved from the SQLite FTS5 + vector hybrid corpus.
2. Verify `citation_confidence >= 0.90` before recommending `APPROVE_STANDARD_PAYOUT`.
3. If an explicit policy exclusion matches the incident facts, recommend `DENY_POLICY_EXCLUSION` (Risk Score 4, RED) with verbatim clause citations.
4. Never fabricate clause IDs or policy section numbers.
