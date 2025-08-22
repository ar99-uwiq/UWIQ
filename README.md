# UnderwriteIQ Universal Parser (MVP)

A minimal, end-to-end MVP for parsing messy financial statements (PDF, Excel, CSV, TXT), normalizing them into a long-form schema, and computing key ratios — with a Streamlit UI.

## Features
- Multi-backend table extraction (pandas, pdfplumber, optional Camelot)
- Layout-agnostic normalization (wide or long tables)
- Fuzzy alias matching for line items
- Date/period parsing from headers or cells
- Currency and scale detection (e.g., "USD in millions")
- Outputs: `statement, normalized_item, source_item, period_end, value, currency, scale, confidence`

## Quick Start (Local)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

> **PDF tip**: `camelot-py` needs Ghostscript installed on your machine. If you can't install it, the app will still work using `pdfplumber` when possible; Excel/CSV are most reliable for MVP demos.

## Deploy Options

### Fastest: Streamlit Cloud (GitHub)
1. Push this folder to a public GitHub repo.
2. On Streamlit Cloud, create a new app and point to `streamlit_app.py` as the entry file.
3. Set Python version to 3.11+, enable build-time caching.
4. If Camelot fails to install, the app still works (PDF extraction may be less robust).

### More Control (API + Frontend) – Next Step
- Backend: FastAPI on Railway/Render
- Storage: Supabase (Postgres + Storage) or AWS S3 + RDS
- Frontend: Next.js (Vercel) or Streamlit for speed
- Auth: Supabase Auth / Clerk / Auth0

## Structure
```
universal_fin_parser.py   # core parser
metrics.py                # ratios + pivots
streamlit_app.py          # MVP UI
requirements.txt
```

## Extending Aliases
Add more mappings inside `DEFAULT_ALIAS_YAML` in `universal_fin_parser.py` or pass overrides into `parse_financial_file(path, alias_override=...)`.

## License
For demo purposes only. Not financial advice.