# Knowledge graph, preprocessing and validation

## Ontology as it appears in the data

The graph uses `schema.org` for establishments, addresses, contact data and
opening hours, `geo:hasGeometry` / `geo:asWKT` for coordinates, and two local
classes `moto:City` and `moto:Street` (`moto:` = `https://motores.ai/ontology/`).
Four property families were added during enrichment (`moto:canonicalCuisine`,
`moto:cityName`, `moto:addressText`, `moto:normalizedInterval`); the original
triples remain intact.

```mermaid
flowchart LR
  subgraph EST["Establishment types (overlapping, rdf:type)"]
    FE["schema:FoodEstablishment<br/>2604"]
    R["schema:Restaurant<br/>1443"]
    CAFE["schema:CafeOrCoffeeShop<br/>877"]
    BAR["schema:BarOrPub<br/>555"]
    OTHER["IceCreamShop 154 / FastFood 45<br/>Brewery 16 / InternetCafe 2"]
  end

  FE --- R & CAFE & BAR & OTHER
  FE -->|"schema:name, telephone, URL,<br/>email, description"| LIT["Literal values<br/>mostly @de / @en"]
  FE -->|"schema:servesCuisine @de / @en"| CUIS["Cuisine literals<br/>53 variants"]
  FE -->|"ENRICHED: moto:canonicalCuisine"| CUIS_EN["English label<br/>29 canonical"]
  FE -->|"schema:address"| PA["schema:PostalAddress<br/>2604"]
  FE -->|"schema:containedInPlace"| CITY["moto:City<br/>370, unlabelled"]
  FE -->|"schema:streetAddress (URI)"| STREET["moto:Street<br/>2261"]
  FE -->|"ENRICHED: moto:cityName,<br/>moto:addressText"| TEXT["Readable city / address<br/>literals"]
  FE -->|"schema:openingHoursSpecification"| OH["schema:OpeningHoursSpecification<br/>11931"]
  FE -->|"geo:hasGeometry"| GEO["geo:Geometry<br/>2604 (geo:asWKT)"]
  FE -->|"rdf:type"| WEB["schema:WebPage<br/>2604"]

  PA -->|"schema:streetAddress (literal),<br/>postalCode, addressLocality,<br/>addressRegion, addressCountry"| PA_LIT["Postal literals<br/>389 localities"]
  STREET -->|"schema:name, schema:containedInPlace"| CITY
  OH -->|"schema:opens, closes, dayOfWeek,<br/>validFrom"| OH_VAL["xsd:time, schema:Weekday URI,<br/>xsd:dateTime"]
  OH -->|"ENRICHED: moto:normalizedInterval"| INTERVAL["'HH:MM-HH:MM'<br/>11932 intervals"]
```

Counts come from `docs/data_overview.md` and `docs/clean_output.md`.
Notable schema details: `schema:streetAddress` is used with **two ranges** — a
literal street-and-number on `PostalAddress` and a URI link to `moto:Street` on
the establishment. `moto:City` resources carry only `rdf:type` and no
`schema:name`, so human-readable city names come from `addressLocality`.
Opening hours use `xsd:time` values such as `17:00:00+01:00` with mixed
`+01:00`, `+02:00` and `+00:00` offsets (12,368 / 11,485 / 10 time literals),
and `schema:dayOfWeek` points to one of the seven `https://schema.org/<Weekday>`
URIs (11,931 triples).

## Preprocessing and enrichment

All steps are reproducible from the untouched `data/kg.ttl` and write only to
`data/processed/` (ignored by git); no doubtful record is deleted.

1. **Loading and caching** (`scripts/common.py`): rdflib parses the Turtle
   (11.5 s, measured by `scripts/explore_data.py`) and stores a pickle cache invalidated by the source file's
   modification time. `scripts/clean_data.py` writes `kg_clean.ttl` and
   `kg_clean.pkl` (**159,776** triples after enrichment).
2. **Cuisine canonicalisation** (`scripts/cuisine_map.py`): the **53** distinct
   `(literal, language)` pairs for `schema:servesCuisine` are mapped to **29**
   canonical English labels added as `moto:canonicalCuisine`. The German→English
   mapping was derived from the most frequent same-restaurant `@de`↔`@en`
   co-occurrence (e.g. `deutsch`→`German` in 745 restaurants,
   `vegetarisch`→`Vegetarian` in 184, `sonstiges`→`Other` in 506). Where no
   identical English partner exists (`bistro`, `fast food`, `international`,
   `regional`, `tapas`, `vegan`), the English word itself is used in
   capitalisation. **1,568** establishments carry both `@de` and `@en` values,
   so deduplication is essential; **0** source cuisine values remain unmapped.
3. **Readable city and address** (`scripts/clean_data.py`): `moto:cityName`
   copies `addressLocality`; `moto:addressText` joins the literal
   `PostalAddress.streetAddress`, `postalCode` and `addressLocality` for all
   **2,604** establishments. Using the PostalAddress literal instead of the
   `moto:Street` link prevents shop/POI names from being shown as streets.
4. **Opening-hour normalisation** (`scripts/clean_data.py`, `src/queries/`):
   timezone offsets are dropped to plain `HH:MM`. Each `(opens, closes)` pair
   becomes one `moto:normalizedInterval` literal (`"HH:MM-HH:MM"`), producing
   **11,932** intervals. **257** intervals close before they open
   (after midnight, e.g. `18:00`–`02:00`) and **561** close at `00:00`; their
   literal times are kept instead of inventing split intervals. One
   specification has two `schema:closes` values and therefore yields two
   intervals.

## Validation and quality findings

`scripts/check_quality.py` writes `docs/data_quality.md` and a detailed
local flag list `data/processed/quality_flags.json`:

- **Completeness**: 0 missing names, addresses or localities; **548 / 2,604**
  establishments lack opening hours, **21** lack a cuisine, **27** lack the
  `moto:Street` link, and **1** PostalAddress has a blank literal street.
- **Duplicates**: **2** groups of identical (name, street, postal code, city)
  and **8** softer (name, city) groups. Both exact-duplicate URIs are kept and
  flagged; merging them would be a guess.
- **Wrong street values**: **154** `moto:Street` resources (affecting **159**
  restaurant links) have shop or POI names such as `EDEKA`, `REWE`, `IKEA`,
  `PENNY`, `Netto Marken-Discount`, hotel or restaurant names, flagged by the
  heuristic in `scripts/check_quality.py`. No triple is removed; queries use
  `moto:addressText` instead.
- **City URIs**: **31** of the 370 `moto:City` URIs are shared by restaurants
  with different `addressLocality` strings (e.g. `Bad Münder am Deister` and
  `Hessisch Oldendorf`). Queries therefore match locality names, not City URIs.
- **Tests** (`tests/test_kg.py`, **14** passing): check the interface contract
  (case-insensitivity, `ValueError`, empty results, field shapes, `HH:MM`
  format), and compare `list_cities`, `list_cuisines`, city/cuisine/day filters,
  one full restaurant record, after-midnight hours and address formatting
  directly against the raw triples in `data/kg.ttl`.

## Limitations

The enrichment is deliberately conservative: it does no geocoding, no external
translation and no record deletion. DST-dependent timezone offsets are stripped
rather than converted; ambiguous City URIs and duplicate restaurant entries
remain as flags in `data/processed/quality_flags.json`; and opening hours that
cross midnight keep the source's single-interval representation, so a strict
"is open at 01:00" check would need additional day-boundary logic.
