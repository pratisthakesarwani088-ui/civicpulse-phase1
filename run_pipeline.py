import argparse
from pathlib import Path
from src.config import DUCKDB_PATH, FILE_PREFIX, RAW_DATA_DIR
from src.loader import load_monthly_file
from src.checks import run as run_checks

def resolve_input_file(file_arg: str | None, month_arg: str | None) -> Path:
    if file_arg:
        path = Path(file_arg)
        return path if path.is_absolute() else (Path.cwd() / path)
    if month_arg:
        normalized = month_arg.strip().replace("-", "_")
        return RAW_DATA_DIR / f"{FILE_PREFIX}{normalized}.csv"
    raise ValueError("Provide either --file or --month (e.g. --month 2026_10).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load one monthly VUVL dockets file into DuckDB.")
    parser.add_argument("--file", help="Path to a specific monthly CSV file")
    parser.add_argument("--month", help="Year-month such as 2026_10 or 2026-10")
    parser.add_argument("--db", default=str(DUCKDB_PATH), help="Target DuckDB path")
    args = parser.parse_args()

    input_path = resolve_input_file(args.file, args.month)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    summary = load_monthly_file(Path(args.db), input_path)
    print(summary)
    run_checks(Path(args.db))


if __name__ == "__main__":
    main()