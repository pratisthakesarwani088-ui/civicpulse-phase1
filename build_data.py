import duckdb
import pandas as pd

from src.config import DUCKDB_PATH, FILE_PREFIX, PROJECT_ROOT, RAW_DATA_DIR
from src.loader import _parse_timestamp, load_monthly_file
from src.measures import _normalise_nature

OUTPUT = PROJECT_ROOT / "dashboard" / "dashboard_data.csv"

files = sorted(RAW_DATA_DIR.glob(f"{FILE_PREFIX}[0-9]*.csv"))
if not files:
    raise SystemExit(f"No monthly CSV files found in {RAW_DATA_DIR}")

for file in files:
    print(load_monthly_file(DUCKDB_PATH, file))

# Only non-personal columns go into the file that is published online
con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
data = con.execute("""
    SELECT json_extract_string(payload, '$.LOGGED_AT') AS LOGGED_AT,
           json_extract_string(payload, '$.CLOSED_AT') AS CLOSED_AT,
           upper(trim(json_extract_string(payload, '$.STATUS'))) AS STATUS,
           upper(trim(json_extract_string(payload, '$.NATURE'))) AS NATURE,
           trim(json_extract_string(payload, '$.SUBDIVISION')) AS SUBDIVISION
    FROM dockets_loaded
""").df()
con.close()

for column in ["LOGGED_AT", "CLOSED_AT"]:
    data[column] = pd.to_datetime(
        data[column].map(lambda value: _parse_timestamp((value or "").strip()))
    )

data["NATURE"] = _normalise_nature(data["NATURE"])
data = data[data["NATURE"].str.upper() != "TEST"]

# Same subdivision is written in different ways in the source files
data["SUBDIVISION"] = (
    data["SUBDIVISION"]
    .str.upper()
    .str.replace(r"\s*(S/DN|\(R\))$", "", regex=True)
    .replace({"KAMPTI": "KAMPTEE"})
)

data.to_csv(OUTPUT, index=False, date_format="%Y-%m-%d %H:%M:%S")
print(f"Saved {len(data)} rows to {OUTPUT}")
