
import pandas as pd
import pytest

from src.measures import (
    volume,
    median_hours_to_close,
    p90_hours_to_close,
    open_backlog,
    share_closed_within_standard,
    run
)


@pytest.fixture
def sample_data():
    """Create sample docket records for testing."""
    return pd.DataFrame({
        "DOCKET_NO": ["D001", "D002", "D003", "D004"],

        "LOGGED_AT": [
            "01-11-2025 08:00",
            "01-11-2025 08:00",
            "01-11-2025 08:00",
            "01-11-2025 08:00"
        ],

        "CLOSED_AT": [
            "01-11-2025 10:00",
            "01-11-2025 16:00",
            "01-11-2025 12:00",
            None
        ],

        "NATURE": [
            "NO SUPPLY",
            "NO SUPPLY",
            "NO SUPPLY",
            "NO SUPPLY"
        ],

        "STATUS": [
            "CLOSED",
            "CLOSED",
            "CLOSED",
            "OPEN"
        ],

        "URBAN_RURAL": [
            "URBAN",
            "RURAL",
            "URBAN",
            "URBAN"
        ]
    })


@pytest.fixture
def sample_targets():
    """Create sample urban and rural targets."""
    return pd.DataFrame({
        "NATURE": ["NO SUPPLY"],
        "URBAN_HRS": [5],
        "RURAL_HRS": [6]
    })


def test_volume(sample_data):
    assert volume(sample_data) == 4


def test_median_hours_to_close(sample_data):
    # Closure times: 2, 8 and 4 hours.
    assert median_hours_to_close(sample_data) == 4.0


def test_p90_hours_to_close(sample_data):
    # 90th percentile of 2, 4 and 8 is 7.2.
    assert p90_hours_to_close(sample_data) == pytest.approx(7.2)


def test_open_backlog(sample_data):
    assert open_backlog(sample_data) == 1


def test_share_closed_within_standard(
    sample_data,
    sample_targets
):
    # Two of three closed dockets meet their standards.
    result = share_closed_within_standard(
        sample_data,
        sample_targets
    )

    assert result == pytest.approx(66.6666667)


def test_run_function(sample_data, sample_targets):
    result = run(sample_data, sample_targets)

    assert result["volume"] == 4
    assert result["median_hours_to_close"] == 4.0
    assert result["p90_hours_to_close"] == pytest.approx(7.2)
    assert result["open_backlog"] == 1
    assert result["share_closed_within_standard"] == pytest.approx(
        66.6666667
    )
