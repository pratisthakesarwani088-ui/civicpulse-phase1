
import pandas as pd


def _parse_dates(series):
    """Parse dates that use different formats."""
    try:
        return pd.to_datetime(
            series,
            errors="coerce",
            dayfirst=True,
            format="mixed"
        )
    except (TypeError, ValueError):
        return pd.to_datetime(
            series,
            errors="coerce",
            dayfirst=True
        )


def _eligible_dockets(df):
    """Remove planned shutdown dockets if a shutdown flag exists."""
    data = df.copy()

    shutdown_columns = [
        "IS_PLANNED_SHUTDOWN",
        "PLANNED_SHUTDOWN",
        "IS_SHUTDOWN"
    ]

    for column in shutdown_columns:
        if column in data.columns:
            values = data[column].astype(str).str.strip().str.lower()
            data = data[
                ~values.isin(["true", "1", "yes", "y"])
            ]
            break

    return data


def _normalise_nature(series):
    """Standardise complaint names for matching targets."""
    values = series.astype(str).str.strip().str.upper()

    mapping = {
        "NO SUPPLY - AREA": "NO SUPPLY",
        "NO SUPPLY (FOC)": "NO SUPPLY",
        "SUPPLY FAILURE": "NO SUPPLY",
        "LOW VOLTAGE": "VOLTAGE",
        "VOLTAGE FLUCTUATION": "VOLTAGE",
        "METER FAULTY": "METER"
    }

    return values.replace(mapping)


def _closed_dockets(df):
    """Return closed dockets with valid closure durations."""
    data = _eligible_dockets(df).copy()

    logged = _parse_dates(data["LOGGED_AT"])
    closed = _parse_dates(data["CLOSED_AT"])

    data["HOURS_TO_CLOSE"] = (
        (closed - logged).dt.total_seconds() / 3600
    )

    data = data[
        data["HOURS_TO_CLOSE"].notna()
        & (data["HOURS_TO_CLOSE"] >= 0)
    ]

    return data


def volume(df):
    """Return the total number of eligible dockets."""
    data = _eligible_dockets(df)
    return int(len(data))


def median_hours_to_close(df):
    """Return the median closure time in hours."""
    data = _closed_dockets(df)

    if data.empty:
        return 0.0

    return float(data["HOURS_TO_CLOSE"].median())


def p90_hours_to_close(df):
    """Return the 90th percentile closure time in hours."""
    data = _closed_dockets(df)

    if data.empty:
        return 0.0

    return float(data["HOURS_TO_CLOSE"].quantile(0.90))


def open_backlog(df):
    """Return the number of dockets that are still open."""
    data = _eligible_dockets(df)

    status = data["STATUS"].astype(str).str.strip().str.upper()

    return int(
        status.isin(["OPEN", "IN PROGRESS"]).sum()
    )


def share_closed_within_standard(df, targets):
    """
    Return the percentage of closed dockets meeting their standard.

    Requires an URBAN_RURAL or AREA_TYPE column containing
    URBAN or RURAL for each docket.
    """
    data = _closed_dockets(df).copy()
    target_data = targets.copy()

    if "URBAN_RURAL" in data.columns:
        area_column = "URBAN_RURAL"
    elif "AREA_TYPE" in data.columns:
        area_column = "AREA_TYPE"
    else:
        raise ValueError(
            "Urban/rural classification is missing. "
            "Add an URBAN_RURAL or AREA_TYPE column."
        )

    required_columns = [
        "NATURE",
        "URBAN_HRS",
        "RURAL_HRS"
    ]

    for column in required_columns:
        if column not in target_data.columns:
            raise ValueError(
                f"Targets file is missing column: {column}"
            )

    data["NATURE_KEY"] = _normalise_nature(data["NATURE"])
    target_data["NATURE_KEY"] = _normalise_nature(
        target_data["NATURE"]
    )

    data["AREA_KEY"] = (
        data[area_column].astype(str).str.strip().str.upper()
    )

    data = data.merge(
        target_data[
            ["NATURE_KEY", "URBAN_HRS", "RURAL_HRS"]
        ],
        on="NATURE_KEY",
        how="inner"
    )

    data["TARGET_HOURS"] = pd.NA

    urban = data["AREA_KEY"] == "URBAN"
    rural = data["AREA_KEY"] == "RURAL"

    data.loc[urban, "TARGET_HOURS"] = data.loc[
        urban, "URBAN_HRS"
    ]

    data.loc[rural, "TARGET_HOURS"] = data.loc[
        rural, "RURAL_HRS"
    ]

    data["TARGET_HOURS"] = pd.to_numeric(
        data["TARGET_HOURS"],
        errors="coerce"
    )

    data = data.dropna(subset=["TARGET_HOURS"])

    if data.empty:
        return 0.0

    successful = (
        data["HOURS_TO_CLOSE"] <= data["TARGET_HOURS"]
    )

    return float(successful.mean() * 100)


def run(df, targets=None):
    """Calculate all available measures and return their results."""
    results = {
        "volume": volume(df),
        "median_hours_to_close": median_hours_to_close(df),
        "p90_hours_to_close": p90_hours_to_close(df),
        "open_backlog": open_backlog(df)
    }

    if targets is not None:
        results["share_closed_within_standard"] = (
            share_closed_within_standard(df, targets)
        )

    return results
