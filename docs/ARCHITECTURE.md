# ReconMind AI v1.5 — implementation blueprint

## Financial policies
- Keep every imported SAP transaction in SQLite, including already-cleared entries.
- Normalize Reason Code: `CLR` = CLEARED and excluded; blank/NULL = OPEN and eligible; any other code = UNKNOWN and held.
- Import is idempotent by transaction identity, with status history on transitions.
- Only OPEN AB entries may match OPEN KR/KG entries within configured GL pairs, same company code, Assignment and selected amount basis/currency.
- One AB -> one KR or many KR/KG is allowed. Many AB -> one KR is forbidden.
- Reconciliation refuses ambiguous subsets, missing Assignment, out-of-scope GL and mismatched signed amounts.
- Avoid automatic clearing of already-cleared documents. AI never overrules monetary rules.
- Matching runs are snapshots; a later CLR import changes current status and is excluded by the next run.

## Two-agent LangGraph MVP
1. Investigation agent: exception + evidence, cloud OpenAI generation, Pydantic output.
2. Validation agent: separate cloud OpenAI grounding check + deterministic citation and approval guardrails.
3. SME -> Affiliate approval and in-app notifications.
4. All SAP posts/clears are simulated; no live SAP action.

## RAG retrieval
BM25 keyword search and Chroma semantic search using OpenAI embeddings, merged by reciprocal rank fusion and reranked by a transparent lexical relevance score. When no key exists, keyword search works but is NOT labeled hybrid. Knowledge docs are synthetic examples.

## MCP
Python MCP v1 read-only stdio server exposes transaction lookup, candidate hints, status overview and synthetic case retrieval. Agent nodes use the same underlying safe functions in process; the optional external MCP client connection is a separate integration demonstration. Nothing in the MVP exposes arbitrary SQL or SAP write-back.

## Provider strategy
OpenAI API is the default cloud provider; no local LLM inference. Optional second provider comparison is deferred (explicitly time-permitting). The deterministic offline walkthrough never pretends to be GenAI. Providers require user-supplied keys; no API calls are made during tests.

## Limitations / sign-off requirements
- Approve actual SAP company/GL pairing matrix and amount basis before using real data.
- If the FBL3N export omits Fiscal Year or Line Item, the fallback transaction fingerprint may conflate identical lines; use official SAP composite IDs for deployment.
- Exact monetary matching only; no FX conversions or tolerance-based matches.
- The bounded subset enumeration supports up to 25 candidate lines per AB; over-limit cases are exceptions.
- SME and Affiliate reviewer identity is entered in-app, not enterprise-authenticated. Demo only.
- Single-instance Streamlit/SQLite. No role-based auth, hardened queue, or cloud deployment.
- Historical case retrieval is synthetic; use only approved/redacted company data and authorized cloud tenancy.
- Confidence hints are not calibrated and are never used for auto-approval.
- Approval can be blocked when source status changes to CLEARED.
- The optional provider comparison is not included in the mandatory MVP code path.

## Flow
Upload -> Store all + status history -> Filter OPEN -> deterministic reconciliation -> open exceptions -> LangGraph investigation -> hybrid RAG -> Pydantic output -> validation -> SME approval + notice -> Affiliate confirmation + notice -> simulated outcome + audit.
