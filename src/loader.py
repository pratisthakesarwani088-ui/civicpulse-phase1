import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid
import duckdb

DROP_COLS = {"consumer_name", "contact"}


def init_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS dockets_loaded (
            payload VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            loaded_at TIMESTAMP NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dockets_set_aside (
            payload VARCHAR NOT NULL,
            reason VARCHAR NOT NULL,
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
    db_path = Path(db_path)
    file_path = Path(file_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    source_file = file_path.name

    seen_keys = set()
    loaded_rows = []
    set_aside_rows = []

    with file_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        keep_cols = [
            col for col in (reader.fieldnames or [])
            if col and col.strip().lower() not in DROP_COLS
        ]
        key_col = keep_cols[0] if keep_cols else None

        for row in reader:
            # 1. Keep only allowed columns (drops CONSUMER_NAME and CONTACT)
            clean_row = {
                col: (row.get(col) or "").strip()
                for col in keep_cols
            }
            payload = json.dumps(clean_row, ensure_ascii=False)

            # 2. Evaluate rejection rules
            if not any(clean_row.values()):
                set_aside_rows.append((payload, "blank_row"))
            elif key_col and not clean_row[key_col]:
                set_aside_rows.append((payload, "missing_key"))
            elif key_col and clean_row[key_col] in seen_keys:
                set_aside_rows.append((payload, "duplicate_key"))
            else:
                if key_col:
                    seen_keys.add(clean_row[key_col])
                loaded_rows.append(payload)

    rows_read = len(loaded_rows) + len(set_aside_rows)
    rows_loaded = len(loaded_rows)
    rows_set_aside = len(set_aside_rows)
    assert rows_read == rows_loaded + rows_set_aside

    con = duckdb.connect(str(db_path))
    try:
        init_tables(con)
        finished_at = datetime.now(timezone.utc)

        con.begin()
        # Replace previous rows for this source_file atomically on re-load
        con.execute("DELETE FROM dockets_loaded WHERE source_file = ?", [source_file])
        con.execute("DELETE FROM dockets_set_aside WHERE source_file = ?", [source_file])

        if loaded_rows:
            con.executemany(
                "INSERT INTO dockets_loaded (payload, source_file, loaded_at) VALUES (?, ?, ?)",
                [(p, source_file, finished_at) for p in loaded_rows],
            )
        if set_aside_rows:
            con.executemany(
                "INSERT INTO dockets_set_aside (payload, reason, source_file, set_aside_at) VALUES (?, ?, ?, ?)",
                [(p, reason, source_file, finished_at) for p, reason in set_aside_rows],
            )
        con.execute(
            """
            INSERT INTO run_log (
                run_id, source_file, rows_read, rows_loaded, rows_set_aside, started_at, finished_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [run_id, source_file, rows_read, rows_loaded, rows_set_aside, started_at, finished_at],
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

    return {
        "run_id": run_id,
        "source_file": source_file,
        "rows_read": rows_read,
        "rows_loaded": rows_loaded,
        "rows_set_aside": rows_set_aside,
    }