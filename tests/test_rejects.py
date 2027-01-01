import csv
import json

import duckdb

from src.checks import run as run_checks
from src.loader import load_monthly_file


FIELDS = [
    "DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION",
    "STATUS", "MODE", "CONSUMER_NAME", "CONTACT", "FEEDER", "CONS_CAT",
]


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def valid_row(docket_no="D-001"):
    return {
        "DOCKET_NO": docket_no,
        "LOGGED_AT": "2025-11-01 10:00:00",
        "CLOSED_AT": "",
        "NATURE": "NO SUPPLY",
        "SUBDIVISION": "HINGNA",
        "STATUS": "OPEN",
        "MODE": "SUBDIVISION",
        "CONSUMER_NAME": "Private Name",
        "CONTACT": "9999999999",
        "FEEDER": "",
        "CONS_CAT": "RES",
    }


def test_missing_logged_at_is_reason_coded_and_source_traceable(tmp_path):
    source = tmp_path / "known_bad.csv"
    bad = valid_row("TEST-REJECT-001")
    bad["LOGGED_AT"] = ""
    write_csv(source, [bad, valid_row("TEST-VALID-001")])
    db = tmp_path / "test.duckdb"

    summary = load_monthly_file(db, source)

    assert summary["rows_read"] == 2
    assert summary["rows_loaded"] == 1
    assert summary["rows_rejected"] == 1

    con = duckdb.connect(str(db), read_only=True)
    try:
        assert con.execute("""
            SELECT reason_code, source_file, source_row_number, disposition
            FROM rejected_dockets
        """).fetchone() == (
            "MISSING_LOGGED_AT", "known_bad.csv", 2, "REJECT"
        )

        # Raw preserves original private fields; rejects and analytical payloads do not.
        raw = con.execute("""
            SELECT raw_payload FROM raw_dockets
            WHERE source_file = 'known_bad.csv' AND source_row_number = 2
        """).fetchone()[0]
        assert json.loads(raw)["CONTACT"] == "9999999999"
        assert "payload" not in {
            row[1] for row in con.execute(
                "PRAGMA table_info('rejected_dockets')"
            ).fetchall()
        }
        loaded_payload = con.execute(
            "SELECT payload FROM dockets_loaded"
        ).fetchone()[0]
        assert "CONSUMER_NAME" not in loaded_payload
        assert "CONTACT" not in loaded_payload
        assert con.execute("SELECT COUNT(*) FROM raw_dockets").fetchone()[0] == 2
    finally:
        con.close()

    result = run_checks(db)
    assert result["raw_rows"] == result["loaded_rows"] + result["rejected_rows"]


def test_duplicate_docket_in_same_file_is_rejected(tmp_path):
    source = tmp_path / "duplicates.csv"
    write_csv(source, [valid_row("DUP-1"), valid_row("DUP-1")])
    db = tmp_path / "duplicates.duckdb"

    summary = load_monthly_file(db, source)

    assert summary["rows_read"] == 2
    assert summary["rows_loaded"] == 1
    assert summary["rows_rejected"] == 1

    con = duckdb.connect(str(db), read_only=True)
    try:
        assert con.execute(
            "SELECT reason_code FROM rejected_dockets"
        ).fetchone()[0] == "DUPLICATE_DOCKET_NO"
    finally:
        con.close()


def test_hold_anomaly_is_recorded_with_reason_code(tmp_path):
    source = tmp_path / "anomaly.csv"
    row = valid_row("ANOMALY-1")
    row["STATUS"] = "CLOSED"
    row["CLOSED_AT"] = "2025-11-01 09:00:00"
    write_csv(source, [row])
    db = tmp_path / "anomaly.duckdb"

    summary = load_monthly_file(db, source)

    assert summary["rows_loaded"] == 0
    assert summary["rows_rejected"] == 1
    con = duckdb.connect(str(db), read_only=True)
    try:
        assert con.execute(
            "SELECT reason_code, disposition FROM rejected_dockets"
        ).fetchone() == ("CLOSED_BEFORE_LOGGED_AT", "HOLD")
    finally:
        con.close()


def test_reloading_same_file_replaces_partition_without_duplicates(tmp_path):
    source = tmp_path / "repeat.csv"
    write_csv(source, [valid_row("D-1")])
    db = tmp_path / "repeat.duckdb"

    load_monthly_file(db, source)
    load_monthly_file(db, source)

    con = duckdb.connect(str(db), read_only=True)
    try:
        assert con.execute("SELECT COUNT(*) FROM raw_dockets").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM dockets_loaded").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM run_log").fetchone()[0] == 1
    finally:
        con.close()


def test_test_row_does_not_replace_real_docket(tmp_path):
    source = tmp_path / "test_row.csv"
    test_row = valid_row("D-100")
    test_row["NATURE"] = "TEST"
    write_csv(source, [test_row, valid_row("D-100")])
    db = tmp_path / "test.duckdb"

    summary = load_monthly_file(db, source)

    assert summary["rows_loaded"] == 1
    assert summary["rows_rejected"] == 1

    con = duckdb.connect(str(db), read_only=True)
    try:
        reason = con.execute("SELECT reason_code FROM rejected_dockets").fetchone()[0]
        assert reason == "TEST_ROW"
    finally:
        con.close()
