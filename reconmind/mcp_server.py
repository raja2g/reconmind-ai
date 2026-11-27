"""Local stdio MCP server. Read-only and not intended for public network exposure.

The same read-only functions may be called in-process by an agent node. Keeping
transaction access behind this layer ensures no arbitrary SQL access is granted.
"""
from __future__ import annotations
from mcp.server.fastmcp import FastMCP  # v1 API, pinned mcp<2
from . import db
from .reconcile import candidates_for_transaction
from .rag import HybridRetriever

mcp = FastMCP('ReconMind Read-Only Transaction Tools')

@mcp.tool()
def get_transaction_details(transaction_key: str) -> dict:
    """Return permitted transaction fields for a given key, never raw confidential payloads."""
    row = db.transaction(transaction_key)
    if not row: return {'error':'Transaction not found'}
    return {k:row.get(k) for k in ('tx_key','company_code','gl_account','document_number',
            'document_type','assignment','text','amount_local','local_currency','reason_code','status')}

@mcp.tool()
def get_reconciliation_status() -> dict:
    """Return current transaction status counts and the latest reconciliation run."""
    return db.overview()

@mcp.tool()
def find_matching_candidates(transaction_key: str) -> list[dict]:
    """Read-only candidate hints for one OPEN transaction, scoped to its company code.

    Candidates are not approved accounting matches.
    """
    return candidates_for_transaction(transaction_key)

@mcp.tool()
def search_historical_exceptions(query: str, limit: int = 5) -> dict:
    """Retrieve limited synthetic SOP/history text with source citations."""
    return HybridRetriever().search(query[:500],limit=max(1,min(limit,10)))

if __name__ == '__main__':
    mcp.run(transport='stdio')
