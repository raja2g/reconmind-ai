from __future__ import annotations
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import pandas as pd
from .settings import CONFIG_PATH

# Real-world exports have multiple similar SAP headers. Add aliases as needed.
FIELD_ALIASES = {
    'reason_code': ['Reason Code', 'Reason Code ', 'Reason'],
    'company_code': ['Company Code', 'CoCd', 'CompanyCode'],
    'gl_account': ['Account', 'G/L Account', 'GL Account'],
    'document_number': ['Document Number', 'Document No.', 'DocumentNumber'],
    'document_type': ['Document Type', 'Doc.Type'],
    'assignment': ['Assignment'],
    'text': ['Text', 'Item Text'],
    'posting_date': ['Posting Date', 'PostingDate'],
    'document_date': ['Document Date', 'DocumentDate'],
    'fiscal_year': ['Fiscal Year', 'FiscalYear'],
    'line_item': ['Line Item', 'Item', 'Line item'],
    'amount_local': ['Amount in Local Currency', 'Amount in local currency'],
    'local_currency': ['Local Currency', 'Loc.Crcy'],
    'amount_document': ['Amount in Doc. Curr.', 'Amount in Document Currency'],
    'document_currency': ['Document Currency', 'Doc. Currency'],
    'amount_local2': ['Amount in Loc.Crcy 2', 'Amount in Local Currency 2'],
    'currency_local2': ['Local currency 2', 'Local Currency 2']
}
MANDATORY = ['company_code','gl_account','document_number','document_type','posting_date','assignment','amount_local','local_currency']

def clean(value: Any) -> str:
    if value is None or pd.isna(value):
        return ''
    return str(value).strip()

def classify(reason: str) -> str:
    value = clean(reason).upper()
    if not value: return 'OPEN'
    if value == 'CLR': return 'CLEARED'
    return 'UNKNOWN'

def decimal_amount(value: Any) -> Decimal:
    raw = clean(value).replace(',', '').replace(' ', '')
    # Support SAP-style trailing minus (100.00-) in addition to -100.00.
    if raw.endswith('-'): raw = '-' + raw[:-1]
    try:
        return Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ValueError(f'Invalid accounting amount: {value!r}') from None

def load_config(path: Path | None = None) -> dict:
    config = json.loads((path or CONFIG_PATH).read_text(encoding='utf-8'))
    if not config.get('scenarios'): raise ValueError('No reconciliation scenarios configured')
    return config

def parse_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() == '.csv':
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
    elif path.suffix.lower() in ('.xlsx', '.xlsm'):
        df = pd.read_excel(path, dtype=str, keep_default_na=False)
    else:
        raise ValueError('Only .csv, .xlsx and .xlsm uploads are supported')
    if df.empty: raise ValueError('Uploaded file has no transactions')
    return df

def normalize_frame(df: pd.DataFrame) -> list[dict]:
    mapping = {}
    normalized_headers = {str(c).strip().casefold(): c for c in df.columns}
    for target, names in FIELD_ALIASES.items():
        for name in [target] + names:
            if name.strip().casefold() in normalized_headers:
                mapping[target] = normalized_headers[name.strip().casefold()]
                break
    missing = [c for c in MANDATORY if c not in mapping]
    if missing: raise ValueError('Missing required columns: ' + ', '.join(missing))
    result = []
    for rowno, (_, source) in enumerate(df.iterrows(), 2):
        obj = {name: clean(source[original]) if name in mapping else '' for name, original in mapping.items()}
        for key in FIELD_ALIASES: obj.setdefault(key, '')
        obj['document_type'] = obj['document_type'].upper()
        obj['company_code'] = obj['company_code'].upper()
        obj['gl_account'] = obj['gl_account'].lstrip('0') or '0'
        obj['reason_code'] = obj['reason_code'].upper()
        obj['status'] = classify(obj['reason_code'])
        for key in ('amount_local', 'amount_document', 'amount_local2'):
            if obj.get(key): obj[key] = str(decimal_amount(obj[key]))
        if not all(obj[c] for c in ('company_code','gl_account','document_number','posting_date','document_type','amount_local','local_currency')):
            raise ValueError(f'Row {rowno}: missing transaction identity or mandatory amount/currency')
        # SAP preferred identity: fiscal year + line item. Safe fallback is a fingerprint
        # of stable fields excluding clearing status, to preserve OPEN -> CLR transitions.
        if obj['fiscal_year'] and obj['line_item']:
            ident = [obj['company_code'], obj['fiscal_year'], obj['document_number'], obj['line_item'], obj['gl_account']]
        else:
            ident = [obj[c] for c in ('company_code','document_number','gl_account','posting_date','document_type','amount_local','local_currency')]
        obj['tx_key'] = hashlib.sha256('|'.join(ident).encode()).hexdigest()[:24]
        obj['source_row'] = rowno
        result.append(obj)
    seen = {}
    for row in result:
        if row['tx_key'] in seen:
            raise ValueError(f"Duplicate transaction identity at rows {seen[row['tx_key']]} and {row['source_row']}; add Fiscal Year and Line Item to disambiguate")
        seen[row['tx_key']] = row['source_row']
    return result
