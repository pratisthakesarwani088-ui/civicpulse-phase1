from datetime import datetime, timezone
from pathlib import Path
import uuid
import duckdb


def ensure_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS dockets_loaded (
            row_payload JSON NOT NULL,
            source_file VARCHAR NOT NULL,
            loaded_at TIMESTAMP NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dockets_set_aside (
            row_payload JSON NOT NULL,
            rejection_reason VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            set_aside_at TIMESTAMP NOT NULL
        );

        CREATE TABLE IF NOT EXISTS run_log (
            run_id VARCHAR PRIMARY KEY,
            source_file VARCHAR NOT NULL,
            rows_read BIGINT NOT NULL,
            rows_loaded BIGINT NOT NULL,
            rows_set_aside BIGINT NOT NULL,
            started_at TIMESTAMP NOT NULL,
            finished_at TIMESTAMP NOT NULL,
            CHECK (rows_read = rows_loaded + rows_set_aside)
        );
    """)


def load_monthly_file(db_path: Path, file_path: Path) -> dict:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    source_name = file_path.name
    in_txn = False

    con = duckdb.connect(str(db_path))
    try:
        ensure_tables(con)

        # Read all columns as VARCHAR first so malformed values can be set aside
        con.execute(
            """
            CREATE OR REPLACE TEMP TABLE staged_raw AS
            SELECT
                ROW_NUMBER() OVER () AS _row_num,
                to_json(s) AS row_payload,
                s.*
            FROM read_csv_auto(?, all_varchar = true, header = true, ignore_errors = false) AS s;
            """,
            [str(file_path)],
        )

        cols = [
            row[0]
            for row in con.execute("DESCRIBE staged_raw").fetchall()
            if row[0] not in ("_row_num", "row_payload")
        ]

        if cols:
            non_empty_expr = " OR ".join(
                f'"{c}" IS NOT NULL AND trim(CAST("{c}" AS VARCHAR)) <> \'\''
                for c in cols
            )
            all_blank_expr = f"NOT ({non_empty_expr})"
            # Customize key_col once you confirm your primary key / unique docket column
            key_col = cols[0]
            dup_expr = (
                f'ROW_NUMBER() OVER (PARTITION BY trim(CAST("{key_col}" AS VARCHAR)) ORDER BY _row_num) > 1 '
                f'AND "{key_col}" IS NOT NULL AND trim(CAST("{key_col}" AS VARCHAR)) <> \'\''
            )
        else:
            all_blank_expr = "TRUE"
            dup_expr = "FALSE"

        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE classified AS
            SELECT
                row_payload,
                CASE
                    WHEN {all_blank_expr} THEN 'completely_blank_row'
                    WHEN {dup_expr} THEN 'duplicate_key'
                    ELSE NULL
                END AS rejection_reason
            FROM staged_raw;
        """)

        rows_read = con.execute("SELECT COUNT(*) FROM classified").fetchone()[0]
        rows_loaded = con.execute(
            "SELECT COUNT(*) FROM classified WHERE rejection_reason IS NULL"
        ).fetchone()[0]
        rows_set_aside = con.execute(
            "SELECT COUNT(*) FROM classified WHERE rejection_reason IS NOT NULL"
        ).fetchone()[0]

        if rows_read != rows_loaded + rows_set_aside:
            raise ValueError(
                f"Row count invariant failed: read={rows_read}, loaded={rows_loaded}, set_aside={rows_set_aside}"
            )

        finished_at = datetime.now(timezone.utc)

        con.execute("BEGIN TRANSACTION;")
        in_txn = True

        con.execute(
            """
            INSERT INTO dockets_loaded (row_payload, source_file, loaded_at)
            SELECT row_payload, ?, ?
            FROM classified
            WHERE rejection_reason IS NULL;
            """,
            [source_name, finished_at],
        )
        con.execute(
            """
            INSERT INTO dockets_set_aside (row_payload, rejection_reason, source_file, set_aside_at)
            SELECT row_payload, rejection_reason, ?, ?
            FROM classified
            WHERE rejection_reason IS NOT NULL;
            """,
            [source_name, finished_at],
        )
        con.execute(
            """
            INSERT INTO run_log (
                run_id, source_file, rows_read, rows_loaded, rows_set_aside, started_at, finished_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            [run_id, source_name, rows_read, rows_loaded, rows_set_aside, started_at, finished_at],
        )
        con.execute("COMMIT;")
        in_txn = False

        return {
            "run_id": run_id,
            "source_file": source_name,
            "rows_read": rows_read,
            "rows_loaded": rows_loaded,
            "rows_set_aside": rows_set_aside,
        }
    except Exception:
        if in_txn:
            try:
                con.execute("ROLLBACK;")
            except duckdb.Error:
                pass
        raise
    finally:
        con.close()