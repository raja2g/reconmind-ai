from __future__ import annotations
import json
from pathlib import Path
from . import db
from .reconcile import exception_cases
from .rag import HybridRetriever

def precision_recall_f1(predicted: set, expected: set) -> dict:
    tp = len(predicted & expected)
    precision = tp / len(predicted) if predicted else (1.0 if not expected else 0.0)
    recall = tp / len(expected) if expected else 1.0
    return {'true_positive':tp,'false_positive':len(predicted-expected),
            'false_negative':len(expected-predicted), 'precision':precision,'recall':recall,
            'f1':2*precision*recall/(precision+recall) if precision+recall else 0.0}

def evaluate_run(truth_file: Path, run_id: int | None = None, path: Path | str | None = None) -> dict:
    truth = json.loads(truth_file.read_text(encoding='utf-8'))
    run = db.latest_run(path) if run_id is None else db.records('SELECT * FROM recon_runs WHERE id=?',(run_id,),path)[0]
    if not run: raise ValueError('No reconciliation run')
    groups = db.records('''SELECT m.group_id, t.document_number FROM match_members m
                    JOIN match_groups g ON g.id=m.group_id JOIN transactions t ON t.tx_key=m.tx_key
                    WHERE g.run_id=? ORDER BY m.group_id''',(run['id'],),path)
    actual_groups: dict[int,set[str]] = {}
    for row in groups: actual_groups.setdefault(row['group_id'],set()).add(row['document_number'])
    predicted = {tuple(sorted(x)) for x in actual_groups.values()}
    expected = {tuple(sorted(x)) for x in truth['match_groups']}
    result = {'match_group_metrics':precision_recall_f1(predicted,expected),
              'exception_count':len(exception_cases(run['id'],path)),'run_id':run['id']}
    # Strict guardrail checks apply to all previously reported matches in this run.
    invalid = db.records('''SELECT COUNT(*) n FROM match_members m
          JOIN match_groups g ON g.id=m.group_id JOIN transactions t ON t.tx_key=m.tx_key
          WHERE g.run_id=? AND t.status<>'OPEN' ''',(run['id'],),path)
    result['currently_cleared_in_prior_matches'] = invalid[0]['n']
    result['notes'] = ('Historical runs are immutable snapshots. A transaction cleared after a run '
                       'can appear in an older match; run reconciliation again for the current view.')
    return result

def retrieval_recall_at_k(retriever: HybridRetriever, eval_cases: list[dict], k: int = 5) -> dict:
    total = len(eval_cases)
    hits = 0
    for case in eval_cases:
        res = retriever.search(case['query'],limit=k)
        if any(x['id'] in case['relevant_ids'] for x in res['results']): hits += 1
    return {'recall_at_k':hits/total if total else 0.0,'hits':hits,'queries':total,'k':k}
