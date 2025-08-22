
import streamlit as st
import pandas as pd
from universal_fin_parser import parse_financial_file
from metrics import compute_ratios, pivot_wide, latest_period
import tempfile, os

st.set_page_config(page_title="UnderwriteIQ - Universal Parser MVP", layout="wide")
st.title("UnderwriteIQ – Universal Financial Parser (MVP)")

st.markdown("""Upload **PDF, Excel, CSV, or TXT** financial statements. 
The parser will auto-detect statement type, standardize line items, and compute key ratios.
""")

uploaded = st.file_uploader("Upload a financial file", type=["pdf","xlsx","xls","csv","txt"])
if uploaded is not None:
    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(uploaded.name)[1]) as tmp:
        tmp.write(uploaded.read())
        tmp_path = tmp.name

    with st.spinner("Parsing file..."):
        df_long = parse_financial_file(tmp_path)

    if df_long.empty:
        st.warning("No structured tables detected. Try a different file or ensure the PDF contains selectable tables.")
    else:
        st.success(f"Parsed {len(df_long)} rows. Latest period detected: {latest_period(df_long)}")
        st.subheader("Normalized Long-Form Data")
        st.dataframe(df_long, use_container_width=True)

        st.subheader("Wide View (Items x Periods)")
        wide = pivot_wide(df_long)
        st.dataframe(wide, use_container_width=True)

        st.subheader("Key Ratios (Latest Period)")
        ratios = compute_ratios(df_long)
        st.dataframe(ratios, use_container_width=True)

        st.download_button("Download normalized CSV", df_long.to_csv(index=False), file_name="underwriteiq_normalized.csv", mime="text/csv")
else:
    st.info("Pick a file to begin. For best results, use Excel/CSV exports or vector PDFs with tables.")
