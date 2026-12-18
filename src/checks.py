from pathlib import Path

import duckdb

from src.config import DUCKDB_PATH


def run(db_path: Path = DUCKDB_PATH) -> dict:
    """Check reject traceability and per-file/global row reconciliation."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        required = {"raw_dockets", "dockets_loaded", "rejected_dockets", "run_log"}
        missing = required - tables
        if missing:
            raise AssertionError(f"Missing required tables: {sorted(missing)}")

        invalid_rejects = con.execute("""
            SELECT COUNT(*)
            FROM rejected_dockets
            WHERE reason_code IS NULL OR trim(reason_code) = ''
               OR source_file IS NULL OR trim(source_file) = ''
               OR source_row_number IS NULL
        """).fetchone()[0]
        if invalid_rejects:
            raise AssertionError(
                f"{invalid_rejects} rejected rows lack a reason code or source reference"
            )

        bad_dispositions = con.execute("""
            SELECT COUNT(*) FROM rejected_dockets
            WHERE disposition NOT IN ('REJECT', 'HOLD')
        """).fetchone()[0]
        if bad_dispositions:
            raise AssertionError(f"{bad_dispositions} rejected rows have invalid dispositions")

        mismatches = con.execute("""
            SELECT r.source_file, r.rows_read, r.rows_loaded, r.rows_rejected
            FROM run_log AS r
            WHERE r.rows_read <> r.rows_loaded + r.rows_rejected
               OR r.rows_read <> (
                    SELECT COUNT(*) FROM raw_dockets AS x
                    WHERE x.source_file = r.source_file
               )
               OR r.rows_loaded <> (
                    SELECT COUNT(*) FROM dockets_loaded AS x
                    WHERE x.source_file = r.source_file
               )
               OR r.rows_rejected <> (
                    SELECT COUNT(*) FROM rejected_dockets AS x
                    WHERE x.source_file = r.source_file
               )
        """).fetchall()
        if mismatches:
            raise AssertionError(f"Per-file reconciliation failed: {mismatches}")

        result = {
            "raw_rows": con.execute("SELECT COUNT(*) FROM raw_dockets").fetchone()[0],
            "loaded_rows": con.execute("SELECT COUNT(*) FROM dockets_loaded").fetchone()[0],
            "rejected_rows": con.execute("SELECT COUNT(*) FROM rejected_dockets").fetchone()[0],
            "rejects_missing_reason_or_source": invalid_rejects,
            "files_checked": con.execute("SELECT COUNT(*) FROM run_log").fetchone()[0],
        }
        if result["raw_rows"] != result["loaded_rows"] + result["rejected_rows"]:
            raise AssertionError("Global raw = loaded + rejected reconciliation failed")

        print(f"[checks] PASS: {result}")
        return result
    finally:
        con.close()


if __name__ == "__main__":
    run()
