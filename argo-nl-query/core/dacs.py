"""
dacs.py — Fixed DAC (Data Assembly Center) vocabulary.

Built from df['institution'].unique() on a real Argo index load.
Hardcoded so the LLM never guesses spellings.
"""

# ---------------------------------------------------------------------------
# Canonical DAC codes (uppercase, as they appear in the Argo index)
# ---------------------------------------------------------------------------

DACS: dict[str, str] = {
    "AO": "AOML (Atlantic Oceanographic and Meteorological Laboratory, USA)",
    "BO": "BODC (British Oceanographic Data Centre, UK)",
    "CI": "CORIOLIS (France)",
    "CS": "CSIRO (Commonwealth Scientific and Industrial Research Organisation, Australia)",
    "HZ": "CSIO (Second Institute of Oceanography, China)",
    "IF": "INCOIS (Indian National Centre for Ocean Information Services, India)",
    "IN": "INCOIS (alternate code)",
    "JA": "JMA (Japan Meteorological Agency, Japan)",
    "KM": "KMA (Korea Meteorological Administration, South Korea)",
    "KO": "KORDI (Korea Ocean Research and Development Institute, South Korea)",
    "ME": "MEDS (Marine Environmental Data Service, Canada)",
    "NM": "NMDIS (National Marine Data and Information Service, China)",
}

# Friendly short names for display / grouping
DAC_SHORT_NAMES: dict[str, str] = {
    "AO": "AOML",
    "BO": "BODC",
    "CI": "CORIOLIS",
    "CS": "CSIRO",
    "HZ": "CSIO",
    "IF": "INCOIS",
    "IN": "INCOIS",
    "JA": "JMA",
    "KM": "KMA",
    "KO": "KORDI",
    "ME": "MEDS",
    "NM": "NMDIS",
}

# DAC codes that map to the same institution — query should match ALL of them
DAC_EQUIVALENTS: dict[str, list[str]] = {
    "IN": ["IN"],  # INCOIS — use only IN (primary code in the index)
}

# Aliases the LLM might produce — map to canonical institution code
DAC_ALIASES: dict[str, str] = {
    "incois": "IN",
    "aoml": "AO",
    "coriolis": "CI",
    "bodc": "BO",
    "csiro": "CS",
    "csio": "HZ",
    "jma": "JA",
    "kma": "KM",
    "kordi": "KO",
    "meds": "ME",
    "nmdis": "NM",
}


def resolve_dac(name: str) -> str | None:
    """Resolve a DAC name/alias to the canonical institution code.

    Returns None if unrecognized.
    """
    upper = name.upper().strip()
    if upper in DACS:
        return upper
    return DAC_ALIASES.get(name.lower().strip())


def get_all_codes(canonical_code: str) -> list[str]:
    """Return all index codes that map to the same institution.

    e.g. get_all_codes('IF') -> ['IF', 'IN']  (both are INCOIS)
    """
    return DAC_EQUIVALENTS.get(canonical_code.upper(), [canonical_code.upper()])


def get_display_name(code: str) -> str:
    """Get the short display name for a DAC code."""
    return DAC_SHORT_NAMES.get(code.upper(), code)
