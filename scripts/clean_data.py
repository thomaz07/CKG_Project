"""Task 3: reproducible enrichment of the original graph into a cleaned graph.

Run from the repository root: python -m scripts.clean_data

The original file in data/ is never modified. The cleaned graph is written to
data/processed/kg_clean.ttl (and cached as kg_clean.pkl), both ignored by git.
No doubtful record is deleted: original triples are kept and curated triples
are added alongside them.
"""

from __future__ import annotations

import pickle

from rdflib import RDF, Graph, Literal, Namespace

from scripts.check_quality import address_of, find_flags, opening_pairs
from scripts.common import PROCESSED_DIR, load_graph, source_file
from scripts.cuisine_map import canonical_cuisine

SCHEMA = Namespace("https://schema.org/")
MOTO = Namespace("https://motores.ai/ontology/")

CLEAN_TTL = PROCESSED_DIR / "kg_clean.ttl"
CLEAN_PKL = PROCESSED_DIR / "kg_clean.pkl"


def build_clean_graph() -> Graph:
    """Copy the original graph and add canonical values used by the interface."""
    original = load_graph(cache=True)
    cleaned = Graph()
    cleaned += original  # never drop original triples

    for est in sorted(set(original.subjects(RDF.type, SCHEMA.FoodEstablishment))):
        # 1. One English label per cuisine (DE/EN variants merged, duplicates removed)
        labels = {
            canonical_cuisine(str(obj), obj.language)
            for obj in original.objects(est, SCHEMA.servesCuisine)
        }
        for label in sorted(label for label in labels if label):
            cleaned.add((est, MOTO.canonicalCuisine, Literal(label, lang="en")))

        # 2. Human-readable city name (City URIs in the source have no labels)
        addr = address_of(original, est)
        if addr is not None:
            locality = next(iter(original.objects(addr, SCHEMA.addressLocality)), None)
            if locality is not None:
                cleaned.add((est, MOTO.cityName, Literal(str(locality), lang="de")))

            # 3. Postal address from the PostalAddress literal streetAddress
            #    (avoids wrong shop/POI names linked via schema:streetAddress)
            street = next(iter(original.objects(addr, SCHEMA.streetAddress)), None)
            postal_code = next(iter(original.objects(addr, SCHEMA.postalCode)), None)
            parts = [
                str(value).strip()
                for value in (street, postal_code, locality)
                if value is not None and str(value).strip()
            ]
            if parts:
                cleaned.add((est, MOTO.addressText, Literal(", ".join(parts), lang="de")))

    # 4. Opening hours as plain "HH:MM-HH:MM" intervals (timezone offset stripped,
    #    after-midnight closing kept literally, multi-closes pairs preserved)
    for spec in sorted(set(original.subjects(SCHEMA.dayOfWeek, None))):
        for opens, closes in opening_pairs(original, spec):
            cleaned.add((spec, MOTO.normalizedInterval, Literal(f"{opens}-{closes}")))

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    cleaned.serialize(CLEAN_TTL, format="turtle")
    with CLEAN_PKL.open("wb") as handle:
        pickle.dump(cleaned, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return cleaned


def load_clean_graph() -> Graph:
    """Return the cleaned graph from cache, building it if missing or stale."""
    src = source_file()
    raw_cache = PROCESSED_DIR / "graph.pkl"
    if (
        CLEAN_PKL.is_file()
        and CLEAN_PKL.stat().st_mtime >= src.stat().st_mtime
        and (not raw_cache.is_file() or CLEAN_PKL.stat().st_mtime >= raw_cache.stat().st_mtime)
    ):
        with CLEAN_PKL.open("rb") as handle:
            return pickle.load(handle)
    return build_clean_graph()


def main() -> None:
    cleaned = build_clean_graph()
    flags = find_flags(load_graph(cache=True))
    print(
        f"Wrote {CLEAN_TTL.relative_to(PROCESSED_DIR.parent.parent)} "
        f"({len(cleaned)} triples; "
        f"{len(set(cleaned.subjects(MOTO.canonicalCuisine, None)))} establishments with canonical cuisine, "
        f"{len(set(cleaned.subjects(MOTO.addressText, None)))} with address text, "
        f"{len(list(cleaned.objects(None, MOTO.normalizedInterval)))} normalised intervals; "
        f"{sum(len(v) for v in flags['suspicious_street_links'].values())} flagged street links kept)"
    )


if __name__ == "__main__":
    main()
