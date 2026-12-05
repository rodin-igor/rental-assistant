"""Plain-Python rental search rules."""

from typing import Any

# https://pe.usps.com/text/pub28/28apb.htm
_STATE_CODES = {
    "alabama": "AL",
    "alaska": "AK",
    "arizona": "AZ",
    "arkansas": "AR",
    "california": "CA",
    "colorado": "CO",
    "connecticut": "CT",
    "delaware": "DE",
    "district of columbia": "DC",
    "florida": "FL",
    "georgia": "GA",
    "hawaii": "HI",
    "idaho": "ID",
    "illinois": "IL",
    "indiana": "IN",
    "iowa": "IA",
    "kansas": "KS",
    "kentucky": "KY",
    "louisiana": "LA",
    "maine": "ME",
    "maryland": "MD",
    "massachusetts": "MA",
    "michigan": "MI",
    "minnesota": "MN",
    "mississippi": "MS",
    "missouri": "MO",
    "montana": "MT",
    "nebraska": "NE",
    "nevada": "NV",
    "new hampshire": "NH",
    "new jersey": "NJ",
    "new mexico": "NM",
    "new york": "NY",
    "north carolina": "NC",
    "north dakota": "ND",
    "ohio": "OH",
    "oklahoma": "OK",
    "oregon": "OR",
    "pennsylvania": "PA",
    "rhode island": "RI",
    "south carolina": "SC",
    "south dakota": "SD",
    "tennessee": "TN",
    "texas": "TX",
    "utah": "UT",
    "vermont": "VT",
    "virginia": "VA",
    "washington": "WA",
    "west virginia": "WV",
    "wisconsin": "WI",
    "wyoming": "WY",
}
_STATE_ABBREVIATIONS = frozenset(_STATE_CODES.values())
_APOSTROPHES = str.maketrans("", "", "'ʻ‘’`")


def normalize_state(state: str) -> str:
    """Use the dataset's postal code for recognized US states."""
    key = " ".join(state.casefold().translate(_APOSTROPHES).split())
    code = key.upper()
    if code in _STATE_ABBREVIATIONS:
        return code
    return _STATE_CODES.get(key, state)


def has_complete_location(city: str | None, state: str | None) -> bool:
    """Require nonblank city and state.

    This checks completeness only, without validating geographic names.
    """
    return bool(city and city.strip() and state and state.strip())


def merge_filter_changes(
    current: dict[str, Any], changes: dict[str, Any]
) -> dict[str, Any]:
    """Keep untouched requirements while honoring explicit removals."""
    result = current | changes
    if "amenities" in result and result["amenities"] is None:
        result["amenities"] = []
    return result


def location_question(city: str | None, state: str | None) -> str | None:
    """Identify missing location text without validating geographic names."""
    if has_complete_location(city, state):
        return None
    missing = []
    if not city or not city.strip():
        missing.append("city")
    if not state or not state.strip():
        missing.append("state")
    return f"Please provide the {' and '.join(missing)} for your rental search."
