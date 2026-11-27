from __future__ import annotations
import json
import os
from .settings import MODEL, has_cloud_key, demo_analysis_mode

class CloudLLM:
    def __init__(self, model: str | None = None):
        self.model = model or MODEL
        if not has_cloud_key(): raise RuntimeError('Cloud analysis needs OPENAI_API_KEY in .env')

    def json_object(self, system: str, user: str) -> dict:
        from openai import OpenAI
        client = OpenAI(timeout=40.0, max_retries=1)
        resp = client.chat.completions.create(
            model=self.model, temperature=0,
            response_format={'type':'json_object'},
            messages=[{'role':'system','content':system},{'role':'user','content':user}]
        )
        content = resp.choices[0].message.content
        if not content: raise ValueError('LLM returned empty response')
        return json.loads(content)

DEMO_LABEL = 'DETERMINISTIC_OFFLINE_DEMO_NOT_GENAI'

def demo_decision(exception: dict, evidence: list[dict]) -> dict:
    """Manual offline UI walkthrough ONLY. Never present as model inference."""
    is_ab = exception['document_type'] == 'AB'
    return {
       'exception_type': 'MISSING_INVOICE' if is_ab else 'MISSING_LEASE',
       'root_cause': 'No eligible exact-offsetting assignment match was found by the deterministic rule engine.',
       'recommendation': 'Request an accounting SME investigation of the unmatched posting.',
       'evidence_ids':[x['id'] for x in evidence[:2]],
       'proposed_action':'INVESTIGATE','confidence_hint':None,'requires_human_approval':True
    }
