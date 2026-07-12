"""
regions.py — Fixed region bounding-box lookup table.

This is the single source of truth the LLM maps region names to.
Never let the LLM invent coordinates — always resolve against this table.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class BBox:
    """Axis-aligned geographic bounding box."""
    lon_min: float
    lon_max: float
    lat_min: float
    lat_max: float

    def contains(self, lon: float, lat: float) -> bool:
        return (
            self.lon_min <= lon <= self.lon_max
            and self.lat_min <= lat <= self.lat_max
        )


# ---------------------------------------------------------------------------
# Region vocabulary
# Keys are the canonical slug used in the intent JSON ("region" field).
# ---------------------------------------------------------------------------

REGIONS: dict[str, BBox] = {
    "bay_of_bengal": BBox(lon_min=80, lon_max=100, lat_min=5, lat_max=23),
    "arabian_sea": BBox(lon_min=50, lon_max=78, lat_min=0, lat_max=25),
    "indian_ocean": BBox(lon_min=20, lon_max=147, lat_min=-60, lat_max=30),
    "equatorial_indian_ocean": BBox(lon_min=50, lon_max=100, lat_min=-10, lat_max=10),
    # INCOIS operational bound — approximate; update with official coords when confirmed
    "incois_operational": BBox(lon_min=30, lon_max=120, lat_min=-40, lat_max=30),
}

# Friendly display names (for charts / answer phrasing)
REGION_DISPLAY_NAMES: dict[str, str] = {
    "bay_of_bengal": "Bay of Bengal",
    "arabian_sea": "Arabian Sea",
    "indian_ocean": "Indian Ocean",
    "equatorial_indian_ocean": "Equatorial Indian Ocean",
    "incois_operational": "INCOIS Operational Area",
}

# Aliases the LLM might produce — map to canonical slugs
REGION_ALIASES: dict[str, str] = {
    "bob": "bay_of_bengal",
    "bengal": "bay_of_bengal",
    "bay of bengal": "bay_of_bengal",
    "as": "arabian_sea",
    "arabian": "arabian_sea",
    "arabian sea": "arabian_sea",
    "io": "indian_ocean",
    "indian ocean": "indian_ocean",
    "full indian ocean": "indian_ocean",
    "equatorial": "equatorial_indian_ocean",
    "equatorial io": "equatorial_indian_ocean",
    "incois": "incois_operational",
    "incois operational": "incois_operational",
}


def resolve_region(name: str) -> str | None:
    """Resolve a region name/alias to a canonical slug.

    Returns None if unrecognized (caller should ask for clarification
    or default to 'indian_ocean' with a warning).
    """
    slug = name.lower().strip().replace(" ", "_")
    if slug in REGIONS:
        return slug
    return REGION_ALIASES.get(name.lower().strip())


def get_bbox(region_slug: str) -> BBox:
    """Get the BBox for a canonical region slug. Raises KeyError if invalid."""
    return REGIONS[region_slug]
