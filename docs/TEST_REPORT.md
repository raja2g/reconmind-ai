# ReconMind AI — Validation report

Date: 2026-11-06
Target runtime: **Python 3.11**
Validation runtime available in creation environment: **Python 3.12.3 only**

## Checks completed

- All repository Python files passed `python -m compileall`.
- `pytest` core/unit checks: **11 passed**.
- Synthetic SAP data generator produced 500 fictional transactions across five company codes and two GL accounts.
- CLI import stored 500 records; 125 have Reason Code CLR and 375 are open.
- Deterministic reconciliation of synthetic demo: 125 matched groups, 300 matched OPEN records, 75 exceptions, 125 cleared records skipped.
- Synthetic match-group ground truth: precision 1.00, recall 1.00, F1 1.00 **on generated test data only**.
- Repeat import did not duplicate records; 500 records updated with zero status changes.
- Keyword-only RAG returned source-labeled synthetic knowledge chunks without API key.
- Tests cover clearance exclusion, GL scope, company isolation, 1:many, ambiguous matches, no counterpart reuse, status history, approval ordering and clearance-based review block.

## Not verified in this execution environment

- Python 3.11 runtime (only 3.12.3 was installed for validation).
- Installation of all optional integration dependencies (`streamlit`, `langgraph`, `mcp`, `chromadb`, `openai`) because package download proxy returned HTTP 403.
- Streamlit UI runtime, MCP protocol transport, LangGraph execution with cloud model, and OpenAI embeddings or reasoning (no user API key available).
- Real-world SAP header variations and enterprise integration; source data supplied is synthetic.

## Notes

The 100% synthetic matching score is **not** evidence of production accuracy. Use an independently labeled, sanitized holdout set before making resume claims. `DEMO_ANALYSIS_MODE=1` creates deterministic walkthrough results, not GenAI outputs. The prototype does not post accounting entries to SAP.
