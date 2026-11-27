"""ReconMind AI interactive capstone interface. Run: streamlit run app/streamlit_app.py"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from reconmind import db
from reconmind.domain import normalize_frame,load_config
from reconmind.reconcile import execute,exception_cases
from reconmind.rag import HybridRetriever
from reconmind.agents import investigate_case
from reconmind.approval import decide, investigations, get_notifications, mark_read
from reconmind.settings import has_cloud_key,demo_analysis_mode,MODEL

st.set_page_config(page_title='ReconMind AI',page_icon='🧠',layout='wide')
st.title('ReconMind AI')
st.caption('Explainable financial reconciliation | Python 3.11 · Advanced RAG · LangGraph · MCP')
db.init_db()
if demo_analysis_mode(): st.warning('DETERMINISTIC OFFLINE WALKTHROUGH — This is NOT a GenAI result. Disable DEMO_ANALYSIS_MODE for cloud AI.')
elif not has_cloud_key(): st.info('To run cloud AI investigations and hybrid vector search, add OPENAI_API_KEY to .env. Reconciliation, approvals and reporting still work locally.')

t1,t2,t3,t4,t5 = st.tabs(['1. Data Upload','2. Dashboard','3. AI Investigator','4. Human Approvals','5. Evaluation & Audit'])

with t1:
    st.subheader('Import SAP FBL3N-style transactions')
    st.caption('All transactions are stored. CLR = CLEARED (skip); blank Reason Code = OPEN (reconcile); other codes = UNKNOWN (hold).')
    up = st.file_uploader('CSV or Excel file',type=['csv','xlsx','xlsm'])
    if up is not None:
        try:
            frame = pd.read_csv(up,dtype=str,keep_default_na=False) if up.name.lower().endswith('.csv') else pd.read_excel(up,dtype=str,keep_default_na=False)
            st.dataframe(frame.head(10),use_container_width=True)
            if st.button('Validate and import',type='primary'):
                rows = normalize_frame(frame)
                st.success(db.ingest(rows,up.name))
        except Exception as exc: st.error(f'Import validation failed: {exc}')
    st.caption('Create the sample dataset with: python scripts/generate_demo_data.py')
    st.subheader('Current database')
    snapshot = db.overview()
    c1,c2,c3,c4 = st.columns(4)
    c1.metric('Total records',snapshot.get('total',0));c2.metric('OPEN',snapshot.get('OPEN',0))
    c3.metric('CLEARED / skipped',snapshot.get('CLEARED',0));c4.metric('UNKNOWN / held',snapshot.get('UNKNOWN',0))
    st.dataframe(db.records('''SELECT document_number,company_code,gl_account,document_type,assignment,amount_local,local_currency,reason_code,status FROM transactions ORDER BY updated_at DESC LIMIT 100'''),use_container_width=True)

with t2:
    st.subheader('Reconciliation dashboard')
    cfg = load_config()
    scenario = st.selectbox('Reconciliation scenario',list(cfg['scenarios']),index=list(cfg['scenarios']).index(cfg['default_scenario']))
    st.json(cfg['scenarios'][scenario],expanded=False)
    if st.button('Run reconciliation for OPEN items',type='primary'):
        try: st.success(execute(scenario))
        except Exception as exc: st.error(f'Reconciliation failed: {exc}')
    run = db.latest_run()
    if run:
        a,b,c = st.columns(3)
        a.metric('Eligible OPEN transactions',run['eligible_count'])
        b.metric('Matched OPEN transactions',run['matched_count'])
        c.metric('Unmatched exceptions',run['exception_count'])
        st.subheader('Exceptions from latest run')
        st.dataframe(exception_cases(run['id']),use_container_width=True)
        st.subheader('Match groups')
        matches = db.records('''SELECT m.group_id,t.company_code,t.document_number,t.document_type,t.amount_local,t.assignment
         FROM match_members m JOIN match_groups g ON g.id=m.group_id
         JOIN transactions t ON t.tx_key=m.tx_key WHERE g.run_id=? ORDER BY m.group_id''',(run['id'],))
        st.dataframe(matches,use_container_width=True)
    else: st.info('Import a CSV first, then run reconciliation.')

with t3:
    st.subheader('AI exception investigation')
    run = db.latest_run()
    if not run: st.info('Run reconciliation first.')
    else:
        cases = exception_cases(run['id'])
        if not cases: st.success('No exceptions in the latest run.')
        else:
            by_label = {f"#{x['id']} | {x['company_code']} | {x['document_number']} | {x['reason']}":x for x in cases}
            selected = by_label[st.selectbox('Select an OPEN exception',list(by_label))]
            st.json({k:v for k,v in selected.items() if k!='tx_key'})
            has_llm = has_cloud_key() or demo_analysis_mode()
            if st.button('Run two-agent investigation',disabled=not has_llm,type='primary'):
                try:
                    with st.spinner('Retrieving evidence, investigating, validating...'):
                        result = investigate_case(selected['id'])
                    st.session_state['last_investigation'] = result
                    st.success(f"Investigation {result['investigation_id']}: {result['status']}")
                except Exception as exc: st.error(f'Investigation failed: {exc}')
            if st.button('Preview RAG evidence (no LLM call)'):
                q = ' '.join(str(selected.get(k,'')) for k in ('reason','assignment','text'))
                retrieved = HybridRetriever().search(q)
                st.write('Retrieval mode:',retrieved['mode'])
                st.dataframe(retrieved['results'],use_container_width=True)
            if st.session_state.get('last_investigation'):
                out = st.session_state['last_investigation']
                st.subheader('Structured recommendation')
                st.json(out['decision']);st.subheader('Validation agent')
                st.json(out['validation']);st.caption('Retrieval mode: '+out['retrieval_mode'])
                st.dataframe(out['evidence'],use_container_width=True)

with t4:
    st.subheader('SME → Affiliate approval center')
    role = st.radio('Review role',['SME','AFFILIATE'],horizontal=True)
    notices = get_notifications(role)
    unread = [n for n in notices if not n['is_read']]
    st.info(f'{len(unread)} unread {role} in-app notification(s)')
    if unread:
        selected_notice = st.selectbox('Notifications',unread,format_func=lambda n:f"#{n['id']}: {n['message']}")
        if st.button('Mark notification read'):
            mark_read(selected_notice['id'],role)
            st.rerun()
    allowed = ['PENDING_SME','NEEDS_MANUAL_REVIEW'] if role=='SME' else ['PENDING_AFFILIATE']
    available = [x for x in investigations() if x['status'] in allowed and x['source_status']=='OPEN']
    if not available: st.caption('No investigations pending this review stage.')
    else:
        item = st.selectbox('Review investigation',available,
             format_func=lambda i:f"Investigation #{i['id']} | {i['company_code']} | Document {i['document_number']} | {i['status']}")
        result = json.loads(item['agent_output']); review = json.loads(item['validation_output'])
        st.json(result['decision']);st.json(review)
        st.dataframe(result['evidence'],use_container_width=True)
        with st.form(f"approval-{item['id']}-{role}"):
            reviewer = st.text_input('Reviewer (demo identity)',value=f'Demo {role}')
            choices = ['APPROVE','REJECT','REQUEST_INFO']
            if item['status']=='NEEDS_MANUAL_REVIEW': choices.remove('APPROVE')
            decision = st.selectbox('Decision',choices)
            comments = st.text_area('Review comments')
            if st.form_submit_button('Record decision',type='primary'):
                try: st.success(decide(item['id'],role,decision,reviewer,comments)); st.rerun()
                except Exception as exc: st.error(str(exc))

with t5:
    st.subheader('Evaluation and audit')
    st.write('Total open and cleared source records:',db.overview())
    truth_path = ROOT/'data'/'demo_ground_truth.json'
    run = db.latest_run()
    if truth_path.exists() and run:
        from reconmind.evaluation import evaluate_run
        if st.button('Evaluate latest reconciliation vs synthetic ground truth'):
            try: st.json(evaluate_run(truth_path))
            except Exception as exc: st.error(str(exc))
    st.subheader('Human approval history')
    st.dataframe(db.records('SELECT * FROM approvals ORDER BY id DESC LIMIT 100'),use_container_width=True)
    st.subheader('Status change history')
    st.dataframe(db.records('SELECT * FROM status_history ORDER BY id DESC LIMIT 100'),use_container_width=True)
    st.subheader('Audit events')
    st.dataframe(db.records('SELECT * FROM audit_events ORDER BY id DESC LIMIT 100'),use_container_width=True)
