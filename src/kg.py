"""Public interface to the Niedersachsen (MoToRes) restaurant knowledge graph.

Implementation of the contract in docs/interface.md.
Data is read from the cleaned graph built by scripts/clean_data.py from the
untouched original `data/kg.ttl`; the graph is cached in memory and on disk
under `data/processed/` (ignored by git).
"""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from rdflib import Literal, URIRef

from scripts.clean_data import load_clean_graph
from scripts.cuisine_map import canonical_cuisine

QUERIES_DIR = Path(__file__).resolve().parent / "queries"
WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


@lru_cache(maxsize=1)
def _graph():
    """Load the cleaned graph once per process (disk cache in data/processed/)."""
    return load_clean_graph()


def _query(name: str) -> str:
    return (QUERIES_DIR / f"{name}.rq").read_text(encoding="utf-8")


def _run(name: str, **bindings):
    return _graph().query(_query(name), initBindings=bindings)


def _resolve_city(city: str) -> str:
    matches = [c for c in list_cities() if c.casefold() == city.casefold()]
    if not matches:
        raise ValueError(f"Unknown city: {city!r}")
    return matches[0]


def _resolve_cuisine(cuisine: str) -> str:
    known = list_cuisines()
    matches = [c for c in known if c.casefold() == cuisine.casefold()]
    if matches:
        return matches[0]
    # German source labels are accepted as input, mapped to the English label.
    canonical = canonical_cuisine(cuisine)
    if canonical in known:
        return canonical
    raise ValueError(f"Unknown cuisine: {cuisine!r}")


def _resolve_day(day: str) -> str:
    matches = [d for d in WEEKDAYS if d.casefold() == day.casefold()]
    if not matches:
        raise ValueError(f"Unknown day: {day!r}")
    return matches[0]


def _aggregate(rows, details: bool = False) -> dict[str, dict]:
    """Turn SPARQL rows (one per cuisine x opening interval) into interface dicts."""
    records: dict[str, dict] = {}
    for row in rows:
        rid = str(row.id)
        rec = records.setdefault(
            rid,
            {
                "id": rid,
                "name": None,
                "address": None,
                "cuisines": set(),
                "opening_hours": defaultdict(list),
                "phone": None,
                "website": None,
                "email": None,
            },
        )
        if rec["name"] is None and row.name is not None:
            rec["name"] = str(row.name)
        if rec["address"] is None and row.address is not None:
            rec["address"] = str(row.address)
        if details:
            for key in ("phone", "website", "email"):
                if rec[key] is None and getattr(row, key) is not None:
                    rec[key] = str(getattr(row, key))
        if row.cuisine is not None:
            rec["cuisines"].add(str(row.cuisine))
        if row.interval is not None and row.day is not None:
            opens, closes = str(row.interval).split("-", 1)
            interval = {"opens": opens, "closes": closes}
            day_hours = rec["opening_hours"][str(row.day)]
            if interval not in day_hours:
                day_hours.append(interval)

    result: dict[str, dict] = {}
    for rid, rec in records.items():
        public: dict = {
            "id": rid,
            "name": rec["name"],
            "address": rec["address"],
            "cuisines": sorted(rec["cuisines"], key=str.casefold),
            "opening_hours": {
                day: sorted(
                    rec["opening_hours"][day], key=lambda i: (i["opens"], i["closes"])
                )
                for day in WEEKDAYS
                if day in rec["opening_hours"]
            },
        }
        if details:
            public.update(phone=rec["phone"], website=rec["website"], email=rec["email"])
        result[rid] = public
    return result


def list_cities() -> list[str]:
    """Return sorted distinct city names (schema:addressLocality)."""
    return sorted(
        {str(row.city) for row in _run("cities")},
        key=str.casefold,
    )


def list_cuisines() -> list[str]:
    """Return sorted distinct canonical English cuisine labels."""
    return sorted(
        {str(row.cuisine) for row in _run("cuisines")},
        key=str.casefold,
    )


def find_restaurants(
    city: str, cuisine: str | None = None, day: str | None = None
) -> list[dict]:
    """Find restaurants in `city`, optionally filtered by `cuisine` and `day`."""
    target_city = _resolve_city(city)
    query = _query("find_restaurants")
    query = query.replace("{{CITY}}", Literal(target_city, lang="de").n3())
    if cuisine is not None:
        target_cuisine = _resolve_cuisine(cuisine)
        query = query.replace(
            "{{CUISINE_FILTER}}",
            f"?id moto:canonicalCuisine {Literal(target_cuisine, lang='en').n3()} .",
        )
    else:
        query = query.replace("{{CUISINE_FILTER}}", "")
    if day is not None:
        target_day = _resolve_day(day)
        query = query.replace(
            "{{DAY_FILTER}}",
            f"?id schema:openingHoursSpecification ?daySpec .\n"
            f"  ?daySpec schema:dayOfWeek <https://schema.org/{target_day}> .",
        )
    else:
        query = query.replace("{{DAY_FILTER}}", "")

    records = _aggregate(_graph().query(query))
    return sorted(
        records.values(),
        key=lambda r: ((r["name"] or "").casefold(), r["id"]),
    )


def get_restaurant_details(id: str) -> dict | None:
    """Return all documented fields for one restaurant id, or None."""
    try:
        subject = URIRef(id)
    except (TypeError, ValueError):
        return None
    records = _aggregate(_run("restaurant_details", id=subject), details=True)
    return records.get(str(subject))
