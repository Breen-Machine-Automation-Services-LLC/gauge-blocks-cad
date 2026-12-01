# Working in this repository

Use synthetic content only. Follow [CONTRIBUTING.md](CONTRIBUTING.md) for content and provenance rules.
Follow CONTRIBUTING.md's claim and accountability rules before starting or submitting work.
Expected values come from independent intents, never from a program's saved output.

Regeneration launches desktop CAD programs and can run a long time. Run it in the
foreground and wait for it to finish. It never commits, pushes, or runs network git commands.

Coverage ([COVERAGE.md](COVERAGE.md)), the map, and `results/` are generated artifacts.
Never edit them by hand; update their sources and regenerate them.

Compute the content digest on the drawing as read, before any audit. An audit can change
in-memory structure even when it reports no fixes. See [checker/VOLATILE.md](checker/VOLATILE.md).

Before proposing a change, run these checks from the repository root with the pinned dependencies:

```sh
python intent/validate.py
python -m pytest tests -q
python map/check_links.py
python checker/verify.py
```

The verification script includes regeneration, so it also requires the configured CAD programs
and must run in the foreground until it finishes.

Native AutoCAD LT and BricsCAD authoring share `generators/autolisp/`: load
`common.lsp`, the program file (`autocad.lsp` or `bricscad.lsp`), then the topic.
Set `*program*` before loading. Use `regenerate.py --with-bricscad` to produce
native BricsCAD drawings for supported topics, one session per topic. Native results
for supported topics are in `results/native_bricscad_checks.json` and
`results/native_bricscad_observations.json`. Run
`generators/autolisp/check_lsp.py` with the topic and intent ID for static validation.

Use `regenerate.py --with-autocad` for native AutoCAD LT authoring. Use
`regenerate.py --with-libredwg --with-autocad` for LibreDWG authoring with
AutoCAD LT enabled as the third DWG reader after ODA and BricsCAD.
The containers, MTEXT variants, and header settings topics have ezdxf natives only.

README tables between `readme-table` markers are generated. Refresh them with
`python -m generators.readme_tables --write`; `regenerate.py` does not do this.

Write published JSON through `checker/json_io.write_json`. Result files, provenance sidecars, and map data use `checker/json_io.py`. The intent and standard inventory writers (`intent/*.py`, `standard/build_inventory.py`, `intent/schema_build.py`, and `map/open_items.py`) do not yet use the shared writer. Published JSON must
contain no non-finite numbers or local paths.
