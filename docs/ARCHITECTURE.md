# System Architecture (`docs/ARCHITECTURE.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)
**Version:** `1.0.0`
**Status:** Approved Baseline (Phase 0.5)

---

## 0. High-Level System Context (C4 Container View)

```mermaid
flowchart LR
    Client["MCP Client / CLI / Gateway"] -->|"stdio JSON-RPC 2.0 or HTTPS /v1/sse (<=10MB, Auth)"| Transport["MCP Transport Layer (server_stdio / server_sse)"]
    Transport -->|"NFKC + PII Redaction"| RAG["Hybrid RAG Retriever (SQLite FTS5 + numpy cosine)"]
    RAG -->|"Top Clauses (<4k tokens)"| Reasoner["3-Tier Reasoner (Gemini -> OpenRouter -> Rules)"]
    Reasoner -->|"Structured Proposal"| Guardrail["GuardrailEngine (Enum, Payout Math, Quarantine, HMAC)"]
    Guardrail -->|"filelock Write (asyncio.to_thread)"| Ledger["SQLite WAL Ledger + Daily JSONL"]
    Transport -->|"Lock-Free MVCC Read"| Ledger
```

---

## 1. Claims Adjudication & N-Tier HITL Governance Flow

```mermaid
flowchart TD
    In["Inbound Claim + Policy ID"] --> Norm["NFKC Normalize & PIIRedactor"]
    Norm --> Idem{"Idempotency Hit?"}
    Idem -->|"Yes"| Cached["Return Cached Signed Plan"]
    Idem -->|"No"| Rag["SQLite FTS5 + numpy Retrieval"]
    Rag --> LLM["3-Tier Reasoner Cascade"]
    LLM --> Gate{"ActionType & Risk Score"}
    Gate -->|"Risk 1: Payout <= $2500 & Cite >= 0.90"| Green["GREEN (#1b5e20): APPROVE_STANDARD_PAYOUT"]
    Gate -->|"Risk 2: Missing Docs / Exclusion"| Yellow["YELLOW (#b26a00): REQUEST_DOCS / DENY_EXCLUSION"]
    Gate -->|"Risk 3-4: >$2500 / SIU Fraud"| Red["RED (#c62828): ESCALATE_ADJUSTER / REFER_SIU"]
    Gate -->|"Risk 5: Invalid Enum / Injection / No Rollback"| Quar["QUARANTINE (#4a0007): QUARANTINE_CLAIM"]
    Green --> Seal["Deterministic Overwrite + HMAC-SHA256 Seal"]
    Yellow --> Seal
    Red --> Seal
    Quar --> Seal

    classDef green fill:#1b5e20,color:#ffffff,stroke:#0d3b12;
    classDef yellow fill:#b26a00,color:#ffffff,stroke:#7a4800;
    classDef red fill:#c62828,color:#ffffff,stroke:#8e0000;
    classDef quarantine fill:#4a0007,color:#ffffff,stroke:#260003;
    class Green green;
    class Yellow yellow;
    class Red red;
    class Quar quarantine;
```

---

## 2. SQLite WAL MVCC Read-Bypass & Write Isolation

```mermaid
sequenceDiagram
    participant API as FastAPI /v1/sse
    participant Thread as asyncio.to_thread Worker
    participant Lock as filelock.FileLock (10s)
    participant DB as SQLite WAL (veritas_ledger.db)

    API->>DB: READ query (SELECT / veritas://audit/ledger) [No FileLock, MVCC]
    DB-->>API: Consistent Snapshot (Non-Blocking)
    API->>Thread: WRITE mutation (INSERT / wal_checkpoint)
    Thread->>Lock: Acquire per-op FileLock
    Lock->>DB: Execute transaction + commit
    DB-->>Lock: Release FileLock
    Thread-->>API: Ack Signed Plan
```

---

## 3. Subsystem Boundaries

- **`rag/` (`ingestor.py`, `retriever.py`, `pii_redactor.py`):** Bounded `< 4,000` token chunking, `pypdf` + UTF-8 Markdown ingestion, PII masking, SQLite FTS5 + `numpy` cosine retrieval (~50MB RAM).
- **`reasoner/` (`client.py`, `openrouter.py`, `prompt_compiler.py`):** Primary Gemini (`thinkingBudget=2048`, `maxOutputTokens=8192`) -> Secondary OpenRouter -> Tertiary Rules cascade with `<untrusted_telemetry_data>` delimiters.
- **`guardrails/` (`risk_scorer.py`, `quarantine.py`, `payout_calculator.py`, `rollback.py`):** Canonical `ActionType` validation, deterministic payout math, unconditional `execution_payload` overwrite, and HMAC-SHA256 sealing.
- **`ledger/` & `mcp/`:** SQLite WAL + daily JSONL rotation (`50MB`/file, `500MB` cap, `30d` retention), dual-transport `stdio` + `/v1/sse` with `10MB` streaming guard and timing-safe auth.
