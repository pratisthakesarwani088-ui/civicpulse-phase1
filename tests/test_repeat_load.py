import csv

import duckdb

from src.loader import load_monthly_file

HEADER = ["DOCKET_NO", "NATURE", "SUBDIVISION", "CONSUMER_NAME", "CONTACT"]
SAMPLE_ROWS = 5


def make_sample_csv(path):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        for i in range(1, SAMPLE_ROWS + 1):
            writer.writerow([f"D{i}", "No supply", f"SD{i}", f"Name {i}", f"Contact {i}"])


def count_rows(db_path, table):
    con = duckdb.connect(str(db_path))
    try:
        return con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        con.close()


def test_loading_same_month_twice_keeps_row_counts(tmp_path):
    csv_path = tmp_path / "VUVL_dockets_test.csv"
    db_path = tmp_path / "test.duckdb"
    make_sample_csv(csv_path)

    load_monthly_file(db_path, csv_path)
    loaded_once = count_rows(db_path, "dockets_loaded")
    set_aside_once = count_rows(db_path, "dockets_set_aside")

    load_monthly_file(db_path, csv_path)

    assert count_rows(db_path, "dockets_loaded") == loaded_once
    assert count_rows(db_path, "dockets_set_aside") == set_aside_once


def test_each_load_adds_one_run_log_row(tmp_path):
    csv_path = tmp_path / "VUVL_dockets_test.csv"
    db_path = tmp_path / "test.duckdb"
    make_sample_csv(csv_path)

    result = load_monthly_file(db_path, csv_path)

    assert count_rows(db_path, "run_log") == 1
    assert result["rows_read"] == result["rows_loaded"] + result["rows_set_aside"]