from __future__ import annotations
from pathlib import Path
from . import db

STAGES = {'SME','AFFILIATE'}
DECISIONS = {'APPROVE','REJECT','REQUEST_INFO'}

def decide(investigation_id: int, stage: str, decision: str, reviewer: str,
           commentary: str = '', path: Path | str | None = None) -> dict:
    stage, decision = stage.upper().strip(), decision.upper().strip()
    if stage not in STAGES or decision not in DECISIONS: raise ValueError('Invalid stage or decision')
    if not reviewer.strip(): raise ValueError('Reviewer name is required')
    with db.connect(path) as c:
        row = c.execute('SELECT i.status, t.status source_status FROM investigations i JOIN exceptions e ON e.id=i.exception_id JOIN transactions t ON t.tx_key=e.tx_key WHERE i.id=?',(investigation_id,)).fetchone()
        if not row: raise ValueError('Investigation not found')
        if row['source_status'] != 'OPEN': raise ValueError('Source is no longer OPEN; review is blocked')
        current = row['status']
        if stage == 'SME':
            if current not in ('PENDING_SME','NEEDS_MANUAL_REVIEW'): raise ValueError('Not pending SME review')
            if current == 'NEEDS_MANUAL_REVIEW' and decision == 'APPROVE':
                raise ValueError('Unsupported investigation must be corrected/re-run before approval')
            new_status = {'APPROVE':'PENDING_AFFILIATE','REJECT':'REJECTED','REQUEST_INFO':'NEEDS_MANUAL_REVIEW'}[decision]
        else:
            if current != 'PENDING_AFFILIATE': raise ValueError('Not pending Affiliate confirmation')
            new_status = {'APPROVE':'APPROVED','REJECT':'REJECTED','REQUEST_INFO':'NEEDS_MANUAL_REVIEW'}[decision]
        c.execute('INSERT INTO approvals(investigation_id,stage,decision,reviewer,commentary) VALUES(?,?,?,?,?)',
                  (investigation_id,stage,decision,reviewer.strip(),commentary[:2000]))
        c.execute('UPDATE investigations SET status=? WHERE id=?',(new_status,investigation_id))
        if new_status == 'PENDING_AFFILIATE':
            c.execute('INSERT INTO notifications(investigation_id,role,message) VALUES(?,?,?)',
                      (investigation_id,'AFFILIATE',f'Investigation {investigation_id} approved by SME; confirm or reject.'))
        db.audit(c,'APPROVAL',investigation_id,{'stage':stage,'decision':decision,'reviewer':reviewer.strip(),'new_status':new_status})
    return {'investigation_id':investigation_id,'status':new_status}

def investigations(path: Path | str | None = None) -> list[dict]:
    return db.records('''SELECT i.*, e.reason, e.run_id, t.company_code, t.document_number,
            t.status source_status FROM investigations i JOIN exceptions e ON e.id=i.exception_id
            JOIN transactions t ON t.tx_key=e.tx_key ORDER BY i.id DESC''',path=path)

def get_notifications(role: str, path: Path | str | None = None) -> list[dict]:
    return db.records('SELECT * FROM notifications WHERE role=? ORDER BY id DESC',(role.upper(),),path)

def mark_read(notification_id: int, role: str, path: Path | str | None = None) -> None:
    with db.connect(path) as c:
        c.execute('UPDATE notifications SET is_read=1 WHERE id=? AND role=?',(notification_id,role.upper()))
