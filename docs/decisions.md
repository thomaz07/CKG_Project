# Decisions log (Person 1 — data)

Every choice below is recorded with its reason. Update this file whenever a
choice changes, especially if a decision affects Person 2's interface.

| # | Decision | Reason |
| --- | --- | --- |
| 1 | `data/` is added to `.gitignore`; the original `.ttl`, the generated cleaned graph and the cache are never committed. | The shared GitHub repository is **public** (checked via `https://api.github.com/repos/thomaz07/CKG_Project`, `"private": false`). Committing the dataset or copies of it would publish the third-party data. Scripts that reproduce the processing are committed instead. |
| 2 | Work on branch `data`; do not merge into `main` without asking; commit and push after each task. | Explicit team agreement; keeps Person 1's data work isolated from Person 2's application work. |
| 3 | Person 1 only edits `src/kg.py`, `src/queries/`, `scripts/`, `tests/`, `docs/` (except the main README), `report/`, `requirements.txt` and `.gitignore`. `README.md` and the Application section belong to Person 2. | Avoids overwriting the teammate's work in the shared repository. |
| 4 | `id` in the interface is the restaurant's full RDF URI string; treated as an opaque identifier by the application. | URIs are stable and unique in RDF, unlike names (which may be duplicated or missing). Revisit if the data uses blank nodes as restaurant subjects. |
| 5 | `opening_hours` keys are English weekday names; intervals that close after midnight keep their literal `opens`/`closes` values (e.g. `18:00`–`02:00`). | Matches the interface specification and avoids inventing split intervals that are not in the data. |
| 6 | Missing scalar values are `None`, missing collections are `[]` or `{}`. | Interface rule "Missing values are None or empty, never guessed". |
| 7 | Unknown `city`, `cuisine` or `day` raises `ValueError`; a known filter with no matching restaurants returns `[]`. | Interface rule; distinguishes a bad query from an empty result. |
| 8 | During Task 1, `src/kg.py` returns invented stub records marked as placeholders. | Lets Person 2 start implementing against the exact interface before the real data is loaded; no stub value will be used in any report figure. |
| 9 | Commits on branch `data` are local only for now; pushing waits until GitHub authentication works. | `git push -u origin data` opened an interactive "Connect to GitHub" credential dialog that could not be completed in this environment; user chose "Commit locally only". No data or work is lost, and the branch can be pushed later with `git push -u origin data`. |
| 10 | No public download source for `Motores_niedersachsen_gastro.ttl` was found (searched the web, GitHub repositories and the MoToRes/L3S project pages). | The file appears to be course-provided (example slides / L3S MoToRes data). Rather than invent or substitute a different dataset, work on Tasks 2–6 waits for the original file or its exact download URL. |
