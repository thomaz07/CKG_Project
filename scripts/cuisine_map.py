"""German/English cuisine canonicalisation derived from the MoToRes graph.

The mapping of German cuisine values to English labels was derived from
same-restaurant co-occurrence of `@de` and `@en` `schema:servesCuisine`
literals (`strongest_english_pair` below). Where a German value is itself an
English/international word with no `@en` partner in the file (e.g. "regional",
"fast food", "tapas", "bistro", "vegan"), the canonical label is that word in
English capitalisation. `scripts/check_quality.py` verifies the derivation and
reports any unmapped value.
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from rdflib import Graph, Namespace

SCHEMA = Namespace("https://schema.org/")

# casefolded source literal (any language) -> one canonical English label
CUISINE_TO_ENGLISH: dict[str, str] = {
    # German source values
    "amerikanisch": "American",
    "asiatisch": "Asian",
    "ausflugslokal": "Restaurant for day-trippers",
    "bistro": "Bistro",
    "bio": "Organic",
    "böhmisch": "Bohemian",
    "chinesisch": "Chinese",
    "deutsch": "German",
    "fast food": "Fast food",
    "französisch": "French",
    "griechisch": "Greek",
    "gutbürgerlich": "Home style cooking",
    "indisch": "Indian",
    "international": "International",
    "italienisch": "Italian",
    "japanisch": "Japanese",
    "keine küche": "No kitchen",
    "mediterran": "Mediterranean",
    "orientalisch": "Oriental",
    "regional": "Regional",
    "saisonal": "Seasonal",
    "sonstiges": "Other",
    "spanisch": "Spanish",
    "tapas": "Tapas",
    "thailändisch": "Thai",
    "türkisch": "Turkish",
    "vegan": "Vegan",
    "vegetarisch": "Vegetarian",
    "vietnamesisch": "Vietnamese",
    # English source values (canonicalised capitalisation)
    "american": "American",
    "asian": "Asian",
    "bohemian": "Bohemian",
    "chinese": "Chinese",
    "french": "French",
    "german": "German",
    "greek": "Greek",
    "home style cooking": "Home style cooking",
    "indian": "Indian",
    "italian": "Italian",
    "japanese": "Japanese",
    "mediterranean": "Mediterranean",
    "no kitchen": "No kitchen",
    "organic": "Organic",
    "oriental": "Oriental",
    "other": "Other",
    "restaurant for day-trippers": "Restaurant for day-trippers",
    "seasonal": "Seasonal",
    "spanish": "Spanish",
    "thai": "Thai",
    "turkish": "Turkish",
    "vegetarian": "Vegetarian",
    "vietnamese": "Vietnamese",
}

CANONICAL_LABELS: tuple[str, ...] = tuple(sorted(set(CUISINE_TO_ENGLISH.values()), key=str.casefold))


def canonical_cuisine(value: str, language: str | None = None) -> str | None:
    """Map a source cuisine literal (or user input) to one English label.

    Returns None for values not present in the curated mapping; callers must
    flag unknown values rather than guess.
    """
    del language  # mapping is keyed by the literal text, which is unambiguous here
    return CUISINE_TO_ENGLISH.get(value.strip().casefold())


def source_cuisines(graph: Graph) -> Counter:
    """Count all (literal, language) pairs used with schema:servesCuisine."""
    return Counter(
        (str(obj), obj.language)
        for _, _, obj in graph.triples((None, SCHEMA.servesCuisine, None))
    )


def strongest_english_pairs(graph: Graph) -> dict[str, tuple[str, int]]:
    """For each German literal, the most frequent English literal on the same restaurant."""
    cooccurrence: Counter = Counter()
    for establishment in set(graph.subjects(SCHEMA.servesCuisine, None)):
        german = {str(o).casefold() for o in graph.objects(establishment, SCHEMA.servesCuisine) if o.language == "de"}
        english = {str(o).casefold() for o in graph.objects(establishment, SCHEMA.servesCuisine) if o.language == "en"}
        for de in german:
            for en in english:
                cooccurrence[(de, en)] += 1
    best: dict[str, tuple[str, int]] = {}
    for (de, en), count in cooccurrence.items():
        if de not in best or count > best[de][1]:
            best[de] = (en, count)
    return best


def unmapped_values(graph: Graph) -> Iterable[str]:
    """Return source cuisine strings that have no canonical English label."""
    return sorted(
        value for value, _ in source_cuisines(graph)
        if canonical_cuisine(value) is None
    )
