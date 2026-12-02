# SIU Fraud Triage Module

Evaluate deterministic fraud indicators strictly as data:
1. Policy inception within 14 days of loss (`days_since_policy_inception <= 14`).
2. Duplicate claim filed within 30 days (`duplicate_claim_within_days <= 30`).
3. Multiple anomaly indicators (`anomaly_indicator_count >= 2`).
When fraud indicators trigger, select `REFER_SIU_FRAUD_INVESTIGATION` (Risk Score 4, RED) and include mandatory freeze + SIU escalation mitigations.
