# ReconMind AI

Explainable multi-agent financial reconciliation with RAG and MCP (IIT Patna GenAI capstone).

Status: Step 1 (project skeleton, settings, logging). The full README is written at the end.

## Quick start

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements-dev.txt
    pip install -e .
    cp .env.example .env
    python -m reconmind
    pytest
