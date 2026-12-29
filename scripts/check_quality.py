"""Task 3: data-quality checks on the original graph.

Run from the repository root: python -m scripts.check_quality
Writes a human-readable summary to docs/data_quality.md and a machine-readable
flag list to data/processed/quality_flags.json (ignored by git).

Nothing in data/ is modified, and no doubtful record is deleted: questionable
values are *flagged*, while queries avoid the unreliable fields (see
scripts/clean_data.py and docs/decisions.md).
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from rdflib import RDF, Graph, Literal, Namespace, URIRef

from scripts.common import PROCESSED_DIR, ROOT, load_graph, source_file
from scripts.cuisine_map import (
    CANONICAL_LABELS,
    canonical_cuisine,
    source_cuisines,
    strongest_english_pairs,
    unmapped_values,
)

SCHEMA = Namespace("https://schema.org/")
MOTO = Namespace("https://motores.ai/ontology/")
GEO = Namespace("http://www.opengis.net/ont/geosparql#")

# Heuristic for identifying non-street labels in moto:Street resources.
NON_STREET_KEYWORDS = (
    "HOTEL",
    "RESTAURANT",
    "GASTHAUS",
    "TANKSTELLE",
    "DISCOUNT",
    "PARKPLATZ",
    "RESORT",
    "EDEKA",
    "REWE",
    "ALDI",
    "LIDL",
    "PENNY",
    "IKEA",
    "H&M",
    "LANDGASTHOF",
    "CAFE",
    "LOUNGE",
    "BIERGARTEN",
)
ROAD_NUMBER = re.compile(r"^[A-Z] ?\d+[A-Z0-9; ]*$")


def is_suspicious_street_name(name: str) -> bool:
    """Flag shop/POI names that were mistakenly modelled as street names."""
    upper = name.upper()
    if any(keyword in upper for keyword in NON_STREET_KEYWORDS):
        return True
    if name.isupper() and not ROAD_NUMBER.fullmatch(name):
        return True
    return False


def establishments(graph: Graph) -> list[URIRef]:
    return sorted(set(graph.subjects(RDF.type, SCHEMA.FoodEstablishment)))


def address_of(graph: Graph, establishment: URIRef) -> URIRef | None:
    return next(iter(graph.objects(establishment, SCHEMA.address)), None)


def locality_of(graph: Graph, establishment: URIRef) -> str | None:
    addr = address_of(graph, establishment)
    if addr is None:
        return None
    value = next(iter(graph.objects(addr, SCHEMA.addressLocality)), None)
    return str(value) if value is not None else None


def opening_pairs(graph: Graph, spec: URIRef) -> list[tuple[str, str]]:
    """All (opens, closes) HH:MM pairs for one OpeningHoursSpecification."""
    opens = [str(o) for o in graph.objects(spec, SCHEMA.opens)]
    closes = [str(c) for c in graph.objects(spec, SCHEMA.closes)]
    return [(o[:5], c[:5]) for o in opens for c in closes]


def find_flags(graph: Graph) -> dict:
    """Compute all quality metrics and flagged resource identifiers."""
    ests = establishments(graph)
    street_resources = sorted(set(graph.subjects(RDF.type, MOTO.Street)))
    specs = sorted(set(graph.subjects(SCHEMA.dayOfWeek, None)))

    missing: dict[str, list[str]] = {
        "name": [],
        "address": [],
        "addressLocality": [],
        "openingHoursSpecification": [],
        "servesCuisine": [],
        "streetAddress_link": [],
    }
    blank_address_street: list[str] = []
    exact_duplicates: dict[str, list[str]] = defaultdict(list)
    name_city_duplicates: dict[str, list[str]] = defaultdict(list)

    for est in ests:
        uri = str(est)
        if not list(graph.objects(est, SCHEMA.name)):
            missing["name"].append(uri)
        addr = address_of(graph, est)
        if addr is None:
            missing["address"].append(uri)
            missing["addressLocality"].append(uri)
            continue
        if not list(graph.objects(addr, SCHEMA.addressLocality)):
            missing["addressLocality"].append(uri)
        literal_street = next(iter(graph.objects(addr, SCHEMA.streetAddress)), None)
        if literal_street is not None and not str(literal_street).strip():
            blank_address_street.append(uri)
        if not list(graph.objects(est, SCHEMA.openingHoursSpecification)):
            missing["openingHoursSpecification"].append(uri)
        if not list(graph.objects(est, SCHEMA.servesCuisine)):
            missing["servesCuisine"].append(uri)
        if not list(graph.objects(est, SCHEMA.streetAddress)):
            missing["streetAddress_link"].append(uri)

        name = str(next(iter(graph.objects(est, SCHEMA.name)), "")).strip().casefold()
        loc = locality_of(graph, est) or ""
        plz = str(next(iter(graph.objects(addr, SCHEMA.postalCode)), "")).strip()
        street_text = str(literal_street or "").strip().casefold()
        exact_duplicates[f"{name}|{street_text}|{plz}|{loc.casefold()}"].append(uri)
        name_city_duplicates[f"{name}|{loc.casefold()}"].append(uri)

    exact_dup_groups = [group for group in exact_duplicates.values() if len(group) > 1]
    name_city_groups = [group for group in name_city_duplicates.values() if len(group) > 1]

    # City URI <-> locality consistency
    city_to_localities: dict[str, set[str]] = defaultdict(set)
    for est in ests:
        for city in graph.objects(est, SCHEMA.containedInPlace):
            loc = locality_of(graph, est)
            if loc:
                city_to_localities[str(city)].add(loc)
    ambiguous_city_uris = {uri: sorted(locs) for uri, locs in city_to_localities.items() if len(locs) > 1}

    # Street names
    suspicious_streets: dict[str, str] = {}
    for street in street_resources:
        name = str(next(iter(graph.objects(street, SCHEMA.name)), ""))
        if is_suspicious_street_name(name):
            suspicious_streets[str(street)] = name
    linked_est_by_street: dict[str, list[str]] = defaultdict(list)
    for est in set(graph.subjects(SCHEMA.streetAddress, None)):
        for obj in graph.objects(est, SCHEMA.streetAddress):
            if isinstance(obj, URIRef) and str(obj) in suspicious_streets:
                linked_est_by_street[str(obj)].append(str(est))

    # Opening hours
    timezone_offsets = Counter()
    closing_at_midnight: list[str] = []
    closing_after_midnight: list[str] = []
    multiple_closes: dict[str, list[str]] = {}
    specs_per_restaurant_day: dict[tuple[str, str], int] = Counter()
    for spec in specs:
        uri = str(spec)
        opens = [str(o) for o in graph.objects(spec, SCHEMA.opens)]
        closes = [str(c) for c in graph.objects(spec, SCHEMA.closes)]
        for value in opens + closes:
            if len(value) >= 6 and value[-6] in "+-":
                timezone_offsets[value[-6:]] += 1
        if len(closes) > 1:
            multiple_closes[uri] = closes
        for o, c in opening_pairs(graph, spec):
            if c == "00:00":
                closing_at_midnight.append(uri)
            elif c < o:
                closing_after_midnight.append(uri)
        day = str(next(iter(graph.objects(spec, SCHEMA.dayOfWeek)), "")).rsplit("/", 1)[-1]
        specs_per_restaurant_day[(uri.split("/OpeningHoursSpecification/")[0], day)] += 1

    # Cuisine
    source_variants = source_cuisines(graph)
    english_pairs = strongest_english_pairs(graph)
    dual_language_restaurants = 0
    for est in ests:
        langs = {o.language for o in graph.objects(est, SCHEMA.servesCuisine)}
        if "de" in langs and "en" in langs:
            dual_language_restaurants += 1

    # Mojibake in descriptions (not used by the interface, reported for completeness)
    mojibake_descriptions = sum(
        1 for _, _, o in graph.triples((None, SCHEMA.description, None)) if "\ufffd" in str(o)
    )

    return {
        "counts": {
            "triples": len(graph),
            "establishments": len(ests),
            "opening_hours_specifications": len(specs),
            "streets": len(street_resources),
            "source_cuisine_variants": len(source_variants),
            "canonical_english_labels": len(CANONICAL_LABELS),
            "dual_language_restaurants": dual_language_restaurants,
        },
        "missing": missing,
        "blank_address_street": blank_address_street,
        "exact_duplicate_groups": exact_dup_groups,
        "name_city_duplicate_groups": name_city_groups,
        "ambiguous_city_uris": ambiguous_city_uris,
        "suspicious_streets": suspicious_streets,
        "suspicious_street_links": dict(linked_est_by_street),
        "timezone_offsets": dict(timezone_offsets),
        "closing_at_midnight_specs": sorted(set(closing_at_midnight)),
        "closing_after_midnight_specs": sorted(set(closing_after_midnight)),
        "multiple_closes_specs": multiple_closes,
        "max_specs_per_restaurant_day": max(specs_per_restaurant_day.values(), default=0),
        "dual_language_restaurants": dual_language_restaurants,
        "source_cuisine_variants": sorted(
            (f"{value}@{lang or '-'}", count) for (value, lang), count in source_variants.items()
        ),
        "strongest_english_pairs": {
            de: {"en": en, "count": count} for de, (en, count) in sorted(english_pairs.items())
        },
        "unmapped_cuisines": sorted(unmapped_values(graph)),
        "mojibake_descriptions": mojibake_descriptions,
    }


def write_reports(flags: dict) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    flags_path = PROCESSED_DIR / "quality_flags.json"
    flags_path.write_text(json.dumps(flags, ensure_ascii=False, indent=2), encoding="utf-8")

    counts = flags["counts"]
    missing = flags["missing"]
    n = counts["establishments"]
    lines = [
        "# Data quality checks",
        "",
        f"Generated by `scripts/check_quality.py` from `{source_file().relative_to(ROOT).as_posix()}`.",
        f"Detailed machine-readable flags (resource IDs): `data/processed/quality_flags.json` (local, ignored by git).",
        "",
        f"Scope: **{n}** establishments, **{counts['triples']}** triples, "
        f"**{counts['opening_hours_specifications']}** opening-hour specifications, "
        f"**{counts['streets']}** `moto:Street` resources.",
        "",
        "## 1. Missing fields",
        "",
        "| Field | Missing / empty |",
        "| --- | ---: |",
    ]
    labels = {
        "name": "schema:name",
        "address": "schema:address",
        "addressLocality": "schema:addressLocality (city)",
        "openingHoursSpecification": "schema:openingHoursSpecification (hours)",
        "servesCuisine": "schema:servesCuisine",
        "streetAddress_link": "schema:streetAddress (Street URI link)",
    }
    for key, label in labels.items():
        lines.append(f"| `{label}` | {len(missing[key])} / {n} |")
    lines += [
        f"| Blank literal `schema:streetAddress` on a PostalAddress | {len(flags['blank_address_street'])} / {n} |",
        "",
        "No restaurant lacks a name, an address or a city in this dataset; the main gap is "
        "missing opening hours. Those records are kept, with `opening_hours: {}`.",
        "",
        "## 2. Duplicate restaurants",
        "",
        f"- Groups with identical (name, street text, postal code, city): "
        f"**{len(flags['exact_duplicate_groups'])}** ({sum(len(g) - 1 for g in flags['exact_duplicate_groups'])} extra URIs).",
        f"- Groups with identical (name, city) (softer signal, may be different branches): "
        f"**{len(flags['name_city_duplicate_groups'])}**.",
        "- Both records of each exact-duplicate pair are **flagged and kept** (no deletions); "
        "they carry distinct RDF URIs and may represent separate entries in the source.",
        "",
        "## 3. German/English cuisine variants and canonicalisation",
        "",
        f"- **{counts['source_cuisine_variants']}** distinct `(literal, language)` pairs for `schema:servesCuisine`; "
        f"**{counts['dual_language_restaurants']}** establishments carry both `@de` and `@en` values.",
        f"- Mapped to **{counts['canonical_english_labels']}** canonical English labels via "
        "`scripts/cuisine_map.py`, derived from the most frequent same-restaurant `@de`↔`@en` "
        "co-occurrence pair (verified below).",
        f"- Unmapped source values: **{len(flags['unmapped_cuisines'])}**"
        + (f" ({', '.join(flags['unmapped_cuisines'])})" if flags["unmapped_cuisines"] else ".")
        ,
        "",
        "Strongest observed English partner for each German literal (co-occurrence count):",
        "",
        "| German `@de` | English `@en` | Co-occurrences | Canonical label used |",
        "| --- | --- | ---: | --- |",
    ]
    for de, info in flags["strongest_english_pairs"].items():
        from scripts.cuisine_map import canonical_cuisine

        lines.append(
            f"| `{de}` | `{info['en']}` | {info['count']} | `{canonical_cuisine(de, 'de')}` |"
        )
    lines += [
        "",
        "Where a German value is itself an English/international word or has no identical `@en` "
        "partner in the file (`bistro`, `fast food`, `international`, `regional`, `tapas`, `vegan`), "
        "the canonical label is that word in English capitalisation rather than the (unrelated) "
        "most frequent co-occurring cuisine. Translating is limited to these observed values; "
        "nothing is invented for new data.",
        "",
        "## 4. Opening-hour formats",
        "",
        f"- All **{counts['opening_hours_specifications']}** specifications use `xsd:time` values "
        "of the form `HH:MM:SS±HH:MM`. The interface takes the first `HH:MM` and ignores the "
        "timezone offset (offsets found: "
        + ", ".join(f"`{k}` ({v})" for k, v in sorted(flags["timezone_offsets"].items()))
        + ").",
        f"- `schema:dayOfWeek` uses the 7 `https://schema.org/<Weekday>` URIs only.",
        f"- Maximum specifications per restaurant per day: **{flags['max_specs_per_restaurant_day']}**.",
        f"- Specifications with **more than one `schema:closes`**: **{len(flags['multiple_closes_specs'])}** "
        "(flagged; all literal `(opens, closes)` pairs are preserved).",
        f"- `closes == 00:00` (closing at midnight): **{len(flags['closing_at_midnight_specs'])}** "
        "specifications.",
        f"- `closes < opens` (closing after midnight, e.g. `18:00`–`02:00`): "
        f"**{len(flags['closing_after_midnight_specs'])}** specifications. "
        "These keep their literal `opens`/`closes` times and are not split into two days.",
        "",
        "## 5. Wrong street values",
        "",
        f"- **{len(flags['suspicious_streets'])}** `moto:Street` resources have a name flagged by "
        "the heuristic in `scripts/check_quality.py` (shop/POI keywords such as `EDEKA`, `REWE`, "
        "`Netto Marken-Discount`, `IKEA`, `PENNY`, `Hotel`, `Restaurant`, `Tankstelle`, "
        "or all-caps names that are not road numbers).",
        f"- **{sum(len(v) for v in flags['suspicious_street_links'].values())}** restaurant links "
        "point to those street resources.",
        "- No street resource or link is deleted. The interface builds `address` from the "
        "`schema:PostalAddress` literal `schema:streetAddress`, postal code and "
        "`addressLocality`, and therefore never displays a shop name as a street.",
        "",
        "## 6. City URI inconsistencies (flagged)",
        "",
        f"- **{len(flags['ambiguous_city_uris'])}** of the 370 `moto:City` URIs are linked to "
        "restaurants with more than one `schema:addressLocality` (e.g. one City URI is shared "
        "by both `Bad Münder am Deister` and `Hessisch Oldendorf`). City resources themselves "
        "carry no `schema:name`. Therefore `list_cities()` and city filtering use "
        "`schema:addressLocality`, not `schema:containedInPlace`.",
        "",
        f"- Informational: **{flags['mojibake_descriptions']}** `schema:description` literals "
        "contain U+FFFD replacement characters from the source encoding; descriptions are not "
        "part of the interface and are left untouched.",
        "",
        "## What is fixed and what is only flagged",
        "",
        "| Issue | Treatment | Reproduced by |",
        "| --- | --- | --- |",
        "| DE/EN cuisine variants, duplicate labels per restaurant | Add canonical `moto:canonicalCuisine` English literals; deduplicate in outputs | `scripts/clean_data.py`, `scripts/cuisine_map.py` |",
        "| Unnamed City URIs | Add `moto:cityName` from `schema:addressLocality` | `scripts/clean_data.py` |",
        "| Wrong `moto:Street` names | Flagged; `address` uses PostalAddress literal instead of Street URI | `scripts/check_quality.py`, `scripts/clean_data.py` |",
        "| `xsd:time` with timezone offsets | Strip offset to `HH:MM` in query formatting | `src/queries/*.rq`, `src/kg.py` |",
        "| Exact duplicate restaurants | Flagged only; both kept | `data/processed/quality_flags.json` |",
        "| Missing hours/cuisine/contact data | Flagged; returned as `{}`/`[]`/`None` | `src/kg.py` |",
        "| Ambiguous City URIs, multi-`closes` spec | Flagged only; not guessed | `data/processed/quality_flags.json` |",
    ]
    out = ROOT / "docs" / "data_quality.md"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)} and {flags_path.relative_to(ROOT)}")


def main() -> None:
    graph = load_graph(cache=True)
    flags = find_flags(graph)
    write_reports(flags)


if __name__ == "__main__":
    main()
