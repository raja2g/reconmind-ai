"""Create a non-destructive ReconMind project *starter template*.

Example: python scripts/create_project_template.py --target ../my-reconmind-project
This is distinct from generate_demo_data.py, which creates SAP input templates.
The distributed ZIP already contains the fully implemented project.
"""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

FOLDERS = ['reconmind','app','scripts','tests','config','knowledge_base','data','docs','.streamlit']
STARTERS = {
  '.env.example':'OPENAI_API_KEY=\nOPENAI_MODEL=gpt-4.1-mini\nOPENAI_EMBEDDING_MODEL=text-embedding-3-small\nDEMO_ANALYSIS_MODE=0\n',
  '.gitignore':'.env\n.venv/\n__pycache__/\ndata/*.db\ndata/chroma/\n',
  'README.md':'# ReconMind AI\n\nPython 3.11 project scaffold. Copy in the implementation modules or use the full project archive.\n',
  'reconmind/__init__.py':'"""ReconMind AI application package."""\n',
  'config/reconciliation.json':json.dumps({'default_scenario':'lease_invoice','scenarios':{
    'lease_invoice':{'company_codes':['*'],'ab_gl_accounts':['220100'],
    'counterpart_gl_accounts':['220200'],'gl_pairs':[{'ab_gl':'220100','counterpart_gl':'220200'}],'ab_document_type':'AB',
    'counterpart_document_types':['KR','KG'],'amount_field':'amount_local',
    'currency_field':'local_currency','amount_tolerance':'0.00','max_counterparts':5}}},indent=2)+'\n',
  'knowledge_base/README.md':'# Approved synthetic SOP and exception examples\n',
}
HEADERS = ['Reason Code','Company Code','Account','Document Number','Document Type','Posting Date',
 'Document Date','Fiscal Year','Line Item','Assignment','Text',
 'Amount in Local Currency','Local Currency','Amount in Doc. Curr.','Document Currency',
 'Amount in Loc.Crcy 2','Local currency 2']

def scaffold(target: Path) -> list[str]:
    target.mkdir(parents=True,exist_ok=True)
    for folder in FOLDERS: (target/folder).mkdir(parents=True,exist_ok=True)
    created = []
    for relative,contents in STARTERS.items():
        dest = target/relative
        if not dest.exists():
            dest.write_text(contents,encoding='utf-8');created.append(str(dest))
    dest = target/'data'/'sap_fbl3n_upload_template.csv'
    if not dest.exists():
        with dest.open('w',newline='',encoding='utf-8-sig') as f:
            csv.writer(f).writerow(HEADERS)
        created.append(str(dest))
    return created

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Create ReconMind blank project/template files')
    p.add_argument('--target',required=True,help='Path to a new project directory')
    args=p.parse_args()
    files=scaffold(Path(args.target).resolve())
    print(f'Created {len(files)} starter files; existing files were not overwritten.')
    print('\n'.join(files))
