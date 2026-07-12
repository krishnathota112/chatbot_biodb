"""
cli.py — Terminal entrypoint for Argo NL Query.

Interactive loop: user types a question → get answer + chart + suggestions.

Usage:
    python -m interface.cli
    # or from project root:
    python interface/cli.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Ensure project root is on sys.path so imports work when run directly
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.charts import pick_chart, render_chart
from core.dacs import get_display_name
from core.executor import execute, load_index
from core.recommend import recommend
from core.regions import REGION_DISPLAY_NAMES
from core.schema import ValidationError
from llm.parse_intent import parse_intent

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

LOG_LEVEL = logging.INFO
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------


def print_header():
    """Print welcome banner."""
    print("\n" + "=" * 60)
    print("  Argo NL Query — Indian Ocean BGC-Argo Explorer")
    print("  Ask questions about Argo float metadata in natural language")
    print("=" * 60)
    print("  Type 'quit' or 'exit' to leave. 'help' for examples.\n")


def print_help():
    """Print example queries."""
    examples = [
        "Last five years, from INCOIS, the number of floats in Bay of Bengal, and count of other DAC floats",
        "How many BGC floats are in the Arabian Sea?",
        "Show INCOIS float deployments by year in the Indian Ocean for the last 10 years",
        "Which BGC parameters are available in Bay of Bengal from 2020 to 2024?",
        "How many floats have dissolved oxygen data in the equatorial Indian Ocean?",
    ]
    print("\nExample queries:")
    for i, ex in enumerate(examples, 1):
        print(f"  {i}. {ex}")
    print()


def print_result(result_df, intent):
    """Pretty-print the query result."""
    region_name = REGION_DISPLAY_NAMES.get(intent.region, intent.region)
    dac_name = get_display_name(intent.filters.dac) if intent.filters.dac else None

    print("\n" + "-" * 50)
    print(f"  Region: {region_name}")
    if dac_name:
        print(f"  DAC filter: {dac_name}")
    print(f"  Metric: {intent.metric}")
    print(f"  Time: {intent.time_range.value or f'{intent.time_range.start} to {intent.time_range.end}'}")
    print("-" * 50)
    print()
    print(result_df.to_string(index=False))
    print()


def print_recommendations(recs: list[str]):
    """Print follow-up suggestions."""
    if not recs:
        return
    print("  Suggested follow-ups:")
    for i, rec in enumerate(recs, 1):
        print(f"    {i}. {rec}")
    print()


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


def run_query(user_query: str, df=None) -> None:
    """Process a single user query end-to-end."""
    # Step 1: Parse natural language → intent
    print("  Parsing your question...")
    try:
        intent = parse_intent(user_query)
    except ConnectionError as e:
        print(f"\n  ERROR: {e}")
        print("  Make sure Ollama is running: ollama serve")
        return
    except RuntimeError as e:
        print(f"\n  ERROR: Could not understand the question after retries.")
        print(f"  Details: {e}")
        return

    logger.debug("Parsed intent: %s", intent)

    # Step 2: Execute against cached index
    print("  Querying the Argo index...")
    try:
        if df is None:
            df = load_index()
        result = execute(intent, df)
    except FileNotFoundError as e:
        print(f"\n  ERROR: {e}")
        print("  Run: python data/refresh_index.py")
        return
    except Exception as e:
        print(f"\n  ERROR executing query: {e}")
        logger.exception("Execution error")
        return

    # Step 3: Display result
    print_result(result, intent)

    # Step 4: Auto-chart
    chart_type = pick_chart(result)
    if chart_type != "none":
        print(f"  [Chart type: {chart_type} — rendering...]")
        fig = render_chart(result, chart_type=chart_type, title=user_query)
        if fig:
            fig.show()

    # Step 5: Recommendations
    recs = recommend(intent)
    print_recommendations(recs)


def main():
    """Interactive CLI loop."""
    print_header()

    # Pre-load index once for the session
    df = None
    try:
        df = load_index()
        print(f"  Index loaded: {len(df):,} rows\n")
    except FileNotFoundError:
        print("  WARNING: No cached index found. Run 'python data/refresh_index.py' first.")
        print("  Queries will fail until the index is cached.\n")

    while True:
        try:
            user_input = input("argo> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break
        if user_input.lower() == "help":
            print_help()
            continue

        run_query(user_input, df=df)


if __name__ == "__main__":
    main()
