import csv
import json
from datetime import datetime, timezone
from pathlib import Path
import uuid

import duckdb

# Original records, including personal fields, are retained only in the
# restricted raw layer. These fields are removed from accepted payloads.
SENSITIVE_COLUMNS = {"consumer_name", "contact"}
VALID_STATUSES = {"OPEN", "IN PROGRESS", "CLOSED"}
TIMESTAMP_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%d/%m/%y %I:%M %p",
)


def _normalize_row(row: dict) -> dict:
    """Normalize header names and whitespace for validation only."""
    return {
        str(key).strip().upper(): (value or "").strip()
        for key, value in row.items()
        if key is not None
    }


def _parse_timestamp(value: str):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        pass
    for fmt in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def _validation_outcome(row: dict, seen_dockets: set[str]) -> tuple[str, str, str] | None:
    """Return (reason_code, detail, disposition) for the first applicable issue.

    Priority is deterministic. REJECT means the row cannot enter the accepted
    table; HOLD means it needs review and is also kept out of analytics.
    """
    docket_no = row.get("DOCKET_NO", "")
    logged_raw = row.get("LOGGED_AT", "")
    closed_raw = row.get("CLOSED_AT", "")
    status = row.get("STATUS", "").upper()

    if not docket_no:
        return ("MISSING_DOCKET_NO", "Docket number is blank.", "REJECT")
    if row.get("NATURE", "").upper() == "TEST":
        return ("TEST_ROW", "Row is marked TEST and is not a docket.", "REJECT")
    if docket_no in seen_dockets:
        return ("DUPLICATE_DOCKET_NO", "Docket number is duplicated in this source file.", "REJECT")
    seen_dockets.add(docket_no)
    if not logged_raw:
        return ("MISSING_LOGGED_AT", "Registration timestamp is blank.", "REJECT")

    logged_at = _parse_timestamp(logged_raw)
    if logged_at is None:
        return ("INVALID_LOGGED_AT", "Registration timestamp cannot be parsed.", "REJECT")

    closed_at = None
    if closed_raw:
        closed_at = _parse_timestamp(closed_raw)
        if closed_at is None:
            return ("INVALID_CLOSED_AT", "Non-empty closure timestamp cannot be parsed.", "REJECT")

    if status not in VALID_STATUSES:
        return ("UNKNOWN_STATUS", f"Status {status!r} is not in the recognized status list.", "REJECT")
    if not row.get("NATURE", ""):
        return ("MISSING_NATURE", "Complaint category is blank.", "REJECT")

    if status == "CLOSED" and not closed_raw:
        return ("CLOSED_WITHOUT_CLOSED_AT", "Status is CLOSED but closure timestamp is blank.", "REJECT")
    if status in {"OPEN", "IN PROGRESS"} and closed_raw:
        return ("OPEN_WITH_CLOSED_AT", "Open or in-progress docket has a closure timestamp.", "HOLD")

    if closed_at is not None:
        # Source timestamps are usually naive. Normalize mixed aware/naive
        # values to UTC before comparison; never alter the stored raw values.
        if (logged_at.tzinfo is None) != (closed_at.tzinfo is None):
            if logged_at.tzinfo is None:
                logged_at = logged_at.replace(tzinfo=timezone.utc)
            if closed_at.tzinfo is None:
                closed_at = closed_at.replace(tzinfo=timezone.utc)
        if closed_at < logged_at:
            return (
                "CLOSED_BEFORE_LOGGED_AT",
                "Closure timestamp is earlier than registration; retained for investigation.",
                "HOLD",
            )

    if not row.get("SUBDIVISION", ""):
        return ("MISSING_SUBDIVISION", "Subdivision is blank; retained for review.", "HOLD")
    if not row.get("CONS_CAT", ""):
        return ("MISSING_CONS_CAT", "Consumer category is blank; retained for review.", "HOLD")

    return None


def init_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS raw_dockets (
            source_file VARCHAR NOT NULL,
            source_row_number BIGINT NOT NULL,
            load_run_id VARCHAR NOT NULL,
            raw_payload VARCHAR NOT NULL,
            loaded_at TIMESTAMP NOT NULL,
            PRIMARY KEY (source_file, source_row_number)
        );

        CREATE TABLE IF NOT EXISTS dockets_loaded (
            payload VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            source_row_number BIGINT NOT NULL,
            load_run_id VARCHAR NOT NULL,
            loaded_at TIMESTAMP NOT NULL,
            UNIQUE (source_file, source_row_number)
        );

        CREATE TABLE IF NOT EXISTS rejected_dockets (
            source_file VARCHAR NOT NULL,
            source_row_number BIGINT NOT NULL,
            load_run_id VARCHAR NOT NULL,
            reason_code VARCHAR NOT NULL,
            reason_detail VARCHAR NOT NULL,
            disposition VARCHAR NOT NULL,
            rejected_at TIMESTAMP NOT NULL,
            UNIQUE (source_file, source_row_number)
        );

        CREATE TABLE IF NOT EXISTS run_log (
            run_id VARCHAR PRIMARY KEY,
            source_file VARCHAR NOT NULL,
            rows_read BIGINT NOT NULL,
            rows_loaded BIGINT NOT NULL,
            rows_rejected BIGINT NOT NULL,
            started_at TIMESTAMP NOT NULL,
            finished_at TIMESTAMP NOT NULL,
            CHECK (rows_read = rows_loaded + rows_rejected)
        );
    """)


def load_monthly_file(db_path: Path, file_path: Path) -> dict:
    db_path = Path(db_path)
    file_path = Path(file_path)
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    run_id = str(uuid.uuid4())
    source_file = file_path.name
    raw_rows = []
    accepted_rows = []
    rejected_rows = []
    seen_dockets: set[str] = set()

    with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {source_file}")

        for source_row_number, row in enumerate(reader, start=2):
            # Keep original source values exactly as read in raw_payload.
            original = {
                str(key): (value if value is not None else "")
                for key, value in row.items()
                if key is not None
            }
            normalized = _normalize_row(original)
            raw_rows.append((
                source_file,
                source_row_number,
                run_id,
                json.dumps(original, ensure_ascii=False),
            ))

            outcome = _validation_outcome(normalized, seen_dockets)
            if outcome:
                reason_code, detail, disposition = outcome
                rejected_rows.append((
                    source_file, source_row_number, run_id,
                    reason_code, detail, disposition,
                ))
            else:
                safe_payload = {
                    key: value for key, value in original.items()
                    if key.strip().lower() not in SENSITIVE_COLUMNS
                }
                accepted_rows.append((
                    json.dumps(safe_payload, ensure_ascii=False),
                    source_file,
                    source_row_number,
                    run_id,
                ))

    rows_read = len(raw_rows)
    rows_loaded = len(accepted_rows)
    rows_rejected = len(rejected_rows)
    if rows_read != rows_loaded + rows_rejected:
        raise AssertionError("Row reconciliation failed before database write.")

    con = duckdb.connect(str(db_path))
    try:
        init_tables(con)
        finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        con.begin()

        # Exclude this file's old partition while detecting cross-file duplicates.
        con.execute("DELETE FROM raw_dockets WHERE source_file = ?", [source_file])
        con.execute("DELETE FROM dockets_loaded WHERE source_file = ?", [source_file])
        con.execute("DELETE FROM rejected_dockets WHERE source_file = ?", [source_file])
        con.execute("DELETE FROM run_log WHERE source_file = ?", [source_file])

        # A docket already accepted from another source file is a duplicate.
        existing_dockets = {
            row[0] for row in con.execute("""
                SELECT json_extract_string(payload, '$.DOCKET_NO')
                FROM dockets_loaded
                WHERE json_extract_string(payload, '$.DOCKET_NO') IS NOT NULL
            """).fetchall()
        }
        filtered_accepted = []
        for payload, sf, row_number, rid in accepted_rows:
            docket_no = json.loads(payload).get("DOCKET_NO", "")
            if docket_no in existing_dockets:
                rejected_rows.append((
                    sf, row_number, rid, "DUPLICATE_DOCKET_NO",
                    "Docket number already exists in another accepted source file.",
                    "REJECT",
                ))
            else:
                existing_dockets.add(docket_no)
                filtered_accepted.append((payload, sf, row_number, rid))

        accepted_rows = filtered_accepted
        rows_loaded = len(accepted_rows)
        rows_rejected = len(rejected_rows)
        if rows_read != rows_loaded + rows_rejected:
            raise AssertionError("Row reconciliation failed after duplicate checks.")

        if raw_rows:
            con.executemany(
                "INSERT INTO raw_dockets VALUES (?, ?, ?, ?, ?)",
                [(sf, rn, rid, payload, finished_at)
                 for sf, rn, rid, payload in raw_rows],
            )
        if accepted_rows:
            con.executemany(
                "INSERT INTO dockets_loaded VALUES (?, ?, ?, ?, ?)",
                [(payload, sf, rn, rid, finished_at)
                 for payload, sf, rn, rid in accepted_rows],
            )
        if rejected_rows:
            con.executemany(
                "INSERT INTO rejected_dockets VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(*row, finished_at) for row in rejected_rows],
            )

        con.execute("""
            INSERT INTO run_log
                (run_id, source_file, rows_read, rows_loaded, rows_rejected, started_at, finished_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [
            run_id, source_file, rows_read, rows_loaded, rows_rejected,
            started_at, finished_at,
        ])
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
        "rows_rejected": rows_rejected,
    }