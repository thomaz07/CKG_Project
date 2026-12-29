"""Public interface to the Niedersachsen restaurant knowledge graph.

STATUS: STUB (Task 1). The records below are invented examples so the
application can be built against the documented interface before the real
SPARQL queries replace this module in Task 4.
"""

from __future__ import annotations

WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

# Invented placeholder data — do not use for any report or answer about the KG.
_STUB_RESTAURANTS: list[dict] = [
    {
        "id": "https://example.org/restaurant/1",
        "_city": "Hannover",
        "name": "Example Vegetarian Restaurant",
        "address": "Beispielstraße 1, 30159 Hannover",
        "phone": "+49 511 123456",
        "website": "https://example.org/vegetarian",
        "email": "info@example.org",
        "cuisines": ["Vegetarian", "German"],
        "opening_hours": {
            "Monday": [{"opens": "11:00", "closes": "22:00"}],
            "Tuesday": [{"opens": "11:00", "closes": "22:00"}],
            "Saturday": [{"opens": "12:00", "closes": "02:00"}],
        },
    },
    {
        "id": "https://example.org/restaurant/2",
        "_city": "Braunschweig",
        "name": "Example Pizzeria",
        "address": "Musterweg 2, 38100 Braunschweig",
        "phone": None,
        "website": None,
        "email": None,
        "cuisines": ["Italian"],
        "opening_hours": {
            "Wednesday": [{"opens": "17:00", "closes": "23:00"}],
        },
    },
    {
        "id": "https://example.org/restaurant/3",
        "_city": None,
        "name": None,
        "address": None,
        "phone": None,
        "website": None,
        "email": None,
        "cuisines": [],
        "opening_hours": {},
    },
]
_STUB_CITIES = ["Hannover", "Braunschweig"]


def _city_of(record: dict) -> str | None:
    return record["_city"]


def _resolve_city(city: str, cities: list[str]) -> str:
    matches = [c for c in cities if c.casefold() == city.casefold()]
    if not matches:
        raise ValueError(f"Unknown city: {city!r}")
    return matches[0]


def _resolve_cuisine(cuisine: str, cuisines: list[str]) -> str:
    matches = [c for c in cuisines if c.casefold() == cuisine.casefold()]
    if not matches:
        raise ValueError(f"Unknown cuisine: {cuisine!r}")
    return matches[0]


def _resolve_day(day: str) -> str:
    matches = [d for d in WEEKDAYS if d.casefold() == day.casefold()]
    if not matches:
        raise ValueError(f"Unknown day: {day!r}")
    return matches[0]


def _public_record(record: dict, details: bool = False) -> dict:
    result = {
        "id": record["id"],
        "name": record["name"],
        "address": record["address"],
        "cuisines": sorted(record["cuisines"], key=str.casefold),
        "opening_hours": {
            day: list(intervals) for day, intervals in record["opening_hours"].items()
        },
    }
    if details:
        result.update(
            phone=record["phone"],
            website=record["website"],
            email=record["email"],
        )
    return result


def list_cities() -> list[str]:
    """Return sorted distinct city names in the graph."""
    return sorted(set(_STUB_CITIES), key=str.casefold)


def list_cuisines() -> list[str]:
    """Return sorted distinct English cuisine labels (one per cuisine)."""
    all_cuisines = {c for r in _STUB_RESTAURANTS for c in r["cuisines"]}
    return sorted(all_cuisines, key=str.casefold)


def find_restaurants(
    city: str, cuisine: str | None = None, day: str | None = None
) -> list[dict]:
    """Find restaurants in `city`, optionally filtered by `cuisine` and `day`."""
    target_city = _resolve_city(city, list_cities())
    target_cuisine = _resolve_cuisine(cuisine, list_cuisines()) if cuisine else None
    target_day = _resolve_day(day) if day else None

    results = []
    for record in _STUB_RESTAURANTS:
        if _city_of(record) != target_city:
            continue
        if target_cuisine and target_cuisine not in record["cuisines"]:
            continue
        if target_day and target_day not in record["opening_hours"]:
            continue
        results.append(_public_record(record))
    return results


def get_restaurant_details(id: str) -> dict | None:
    """Return all documented fields for one restaurant id, or None."""
    for record in _STUB_RESTAURANTS:
        if record["id"] == id:
            return _public_record(record, details=True)
    return None
