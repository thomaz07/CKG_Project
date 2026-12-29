# Data interface (`src/kg.py`)

This module is the boundary between the knowledge graph and the application.
It runs SPARQL queries over the cleaned graph built from `data/kg.ttl` (see
`scripts/clean_data.py`); the graph is cached in memory and in
`data/processed/` (ignored by git). `docs/data_setup.md` explains the setup.

All functions are synchronous and take plain Python strings. Paths are resolved
relative to the repository root, so the functions work from any working directory
as long as the repository layout is intact.

## Functions

### `find_restaurants(city: str, cuisine: str | None = None, day: str | None = None) -> list[dict]`

Return restaurants in `city`, optionally filtered by `cuisine` and/or `day`.

- `city`: required. Matched case-insensitively against `list_cities()`. These are
  the German locality names from `schema:addressLocality` (e.g. `"Rinteln"`,
  `"Emsbüren"`, `"Bremerhaven"`), because `schema:containedInPlace` points to
  City URIs that carry no name in the source file.
- `cuisine`: optional English cuisine label (see `list_cuisines()`). Matched
  case-insensitively. German source labels (e.g. `"vegetarisch"`) are also
  accepted and mapped to their English label; `list_cuisines()` always returns
  one canonical English label per cuisine.
- `day`: optional English weekday name (`"Monday"`, `"Tuesday"`, `"Wednesday"`,
  `"Thursday"`, `"Friday"`, `"Saturday"`, `"Sunday"`), matched
  case-insensitively. A restaurant matches if it has at least one opening
  interval on that day.

Result: a list of dictionaries, each with keys:

| key | type | description |
| --- | --- | --- |
| `id` | `str` | Stable identifier of the restaurant (currently its RDF URI). |
| `name` | `str \| None` | `schema:name`. |
| `address` | `str \| None` | Human-readable postal address, or `None` if no address triple exists. |
| `cuisines` | `list[str]` | English cuisine labels, sorted; `[]` if none. |
| `opening_hours` | `dict[str, list[dict[str, str]]]` | English weekday -> list of `{"opens": "HH:MM", "closes": "HH:MM"}`; `{}` if none. |

No matching restaurants returns `[]`. An unknown `city`, `cuisine` or `day`
raises `ValueError` with a helpful message.

### `get_restaurant_details(id: str) -> dict | None`

Return one restaurant by its `id` (the same `id` string returned by
`find_restaurants`). Returns `None` if the id is unknown.

Result dictionary has the same five keys as above plus:

| key | type | description |
| --- | --- | --- |
| `phone` | `str \| None` | `schema:telephone`, or `None`. |
| `website` | `str \| None` | `schema:URL`, or `None`. |
| `email` | `str \| None` | `schema:email`, or `None`. |

Missing values are always `None` (scalars) or `[]` / `{}` (collections);
nothing is guessed or filled in.

### `list_cities() -> list[str]`

Sorted list of distinct city/locality names present in the graph (389 values,
from `schema:addressLocality`). Case-insensitive sorting.

### `list_cuisines() -> list[str]`

Sorted list of distinct **English** cuisine labels (29 values), one label per
cuisine (German/English variants are merged; see `docs/decisions.md`).

## Examples

```python
from src.kg import find_restaurants, get_restaurant_details, list_cities, list_cuisines

list_cities()[:3]
# ['Achim', 'Aerzen', 'Alfeld (Leine)']

list_cuisines()[:4]
# ['American', 'Asian', 'Bistro', 'Bohemian']

find_restaurants("rinteln", day="monday")
# [{
#   'id': 'https://motores.ai/resource/Gastro_g_100046860',
#   'name': 'Bistro GreenBee',
#   'address': 'Klosterstraße 44, 31737, Rinteln',
#   'cuisines': ['Other'],
#   'opening_hours': {'Monday': [{'opens': '16:00', 'closes': '20:00'}], ...},
# }]

get_restaurant_details("https://motores.ai/resource/Gastro_g_100046860")
# {..., 'phone': '+49 5751 9215995', 'email': 'info@bistro-greenbee.de'}
```

The numbers above come from `scripts/explore_data.py` and `scripts/check_quality.py`;
current data figures are always in `docs/data_overview.md` and `docs/data_quality.md`.

## Notes for the application

- Treat `id` as an opaque string; pass it back unchanged to
  `get_restaurant_details`.
- Do not assume a restaurant has a name, address, phone, website, email,
  cuisine or opening hours: every field can be empty/None.
- `opening_hours` keys are always English weekday names, even if the source
  data uses German abbreviations. Intervals that cross midnight keep their
  literal `opens` and `closes` times (e.g. `{"opens": "18:00", "closes": "02:00"}`)
  rather than being split into two entries.
- The function signatures, return shapes and error behaviour have **not**
  changed since Task 1. The only data-specific details Person 2 should know:
  city strings are German `addressLocality` values (not City URIs),
  `list_cuisines()` returns 29 English labels (German input is also accepted),
  and `opening_hours` can be `{}` for 548 restaurants with no hours in the
  source.
