# ReconMind AI — Python 3.11 Capstone MVP

**Explainable multi-agent financial reconciliation using advanced RAG, MCP, structured output and human approval.**

Built for the IIT Patna *Generative AI & Agentic AI for Developers* capstone. Uses **synthetic FBL3N-style data only**. The application does **not** connect to SAP or post journals.

## Features implemented

- SQLite storage of **all** transactions; repeat imports and OPEN -> CLR status-history tracking.
- Rule: Reason Code `CLR` = **CLEARED, stored but never reconciled**; blank = **OPEN, eligible**; other = **UNKNOWN, held**.
- Deterministic one AB -> one or multiple KR/KG matching with explicit configurable GL matching matrix, amount basis, currency and company scope. Ambiguity fails closed.
- Advanced RAG: BM25 + Chroma vector search with OpenAI embeddings, reciprocal rank fusion and a **lightweight lexical reranking** stage.
- LangGraph: Investigation and Validation agents using an OpenAI cloud model; Pydantic-validated outputs.
- Local read-only **MCP v1** stdio server: transaction details, candidate hints, reconciliation status and historical exception retrieval.
- Two-stage SME then Affiliate approval, in-app notifications and append-only audit event records.
- Five-tab Streamlit UI and synthetic-ground-truth evaluation.
- Offline deterministic walkthrough option for UI demo only (**not GenAI**).
- Scaffold script **and** SAP upload/data-template generator included.

## Requirements

- **Python 3.11** (target version; built using syntax compatible with Python 3.11).
- Internet connectivity and a user-supplied **OpenAI API key** for GenAI and cloud embeddings. Billing/usage costs may apply.
- All CLI commands should run from the extracted project root.

## Quick start (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set OPENAI_API_KEY for the real cloud-AI workflow
python scripts/generate_demo_data.py
python -m reconmind.cli init-db
python -m reconmind.cli import data/demo_fbl3n.csv
python -m reconmind.cli reconcile
python -m reconmind.cli evaluate --truth data/demo_ground_truth.json
python -m reconmind.cli index-knowledge
streamlit run app/streamlit_app.py
```

## Quick start (macOS / Linux)

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: OPENAI_API_KEY=...
python scripts/generate_demo_data.py
python -m reconmind.cli init-db
python -m reconmind.cli import data/demo_fbl3n.csv
python -m reconmind.cli reconcile
python -m reconmind.cli evaluate
python -m reconmind.cli index-knowledge
streamlit run app/streamlit_app.py
```

If you have **no API key** yet, reconciliation and the evaluation CLI work without one. To preview agent screens deterministically, set `DEMO_ANALYSIS_MODE=1` in `.env`; UI clearly labels the results as **not GenAI**. To demonstrate real AI, set the API key and use `DEMO_ANALYSIS_MODE=0`.

## Template creation scripts

**Blank project and SAP upload template** (does not overwrite existing files):

```bash
python scripts/create_project_template.py --target ../reconmind-starter
```

**500-row fictional SAP-style data + header-only upload template + ground-truth labels:**

```bash
python scripts/generate_demo_data.py
```

Running the generator a second time requires `--force`; this overwrites only generated demo files. The archive already includes generated demo files.

## Project structure

```text
reconmind-ai/
  reconmind/
    domain.py        # SAP column mapping and CLR / blank classification
    db.py            # SQLite transactions, import status history, audit events
    reconcile.py     # config-driven finance-safe AB:KR/KG matching
    rag.py           # hybrid retrieval + second-stage lexical reranking
    llm.py           # cloud LLM; explicit offline-demo fallback
    agents.py        # LangGraph Investigation & Validation agents
    schemas.py       # Pydantic output contracts
    approval.py      # SME -> Affiliate and in-app notifications
    mcp_server.py    # local read-only MCP tools
    evaluation.py    # match ground-truth metrics + retrieval metrics
    cli.py           # import, reconcile, evaluate, index
  app/streamlit_app.py
  scripts/create_project_template.py
  scripts/generate_demo_data.py
  config/reconciliation.json
  knowledge_base/*.md
  data/demo_fbl3n.csv
  data/sap_fbl3n_upload_template.csv
  data/demo_ground_truth.json
  tests/
  docs/ARCHITECTURE.md
```

## Run MCP tool server (optional separate terminal)

```bash
python -m reconmind.mcp_server
```

This starts a **stdio** MCP server for a local client; it will appear to wait for a client. It is pinned to MCP Python SDK v1 (`mcp>=1.28,<2`), since the v2 API uses a different import. **Do not** expose this local unauthenticated demo server to the public internet.

## Responsible AI guardrails

No live SAP write-back, no direct AI reconciliation matches, evidence ID validation, two-stage approval, open-item enforcement even during approval, no unapproved company-specific source data, and explicit failure/manual-review mode when evidence is insufficient.

## Evaluation and known limitations

`python -m reconmind.cli evaluate` reports precision, recall and F1 for **matched groups** against synthetic labels. Exception classification F1 and retrieval Recall@5 require a separate labeled evaluation set as described in `docs/ARCHITECTURE.md`; do not claim these metrics have been measured without collecting labels. Hybrid retrieval uses a lightweight lexical relevance rerank, not a learned cross-encoder. The application is a **capstone prototype** with simulated users, not a finance production release.

## Troubleshooting

- `Missing required columns`: start from `data/sap_fbl3n_upload_template.csv`; adjust SAP aliases in `reconmind/domain.py` only if verified.
- `Duplicate transaction identity`: use `Fiscal Year` and `Line Item` columns from SAP when available.
- `OPENAI_API_KEY missing`: configure `.env`; do not paste secrets into code or GitHub.
- Vector retrieval fails: run `python -m reconmind.cli index-knowledge`; the error should be visible. BM25 can still operate as keyword-only fallback.
- Different account mapping: edit `config/reconciliation.json` and rerun reconciliation (old runs remain historical).
- `python` is not 3.11: confirm `python --version` inside your activated environment.

## License and sharing

The data and fictional SOPs in this project are generated for demonstration. Do not include confidential Novo Nordisk/SAP transactions, internal policies or credentials in a public repository or transmit them to an unapproved cloud API.
