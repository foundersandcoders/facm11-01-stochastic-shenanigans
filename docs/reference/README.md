# Reference documents

Material that QA skills point the agent at. A skill lists what it needs in its metadata, and the agent reads one file at a time with the read-only `load_reference` tool:

```yaml
metadata:
  assigned_roles: qa
  references: example-mapping, gherkin/rule   # docs/reference/<id>[/<file>]
```

A name is a path under this folder without `.md`: `gherkin` (or `gherkin/*`) is every file in `gherkin/`, `gherkin/rule` is one file, and `data/blns.txt` keeps its suffix. `python -m harness.skills.validate` fails if a skill names a reference that doesn't exist.

## Sources and licences

`sources.yaml` has one entry per source: its id (the folder here), URL, licence and how it is stored.

| `stored` | Licence | What is here |
|---|---|---|
| `full` | Open (MIT, CC0, CC BY-SA) | The original in `_originals/<id>/` and a Markdown copy in `<id>/`, split at headings so the agent loads one topic, not the whole document. |
| `notes` | All rights reserved, or extracts only | Our own short notes, with the author, title and link at the top. This repo is public, so these sources are not copied. |

| Id | Source | Licence |
|---|---|---|
| `example-mapping`, `gherkin` | Cucumber documentation | MIT |
| `data/blns.txt` | Big List of Naughty Strings (Max Woolf) | MIT |
| `data/falsehoods.md` | awesome-falsehood (Kevin Deldycke and contributors) | CC0 |
| `data/owasp-wstg-*` | OWASP Web Security Testing Guide, Injection chapter | CC BY-SA 4.0 |
| `invest`, `test-heuristics-cheat-sheet`, `htsm`, `istqb-ctfl`, `rcrcrc` | Bill Wake; Hendrickson, Lyndsay and Emery; James Bach; ISTQB; Karen N. Johnson | Notes only |

The OWASP files are shared under CC BY-SA 4.0: changes to them must keep that licence.

## Updating

```
uv run python scripts/fetch_references.py            # every source
uv run python scripts/fetch_references.py gherkin    # one source
git diff docs/reference                              # what changed upstream
```

The script re-downloads the `full` sources, rewrites their Markdown and records `retrieved` and `sha256` in `sources.yaml`. For `notes` sources it prints the link, so someone re-reads the original and updates the notes by hand.

To add a source: add an entry to `sources.yaml` (`stored: full` only for an open licence), run the script, and name the new files in a skill's `references`.
