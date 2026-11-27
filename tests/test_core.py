from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
import pytest
from reconmind import db
from reconmind.domain import classify,normalize_frame
from reconmind.reconcile import execute,exception_cases
from reconmind.approval import decide
from scripts.generate_demo_data import generate
from scripts.create_project_template import scaffold


def config():
    return {'default_scenario':'test','scenarios':{'test':{
        'company_codes':['*'], 'ab_gl_accounts':['220100'],
        'counterpart_gl_accounts':['220200'],'ab_document_type':'AB',
        'counterpart_document_types':['KR','KG'],'amount_field':'amount_local',
        'currency_field':'local_currency','max_counterparts':5,
        'max_candidates_per_ab':25,'amount_tolerance':'0.00'}}}

def make_doc(n,typ,amount,co='1001',assignment='A1',reason='',gl=None):
    return {'Reason Code':reason,'Company Code':co,'Account':gl or ('220100' if typ=='AB' else '220200'),
        'Document Number':n,'Document Type':typ,'Posting Date':'2026-10-01','Fiscal Year':'2026',
        'Line Item':'001','Assignment':assignment,'Text':'Synthetic',
        'Amount in Local Currency':str(amount),'Local Currency':'INR'}

def load(tmp_path,entries):
    path = tmp_path/'cases.db'
    db.ingest(normalize_frame(pd.DataFrame(entries)),'test.csv',path)
    return path

def test_reason_classification():
    assert classify('CLR') == 'CLEARED'
    assert classify(' clr ') == 'CLEARED'
    assert classify(' ') == 'OPEN'
    assert classify(None) == 'OPEN'
    assert classify('HOLD') == 'UNKNOWN'

def test_matching_excludes_cleared_and_unknown(tmp_path):
    rows = [make_doc('1','AB','1000'),make_doc('2','KR','-1000'),
        make_doc('3','AB','400',reason='CLR'),make_doc('4','KR','-400',reason='CLR'),
        make_doc('5','AB','250',reason='HOLD')]
    path = load(tmp_path,rows)
    res = execute(path=path,config=config())
    assert res['matched_transactions']==2
    assert res['ignored_cleared']==2
    assert res['eligible']==2
    assert res['exceptions']==0
    assert db.overview(path)['total']==5

def test_one_ab_to_many_kr_and_different_company_never_match(tmp_path):
    path = load(tmp_path,[make_doc('1','AB','1000'),make_doc('2','KR','-600'),
        make_doc('3','KG','-400'),make_doc('4','KR','-1000',co='1002')])
    res = execute(path=path,config=config())
    assert res['matched_groups']==1
    assert res['matched_transactions']==3
    assert res['exceptions']==1

def test_ambiguous_match_is_not_auto_approved(tmp_path):
    path = load(tmp_path,[make_doc('1','AB','1000'),make_doc('2','KR','-1000'),make_doc('3','KR','-1000')])
    res = execute(path=path,config=config())
    assert res['matched_groups']==0
    assert res['exceptions']==3
    assert any(x['reason']=='AMBIGUOUS_CANDIDATES' for x in exception_cases(res['run_id'],path))

def test_one_kr_cannot_be_reused_for_two_ab(tmp_path):
    path = load(tmp_path,[make_doc('1','AB','1000'),make_doc('2','AB','1000'),make_doc('3','KR','-1000')])
    res = execute(path=path,config=config())
    assert res['matched_groups']==1
    assert res['exceptions']==1

def test_source_update_to_cleared_and_history(tmp_path):
    doc=make_doc('1','AB','1000')
    path = load(tmp_path,[doc])
    doc2={**doc,'Reason Code':'CLR'}
    db.ingest(normalize_frame(pd.DataFrame([doc2])),'update.csv',path)
    assert db.overview(path)['CLEARED']==1
    assert len(db.records('SELECT * FROM status_history',path=path))==2
    assert execute(path=path,config=config())['eligible']==0

def test_approval_order_and_block_after_clear(tmp_path):
    path = load(tmp_path,[make_doc('1','AB','1000')])
    run = execute(path=path,config=config())
    case = exception_cases(run['run_id'],path)[0]
    with db.connect(path) as c:
        inv=c.execute("INSERT INTO investigations(exception_id,agent_output,validation_output,retrieval_mode,model_name,status) VALUES(?,?,?,?,?,?)",
            (case['id'],'{}','{}','keyword-only','TEST','PENDING_SME')).lastrowid
    with pytest.raises(ValueError,match='Not pending Affiliate'):
        decide(inv,'AFFILIATE','APPROVE','Affiliate','',path)
    assert decide(inv,'SME','APPROVE','SME','good',path)['status']=='PENDING_AFFILIATE'
    assert len(db.records("SELECT * FROM notifications WHERE role='AFFILIATE'",path=path))==1
    assert decide(inv,'AFFILIATE','APPROVE','Affiliate','good',path)['status']=='APPROVED'
    with pytest.raises(ValueError,match='Not pending SME'):
        decide(inv,'SME','APPROVE','SME','',path)

def test_manual_review_cannot_be_approved(tmp_path):
    path = load(tmp_path,[make_doc('1','AB','1000')])
    case = exception_cases(execute(path=path,config=config())['run_id'],path)[0]
    with db.connect(path) as c:
        inv=c.execute('INSERT INTO investigations(exception_id,agent_output,validation_output,retrieval_mode,model_name,status) VALUES(?,?,?,?,?,?)',
            (case['id'],'{}','{}','keyword-only','TEST','NEEDS_MANUAL_REVIEW')).lastrowid
    with pytest.raises(ValueError,match='Unsupported investigation'):
        decide(inv,'SME','APPROVE','SME','',path)

def test_generator_and_scaffold(tmp_path):
    result=generate(tmp_path)
    assert result['total']==500
    assert len(pd.read_csv(result['csv']))==500
    assert len(json.loads(Path(result['truth']).read_text())['match_groups'])==125
    files=scaffold(tmp_path/'scaffold')
    assert len(files)>=4
    assert scaffold(tmp_path/'scaffold')==[]

def test_explicit_gl_matrix_does_not_cross_unauthorized_pair(tmp_path):
    rows = [make_doc('1','AB','1000',gl='220100'),
            make_doc('2','KR','-1000',gl='220300')]
    path = load(tmp_path,rows)
    settings = config()
    settings['scenarios']['test']['gl_pairs'] = [
        {'ab_gl':'220100','counterpart_gl':'220200'},
        {'ab_gl':'220400','counterpart_gl':'220300'}]
    result = execute(path=path,config=settings)
    assert result['matched_groups'] == 0
    assert result['exceptions'] == 2


def test_cleared_transition_blocks_pending_approval(tmp_path):
    doc = make_doc('1','AB','1000')
    path = load(tmp_path,[doc])
    case = exception_cases(execute(path=path,config=config())['run_id'],path)[0]
    with db.connect(path) as c:
        inv = c.execute('INSERT INTO investigations(exception_id,agent_output,validation_output,retrieval_mode,model_name,status) VALUES(?,?,?,?,?,?)',
            (case['id'],'{}','{}','keyword-only','TEST','PENDING_SME')).lastrowid
    db.ingest(normalize_frame(pd.DataFrame([{**doc,'Reason Code':'CLR'}])),'update.csv',path)
    with pytest.raises(ValueError,match='no longer OPEN'):
        decide(inv,'SME','APPROVE','SME','',path)
