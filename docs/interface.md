# Data interface (`src/kg.py`)

This module is the boundary between the knowledge graph and the application.
Person 2 can develop against it immediately: until Task 4 is finished, `src/kg.py`
is a **stub that returns invented example data** in exactly the documented shapes.

All functions are synchronous and take plain Python strings. Paths are resolved
relative to the repository root, so the functions work from any working directory
as long as the repository layout is intact.

## Functions

### `find_restaurants(city: str, cuisine: str | None = None, day: str | None = None) -> list[dict]`

Return restaurants in `city`, optionally filtered by `cuisine` and/or `day`.

- `city`: required. Matched case-insensitively against the known city names.
- `cuisine`: optional English cuisine label (see `list_cuisines()`). Matched
  case-insensitively. German labels are also accepted when the graph provides
  them, but `list_cuisines()` always returns one canonical English label per
  cuisine.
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

Sorted list of distinct city names present in the graph (including cities of
restaurants whose other data is incomplete). Case-insensitive sorting.

### `list_cuisines() -> list[str]`

Sorted list of distinct **English** cuisine labels, one label per cuisine
(German/English variants are merged; see `docs/decisions.md`).

## Examples

```python
from src.kg import find_restaurants, get_restaurant_details, list_cities, list_cuisines

list_cities()
# ['Hannover', 'Braunschweig']

list_cuisines()
# ['German', 'Italian', 'Vegetarian']

find_restaurants("hannover", cuisine="vegetarian", day="monday")
# [{
#   'id': 'https://example.org/restaurant/1',
#   'name': 'Example Vegetarian Restaurant',
#   'address': 'Beispielstraße 1, 30159 Hannover',
#   'cuisines': ['Vegetarian'],
#   'opening_hours': {'Monday': [{'opens': '11:00', 'closes': '22:00'}]},
# }]

get_restaurant_details("https://example.org/restaurant/1")
# {..., 'phone': '+49 511 123456', 'website': 'https://example.org', 'email': 'info@example.org'}
```

## Notes for the application

- Treat `id` as an opaque string; pass it back unchanged to
  `get_restaurant_details`.
- Do not assume a restaurant has a name, address, phone, website, email,
  cuisine or opening hours: every field can be empty/None.
- `opening_hours` keys are always English weekday names, even if the source
  data uses German abbreviations. Intervals that cross midnight keep their
  literal `opens` and `closes` times (e.g. `{"opens": "18:00", "closes": "02:00"}`)
  rather than being split into two entries.
- If the real data forces any change to this contract, it will be documented
  here and called out in the final summary.
