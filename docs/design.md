# CivicPulse Phase 1 — Data Warehouse and Validation Design

**Client:** Vidarbha Urja Vitaran Limited (VUVL)  
**Project:** CivicPulse Phase 1  
**Status:** Draft — pending mentor and client approval  
**Database:** DuckDB

## 1. Purpose

This document defines the proposed data warehouse structure, data validation rules, rejection reason codes, and reporting approach for the VUVL electricity complaint docket dataset.

The primary business question is:

> Are rural consumers waiting longer than the permitted restoration standard, and where?

The design must preserve source data, prevent duplicate loads, make rejected records traceable, and ensure that reported measures can be reproduced.

## 2. Source data and observed profile

The source ZIP contains 12 monthly docket CSV files covering November 2025 to October 2026, plus one restoration-target CSV.

Observed profile:

| Item | Observed result |
|---|---:|
| Total docket rows | 36,518 |
| Rows with `CLOSED_AT` | 33,402 |
| Rows without `CLOSED_AT` | 3,116 |
| Repeated `DOCKET_NO` values | 0 |
| Missing `SUBDIVISION` | 1,472 |
| Missing `FEEDER` | 24,950 |
| Missing `CONS_CAT` | 754 |
| Closure-before-registration timestamps | 313 |

All 36,518 `LOGGED_AT` values and all 33,402 non-empty `CLOSED_AT` values parsed using the identified source timestamp formats.

The status and closure timestamp profile is consistent:

- All 33,402 `CLOSED` rows have a closure timestamp.
- All 1,261 `IN PROGRESS` rows have no closure timestamp.
- All 1,855 `OPEN` rows have no closure timestamp.

There are 313 rows where `CLOSED_AT` is earlier than `LOGGED_AT`. These must be flagged for investigation; timestamps must not be silently corrected.

### Important source observations

- `NATURE` contains spelling and naming variations. Values must be preserved, and category consolidation must follow an approved mapping.
- `BILLING` and `NEW CONNECTION` appear in the docket data but do not appear in the supplied restoration-target file.
- `TEST` appears in 119 rows. Its treatment requires an approved business rule.
- Some subdivision values appear to be naming variants, but they must not be merged without confirmation.
- `FEEDER` is missing in many records. A missing feeder code does not automatically make a docket unusable for docket-level reporting.
- The source does not contain an explicit urban/rural field.

## 3. Data processing flow

The proposed processing sequence is:

1. Discover monthly source files.
2. Register a pipeline run.
3. Read one monthly file and preserve its source identity.
4. Validate structure, required fields, data types, and business rules.
5. Record rejected rows using reason codes and source-row references.
6. Transform valid records into warehouse dimensions and facts.
7. Build reporting measures from the warehouse.
8. Record load counts and pipeline status.

The pipeline must be idempotent: loading the same monthly file again must not create duplicate warehouse records.

For every file:

`Rows read = Rows loaded + Rows rejected`

A failed run must also be recorded in the pipeline run log.

## 4. Proposed DuckDB tables

### 4.1 `raw_dockets`

**Grain:** One row per source docket record.

Purpose: Preserve the original source fields for traceability and reprocessing.

| Column | Purpose |
|---|---|
| `source_file` | Original CSV filename |
| `source_row_number` | Row number within the source file |
| `load_run_id` | Pipeline run identifier |
| `loaded_at` | Ingestion timestamp |
| `docket_no` | Source docket number |
| `logged_at_raw` | Original registration timestamp |
| `closed_at_raw` | Original closure timestamp |
| `nature_raw` | Original complaint category |
| `subdivision_raw` | Original subdivision |
| `status_raw` | Original status |
| `mode_raw` | Original complaint channel |
| `consumer_name_raw` | Original consumer name |
| `contact_raw` | Original contact value |
| `feeder_raw` | Original feeder code |
| `cons_cat_raw` | Original consumer category |

**Privacy:** This is the restricted raw layer. Consumer names and contact details must not be copied into warehouse facts, dimensions, dashboard datasets, reports, or rejection records.

### 4.2 `rejected_dockets`

**Grain:** One row per rejected source record per validation outcome.

Purpose: Track records that cannot safely enter the analytical warehouse.

| Column | Purpose |
|---|---|
| `source_file` | Original CSV filename |
| `source_row_number` | Source row reference |
| `load_run_id` | Pipeline run identifier |
| `reason_code` | Standardized validation code |
| `reason_detail` | Short explanation of the failure |
| `rejected_at` | Time the rejection was recorded |

Do not duplicate consumer names or contact details into this table. The source record can be retrieved from the restricted raw layer using its source reference.

### 4.3 `pipeline_run_log`

**Grain:** One row per file-processing attempt.

| Column | Purpose |
|---|---|
| `load_run_id` | Unique run identifier |
| `source_file` | File being processed |
| `source_month` | Month represented by the file |
| `started_at` | Run start time |
| `completed_at` | Run completion time |
| `rows_read` | Number of source rows read |
| `rows_loaded` | Number of records accepted |
| `rows_rejected` | Number of records rejected |
| `run_status` | Success or failure |
| `error_message` | Failure details, if applicable |

The log must support verification of the row-count reconciliation for every file.

### 4.4 `dim_nature`

**Grain:** One row per approved complaint category.

| Column | Purpose |
|---|---|
| `nature_id` | Primary key |
| `nature_source_value` | Original source category |
| `nature_standardized` | Approved standardized category |
| `is_target_available` | Whether a restoration target exists |

Source values must remain traceable. Similar-looking categories must not be merged without approval.

### 4.5 `dim_subdivision`

**Grain:** One row per approved subdivision.

| Column | Purpose |
|---|---|
| `subdivision_id` | Primary key |
| `subdivision_source_value` | Original subdivision value |
| `subdivision_standardized` | Approved subdivision name |
| `is_allocated` | Whether the record maps to an approved subdivision |

Missing subdivision values must remain identifiable. They must not be assigned to a real subdivision without evidence or approval.

### 4.6 `dim_consumer_category`

**Grain:** One row per approved consumer category.

| Column | Purpose |
|---|---|
| `consumer_category_id` | Primary key |
| `consumer_category_code` | Source category code |
| `consumer_category_name` | Approved description |

The source contains categories such as `RES`, `COM`, `IND`, and `AG`, along with missing values.

Consumer category must not be treated as a substitute for urban/rural classification.

### 4.7 `dim_restoration_target`

**Grain:** One row per complaint category and consumer-area classification for which a target is supplied and approved.

| Column | Purpose |
|---|---|
| `target_id` | Primary key |
| `nature_id` | Complaint category |
| `area_type` | Urban or rural |
| `allowed_hours` | Supplied restoration limit in hours |
| `source_file` | Target source filename |

The supplied target CSV is the source of restoration limits. No target should be invented for a category that is absent from that file.

### 4.8 `fact_dockets`

**Grain:** One row per unique docket.

Purpose: Support docket-level operational reporting.

| Column | Purpose |
|---|---|
| `docket_no` | Docket identifier |
| `logged_at` | Parsed registration timestamp |
| `closed_at` | Parsed closure timestamp, nullable |
| `nature_id` | Complaint category reference |
| `subdivision_id` | Subdivision reference |
| `consumer_category_id` | Consumer category reference |
| `status` | Approved docket status |
| `mode` | Complaint channel |
| `feeder_code` | Feeder identifier, nullable |
| `closure_duration_hours` | Elapsed time between registration and closure |
| `source_file` | Source filename |
| `source_row_number` | Source row reference |
| `load_run_id` | Pipeline run identifier |

Consumer names and contact details are excluded from this analytical fact table.

### 4.9 Feeder-event data — deferred

The client has stated that one feeder fault can generate multiple dockets.

The current source schema does not provide a confirmed feeder-event identifier or a reliable mapping from dockets to actual fault events.

Therefore, an event-level fact table must not be populated by assuming that each docket represents one event. Its grain, event identifier, and docket-to-event relationship require client confirmation.

## 5. Validation reason codes

The following are proposed codes for review. They are not yet client-approved.

| Reason code | Condition | Proposed handling |
|---|---|---|
| `MISSING_DOCKET_NO` | Docket number is blank | Reject |
| `MISSING_LOGGED_AT` | Registration timestamp is blank | Reject |
| `INVALID_LOGGED_AT` | Registration timestamp cannot be parsed | Reject |
| `INVALID_CLOSED_AT` | Non-empty closure timestamp cannot be parsed | Reject |
| `UNKNOWN_STATUS` | Status is not in the approved status list | Reject or hold for review |
| `MISSING_NATURE` | Complaint category is blank | Reject |
| `UNKNOWN_NATURE` | Complaint category has no approved mapping | Hold for review |
| `MISSING_SUBDIVISION` | Subdivision is blank | Hold for review or reject, subject to approval |
| `UNKNOWN_SUBDIVISION` | Subdivision has no approved mapping | Hold for review |
| `MISSING_CONS_CAT` | Consumer category is blank | Hold for review |
| `UNKNOWN_CONS_CAT` | Consumer category has no approved mapping | Hold for review |
| `CLOSED_WITHOUT_CLOSED_AT` | Status is CLOSED but closure timestamp is missing | Reject |
| `OPEN_WITH_CLOSED_AT` | Status is OPEN or IN PROGRESS but closure timestamp is present | Hold for review |
| `CLOSED_BEFORE_LOGGED_AT` | Closure timestamp is earlier than registration timestamp | Hold for investigation |
| `DUPLICATE_DOCKET_NO` | Docket number already exists in the accepted dataset | Reject duplicate load |

### Conditions that should not automatically cause rejection

- Missing feeder code: retain the docket for docket-level analysis, while marking feeder-level linkage as unavailable.
- Missing restoration target: retain the docket, but do not calculate target-compliance status until a valid target is available.
- `TEST` category: follow the client's approved treatment; do not silently delete it.
- Naming variations: preserve source values until a standardization mapping is approved.

A row may have more than one validation issue. The implementation must document whether it records all applicable reason codes or applies a defined primary-reason priority.

## 6. Reporting and measure design

Measures must be defined once and computed in one place.

Proposed measures:

| Measure | Definition |
|---|---|
| Docket volume | Count of eligible dockets in the selected period |
| Median closure time | Median elapsed hours from `logged_at` to `closed_at` for eligible closed dockets |
| P90 closure time | 90th percentile elapsed hours for eligible closed dockets |
| Open backlog | Count of eligible dockets not closed as of the reporting cut-off |
| Within-target share | Eligible closed dockets meeting the applicable approved restoration target divided by eligible closed dockets with a valid target |

The dashboard should support date, complaint category, subdivision, and area-type filters, subject to approved mappings.

Daily summaries should be derived from documented SQL. A daily summary view or table may include date, subdivision, area type, complaint category, docket volume, median closure time, P90 closure time, open backlog, and within-target share.

Docket-level closure measures must be clearly labelled as docket measures. They must not be presented as feeder-event restoration performance unless the client confirms that the closure timestamp and docket-to-event relationship support that interpretation.

## 7. Business questions requiring approval

The following decisions are required before finalizing the analytical rules:

1. **Restoration timestamp:** Does `CLOSED_AT` represent actual supply restoration, or only administrative docket closure?
2. **Urban/rural classification:** What authoritative source or mapping identifies each consumer or docket as urban or rural?
3. **Subdivision variants:** Which subdivision names should be treated as aliases, and what should happen to missing subdivision values?
4. **Feeder events:** How should multiple dockets be associated with one feeder fault or restoration event?
5. **Planned shutdowns:** Where is the planned-shutdown information stored, and how should affected dockets be excluded from restoration-standard calculations?
6. **Consumer categories:** What restoration classification applies to agricultural consumers, and are there category-specific rules?
7. **Unmapped categories:** How should `BILLING`, `NEW CONNECTION`, and `TEST` records be treated?
8. **Timestamp anomalies:** Should the 313 closure-before-registration records be quarantined, corrected by an approved rule, or retained with an exception flag?
9. **Source-month alignment:** Should records whose registration dates do not fall within the month named by their source file be accepted, flagged, or assigned according to another rule?

These decisions must be documented before the relevant business rules are treated as final.

## 8. Idempotency, privacy, and reproducibility

- Use a deterministic source identity, such as `source_file` plus `source_row_number`, to trace each raw record.
- Enforce uniqueness for accepted docket identifiers where the client confirms docket number is globally unique.
- Reprocessing an already-loaded file must not add duplicate facts.
- Record every load attempt, including failures.
- Preserve original raw values and avoid silent data corrections.
- Keep consumer personal information restricted to the raw layer.
- Generate analytical outputs without consumer names or contact details.
- Keep SQL definitions for warehouse transformations and measures in version control.
- Ensure dashboard figures can be reproduced from the warehouse using documented SQL.

## 9. Approval status

This is a proposed design, not an approved business-rule specification.

Approval is required for the table structure, validation handling, category mappings, urban/rural classification, restoration timestamp interpretation, planned-shutdown exclusion, and event-level reporting approach.

**Next milestone:** Obtain mentor/client feedback and update this document before implementing the warehouse schema and validation logic.

### 4.10 `daily_service_summary`

**Grain:** One row per date, subdivision, area type, and complaint category.

| Column | Purpose |
|---|---|
| `summary_date` | Reporting date |
| `subdivision_id` | Subdivision reference |
| `area_type` | Urban or rural classification |
| `nature_id` | Complaint category reference |
| `docket_volume` | Number of eligible dockets |
| `median_closure_hours` | Median closure duration |
| `p90_closure_hours` | 90th percentile closure duration |
| `open_backlog` | Number of open dockets at the reporting cut-off |
| `within_target_share` | Share of eligible closed dockets meeting the applicable target |

This table must be derived from documented SQL and use approved urban/rural mappings and restoration targets.

## 10. Rejects-table implementation and verification

The loader implements the operational split below:

- `raw_dockets` stores every source CSV row, including original values, with `source_file`, `source_row_number`, and `load_run_id`. This is the restricted raw layer and may contain personal information.
- `dockets_loaded` stores accepted rows with consumer name and contact columns excluded.
- `rejected_dockets` stores one primary `reason_code`, `reason_detail`, `disposition` (`REJECT` or `HOLD`), source filename, source row number, and run identifier. It does not copy the source payload or personal information.
- `run_log` stores per-file row counts and timestamps.

The implementation applies a deterministic first-match validation priority. It records missing docket numbers, duplicate docket numbers, missing or invalid registration timestamps, invalid closure timestamps, unrecognized statuses, missing complaint nature, CLOSED records without closure timestamps, OPEN/IN PROGRESS records with closure timestamps, closure-before-registration anomalies, and missing subdivision or consumer category values. Conditions described as requiring review in Section 5 receive `HOLD`; hard validation failures receive `REJECT`. Optional feeder values are not a rejection condition.

Only one primary reason is stored per source row in this implementation. The raw source record remains available by source filename and row number. Reprocessing a file replaces that file's raw, accepted, rejected, and run-log partitions in a single transaction.

The checks verify that every reject has a reason code and source reference, each file's raw count equals its loaded plus rejected count, and the global raw count equals the global loaded plus rejected count.

This implementation does not change the approval status of the design or business rules. The document remains a draft pending mentor/client approval.
