"""Interface tests plus cross-checks against the raw triples in data/kg.ttl.

Run from the repository root: python -m pytest
"""

from __future__ import annotations

import re

import pytest
from rdflib import RDF, Namespace, URIRef

from scripts.check_quality import opening_pairs
from scripts.common import load_graph
from scripts.cuisine_map import CANONICAL_LABELS, canonical_cuisine
from src import kg

SCHEMA = Namespace("https://schema.org/")
MOTO = Namespace("https://motores.ai/ontology/")
WEEKDAYS = set(kg.WEEKDAYS)
TIME_HHMM = re.compile(r"^\d{2}:\d{2}$")


@pytest.fixture(scope="module")
def raw():
    """Original, untouched graph."""
    return load_graph(cache=True)


# ---------------------------------------------------------------------------
# Contract tests
# ---------------------------------------------------------------------------


def test_list_cities_is_sorted_distinct_and_matches_raw_locality(raw):
    cities = kg.list_cities()
    raw_cities = {
        str(loc)
        for est in raw.subjects(RDF.type, SCHEMA.FoodEstablishment)
        for addr in raw.objects(est, SCHEMA.address)
        for loc in raw.objects(addr, SCHEMA.addressLocality)
    }
    assert cities == sorted(raw_cities, key=str.casefold)
    assert len(cities) == len(set(cities))


def test_list_cuisines_returns_one_english_label_per_cuisine(raw):
    cuisines = kg.list_cuisines()
    raw_canonical = {
        canonical_cuisine(str(obj), obj.language)
        for _, _, obj in raw.triples((None, SCHEMA.servesCuisine, None))
    }
    raw_canonical.discard(None)
    assert cuisines == sorted(raw_canonical, key=str.casefold)
    assert len(cuisines) == len(set(cuisines)) == len(CANONICAL_LABELS)


@pytest.mark.parametrize("bad_args", [("NoSuchCity",), ("Rinteln", "NoSuchCuisine"), ("Rinteln", None, "Funday")])
def test_unknown_city_cuisine_or_day_raises_value_error(bad_args):
    with pytest.raises(ValueError):
        kg.find_restaurants(*bad_args)


def test_known_filter_with_no_match_returns_empty_list():
    # "American" is a known cuisine, but no restaurant in Rinteln serves it.
    assert kg.find_restaurants("Rinteln", cuisine="American") == []


def test_matching_ignores_case_and_accepts_german_cuisine():
    english = kg.find_restaurants("RINTELN", cuisine="Vegetarian", day="MONDAY")
    german = kg.find_restaurants("rinteln", cuisine="vegetarisch", day="monday")
    assert english == german


def test_find_restaurants_record_shape_and_time_format():
    results = kg.find_restaurants("Rinteln", day="Monday")
    assert results
    for record in results:
        assert set(record) == {"id", "name", "address", "cuisines", "opening_hours"}
        assert isinstance(record["id"], str)
        assert record["name"] is None or isinstance(record["name"], str)
        assert record["address"] is None or isinstance(record["address"], str)
        assert isinstance(record["cuisines"], list)
        assert "Monday" in record["opening_hours"]
        assert set(record["opening_hours"]) <= WEEKDAYS
        for day, intervals in record["opening_hours"].items():
            assert day in WEEKDAYS
            for interval in intervals:
                assert set(interval) == {"opens", "closes"}
                assert TIME_HHMM.match(interval["opens"])
                assert TIME_HHMM.match(interval["closes"])


def test_get_restaurant_details_shape_and_missing_values():
    first = kg.find_restaurants("Rinteln")[0]
    details = kg.get_restaurant_details(first["id"])
    assert details is not None
    assert set(details) == {
        "id", "name", "address", "phone", "website", "email", "cuisines", "opening_hours"
    }
    for key in ("id", "name", "address", "cuisines", "opening_hours"):
        assert details[key] == first[key]
    for key in ("phone", "website", "email"):
        assert details[key] is None or isinstance(details[key], str)
    assert kg.get_restaurant_details("https://motores.ai/resource/does-not-exist") is None
    # A City/Street URI is not a restaurant id.
    assert kg.get_restaurant_details("https://motores.ai/resource/City/1169354") is None


# ---------------------------------------------------------------------------
# Cross-checks against raw triples
# ---------------------------------------------------------------------------


def _raw_cuisines(raw, est):
    return sorted(
        {canonical_cuisine(str(o), o.language) for o in raw.objects(est, SCHEMA.servesCuisine)},
        key=str.casefold,
    )


def _raw_opening_hours(raw, est):
    hours = {}
    for spec in raw.objects(est, SCHEMA.openingHoursSpecification):
        day_uri = next(iter(raw.objects(spec, SCHEMA.dayOfWeek)), None)
        if day_uri is None:
            continue
        day = str(day_uri).rsplit("/", 1)[-1]
        for opens, closes in opening_pairs(raw, spec):
            hours.setdefault(day, []).append({"opens": opens, "closes": closes})
    return hours


def test_city_results_equal_raw_triples(raw):
    city = "Rinteln"
    expected_ids = {
        str(est)
        for est in raw.subjects(RDF.type, SCHEMA.FoodEstablishment)
        if any(
            str(loc) == city
            for addr in raw.objects(est, SCHEMA.address)
            for loc in raw.objects(addr, SCHEMA.addressLocality)
        )
    }
    returned = kg.find_restaurants(city)
    assert {r["id"] for r in returned} == expected_ids
    assert len(returned) == len(expected_ids)


def test_cuisine_and_day_filter_equal_raw_triples(raw):
    city, cuisine, day = "Bremerhaven", "Vegetarian", "Monday"
    day_uri = URIRef(f"https://schema.org/{day}")
    expected_ids = {
        str(est)
        for est in raw.subjects(RDF.type, SCHEMA.FoodEstablishment)
        if any(
            str(loc) == city
            for addr in raw.objects(est, SCHEMA.address)
            for loc in raw.objects(addr, SCHEMA.addressLocality)
        )
        and cuisine in _raw_cuisines(raw, est)
        and any(
            day_uri in set(raw.objects(spec, SCHEMA.dayOfWeek))
            for spec in raw.objects(est, SCHEMA.openingHoursSpecification)
        )
    }
    returned = kg.find_restaurants(city=city, cuisine=cuisine, day=day)
    assert {r["id"] for r in returned} == expected_ids


def test_single_restaurant_matches_raw_triples(raw):
    est = URIRef("https://motores.ai/resource/Gastro_g_100003560")
    details = kg.get_restaurant_details(str(est))
    assert details is not None

    # Name, address parts and contact fields come straight from the original triples.
    addr = next(iter(raw.objects(est, SCHEMA.address)))
    street = str(next(iter(raw.objects(addr, SCHEMA.streetAddress))))
    postal = str(next(iter(raw.objects(addr, SCHEMA.postalCode))))
    locality = str(next(iter(raw.objects(addr, SCHEMA.addressLocality))))
    assert details["name"] == str(next(iter(raw.objects(est, SCHEMA.name))))
    assert details["address"] == f"{street}, {postal}, {locality}"
    assert details["phone"] == str(next(iter(raw.objects(est, SCHEMA.telephone))))
    assert details["website"] == str(next(iter(raw.objects(est, SCHEMA.URL))))
    assert details["email"] == str(next(iter(raw.objects(est, SCHEMA.email))))

    assert details["cuisines"] == _raw_cuisines(raw, est)
    assert details["opening_hours"] == _raw_opening_hours(raw, est)


def test_after_midnight_hours_are_preserved(raw):
    """A closing time before the opening time must keep its literal HH:MM values."""
    after_midnight = None
    for est in raw.subjects(RDF.type, SCHEMA.FoodEstablishment):
        for spec in raw.objects(est, SCHEMA.openingHoursSpecification):
            for opens, closes in opening_pairs(raw, spec):
                if closes < opens and closes != "00:00":
                    day = str(next(iter(raw.objects(spec, SCHEMA.dayOfWeek)))).rsplit("/", 1)[-1]
                    after_midnight = (str(est), day, {"opens": opens, "closes": closes})
                    break
            if after_midnight:
                break
        if after_midnight:
            break
    assert after_midnight is not None
    est_id, day, interval = after_midnight
    details = kg.get_restaurant_details(est_id)
    assert details is not None
    assert interval in details["opening_hours"][day]


def test_addresses_never_use_suspicious_street_names(raw):
    """The flagged `moto:Street` names (e.g. EDEKA) must not appear in `address`."""
    suspicious = {
        str(name)
        for street in raw.subjects(RDF.type, MOTO.Street)
        for name in raw.objects(street, SCHEMA.name)
        if str(name) in {"EDEKA", "REWE", "IKEA", "PENNY", "Netto Marken-Discount"}
    }
    assert {"EDEKA", "REWE"}.issubset(suspicious)
    for record in kg.find_restaurants("Rinteln"):
        assert record["address"] is None or not any(
            name in record["address"] for name in suspicious
        )
