
from __future__ import annotations
import pandas as pd
import numpy as np

def pivot_wide(df_long: pd.DataFrame) -> pd.DataFrame:
    pivot = df_long.pivot_table(index=['normalized_item'], columns='period_end', values='value', aggfunc='sum')
    return pivot

def compute_ratios(df_long: pd.DataFrame) -> pd.DataFrame:
    # Last available period per item
    latest = df_long.sort_values('period_end').dropna(subset=['period_end'])
    latest = latest.groupby('normalized_item').tail(1).set_index('normalized_item')['value']

    def g(key): 
        return latest.get(key, np.nan)

    # Profitability
    gross_margin = (g('gross_profit')/g('revenue')) if g('revenue') else np.nan
    op_margin    = (g('operating_income')/g('revenue')) if g('revenue') else np.nan
    net_margin   = (g('net_income')/g('revenue')) if g('revenue') else np.nan

    # Liquidity
    curr_ratio = g('current_assets')/g('current_liabilities') if g('current_liabilities') else np.nan
    quick_ratio = (g('current_assets')-g('inventory'))/g('current_liabilities') if g('current_liabilities') else np.nan

    # Leverage
    d_e = (g('long_term_debt')+g('short_term_debt'))/g('total_equity') if g('total_equity') else np.nan

    # Coverage
    ebit = g('operating_income')
    int_exp = g('interest_expense')
    int_cov = ebit/abs(int_exp) if (int_exp and int_exp != 0) else np.nan

    # Cash flow proxies
    cfo = g('net_cash_from_operations')
    dscr_approx = (cfo + g('interest_expense')) / (abs(g('interest_expense')) + np.nan) if g('interest_expense') else np.nan

    rows = [
        ('Gross Margin', gross_margin),
        ('Operating Margin', op_margin),
        ('Net Margin', net_margin),
        ('Current Ratio', curr_ratio),
        ('Quick Ratio', quick_ratio),
        ('Debt-to-Equity', d_e),
        ('Interest Coverage (EBIT/Interest)', int_cov),
        ('CFO (latest)', cfo),
        ('Approx. DSCR (CFO+Int)/Int', dscr_approx),
    ]
    out = pd.DataFrame(rows, columns=['Metric','Value'])
    return out

def latest_period(df_long: pd.DataFrame):
    return df_long['period_end'].dropna().max() if not df_long.empty else None
