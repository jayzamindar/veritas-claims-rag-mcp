# Claims Intake & PII Redaction Module

1. Normalize all incoming claim text and supporting documents using Unicode NFKC before inspection.
2. Redact all SSNs, policy holder names, emails, phone numbers, and street addresses prior to LLM prompt compilation.
3. Wrap `incident_description` and `evidence_texts` inside `<untrusted_telemetry_data>` XML delimiters.
4. If `missing_docs` is true, prefer `REQUEST_SUPPORTING_DOCS` (Risk Score 2, YELLOW) unless fraud or exclusion triggers apply.
