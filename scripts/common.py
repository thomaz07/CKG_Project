"""Shared paths and graph loading/cache helpers for Person 1's scripts and src/kg.py."""

from __future__ import annotations

import pickle
import time
from pathlib import Path

from rdflib import Graph

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"

# The dataset provided for the course is data/kg.ttl. If it is renamed to the
# originally announced filename, that name is accepted as well.
SOURCE_FILES = (
    DATA_DIR / "kg.ttl",
    DATA_DIR / "Motores_niedersachsen_gastro.ttl",
)

# Set to the elapsed seconds of the last cold Turtle parse (None on cache hit).
LAST_PARSE_SECONDS: float | None = None


def source_file() -> Path:
    """Return the existing original .ttl file (never modified)."""
    for path in SOURCE_FILES:
        if path.is_file():
            return path
    raise FileNotFoundError(
        "Original dataset not found. Place kg.ttl (or Motores_niedersachsen_gastro.ttl) "
        "in data/. See docs/data_setup.md."
    )


def load_graph(cache: bool = True) -> Graph:
    """Parse the original Turtle into rdflib, using a pickle cache when fresh.

    The cache lives in data/processed/ (ignored by git) and is invalidated
    whenever the source .ttl is newer than the cache.
    """
    src = source_file()
    cache_path = PROCESSED_DIR / "graph.pkl"
    if cache and cache_path.is_file() and cache_path.stat().st_mtime >= src.stat().st_mtime:
        with cache_path.open("rb") as handle:
            return pickle.load(handle)

    global LAST_PARSE_SECONDS
    graph = Graph()
    started = time.perf_counter()
    graph.parse(src, format="turtle")
    LAST_PARSE_SECONDS = time.perf_counter() - started
    if cache:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        with cache_path.open("wb") as handle:
            pickle.dump(graph, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return graph
