
from __future__ import annotations
import re
import io
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

# Optional imports guarded
try:
    import pdfplumber  # type: ignore
except Exception:
    pdfplumber = None
try:
    import camelot  # type: ignore
except Exception:
    camelot = None

from dateutil import parser as dateparser
from rapidfuzz import fuzz
import yaml

DEFAULT_ALIAS_YAML = """
statements:
  income_statement:
    - income statement
    - statement of earnings
    - statement of income
    - profit and loss
    - p&l
    - operations
  balance_sheet:
    - balance sheet
    - statement of financial position
    - financial position
  cash_flow:
    - cash flow
    - statement of cash flows
    - cashflows
    - cash-flow

items:
  revenue:
    - revenue
    - total revenue
    - net revenue
    - sales
    - net sales
    - operating revenue
  cost_of_goods_sold:
    - cost of goods sold
    - cogs
    - cost of sales
    - cost of revenues
  gross_profit:
    - gross profit
    - gross margin
  operating_expenses:
    - operating expenses
    - opex
  selling_general_admin:
    - sga
    - selling general and administrative
    - selling, general and administrative
  research_and_development:
    - research and development
    - r&d
    - research & development
  depreciation_amortization:
    - depreciation
    - amortization
    - depreciation and amortization
    - d&a
  operating_income:
    - operating income
    - operating profit
    - ebit
  interest_expense:
    - interest expense
    - finance cost
  interest_income:
    - interest income
  other_income_expense:
    - other income
    - other (income) expense
    - other expense
  pretax_income:
    - income before taxes
    - earnings before taxes
    - ebt
    - pretax income
  income_tax_expense:
    - income tax
    - provision for income taxes
  net_income:
    - net income
    - net profit
    - earnings
    - net earnings

  total_assets:
    - total assets
    - assets total
  current_assets:
    - total current assets
    - current assets
  cash_and_equivalents:
    - cash and cash equivalents
    - cash & cash equivalents
    - cash
  accounts_receivable:
    - accounts receivable
    - trade receivables
    - receivables
  inventory:
    - inventory
    - inventories
  noncurrent_assets:
    - total non-current assets
    - noncurrent assets
    - long-term assets
  ppe_net:
    - property plant and equipment
    - ppe
    - property, plant and equipment
  goodwill_intangibles:
    - goodwill
    - intangible assets
    - intangibles

  total_liabilities:
    - total liabilities
  current_liabilities:
    - total current liabilities
    - current liabilities
  accounts_payable:
    - accounts payable
    - trade payables
  short_term_debt:
    - short-term debt
    - current portion of long-term debt
  long_term_debt:
    - long-term debt
    - notes payable
    - borrowings
  total_equity:
    - total equity
    - shareholders' equity
    - stockholders' equity
    - equity attributable to owners
  retained_earnings:
    - retained earnings

  net_cash_from_operations:
    - net cash provided by operating activities
    - cash from operations
    - cfo
  net_cash_from_investing:
    - net cash used in investing activities
    - cash from investing
    - cfi
  net_cash_from_financing:
    - net cash provided by financing activities
    - cash from financing
    - cff
  net_change_in_cash:
    - net increase (decrease) in cash
    - net change in cash
    - change in cash and cash equivalents
"""

ALIAS_MAP = yaml.safe_load(DEFAULT_ALIAS_YAML)
CURRENCY_REGEX = re.compile(r"(?i)(USD|CAD|EUR|GBP|JPY|CHF|AUD|CNY|INR|MXN|RUB|\$|€|£)")
NEG_PARENS = re.compile(r"^\s*\(([^)]+)\)\s*$")
SCALE_HINTS = {
    'thousands': 1_000, 'thousand': 1_000, 'k': 1_000,
    'millions': 1_000_000, 'million': 1_000_000, 'm': 1_000_000,
    'billions': 1_000_000_000, 'billion': 1_000_000_000, 'b': 1_000_000_000,
}
DATE_PATTERNS = [
    r"\b(19|20)\d{2}[-/](0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])\b",
    r"\b(0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])[-/](19|20)\d{2}\b",
    r"\b(19|20)\d{2}[-/](0?[1-9]|1[0-2])\b",
    r"\b(19|20)\d{2}\b",
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+(\d{4})\b",
]
DATE_REGEXES = [re.compile(p, re.IGNORECASE) for p in DATE_PATTERNS]

def clean_cell(x: Any) -> Any:
    if pd.isna(x):
        return np.nan
    if isinstance(x, (int, float)):
        return x
    s = str(x).strip().replace('\u2013', '-')
    s = re.sub(r"[,$€£]", "", s)
    m = NEG_PARENS.match(s)
    if m:
        s = f"-{m.group(1)}"
    s = re.sub(r"(?<=\d)\s+(?=\d)", "", s)
    if re.fullmatch(r"[+-]?\d+(\.\d+)?", s):
        try:
            return float(s)
        except ValueError:
            return np.nan
    return x

def detect_scale(text: str) -> int:
    text = text.lower()
    for k, v in SCALE_HINTS.items():
        if k in text:
            return v
    return 1

def extract_currency(text: str) -> Optional[str]:
    m = CURRENCY_REGEX.search(text)
    if not m:
        return None
    token = m.group(1).upper()
    return {'$': 'USD', '€': 'EUR', '£': 'GBP'}.get(token, token)

def parse_period(token: str) -> Optional[pd.Timestamp]:
    token = str(token).strip()
    try:
        dt = dateparser.parse(token, dayfirst=False, default=pd.Timestamp('1900-01-01'))
        if dt:
            return pd.Timestamp(dt.date())
    except Exception:
        pass
    for rgx in DATE_REGEXES:
        m = rgx.search(token)
        if m:
            try:
                dt = dateparser.parse(m.group(0), dayfirst=False)
                if dt:
                    return pd.Timestamp(dt.date())
            except Exception:
                continue
    return None

def normalize_headers(df: pd.DataFrame) -> pd.DataFrame:
    df2 = df.copy()
    if any(str(c).lower().startswith('unnamed') or isinstance(c, (int, float)) for c in df2.columns):
        for i in range(min(5, len(df2))):
            row = df2.iloc[i].astype(str)
            if (row.notna()).sum() >= max(2, int(0.5 * len(row))):
                df2.columns = [str(x).strip() for x in row]
                df2 = df2.iloc[i+1:].reset_index(drop=True)
                break
    df2.columns = [str(c).strip() for c in df2.columns]
    return df2

def wide_or_long(df: pd.DataFrame) -> str:
    num_cols = df.select_dtypes(include=[np.number]).shape[1]
    if num_cols >= 2:
        return 'wide'
    date_like = sum(parse_period(str(c)) is not None for c in df.columns)
    if date_like >= 2:
        return 'wide'
    return 'long'

def guess_statement_type(df: pd.DataFrame) -> Tuple[str, float]:
    haystack = ' '.join([' '.join(map(str, df.columns.values))] +
                        [' '.join(map(str, r)) for _, r in df.head(10).iterrows()]).lower()
    best = ('unknown', 0.0)
    for s_type, aliases in ALIAS_MAP['statements'].items():
        score = max(fuzz.partial_ratio(a, haystack) for a in aliases)
        if score > best[1]:
            best = (s_type, float(score)/100.0)
    return best

def best_item_match(token: str) -> Tuple[str, float]:
    token_low = token.lower().strip()
    best_key, best_score = 'other', 0.0
    for key, aliases in ALIAS_MAP['items'].items():
        all_aliases = set(aliases + [key.replace('_', ' ')])
        score = max(fuzz.partial_ratio(a, token_low) for a in all_aliases)
        if score > best_score:
            best_key, best_score = key, float(score)
    return best_key, best_score / 100.0

def read_excel_csv(path: str) -> List[pd.DataFrame]:
    frames: List[pd.DataFrame] = []
    if path.lower().endswith(('.csv', '.txt')):
        df = pd.read_csv(path, header=None, dtype=object)
        frames.append(df)
        return frames
    xl = pd.ExcelFile(path)
    for sheet_name in xl.sheet_names:
        df = xl.parse(sheet_name, header=None, dtype=object)
        frames.append(df)
    return frames

def read_pdf(path: str) -> List[pd.DataFrame]:
    frames: List[pd.DataFrame] = []
    if pdfplumber:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                try:
                    tables = page.extract_tables() or []
                except Exception:
                    tables = []
                for t in tables:
                    if t:
                        frames.append(pd.DataFrame(t))
    if camelot:
        try:
            tables = camelot.read_pdf(path, pages='all', flavor='stream')
            for t in tables:
                frames.append(t.df)
        except Exception:
            pass
    return frames

def extract_tables(path: str) -> List[pd.DataFrame]:
    if path.lower().endswith(('.xlsx', '.xls', '.csv', '.txt')):
        return read_excel_csv(path)
    elif path.lower().endswith('.pdf'):
        return read_pdf(path)
    else:
        try:
            return [pd.read_csv(path, header=None, dtype=object)]
        except Exception as e:
            raise ValueError(f"Unsupported file type: {path}") from e

def normalize_table(df_raw: pd.DataFrame) -> pd.DataFrame:
    raw = df_raw.copy()
    raw = raw.dropna(how='all').reset_index(drop=True)
    raw = raw.loc[:, raw.notna().any()].copy()
    if raw.empty:
        return pd.DataFrame(columns=['statement','normalized_item','source_item','period_end','value','currency','scale','confidence'])
    df = normalize_headers(raw)
    sniff_text = ' '.join(map(str, df.columns)) + ' ' + ' '.join(' '.join(map(str, r)) for _, r in df.head(3).iterrows())
    scale = detect_scale(sniff_text)
    currency = extract_currency(sniff_text)
    df = df.applymap(lambda x: clean_cell(x))
    layout = wide_or_long(df)

    label_col = None
    for c in df.columns:
        if not pd.api.types.is_numeric_dtype(df[c]):
            label_col = c
            break
    if label_col is None:
        label_col = 'label'
        df[label_col] = [f'row_{i}' for i in range(len(df))]

    s_type, s_conf = guess_statement_type(df)
    records = []

    if layout == 'wide':
        periods = [None if c == label_col else parse_period(str(c)) for c in df.columns]
        for _, row in df.iterrows():
            source_item = str(row[label_col]).strip()
            if not source_item or source_item.lower() in {'nan','none'}:
                continue
            norm_key, conf = best_item_match(source_item)
            for j, c in enumerate(df.columns):
                if c == label_col:
                    continue
                val = row[c]
                if pd.isna(val) or not isinstance(val, (int, float)):
                    continue
                period = periods[j]
                records.append({
                    'statement': s_type,
                    'normalized_item': norm_key,
                    'source_item': source_item,
                    'period_end': period,
                    'value': float(val) * scale,
                    'currency': currency or 'USD',
                    'scale': scale,
                    'confidence': round(0.5*s_conf + 0.5*conf, 3),
                })
    else:
        date_col = None
        for c in df.columns:
            if re.search(r"(?i)date|period|as of|year|quarter|month", str(c)):
                date_col = c
                break
        if date_col is None:
            date_col = label_col
        df['__period__'] = df[date_col].apply(lambda x: parse_period(str(x)) if pd.notna(x) else None)
        num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        if num_cols:
            value_col = num_cols[0]
            for _, row in df.iterrows():
                period = row.get('__period__', None)
                source_item = str(row[label_col]).strip()
                if not source_item or source_item.lower() in {'nan','none'}:
                    continue
                norm_key, conf = best_item_match(source_item)
                val = row[value_col]
                if pd.isna(val) or not isinstance(val, (int, float)):
                    continue
                records.append({
                    'statement': s_type,
                    'normalized_item': norm_key,
                    'source_item': source_item,
                    'period_end': period,
                    'value': float(val) * scale,
                    'currency': currency or 'USD',
                    'scale': scale,
                    'confidence': round(0.5*s_conf + 0.5*conf, 3),
                })

    out = pd.DataFrame.from_records(records)
    if not out.empty:
        out = out[~(out['value'] == 0)].copy()
        out['period_end'] = pd.to_datetime(out['period_end'])
    return out

def parse_financial_file(path: str, alias_override: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
    alias_map = ALIAS_MAP.copy()
    if alias_override:
        for k, v in alias_override.items():
            if isinstance(v, dict) and k in alias_map and isinstance(alias_map[k], dict):
                alias_map[k].update(v)
            else:
                alias_map[k] = v
    frames = []
    for tbl in extract_tables(path):
        try:
            frames.append(normalize_table(tbl))
        except Exception:
            continue
    if not frames:
        return pd.DataFrame(columns=['statement','normalized_item','source_item','period_end','value','currency','scale','confidence'])
    df = pd.concat(frames, ignore_index=True)

    # Light balance-sheet identity nudge
    bs_candidates = df[df['normalized_item'].isin(['total_assets','total_liabilities','total_equity'])]
    if not bs_candidates.empty:
        for per, grp in bs_candidates.groupby('period_end'):
            totals = grp.groupby('normalized_item')['value'].sum().to_dict()
            if {'total_assets','total_liabilities','total_equity'} <= set(totals.keys()):
                mask = (df['period_end']==per) & (df['normalized_item'].isin([
                    'total_assets','current_assets','noncurrent_assets','cash_and_equivalents','accounts_receivable','inventory',
                    'total_liabilities','current_liabilities','long_term_debt','accounts_payable','short_term_debt',
                    'total_equity','retained_earnings','goodwill_intangibles','ppe_net'
                ]))
                df.loc[mask & (df['statement']=='unknown'), 'statement'] = 'balance_sheet'

    return df.sort_values(['statement','normalized_item','period_end']).reset_index(drop=True)
