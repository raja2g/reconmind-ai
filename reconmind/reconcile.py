from __future__ import annotations
import json
from decimal import Decimal
from pathlib import Path
from . import db
from .domain import decimal_amount, load_config

# Unique-subset matching is bounded to avoid combinatorial explosion and
# deliberately refuses ambiguous solutions. No AI may override this engine.
def unique_offsets(ab: dict, candidates: list[dict], amount_field: str, max_items: int, tolerance: Decimal) -> tuple[list[dict] | None, str]:
    target = -decimal_amount(ab[amount_field])
    solutions: list[list[dict]] = []
    candidates = sorted(candidates, key=lambda r: (r['posting_date'],r['document_number'],r['tx_key']))

    def walk(at: int, selected: list[dict], total: Decimal) -> None:
        if len(solutions) > 1: return
        if selected and abs(total - target) <= tolerance:
            solutions.append(selected.copy())
            return
        if len(selected) >= max_items: return
        for pos in range(at,len(candidates)):
            selected.append(candidates[pos])
            walk(pos+1, selected, total + decimal_amount(candidates[pos][amount_field]))
            selected.pop()
            if len(solutions) > 1: return
    walk(0, [], Decimal('0'))
    if len(solutions) > 1: return None, 'AMBIGUOUS_CANDIDATES'
    if len(solutions) == 1: return solutions[0], 'MATCHED'
    return None, 'NO_EXACT_OFFSET'

def normalize_gl(value: str) -> str:
    return str(value).strip().lstrip('0') or '0'

def configured_pairs(cfg: dict) -> set[tuple[str,str]]:
    if cfg.get('gl_pairs'):
        return {(normalize_gl(p['ab_gl']),normalize_gl(p['counterpart_gl'])) for p in cfg['gl_pairs']}
    # Backwards-compatible legacy array config: all listed pairs are authorized.
    return {(normalize_gl(a),normalize_gl(b)) for a in cfg['ab_gl_accounts']
            for b in cfg['counterpart_gl_accounts']}

def eligible(row: dict, cfg: dict, kind: str) -> bool:
    if row['status'] != 'OPEN': return False
    codes = cfg.get('company_codes', ['*'])
    if '*' not in codes and row['company_code'] not in codes: return False
    pairs = configured_pairs(cfg)
    if kind == 'AB':
        return row['document_type'] == cfg['ab_document_type'] and row['gl_account'] in {a for a,_ in pairs}
    return row['document_type'] in cfg['counterpart_document_types'] and row['gl_account'] in {b for _,b in pairs}

def execute(scenario: str | None = None, path: Path | str | None = None, config: dict | None = None) -> dict:
    db.init_db(path)
    full = config or load_config()
    scenario = scenario or full['default_scenario']
    if scenario not in full['scenarios']: raise ValueError(f'Unknown scenario: {scenario}')
    cfg = full['scenarios'][scenario]
    field = cfg['amount_field']
    curr_field = cfg['currency_field']
    if field not in ('amount_local','amount_document','amount_local2') or curr_field not in ('local_currency','document_currency','currency_local2'):
        raise ValueError('Invalid amount/currency configuration')
    tolerance = decimal_amount(cfg.get('amount_tolerance','0'))
    if tolerance != 0: raise ValueError('The MVP only supports exact zero tolerance for financial safety')
    maximum = min(max(int(cfg.get('max_counterparts',5)),1),8)
    max_candidates = min(max(int(cfg.get('max_candidates_per_ab',25)),1),30)
    all_open = db.records("SELECT * FROM transactions WHERE status='OPEN'",path=path)
    ab_rows = [x for x in all_open if eligible(x,cfg,'AB')]
    kr_rows = [x for x in all_open if eligible(x,cfg,'KR')]
    in_scope = ab_rows + kr_rows
    consumed: set[str] = set()
    groups: list[tuple[dict,list[dict]]] = []
    exception_reason: dict[str,str] = {}
    for ab in sorted(ab_rows,key=lambda x:(x['posting_date'],x['document_number'],x['tx_key'])):
        # Identity, company code, configured GL pair and currency are hard constraints.
        currency = ab.get(curr_field,'')
        assignment = (ab.get('assignment') or '').strip().upper()
        if not assignment:
            exception_reason[ab['tx_key']] = 'MISSING_ASSIGNMENT'
            continue
        if not ab.get(field) or not currency:
            exception_reason[ab['tx_key']] = 'MISSING_AMOUNT_OR_CURRENCY'
            continue
        candidates = [kr for kr in kr_rows if kr['tx_key'] not in consumed
                      and kr['company_code'] == ab['company_code']
                      and (ab['gl_account'],kr['gl_account']) in configured_pairs(cfg)
                      and (kr.get('assignment') or '').strip().upper() == assignment
                      and kr.get(curr_field,'') == currency and kr.get(field)]
        if len(candidates) > max_candidates:
            exception_reason[ab['tx_key']] = 'TOO_MANY_CANDIDATES'
            continue
        chosen, outcome = unique_offsets(ab,candidates,field,maximum,tolerance)
        if chosen:
            consumed.add(ab['tx_key'])
            consumed.update(x['tx_key'] for x in chosen)
            groups.append((ab,chosen))
        else:
            exception_reason[ab['tx_key']] = outcome
    for row in in_scope:
        if row['tx_key'] not in consumed and row['tx_key'] not in exception_reason:
            exception_reason[row['tx_key']] = 'UNMATCHED_COUNTERPART'
    with db.connect(path) as c:
        run_id = c.execute('INSERT INTO recon_runs(scenario,eligible_count,matched_count,exception_count) VALUES(?,?,?,?)',
                           (scenario,len(in_scope),len(consumed),len(exception_reason))).lastrowid
        for ab, counterparts in groups:
            group_id = c.execute('INSERT INTO match_groups(run_id,ab_tx_key,amount_basis) VALUES(?,?,?)',
                                 (run_id,ab['tx_key'],field)).lastrowid
            for entry in [ab,*counterparts]:
                c.execute('INSERT INTO match_members(group_id,tx_key) VALUES(?,?)',(group_id,entry['tx_key']))
        for tx_key,reason in exception_reason.items():
            c.execute('INSERT INTO exceptions(run_id,tx_key,reason) VALUES(?,?,?)',(run_id,tx_key,reason))
        db.audit(c,'RECONCILE',run_id,{'scenario':scenario,'eligible':len(in_scope),'matched_transactions':len(consumed),'exceptions':len(exception_reason)})
    return {'run_id':run_id,'scenario':scenario,'eligible':len(in_scope),'matched_transactions':len(consumed),'matched_groups':len(groups),'exceptions':len(exception_reason),'ignored_cleared':len([x for x in db.records("SELECT tx_key FROM transactions WHERE status='CLEARED'",path=path)])}

def exception_cases(run_id: int, path: Path | str | None = None) -> list[dict]:
    return db.records('''SELECT e.id, e.run_id, e.tx_key, e.reason, t.company_code, t.gl_account,
       t.document_number, t.document_type, t.assignment, t.text, t.amount_local,
       t.local_currency, t.status
       FROM exceptions e JOIN transactions t ON t.tx_key=e.tx_key
       WHERE e.run_id=? ORDER BY e.id''',(run_id,),path)

def candidates_for_transaction(tx_key: str, path: Path | str | None = None) -> list[dict]:
    t = db.transaction(tx_key,path)
    if not t or t['status'] != 'OPEN': return []
    return db.records('''SELECT tx_key,company_code,gl_account,document_number,document_type,
         assignment,text,amount_local,local_currency,status FROM transactions
         WHERE status='OPEN' AND company_code=? AND tx_key<>?
         AND (UPPER(assignment)=UPPER(?) OR UPPER(text) LIKE ?)
         LIMIT 25''', (t['company_code'],t['tx_key'],t['assignment'], '%'+(t['assignment'] or '<<NO_MATCH>>')+'%'),path)
