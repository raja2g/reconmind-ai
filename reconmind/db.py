from __future__ import annotations
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from .settings import DB_PATH

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS import_batches (
 id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 imported_count INTEGER NOT NULL DEFAULT 0, changed_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS transactions (
 tx_key TEXT PRIMARY KEY, company_code TEXT NOT NULL, gl_account TEXT NOT NULL,
 document_number TEXT NOT NULL, document_type TEXT NOT NULL, assignment TEXT,
 text TEXT, posting_date TEXT, amount_local TEXT, local_currency TEXT,
 amount_document TEXT, document_currency TEXT, amount_local2 TEXT, currency_local2 TEXT,
 reason_code TEXT, status TEXT NOT NULL CHECK (status IN ('OPEN','CLEARED','UNKNOWN')),
 raw_json TEXT NOT NULL, first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP, last_batch_id INTEGER REFERENCES import_batches(id)
);
CREATE TABLE IF NOT EXISTS status_history (
 id INTEGER PRIMARY KEY AUTOINCREMENT, tx_key TEXT NOT NULL REFERENCES transactions(tx_key),
 old_status TEXT, new_status TEXT NOT NULL, batch_id INTEGER NOT NULL REFERENCES import_batches(id),
 changed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS recon_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT, scenario TEXT NOT NULL,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, eligible_count INTEGER NOT NULL DEFAULT 0,
 matched_count INTEGER NOT NULL DEFAULT 0, exception_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS match_groups (
 id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL REFERENCES recon_runs(id),
 ab_tx_key TEXT NOT NULL REFERENCES transactions(tx_key), amount_basis TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS match_members (
 group_id INTEGER NOT NULL REFERENCES match_groups(id),
 tx_key TEXT NOT NULL REFERENCES transactions(tx_key),
 PRIMARY KEY(group_id,tx_key)
);
CREATE TABLE IF NOT EXISTS exceptions (
 id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL REFERENCES recon_runs(id),
 tx_key TEXT NOT NULL REFERENCES transactions(tx_key), reason TEXT NOT NULL,
 UNIQUE(run_id, tx_key)
);
CREATE TABLE IF NOT EXISTS investigations (
 id INTEGER PRIMARY KEY AUTOINCREMENT, exception_id INTEGER NOT NULL REFERENCES exceptions(id),
 agent_output TEXT NOT NULL, validation_output TEXT NOT NULL,
 retrieval_mode TEXT NOT NULL, model_name TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'PENDING_SME', created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS approvals (
 id INTEGER PRIMARY KEY AUTOINCREMENT, investigation_id INTEGER NOT NULL REFERENCES investigations(id),
 stage TEXT NOT NULL CHECK(stage IN ('SME','AFFILIATE')),
 decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT','REQUEST_INFO')),
 reviewer TEXT NOT NULL, commentary TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY AUTOINCREMENT, investigation_id INTEGER NOT NULL REFERENCES investigations(id),
 role TEXT NOT NULL, message TEXT NOT NULL,
 is_read INTEGER NOT NULL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL,
 entity_id TEXT, detail_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
'''

@contextmanager
def connect(path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    p = Path(path) if path is not None else DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db(path: Path | str | None = None) -> None:
    with connect(path) as c: c.executescript(SCHEMA)

def audit(c: sqlite3.Connection, kind: str, entity: object, detail: dict) -> None:
    c.execute('INSERT INTO audit_events(event_type, entity_id, detail_json) VALUES(?,?,?)',
              (kind, str(entity), json.dumps(detail, default=str)))

def ingest(rows: list[dict], filename: str, path: Path | str | None = None) -> dict:
    init_db(path)
    inserted = changed = 0
    with connect(path) as c:
        batch_id = c.execute('INSERT INTO import_batches(filename) VALUES(?)', (filename,)).lastrowid
        for row in rows:
            old = c.execute('SELECT status FROM transactions WHERE tx_key=?', (row['tx_key'],)).fetchone()
            fields = ('company_code','gl_account','document_number','document_type','assignment','text','posting_date','amount_local','local_currency','amount_document','document_currency','amount_local2','currency_local2','reason_code','status')
            if old is None:
                c.execute('INSERT INTO transactions(tx_key, '+','.join(fields)+',raw_json,last_batch_id) VALUES(' + ','.join(['?']*(len(fields)+3)) + ')',
                          [row['tx_key']] + [row[k] for k in fields] + [json.dumps(row)] + [batch_id])
                inserted += 1
            else:
                c.execute('UPDATE transactions SET '+','.join(f'{x}=?' for x in fields)+',raw_json=?,last_batch_id=?,updated_at=CURRENT_TIMESTAMP WHERE tx_key=?',
                          [row[k] for k in fields] + [json.dumps(row),batch_id,row['tx_key']])
                if old['status'] != row['status']: changed += 1
            if old is None or old['status'] != row['status']:
                c.execute('INSERT INTO status_history(tx_key,old_status,new_status,batch_id) VALUES(?,?,?,?)',
                          (row['tx_key'],old['status'] if old else None,row['status'],batch_id))
        c.execute('UPDATE import_batches SET imported_count=?, changed_count=? WHERE id=?', (len(rows),changed,batch_id))
        audit(c,'IMPORT',batch_id,{'filename':filename,'rows':len(rows),'inserted':inserted,'changed_statuses':changed})
    return {'batch_id':batch_id,'rows':len(rows),'inserted':inserted,'updated':len(rows)-inserted,'changed_statuses':changed}

def records(sql: str, args: tuple = (), path: Path | str | None = None) -> list[dict]:
    init_db(path)
    with connect(path) as c: return [dict(r) for r in c.execute(sql,args).fetchall()]

def transaction(tx_key: str, path: Path | str | None = None) -> dict | None:
    rows = records('SELECT * FROM transactions WHERE tx_key=?',(tx_key,),path)
    return rows[0] if rows else None

def latest_run(path: Path | str | None = None) -> dict | None:
    xs = records('SELECT * FROM recon_runs ORDER BY id DESC LIMIT 1',path=path)
    return xs[0] if xs else None

def overview(path: Path | str | None = None) -> dict:
    statuses = records('SELECT status, COUNT(*) n FROM transactions GROUP BY status',path=path)
    result = {x['status']:x['n'] for x in statuses}
    result['total'] = sum(result.values())
    result['latest_run'] = latest_run(path)
    return result
