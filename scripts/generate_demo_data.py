"""Generate 500 fictional SAP-style FBL3N transactions and labeled ground truth.

Run: python scripts/generate_demo_data.py
This is safe to share; it contains no real SAP or company transactions.
"""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
HEADERS = [
 'Reason Code','Company Code','Account','Document Number','Document Type',
 'Posting Date','Document Date','Fiscal Year','Line Item','Assignment','Text',
 'Amount in Local Currency','Local Currency','Amount in Doc. Curr.',
 'Document Currency','Amount in Loc.Crcy 2','Local currency 2'
]

def generate(root: Path = PROJECT, force: bool = False):
    output = root / 'data'; output.mkdir(parents=True,exist_ok=True)
    csv_path = output / 'demo_fbl3n.csv'
    truth_path = output / 'demo_ground_truth.json'
    template_path = output / 'sap_fbl3n_upload_template.csv'
    if not force and (csv_path.exists() or truth_path.exists()):
        raise FileExistsError('Demo files exist. Pass --force to replace only generated synthetic files.')
    rows = []; groups = []; expected_exceptions = []
    counter = 9000000000
    def add(company,account,doctype,amt,assignment,reason='',text='Fictional accounting document'):
        nonlocal counter
        counter += 1
        doc = str(counter)
        rows.append({
            'Reason Code':reason,'Company Code':company,'Account':account,
            'Document Number':doc,'Document Type':doctype,'Posting Date':'2026-10-31',
            'Document Date':'2026-10-28','Fiscal Year':'2026','Line Item':'001',
            'Assignment':assignment,'Text':text,'Amount in Local Currency':f'{amt:.2f}',
            'Local Currency':'INR','Amount in Doc. Curr.':f'{amt:.2f}',
            'Document Currency':'INR','Amount in Loc.Crcy 2':f'{amt:.2f}',
            'Local currency 2':'INR'})
        return doc
    for co in ('1001','1002','1003','1004','1005'):
        for j in range(15):
            a = f'{co}-PAIR-{j:02d}'
            ab = add(co,'220100','AB',1000+j*100,a,text='Lease item '+a)
            kr = add(co,'220200','KR',-(1000+j*100),a,text='Invoice item '+a)
            groups.append([ab,kr])
        for j in range(10):
            a = f'{co}-SPLIT-{j:02d}'
            ab = add(co,'220100','AB',1100+j*100,a,text='Lease split '+a)
            kr1 = add(co,'220200','KR',-(500+j*50),a,text='Invoice installment 1 '+a)
            kr2 = add(co,'220200','KG',-(600+j*50),a,text='Invoice installment 2 '+a)
            groups.append([ab,kr1,kr2])
        for j in range(10):
            a = f'{co}-MISSING-{j:02d}'
            expected_exceptions.append(add(co,'220100','AB',2000+j*50,a,text='Missing invoice '+a))
        for j in range(5):
            a = f'{co}-UNMATCHEDKR-{j:02d}'
            expected_exceptions.append(add(co,'220200','KR',-(650+j*50),a,text='Unmatched invoice '+a))
        for j in range(25):
            a = f'{co}-CLEARED-{j:02d}'
            add(co,'220100' if j%2==0 else '220200', 'AB' if j%2==0 else 'KR',
                100+j*10 if j%2==0 else -(100+j*10),a,reason='CLR',text='Already cleared '+a)
    assert len(rows)==500 and len(expected_exceptions)==75 and len(groups)==125
    with csv_path.open('w',newline='',encoding='utf-8-sig') as f:
        wr = csv.DictWriter(f,fieldnames=HEADERS); wr.writeheader(); wr.writerows(rows)
    with template_path.open('w',newline='',encoding='utf-8-sig') as f:
        csv.DictWriter(f,fieldnames=HEADERS).writeheader()
    truth_path.write_text(json.dumps({'description':'Synthetic labels only','match_groups':groups,
                 'exception_document_numbers':expected_exceptions,'total':500,'cleared':125,
                 'open':375},indent=2),encoding='utf-8')
    return {'csv':str(csv_path),'template':str(template_path),'truth':str(truth_path),
            'total':500,'open':375,'cleared':125,'match_groups':125,'exceptions':75}

if __name__ == '__main__':
    p = argparse.ArgumentParser();p.add_argument('--force',action='store_true');p.add_argument('--output',default=str(PROJECT));args=p.parse_args()
    print(json.dumps(generate(Path(args.output),args.force),indent=2))
