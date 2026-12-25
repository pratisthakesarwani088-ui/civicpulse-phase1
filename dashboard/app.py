import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))
from src.measures import median_hours_to_close, open_backlog, p90_hours_to_close, volume

DATA_FILE = Path(__file__).resolve().parent / "dashboard_data.csv"
GOLD = "#D4A017"
TOP_N = 10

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


@st.cache_data
def load_data():
    return pd.read_csv(DATA_FILE, parse_dates=["LOGGED_AT", "CLOSED_AT"])


st.title("CivicPulse: Service Analytics")

if not DATA_FILE.exists():
    st.error("Data file not found. Run: python build_data.py")
    st.stop()

data = load_data()
first_day = data["LOGGED_AT"].min().date()
last_day = data["LOGGED_AT"].max().date()

st.sidebar.header("Filters")
dates = st.sidebar.date_input(
    "Date range", (first_day, last_day), min_value=first_day, max_value=last_day
)
categories = st.sidebar.multiselect("Category", sorted(data["NATURE"].dropna().unique()))
areas = st.sidebar.multiselect(
    "Area (subdivision)", sorted(data["SUBDIVISION"].dropna().unique())
)

# While the user is still picking the end date, only one date is returned
start = dates[0] if dates else first_day
end = dates[1] if len(dates) > 1 else last_day
filtered = data[data["LOGGED_AT"].dt.date.between(start, end)]
if categories:
    filtered = filtered[filtered["NATURE"].isin(categories)]
if areas:
    filtered = filtered[filtered["SUBDIVISION"].isin(areas)]

if filtered.empty:
    st.warning("No dockets match these filters.")
    st.stop()

st.header("1. Overview")
cards = st.columns(5)
cards[0].metric("Dockets", f"{volume(filtered):,}")
cards[1].metric("Median hours", f"{median_hours_to_close(filtered):.1f}")
cards[2].metric("P90 hours", f"{p90_hours_to_close(filtered):.1f}")
cards[3].metric("Open backlog", f"{open_backlog(filtered):,}")
cards[4].metric("% within standard", "N/A")

st.header("2. Daily and Backlog Trend")
by_day = filtered.groupby(filtered["LOGGED_AT"].dt.date)
trend = pd.DataFrame(
    {
        "Dockets logged": by_day.apply(volume),
        "Still open": by_day.apply(open_backlog),
    }
)
trend.index = pd.to_datetime(trend.index).rename("Date")
points = trend.reset_index().melt("Date", var_name="Series", value_name="Count")
line = (
    alt.Chart(points)
    .mark_line(point=len(trend) < 60)
    .encode(
        x="Date:T",
        y="Count:Q",
        color=alt.Color(
            "Series:N",
            scale=alt.Scale(range=[GOLD, "#FF6B6B"]),
            legend=alt.Legend(orient="bottom", title=None),
        ),
        tooltip=["Date:T", "Series:N", "Count:Q"],
    )
)
st.altair_chart(line, width="stretch")

st.header("3. Urban vs Rural")
st.info(
    "The source data has no urban/rural field, so this comparison and "
    "'% within standard' are not shown until the client confirms a mapping."
)

st.header("4. Subdivision Risk Ranking")
ranking = pd.DataFrame(
    [
        {
            "Subdivision": name,
            "Dockets": volume(group),
            "Open backlog": open_backlog(group),
            "Median hours": round(median_hours_to_close(group), 1),
            "P90 hours": round(p90_hours_to_close(group), 1),
        }
        for name, group in filtered.groupby("SUBDIVISION")
    ]
)
ranking = ranking.sort_values(["P90 hours", "Open backlog"], ascending=False)
ranking.insert(0, "Rank", range(1, len(ranking) + 1))
st.caption("Ranked by P90 hours to close, then open backlog (worst first).")
bars = (
    alt.Chart(ranking.head(TOP_N))
    .mark_bar(color=GOLD)
    .encode(
        x=alt.X("Subdivision:N", sort="-y"),
        y="P90 hours:Q",
        tooltip=["Subdivision", "P90 hours", "Dockets"],
    )
)
st.altair_chart(bars, width="stretch")
st.dataframe(ranking, hide_index=True, width="stretch")

st.header("5. Category by Month")
month = filtered["LOGGED_AT"].dt.strftime("%Y-%m")
st.dataframe(pd.crosstab(filtered["NATURE"], month), width="stretch")
