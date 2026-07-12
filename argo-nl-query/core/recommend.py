"""
recommend.py — Template-based follow-up query suggestions.

Simple and deterministic. No LLM call needed — keeps latency down.
"""

from __future__ import annotations

from core.regions import REGION_DISPLAY_NAMES
from core.dacs import get_display_name
from core.schema import Intent


def recommend(intent: Intent) -> list[str]:
    """Generate 2-3 related follow-up query suggestions based on the intent just executed.

    Parameters
    ----------
    intent : Intent
        The validated intent that was just executed.

    Returns
    -------
    list[str]
        Natural-language follow-up suggestions.
    """
    recs: list[str] = []
    region_name = REGION_DISPLAY_NAMES.get(intent.region, intent.region)
    dac_name = get_display_name(intent.filters.dac) if intent.filters.dac else None

    # Suggest trend over time if the current query wasn't time-grouped
    if intent.group_by != "year":
        if dac_name:
            recs.append(
                f"Show the trend of {dac_name} floats over time in {region_name}"
            )
        else:
            recs.append(f"Show the float deployment trend over time in {region_name}")

    # Suggest parameter availability if not already asked
    if intent.metric != "count_by_parameter":
        recs.append(f"Which BGC parameters are most available in {region_name}?")

    # Suggest comparison with a peer region (never compare a parent with a child)
    # indian_ocean contains both BoB and AS — don't suggest comparing them
    PEER_COMPARISONS: dict[str, str] = {
        "bay_of_bengal": "Arabian Sea",
        "arabian_sea": "Bay of Bengal",
        "equatorial_indian_ocean": "Bay of Bengal",
        # indian_ocean and incois_operational are top-level — no peer comparison
    }
    if intent.region in PEER_COMPARISONS:
        peer = PEER_COMPARISONS[intent.region]
        recs.append(f"Compare {region_name} with {peer}")

    # Suggest DAC comparison if not already comparing
    if not intent.compare and intent.group_by != "dac":
        recs.append(f"Show float count by DAC in {region_name}")

    # Limit to 3 recommendations
    return recs[:3]
