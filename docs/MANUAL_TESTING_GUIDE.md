# Veritas Claims RAG & MCP Manual Testing & Live Demo Runbook

> **CI Secret-Scanner Safety Notice:** All API keys and signing secrets in this guide use short synthetic placeholders (`local-demo-key`, `local-demo-secret`). Never commit real credentials or production secrets.

---

## Prerequisites & Environment Setup

Verify the virtual environment and CLI entrypoint (`veritas-claims-rag-mcp`) are installed:

**Windows PowerShell:**
```powershell
.venv\Scripts\Activate.ps1
veritas-claims-rag-mcp --version
```

**POSIX Bash (Linux / macOS):**
```bash
source .venv/bin/activate
veritas-claims-rag-mcp --version
```

---

## 1. Local CLI Dry-Run & Live Audit

### 1a. Clean Happy-Path Claim (`GREEN` Auto-Approval, Net Payout <= \$2,500)

Create a temporary claim fixture `tmp_claim_green.json` (`ClaimIntake` schema):

**Windows PowerShell:**
```powershell
@'
{
  "claim_id": "CLM-DEMO-001",
  "policy": {
    "policy_id": "POL-AUTO-1001",
    "policy_type": "auto",
    "policy_active": true,
    "coverage_limit_usd": 25000.0,
    "deductible_usd": 500.0,
    "coinsurance_pct": 1.0,
    "days_since_policy_inception": 365,
    "exclusions": []
  },
  "claimed_amount_usd": 1200.0,
  "incident_description": "Rear bumper collision in grocery parking lot.",
  "missing_docs": false,
  "missing_doc_types": [],
  "anomaly_indicator_count": 0,
  "duplicate_claim_within_days": null,
  "evidence": [
    {
      "evidence_id": "EV-DEMO-001",
      "document_type": "police_report",
      "redacted_text": "Low-speed rear collision documented at scene.",
      "pii_redacted_count": 0,
      "citations": [
        {
          "clause_id": "AUTO-COL-4.1",
          "section": "Collision Coverage",
          "verbatim_text": "Collision coverage pays actual cash value up to limit minus deductible.",
          "confidence": 0.95
        }
      ]
    }
  ]
}
'@ | Set-Content -Path tmp_claim_green.json -Encoding utf8

# Dry-run (no SQLite/JSONL persistence)
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_green.json --dry-run

# Live audit (persists signed plan to SQLite WAL + audit_logs/audit-YYYY-MM-DD.jsonl)
$env:PLAN_SIGNING_SECRET = "local-demo-secret"
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_green.json
```

**POSIX Bash:**
```bash
cat <<'EOF' > tmp_claim_green.json
{
  "claim_id": "CLM-DEMO-001",
  "policy": {
    "policy_id": "POL-AUTO-1001",
    "policy_type": "auto",
    "policy_active": true,
    "coverage_limit_usd": 25000.0,
    "deductible_usd": 500.0,
    "coinsurance_pct": 1.0,
    "days_since_policy_inception": 365,
    "exclusions": []
  },
  "claimed_amount_usd": 1200.0,
  "incident_description": "Rear bumper collision in grocery parking lot.",
  "missing_docs": false,
  "missing_doc_types": [],
  "anomaly_indicator_count": 0,
  "duplicate_claim_within_days": null,
  "evidence": [
    {
      "evidence_id": "EV-DEMO-001",
      "document_type": "police_report",
      "redacted_text": "Low-speed rear collision documented at scene.",
      "pii_redacted_count": 0,
      "citations": [
        {
          "clause_id": "AUTO-COL-4.1",
          "section": "Collision Coverage",
          "verbatim_text": "Collision coverage pays actual cash value up to limit minus deductible.",
          "confidence": 0.95
        }
      ]
    }
  ]
}
EOF

# Dry-run (no SQLite/JSONL persistence)
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_green.json --dry-run

# Live audit (persists signed plan to SQLite WAL + audit_logs/audit-YYYY-MM-DD.jsonl)
PLAN_SIGNING_SECRET="local-demo-secret" veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_green.json
```

**Expected Response Shape:**
```json
{
  "plan_id": "plan-...",
  "claim_id": "CLM-DEMO-001",
  "action_type": "APPROVE_STANDARD_PAYOUT",
  "risk_score": 1,
  "tier": "GREEN",
  "tier_color": "#1b5e20",
  "quarantined": false,
  "quarantine_reason": null,
  "execution_payload": {
    "payout_calculation": {
      "claimed_amount_usd": 1200.0,
      "coverage_limit_usd": 25000.0,
      "deductible_usd": 500.0,
      "coinsurance_pct": 1.0,
      "net_payout_usd": 700.0
    }
  }
}
```
*(In live mode without `--dry-run`, `plan_digest` and `plan_signature` are populated with non-empty SHA-256 / HMAC-SHA256 hex strings.)*

---

### 1b. High-Risk SIU / Quarantine Fixture (`RED` Referral & PII Redaction)

**Windows PowerShell:**
```powershell
@'
{
  "claim_id": "CLM-DEMO-SIU-002",
  "policy": {
    "policy_id": "POL-AUTO-2002",
    "policy_type": "auto",
    "policy_active": true,
    "coverage_limit_usd": 25000.0,
    "deductible_usd": 500.0,
    "coinsurance_pct": 1.0,
    "days_since_policy_inception": 5,
    "exclusions": []
  },
  "claimed_amount_usd": 9500.0,
  "incident_description": "Total loss reported by SSN 123-45-6789 five days after inception.",
  "missing_docs": false,
  "missing_doc_types": [],
  "anomaly_indicator_count": 2,
  "duplicate_claim_within_days": 10,
  "evidence": []
}
'@ | Set-Content -Path tmp_claim_siu.json -Encoding utf8
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_siu.json --dry-run
```

**POSIX Bash:**
```bash
cat <<'EOF' > tmp_claim_siu.json
{
  "claim_id": "CLM-DEMO-SIU-002",
  "policy": {
    "policy_id": "POL-AUTO-2002",
    "policy_type": "auto",
    "policy_active": true,
    "coverage_limit_usd": 25000.0,
    "deductible_usd": 500.0,
    "coinsurance_pct": 1.0,
    "days_since_policy_inception": 5,
    "exclusions": []
  },
  "claimed_amount_usd": 9500.0,
  "incident_description": "Total loss reported by SSN 123-45-6789 five days after inception.",
  "missing_docs": false,
  "missing_doc_types": [],
  "anomaly_indicator_count": 2,
  "duplicate_claim_within_days": 10,
  "evidence": []
}
EOF
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_siu.json --dry-run
```

**Expected Response:**
- `action_type`: `"REFER_SIU_FRAUD_INVESTIGATION"`
- `risk_score`: `4`
- `tier`: `"RED"` (`#c62828`)
- `pii_redaction_summary.total_redacted`: `>= 1` (SSN `123-45-6789` masked before reasoning/persistence)

---

## 2. Domain Policy / Math Rejection Payload (Deterministic Threshold Escalation)

Claims with `net_payout_usd > 2500.00` or `policy_active: false` are deterministically blocked from `APPROVE_STANDARD_PAYOUT`.

**Windows PowerShell:**
```powershell
@'
{
  "claim_id": "CLM-DEMO-HIGH-003",
  "policy": {
    "policy_id": "POL-HOME-3003",
    "policy_type": "homeowners",
    "policy_active": true,
    "coverage_limit_usd": 100000.0,
    "deductible_usd": 1000.0,
    "coinsurance_pct": 1.0,
    "days_since_policy_inception": 400,
    "exclusions": []
  },
  "claimed_amount_usd": 6000.0,
  "incident_description": "Kitchen pipe burst causing cabinet water damage.",
  "missing_docs": false,
  "missing_doc_types": [],
  "anomaly_indicator_count": 0,
  "duplicate_claim_within_days": null,
  "evidence": [
    {
      "evidence_id": "EV-DEMO-003",
      "document_type": "adjuster_report",
      "redacted_text": "Verified sudden plumbing discharge.",
      "pii_redacted_count": 0,
      "citations": [
        {
          "clause_id": "HOME-PLUMB-3.1",
          "section": "Water Damage",
          "verbatim_text": "Covers sudden and accidental discharge from plumbing.",
          "confidence": 0.94
        }
      ]
    }
  ]
}
'@ | Set-Content -Path tmp_claim_high.json -Encoding utf8
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_high.json --dry-run
```

**POSIX Bash:**
```bash
cat <<'EOF' > tmp_claim_high.json
{
  "claim_id": "CLM-DEMO-HIGH-003",
  "policy": {
    "policy_id": "POL-HOME-3003",
    "policy_type": "homeowners",
    "policy_active": true,
    "coverage_limit_usd": 100000.0,
    "deductible_usd": 1000.0,
    "coinsurance_pct": 1.0,
    "days_since_policy_inception": 400,
    "exclusions": []
  },
  "claimed_amount_usd": 6000.0,
  "incident_description": "Kitchen pipe burst causing cabinet water damage.",
  "missing_docs": false,
  "missing_doc_types": [],
  "anomaly_indicator_count": 0,
  "duplicate_claim_within_days": null,
  "evidence": [
    {
      "evidence_id": "EV-DEMO-003",
      "document_type": "adjuster_report",
      "redacted_text": "Verified sudden plumbing discharge.",
      "pii_redacted_count": 0,
      "citations": [
        {
          "clause_id": "HOME-PLUMB-3.1",
          "section": "Water Damage",
          "verbatim_text": "Covers sudden and accidental discharge from plumbing.",
          "confidence": 0.94
        }
      ]
    }
  ]
}
EOF
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_high.json --dry-run
```

**Expected Response:**
- `net_payout_usd`: `5000.0` (`(6000 - 1000) * 1.0`)
- `action_type`: `"ESCALATE_ADJUSTER_REVIEW"` (`risk_score: 3`, `tier: "RED"`, `quarantined: false`) — auto-approval is rejected because `5000.0 > 2500.00`.

---

## 3. End-to-End Live Pipeline Walkthrough (Start Service → Ingest → Retrieve/Audit → Verify SQLite WAL)

### Step 1: Ingest a Policy Document into SQLite FTS5

**Windows PowerShell:**
```powershell
@"
# Auto Collision Policy

## Section 4.1 Collision Coverage
Collision coverage pays actual cash value up to the coverage limit minus the policy deductible.
"@ | Set-Content -Path tmp_auto_policy.md -Encoding utf8

veritas-claims-rag-mcp ingest --policy-file tmp_auto_policy.md --section auto_collision
```

**POSIX Bash:**
```bash
cat <<'EOF' > tmp_auto_policy.md
# Auto Collision Policy

## Section 4.1 Collision Coverage
Collision coverage pays actual cash value up to the coverage limit minus the policy deductible.
EOF

veritas-claims-rag-mcp ingest --policy-file tmp_auto_policy.md --section auto_collision
```

**Expected Output:**
`{"policy_file": "tmp_auto_policy.md", "batches": 1, "chunks": 1, "dry_run": false}`

### Step 2: Start the Authenticated MCP SSE Server

*(Use `ENVIRONMENT=development` + `REQUIRE_AUTH=true` with synthetic `local-demo-*` placeholders; in `ENVIRONMENT=production`, `Settings` fails closed unless non-default secrets `>= 12` chars are provided.)*

**Windows PowerShell:**
```powershell
$env:ENVIRONMENT = "development"
$env:REQUIRE_AUTH = "true"
$env:MCP_API_KEY = "local-demo-key"
$env:PLAN_SIGNING_SECRET = "local-demo-secret"
$env:VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET = "local-demo-secret"
veritas-claims-rag-mcp run-mcp --transport sse --port 8080
```

**POSIX Bash:**
```bash
ENVIRONMENT=development \
REQUIRE_AUTH=true \
MCP_API_KEY=local-demo-key \
PLAN_SIGNING_SECRET=local-demo-secret \
VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET=local-demo-secret \
veritas-claims-rag-mcp run-mcp --transport sse --port 8080
```

### Step 3: Retrieve Citations & Adjudicate via `/v1/messages`

**Windows PowerShell:**
```powershell
$headers = @{
  "Authorization" = "Bearer local-demo-key"
  "Content-Type"  = "application/json"
}

# 3a. Hybrid RAG search_policy_corpus
$searchBody = '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_policy_corpus","arguments":{"query":"collision deductible","top_k":3}}}'
Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/messages" -Method Post -Headers $headers -Body $searchBody

# 3b. Adjudicate claim via MCP tool (persists to SQLite WAL + JSONL)
$claimJson = Get-Content tmp_claim_green.json -Raw
$adjBody = "{`"jsonrpc`":`"2.0`",`"id`":2,`"method`":`"tools/call`",`"params`":{`"name`":`"adjudicate_claim`",`"arguments`":{`"claim`":$claimJson,`"dry_run`":false}}}"
Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/messages" -Method Post -Headers $headers -Body $adjBody
```

**POSIX Bash:**
```bash
# 3a. Hybrid RAG search_policy_corpus
curl -sS -X POST "http://127.0.0.1:8080/v1/messages" \
  -H "Authorization: Bearer local-demo-key" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_policy_corpus","arguments":{"query":"collision deductible","top_k":3}}}'

# 3b. Adjudicate claim via MCP tool (persists to SQLite WAL + JSONL)
CLAIM_PAYLOAD=$(cat tmp_claim_green.json)
curl -sS -X POST "http://127.0.0.1:8080/v1/messages" \
  -H "Authorization: Bearer local-demo-key" \
  -H "Content-Type: application/json" \
  -d "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"tools/call\",\"params\":{\"name\":\"adjudicate_claim\",\"arguments\":{\"claim\":${CLAIM_PAYLOAD},\"dry_run\":false}}}"
```

### Step 4: Verify SQLite WAL & JSONL Ledger Persistence

**Windows PowerShell:**
```powershell
.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('data/veritas_ledger.db'); print(c.execute('PRAGMA journal_mode;').fetchone()); print(c.execute('SELECT count(*) FROM adjudication_plans').fetchone())"
Get-ChildItem audit_logs\audit-*.jsonl
```

**POSIX Bash:**
```bash
python -c "import sqlite3; c=sqlite3.connect('data/veritas_ledger.db'); print(c.execute('PRAGMA journal_mode;').fetchone()); print(c.execute('SELECT count(*) FROM adjudication_plans').fetchone())"
ls -la audit_logs/audit-*.jsonl
```

---

## 4. Security & Transport Boundary Probes

### 4a. `/health` & `/ready` Probes (HTTP 200)

**Windows PowerShell:**
```powershell
Invoke-WebRequest -Uri "http://127.0.0.1:8080/health" | Select-Object StatusCode, Content
Invoke-WebRequest -Uri "http://127.0.0.1:8080/ready"  | Select-Object StatusCode, Content
```

**POSIX Bash:**
```bash
curl -i -sS http://127.0.0.1:8080/health
curl -i -sS http://127.0.0.1:8080/ready
```

### 4b. Missing / Invalid API Key Probe (HTTP 401)

**Windows PowerShell:**
```powershell
try {
  Invoke-WebRequest -Uri "http://127.0.0.1:8080/v1/messages" -Method Post -Body '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' -ContentType "application/json"
} catch {
  $_.Exception.Response.StatusCode.value__
}
# Expected: 401
```

**POSIX Bash:**
```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8080/v1/messages \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
# Expected: 401
```

### 4c. Oversized `> 10MB` Payload Defense Probe (HTTP 413)

**Windows PowerShell:**
```powershell
.venv\Scripts\python.exe -c "import httpx; r=httpx.post('http://127.0.0.1:8080/v1/messages', headers={'Authorization':'Bearer local-demo-key'}, content=b'x'*(10*1024*1024+1)); print(r.status_code)"
# Expected: 413
```

**POSIX Bash:**
```bash
python -c "import httpx; r=httpx.post('http://127.0.0.1:8080/v1/messages', headers={'Authorization':'Bearer local-demo-key'}, content=b'x'*(10*1024*1024+1)); print(r.status_code)"
# Expected: 413
```

### 4d. `stdio` JSON-RPC 2.0 Transport Probe

**Windows PowerShell:**
```powershell
'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"manual-probe","version":"1.0"}}}' | veritas-claims-rag-mcp run-mcp --transport stdio
```

**POSIX Bash:**
```bash
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"manual-probe","version":"1.0"}}}\n' | veritas-claims-rag-mcp run-mcp --transport stdio
```

**Expected Output:**
JSON-RPC 2.0 `result` containing `"protocolVersion": "2024-11-05"` and `"serverInfo": {"name": "veritas-claims-rag-mcp", ...}`.
