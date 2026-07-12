"""
executor.py — Deterministic pandas query execution against the cached Argo index.

No LLM involvement here. The Intent has already been validated.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from core.regions import get_bbox
from core.dacs import get_all_codes
from core.schema import Intent, TimeRange, TimeRangeType


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

DEFAULT_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "cache" / "argo_bgc_index.parquet"


# ---------------------------------------------------------------------------
# Index loading
# ---------------------------------------------------------------------------


def load_index(path: Path = DEFAULT_CACHE_PATH) -> pd.DataFrame:
    """Load the cached Argo index from Parquet.

    Raises FileNotFoundError if cache doesn't exist yet
    (run data/refresh_index.py first).
    """
    if not path.exists():
        raise FileNotFoundError(
            f"Cached index not found at {path}. "
            "Run 'python data/refresh_index.py' to build the cache."
        )
    df = pd.read_parquet(path)

    # Normalize column names (Argo index columns can vary slightly)
    # Ensure a 'date' column exists as datetime
    date_candidates = ["date", "date_update", "profile_date"]
    for col in date_candidates:
        if col in df.columns:
            df["date"] = pd.to_datetime(df[col], errors="coerce")
            break

    # Ensure institution column is consistently named
    inst_candidates = ["institution", "institution_code", "dac"]
    for col in inst_candidates:
        if col in df.columns and col != "institution":
            df["institution"] = df[col]
            break

    return df


# ---------------------------------------------------------------------------
# Time range resolution
# ---------------------------------------------------------------------------


def resolve_time_range(tr: TimeRange) -> tuple[datetime, datetime]:
    """Convert a TimeRange to (start, end) datetime pair."""
    now = datetime.utcnow()

    if tr.type == TimeRangeType.ABSOLUTE:
        start = pd.to_datetime(tr.start)
        end = pd.to_datetime(tr.end)
        return start, end

    # Relative
    value = tr.value or "all"
    if value == "all":
        return datetime(1990, 1, 1), now

    years = int(value.replace("y", ""))
    start = now - timedelta(days=years * 365)
    return start, now


# ---------------------------------------------------------------------------
# Main executor
# ---------------------------------------------------------------------------


def execute(intent: Intent, df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Execute a validated intent against the Argo index.

    Parameters
    ----------
    intent : Intent
        Validated query intent from schema.validate_intent().
    df : pd.DataFrame, optional
        Pre-loaded index DataFrame. If None, loads from default cache.

    Returns
    -------
    pd.DataFrame
        Result table ready for display / charting.
    """
    if df is None:
        df = load_index()

    # --- Spatial filter ---
    bbox = get_bbox(intent.region)
    mask = (
        df["longitude"].between(bbox.lon_min, bbox.lon_max)
        & df["latitude"].between(bbox.lat_min, bbox.lat_max)
    )

    # --- Temporal filter ---
    start, end = resolve_time_range(intent.time_range)
    if "date" in df.columns:
        mask = mask & df["date"].between(start, end)

    sub = df[mask].copy()

    # --- Parameter filter ---
    if intent.filters.has_parameter:
        param = intent.filters.has_parameter.upper()
        if "parameters" in sub.columns:
            sub = sub[sub["parameters"].str.contains(param, case=False, na=False)]

    # --- DAC comparison mode ---
    if intent.compare and intent.filters.dac:
        target_dac = intent.filters.dac
        target_codes = get_all_codes(target_dac)
        display_name = target_codes[0]  # use canonical code as label
        sub_target = sub[sub["institution"].isin(target_codes)]
        sub_other = sub[~sub["institution"].isin(target_codes)]

        if intent.metric == "count_distinct_platforms":
            return pd.DataFrame({
                "group": [display_name, "other_dacs"],
                "float_count": [
                    sub_target["platform_number"].nunique(),
                    sub_other["platform_number"].nunique(),
                ],
            })
        elif intent.metric == "count_profiles":
            return pd.DataFrame({
                "group": [display_name, "other_dacs"],
                "profile_count": [len(sub_target), len(sub_other)],
            })

    # --- DAC filter (non-comparison) ---
    if intent.filters.dac and not intent.compare:
        target_codes = get_all_codes(intent.filters.dac)
        sub = sub[sub["institution"].isin(target_codes)]

    # --- Group-by ---
    if intent.group_by and intent.group_by != "none":
        group_col = _resolve_group_column(intent.group_by, sub)

        if intent.metric == "count_distinct_platforms":
            result = (
                sub.groupby(group_col)["platform_number"]
                .nunique()
                .reset_index()
                .rename(columns={"platform_number": "float_count"})
            )
        elif intent.metric == "count_profiles":
            result = (
                sub.groupby(group_col)
                .size()
                .reset_index(name="profile_count")
            )
        elif intent.metric == "count_by_parameter":
            if "parameters" in sub.columns:
                # Explode parameters and count
                exploded = sub.assign(
                    parameter=sub["parameters"].str.split(r"\s+")
                ).explode("parameter")
                result = (
                    exploded.groupby("parameter")["platform_number"]
                    .nunique()
                    .reset_index()
                    .rename(columns={"platform_number": "float_count"})
                    .sort_values("float_count", ascending=False)
                )
            else:
                result = pd.DataFrame({"error": ["No 'parameters' column in index"]})
        else:
            result = sub.groupby(group_col).size().reset_index(name="count")

        return result.reset_index(drop=True)

    # --- No group-by: aggregate ---
    if intent.metric == "count_distinct_platforms":
        count = sub["platform_number"].nunique()
        return pd.DataFrame({"metric": ["distinct_floats"], "value": [count]})
    elif intent.metric == "count_profiles":
        return pd.DataFrame({"metric": ["total_profiles"], "value": [len(sub)]})
    elif intent.metric == "count_by_parameter":
        if "parameters" in sub.columns:
            exploded = sub.assign(
                parameter=sub["parameters"].str.split(r"\s+")
            ).explode("parameter")
            result = (
                exploded.groupby("parameter")["platform_number"]
                .nunique()
                .reset_index()
                .rename(columns={"platform_number": "float_count"})
                .sort_values("float_count", ascending=False)
            )
            return result.reset_index(drop=True)

    return sub


def _resolve_group_column(group_by: str, df: pd.DataFrame) -> str:
    """Map group_by intent value to actual DataFrame column, creating it if needed."""
    if group_by == "dac":
        return "institution"
    elif group_by == "year":
        if "year" not in df.columns and "date" in df.columns:
            df["year"] = df["date"].dt.year
        return "year"
    elif group_by == "month":
        if "month" not in df.columns and "date" in df.columns:
            df["month"] = df["date"].dt.to_period("M").astype(str)
        return "month"
    elif group_by == "parameter":
        return "parameters"
    elif group_by == "data_mode":
        # Try common column names
        for col in ["parameter_data_mode", "data_mode"]:
            if col in df.columns:
                return col
        return "data_mode"
    return group_by
