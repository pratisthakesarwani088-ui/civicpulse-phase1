import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))
from src.config import RAW_DATA_DIR

CHARTS = ROOT / "report" / "charts"
OUTSIDE_CITY = ["UMRED", "KATOL", "HINGNA", "BUTIBORI", "SAONER", "KAMPTEE"]
COLORS = {"Outside the city": "#eb6834", "City": "#2a78d6"}
STORM_SIZE = 30  # No Supply complaints in one area on one day
BAD_DAY = 90  # % late that makes a storm day very bad

targets = pd.read_csv(RAW_DATA_DIR / "VUVL_dockets_targets.csv", index_col="NATURE")
rural_limit = targets.loc["NO SUPPLY", "RURAL_HRS"]
city_limit = targets.loc["NO SUPPLY", "URBAN_HRS"]

data = pd.read_csv(
    ROOT / "dashboard" / "dashboard_data.csv", parse_dates=["LOGGED_AT", "CLOSED_AT"]
)
supply = data[data["NATURE"] == "NO SUPPLY"].copy()
supply["HOURS"] = (supply["CLOSED_AT"] - supply["LOGGED_AT"]).dt.total_seconds() / 3600

# Open complaints have no hours, so they count as late (same as the client's monthly report)
late = {True: 0, False: 100}
supply["LATE_24"] = (supply["HOURS"] <= rural_limit).map(late)
supply["LATE_4"] = (supply["HOURS"] <= city_limit).map(late)

supply["GROUP"] = supply["SUBDIVISION"].isin(OUTSIDE_CITY).map(
    {True: "Outside the city", False: "City"}
)
supply["DAY"] = supply["LOGGED_AT"].dt.date
supply["MONTH"] = supply["LOGGED_AT"].dt.to_period("M")
supply["SAME_DAY"] = supply.groupby(["SUBDIVISION", "DAY"])["LATE_24"].transform("size")
storm = supply[supply["SAME_DAY"] >= STORM_SIZE]
normal = supply[supply["SAME_DAY"] < STORM_SIZE]


def monthly_late(rows):
    table = rows.groupby(["MONTH", "GROUP"])["LATE_24"].mean().unstack()
    table["Gap"] = table["Outside the city"] - table["City"]
    return table


def bar_chart(values, colors, title):
    fig, ax = plt.subplots(figsize=(8, 0.36 * len(values) + 1))
    bars = ax.barh(values.index.str.title(), values, color=colors, height=0.7)
    ax.bar_label(bars, fmt="%.1f%%", padding=4)
    ax.set_title(title, loc="left", fontweight="bold")
    ax.set_xticks([])
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    return fig, ax


def save(fig, name):
    fig.tight_layout()
    fig.savefig(CHARTS / name, dpi=150)
    plt.close(fig)


CHARTS.mkdir(parents=True, exist_ok=True)

areas = supply.groupby("SUBDIVISION")["LATE_24"].mean().sort_values()
area_colors = [
    COLORS["Outside the city" if area in OUTSIDE_CITY else "City"] for area in areas.index
]
fig, ax = bar_chart(areas, area_colors, "No Supply complaints not fixed within 24 hours")
handles = [plt.Rectangle((0, 0), 1, 1, color=color) for color in COLORS.values()]
ax.legend(handles, COLORS.keys(), loc="lower right", frameon=False)
save(fig, "1_late_24_hours.png")

trend = monthly_late(normal)
fig, ax = plt.subplots(figsize=(8, 3.4))
for group, color in COLORS.items():
    ax.plot(trend.index.strftime("%b"), trend[group], color=color, linewidth=2, marker="o")
    ax.text(11.2, trend[group].iloc[-1], group, va="center")
ax.set_title(
    "Not fixed within 24 hours, month by month (%), storm days left out",
    loc="left",
    fontweight="bold",
)
ax.set_ylim(0, 50)
ax.set_xlim(-0.3, 13.2)
ax.grid(axis="y", color="#dddddd")
ax.set_axisbelow(True)
ax.spines[["top", "right", "left"]].set_visible(False)
save(fig, "2_monthly_gap.png")

city = supply[supply["GROUP"] == "City"].groupby("SUBDIVISION")["LATE_4"].mean().sort_values()
fig, ax = bar_chart(city, COLORS["City"], "City: No Supply complaints not fixed within 4 hours")
save(fig, "3_city_4_hours.png")

print("Complaints in scope:", len(data), "| No Supply:", len(supply))
print("Never closed:", supply["HOURS"].isna().sum())
print("\nLate after 24 hours, by area\n", areas.round(1).to_string())
print("\nBy group\n", supply.groupby("GROUP")[["LATE_24", "LATE_4"]].mean().round(1))
print("\nMiddle (median) hours\n", supply.groupby("GROUP")["HOURS"].median().round(1))
closed = supply[supply["HOURS"].notna()]
print("\nClosed complaints only\n", closed.groupby("GROUP")["LATE_24"].mean().round(1))
print("\nWithout storm days\n", normal.groupby("GROUP")["LATE_24"].mean().round(1))
for label, table in [("without storm days", trend), ("all days", monthly_late(supply))]:
    print(f"\nGap by month, {label}\n", table.round(1).to_string())
    print("First 6 months:", round(table["Gap"][:6].mean(), 1))
    print("Last 6 months:", round(table["Gap"][6:].mean(), 1))
days = storm.groupby(["DAY", "SUBDIVISION"])["LATE_24"].agg(["size", "mean"])
days["fixed_in_24"] = 100 - days["mean"]
print("\nVery bad storm days\n", days[days["mean"] > BAD_DAY].round(1))
print("\nLate in 4 hours, city areas\n", city.round(1).to_string())
print("\nNormal complaints per area per day:", normal.groupby(["SUBDIVISION", "DAY"]).size().median())
