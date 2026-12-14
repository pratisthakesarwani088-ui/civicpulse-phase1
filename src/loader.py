import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid
import duckdb

PII_COLUMNS = {"CONSUMER_NAME", "CONTACT"}


def _is_pii_column(col_name: str | None) -> bool:
    if not col_name:
        return False
    return col_name.strip().upper() in PII_COLUMNS


def _sanitize_row(row: dict[str | None, str | None]) -> dict[str, str]:
    """Drop PII columns (CONSUMER_NAME, CONTACT) before payload creation or validation."""
    sanitized: dict[str, str] = {}
    for key, val in row.items():
        if _is_pii_column(key):
            continue
        clean_key = (key or "").strip()
        if not clean_key:
            continue
        sanitized[clean_key] = val.strip() if isinstance(val, str) else ""
    return sanitized


def ensure_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS dockets_loaded (
            row_payload VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            loaded_at TIMESTAMP NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dockets_set_aside (
            row_payload VARCHAR NOT NULL,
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
    resolved_db = Path(db_path).resolve()
    resolved_file = Path(file_path).resolve()
    resolved_db.parent.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    source_name = resolved_file.name
    in_txn = False

    seen_keys: set[str] = set()
    to_load: list[tuple[str, str, datetime]] = []
    to_set_aside: list[tuple[str, str, str, datetime]] = []

    with resolved_file.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        safe_fields = [
            col.strip()
            for col in (reader.fieldnames or [])
            if col and col.strip() and not _is_pii_column(col)
        ]
        key_col = safe_fields[0] if safe_fields else None

        for raw_row in reader:
            clean_row = _sanitize_row(raw_row)
            raw_json = json.dumps(clean_row, ensure_ascii=False)

            if not any(clean_row.values()):
                to_set_aside.append((raw_json, "completely_blank_row", source_name, started_at))
                continue

            if key_col is not None:
                key_val = clean_row.get(key_col, "")
                if not key_val:
                    to_set_aside.append((raw_json, "missing_key", source_name, started_at))
                    continue
                if key_val in seen_keys:
                    to_set_aside.append((raw_json, "duplicate_key", source_name, started_at))
                    continue
                seen_keys.add(key_val)

            to_load.append((raw_json, source_name, started_at))

    rows_read = len(to_load) + len(to_set_aside)
    rows_loaded = len(to_load)
    rows_set_aside = len(to_set_aside)

    con = duckdb.connect(str(resolved_db))
    try:
        ensure_tables(con)
        finished_at = datetime.now(timezone.utc)

        con.execute("BEGIN TRANSACTION;")
        in_txn = True

        if to_load:
            con.executemany(
                "INSERT INTO dockets_loaded (row_payload, source_file, loaded_at) VALUES (?, ?, ?);",
                [(payload, src, finished_at) for payload, src, _ in to_load],
            )

        if to_set_aside:
            con.executemany(
                "INSERT INTO dockets_set_aside (row_payload, rejection_reason, source_file, set_aside_at) VALUES (?, ?, ?, ?);",
                [(payload, reason, src, finished_at) for payload, reason, src, _ in to_set_aside],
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