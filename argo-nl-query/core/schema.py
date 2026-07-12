"""
schema.py — Intent JSON schema definition and validation.

The LLM's only job is to produce a JSON object matching this schema.
This module validates that output before it ever reaches the executor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from core.regions import REGIONS, resolve_region
from core.dacs import resolve_dac


# ---------------------------------------------------------------------------
# Enums — restricted vocabularies
# ---------------------------------------------------------------------------


class TimeRangeType(str, Enum):
    RELATIVE = "relative"
    ABSOLUTE = "absolute"


# Allowed relative time values (deterministic parsing, no LLM date math)
ALLOWED_RELATIVE_VALUES = {"1y", "2y", "3y", "5y", "10y", "all"}


class Metric(str, Enum):
    COUNT_DISTINCT_PLATFORMS = "count_distinct_platforms"
    COUNT_PROFILES = "count_profiles"
    COUNT_BY_PARAMETER = "count_by_parameter"
    AVG_VALUE = "avg_value"  # v2 — flag as unsupported for now


class GroupBy(str, Enum):
    DAC = "dac"
    YEAR = "year"
    MONTH = "month"
    PARAMETER = "parameter"
    DATA_MODE = "data_mode"
    NONE = "none"


# ---------------------------------------------------------------------------
# Intent dataclass
# ---------------------------------------------------------------------------


@dataclass
class TimeRange:
    type: TimeRangeType
    value: str | None = None  # e.g. "5y" for relative
    start: str | None = None  # ISO date string for absolute
    end: str | None = None    # ISO date string for absolute


@dataclass
class Filters:
    dac: str | None = None          # canonical DAC code (e.g. "IF")
    has_parameter: str | None = None  # e.g. "DOXY", "NITRATE"


@dataclass
class Intent:
    """Validated query intent — safe to pass to the executor."""
    time_range: TimeRange
    region: str  # canonical region slug
    filters: Filters = field(default_factory=Filters)
    group_by: str = "none"
    metric: str = "count_distinct_platforms"
    compare: bool = False


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class ValidationError(Exception):
    """Raised when LLM output fails schema validation."""
    pass


def validate_intent(raw: dict[str, Any]) -> Intent:
    """Validate raw LLM JSON output and return a typed Intent.

    Raises ValidationError with a human-readable message on failure,
    which can be fed back to the LLM for retry.
    """
    errors: list[str] = []

    # --- time_range ---
    tr_raw = raw.get("time_range", {})
    if not isinstance(tr_raw, dict):
        errors.append("'time_range' must be an object.")
        tr_raw = {}

    tr_type_str = tr_raw.get("type", "relative")
    try:
        tr_type = TimeRangeType(tr_type_str)
    except ValueError:
        errors.append(
            f"'time_range.type' must be 'relative' or 'absolute', got '{tr_type_str}'."
        )
        tr_type = TimeRangeType.RELATIVE

    tr_value = tr_raw.get("value")
    tr_start = tr_raw.get("start")
    tr_end = tr_raw.get("end")

    if tr_type == TimeRangeType.RELATIVE:
        if tr_value not in ALLOWED_RELATIVE_VALUES:
            errors.append(
                f"'time_range.value' must be one of {sorted(ALLOWED_RELATIVE_VALUES)}, "
                f"got '{tr_value}'."
            )
    elif tr_type == TimeRangeType.ABSOLUTE:
        if not tr_start or not tr_end:
            errors.append(
                "'time_range.start' and 'time_range.end' are required for absolute ranges."
            )

    time_range = TimeRange(type=tr_type, value=tr_value, start=tr_start, end=tr_end)

    # --- region ---
    region_raw = raw.get("region", "")
    region_slug = resolve_region(str(region_raw)) if region_raw else None
    if region_slug is None:
        errors.append(
            f"Unrecognized region '{region_raw}'. "
            f"Valid regions: {sorted(REGIONS.keys())}."
        )
        # Default to indian_ocean with warning
        region_slug = "indian_ocean"

    # --- filters ---
    filters_raw = raw.get("filters", {}) or {}
    dac_raw = filters_raw.get("dac")
    dac_code = None
    if dac_raw:
        dac_code = resolve_dac(str(dac_raw))
        if dac_code is None:
            errors.append(
                f"Unrecognized DAC '{dac_raw}'. Use a known institution code or name."
            )

    has_param = filters_raw.get("has_parameter")
    filters = Filters(dac=dac_code, has_parameter=has_param)

    # --- group_by ---
    group_by_raw = raw.get("group_by", "none") or "none"
    try:
        group_by = GroupBy(group_by_raw).value
    except ValueError:
        errors.append(
            f"'group_by' must be one of {[g.value for g in GroupBy]}, got '{group_by_raw}'."
        )
        group_by = "none"

    # --- metric ---
    metric_raw = raw.get("metric", "count_distinct_platforms") or "count_distinct_platforms"
    try:
        metric = Metric(metric_raw)
    except ValueError:
        errors.append(
            f"'metric' must be one of {[m.value for m in Metric]}, got '{metric_raw}'."
        )
        metric = Metric.COUNT_DISTINCT_PLATFORMS

    if metric == Metric.AVG_VALUE:
        errors.append("'avg_value' metric is not supported in v1. Use count-based metrics.")

    # --- compare ---
    compare = bool(raw.get("compare", False))

    # --- Raise if hard errors ---
    if errors:
        raise ValidationError("Intent validation failed:\n- " + "\n- ".join(errors))

    return Intent(
        time_range=time_range,
        region=region_slug,
        filters=filters,
        group_by=group_by,
        metric=metric.value,
        compare=compare,
    )
