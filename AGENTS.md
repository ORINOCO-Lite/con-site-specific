# Agent instructions

Before adding or changing anything under `metadata/` or `sources/curation-evidence/`, read [docs/metadata-curation.md](docs/metadata-curation.md).
It sets the rules for hand-curated records: how to encode timed associations and roles, the evidence every date needs, and which way a bound points.

Validate before committing:

```console
pre-commit run --all-files
THINGS_SCHEMAS=/path/to/things-schemas pre-commit run --all-files --hook-stage manual linkml-check
```

The first runs `tools/validate_records.py` and the YAML checks; the second runs `tools/linkml_check.sh`.
`pre-commit install` runs the first on every commit, and CI runs both on every pull request.

In a hand-written record, put each fact in one place:

- Do not repeat a top-level slot as an `attributes` entry: no `skos:prefLabel`, `dlthings:given_name`, `dlthings:family_name`, `dlthings:formatted_name`, `dlthings:short_name` or `dcterms:description` attribute.
  Imported records carry these copies because `con/dump-research-info` emits them, and nothing here reads them.
  `tools/validate_records.py` fails a copy that differs from its slot, so correct the slot and drop the stale copy.
  A second name that is not the preferred label is an `skos:altLabel` attribute, never a second `skos:prefLabel`.
- Leave out a `display_label` that repeats `title`; every consumer reads `display_label or title`.
- Leave out `display_label` and `formatted_name` on a person when `given_name` and `family_name` already compose the name.
- Keep `description` (plain text) and, where links help, the `dlthings:description_html` attribute.
  For a person or a project, write only the HTML: `description` is its lead as plain text, so run `tools/sync_descriptions.py` after editing it, and `validate_records.py` fails if the two differ.
  Both sites render the HTML where there is one.
- Store ORCID and GitHub accounts under `identifiers`, with a `creator` that identifies the issuer.
  For ORCID, use `schema_type: xyzri:ORCID`, `creator: ror:04fa4r544`, and the bare ORCID number.
  For GitHub, use `schema_type: dlthings:Identifier`, `creator: rrid:SCR_002630`, and the bare handle.
  A lab account belongs to the lab record.
- Store Mastodon and Google Scholar profiles under `identifiers` with `schema_type: dlthings:Identifier`.
  For Mastodon, use the server record as `creator` and the profile URL as `notation`.
  The Fosstodon server record uses `http://www.wikidata.org/entity/Q115223367`.
  For Scholar, use `creator: rrid:SCR_008878` and the profile's `user` ID.
The curation gate rejects GitHub, ORCID, Fosstodon, and Scholar profile URLs in `foaf:account`.
  The curation gate rejects `dlthings:orcid`, `dlthings:github`, `dlthings:scholar`, and `dlthings:home_page`.
- Use `foaf:homepage` for the person's homepage, `foaf:page` for a third-party page about them, and `foaf:account` for an account they hold.
- Link to another record by its pid, `<a href="xyzrins:projects/datalad">`, not by a URL of either site; each site resolves it, and `validate_records.py` checks that the record exists.

Append new entries to the end of a list such as `associated_with`.
Evidence addresses entries by index, so inserting one elsewhere re-points every later evidence entry.
