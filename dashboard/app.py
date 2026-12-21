import sys
from pathlib import Path

import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))
from src.config import DUCKDB_PATH

GOLD = "#D4A017"
KPIS = ["Dockets", "Median hours", "P90 hours", "Open backlog", "% within standard"]
SECTIONS = [
    "2. Daily and Backlog Trend",
    "3. Urban vs Rural",
    "4. Subdivision Risk Ranking",
    "5. Category by Month",
]

st.set_page_config(page_title="CivicPulse", layout="wide")
st.markdown(
    f"""
    <style>
    h1, h2, h3 {{ color: {GOLD} !important; }}
    [data-testid="stMetric"] {{
        background: #1B2A7A; border: 1px solid {GOLD};
        border-radius: 8px; padding: 12px;
    }}
    [data-testid="stMetricValue"] {{ font-size: 2.2rem; }}
    </style>
    """,
    unsafe_allow_html=True,
)

st.sidebar.header("Filters")
st.sidebar.date_input("Date range", [])
st.sidebar.multiselect("Category", [])
st.sidebar.multiselect("Subdivision", [])

st.title("CivicPulse: Service Analytics")

if not Path(DUCKDB_PATH).exists():
    st.warning("Database not found. Run the pipeline first.")

st.header("1. Overview")
for col, name in zip(st.columns(len(KPIS)), KPIS):
    col.metric(name, "–")

for section in SECTIONS:
    st.header(section)
    st.info("Chart will appear here once measures are connected.")