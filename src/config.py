from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"
DUCKDB_PATH = PROCESSED_DATA_DIR / "vuvl_dockets.duckdb"
FILE_PREFIX = "VUVL_dockets_"