"""
charts.py — Auto-pick visualization type and render Plotly charts.

Rule-based, not LLM-driven — deterministic and fast.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


# ---------------------------------------------------------------------------
# Chart type selection
# ---------------------------------------------------------------------------

ChartType = str  # "bar", "line", "map", "none"


def pick_chart(result_df: pd.DataFrame) -> ChartType:
    """Auto-pick the best chart type based on result shape.

    Rules:
        - Time series (year/month column) → line chart
        - Single row / single number → no chart
        - Lat/lon columns present → map scatter
        - Otherwise → bar chart
    """
    if result_df is None or result_df.empty:
        return "none"

    cols = set(result_df.columns)

    # Single number result
    if len(result_df) <= 1 and "value" in cols:
        return "none"

    # Time series
    if "year" in cols or "month" in cols or "date" in cols:
        return "line"

    # Spatial data
    if "latitude" in cols and "longitude" in cols:
        return "map"

    # Default: bar chart for categorical comparisons
    return "bar"


# ---------------------------------------------------------------------------
# Chart rendering
# ---------------------------------------------------------------------------


def render_chart(
    result_df: pd.DataFrame,
    chart_type: ChartType | None = None,
    title: str = "Query Result",
    save_path: Path | None = None,
) -> go.Figure | None:
    """Render a Plotly figure based on result data.

    Parameters
    ----------
    result_df : pd.DataFrame
        The query result to visualize.
    chart_type : str, optional
        Override auto-pick. If None, auto-detects.
    title : str
        Chart title.
    save_path : Path, optional
        If provided, saves chart as HTML file.

    Returns
    -------
    go.Figure or None
        Plotly figure object, or None if chart_type is "none".
    """
    if chart_type is None:
        chart_type = pick_chart(result_df)

    if chart_type == "none":
        return None

    fig = None

    if chart_type == "bar":
        fig = _render_bar(result_df, title)
    elif chart_type == "line":
        fig = _render_line(result_df, title)
    elif chart_type == "map":
        fig = _render_map(result_df, title)

    if fig and save_path:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        fig.write_html(str(save_path))

    return fig


def _render_bar(df: pd.DataFrame, title: str) -> go.Figure:
    """Render a bar chart from result DataFrame."""
    # Identify x and y columns
    x_col = _find_category_column(df)
    y_col = _find_value_column(df)

    fig = px.bar(
        df,
        x=x_col,
        y=y_col,
        title=title,
        text_auto=True,
    )
    fig.update_layout(xaxis_title=x_col, yaxis_title=y_col)
    return fig


def _render_line(df: pd.DataFrame, title: str) -> go.Figure:
    """Render a line chart (time series)."""
    # Find time column
    time_col = None
    for col in ["year", "month", "date"]:
        if col in df.columns:
            time_col = col
            break

    y_col = _find_value_column(df)

    fig = px.line(
        df.sort_values(time_col),
        x=time_col,
        y=y_col,
        title=title,
        markers=True,
    )
    return fig


def _render_map(df: pd.DataFrame, title: str) -> go.Figure:
    """Render a geographic scatter map."""
    fig = px.scatter_geo(
        df,
        lat="latitude",
        lon="longitude",
        title=title,
        projection="natural earth",
        scope="asia",
    )
    # Focus on Indian Ocean region
    fig.update_geos(
        lonaxis_range=[20, 150],
        lataxis_range=[-60, 30],
    )
    return fig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_category_column(df: pd.DataFrame) -> str:
    """Find the best column to use as x-axis (categorical)."""
    priority = ["group", "institution", "dac", "parameter", "region", "data_mode"]
    for col in priority:
        if col in df.columns:
            return col
    # Fall back to first non-numeric column
    for col in df.columns:
        if df[col].dtype == object:
            return col
    return df.columns[0]


def _find_value_column(df: pd.DataFrame) -> str:
    """Find the best column to use as y-axis (numeric value)."""
    priority = ["float_count", "profile_count", "count", "value"]
    for col in priority:
        if col in df.columns:
            return col
    # Fall back to first numeric column
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            return col
    return df.columns[-1]
