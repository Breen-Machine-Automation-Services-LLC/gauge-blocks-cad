# Authored LibreDWG recipes

Each topic module declares `RECIPE` and constructs synthetic geometry with independently authored intent values. `builder.build_topic` returns a versioned JSON ownership graph without running a CAD tool. The native runner validates every selected graph before starting authoring.

The JSON skeleton and templates are data output by LibreDWG's `dwgadd` from the adjacent authored command files. Reproduce the skeleton with:

```sh
dwgadd --as r2000 --json -o skeleton.json templates/skeleton.dwgadd
```

For each other `templates/<name>.dwgadd`, use the same command with output `templates/<name>.json`. Run with the configured installation's library directory in `LD_LIBRARY_PATH`. These inputs contain synthetic geometry and are not copied from another program's drawings or LibreDWG's installation data.

`graph.py` wires absolute handles, owners, legacy first/last links, and modern ownership arrays. `recipe_common.py` supplies shared entities and dictionaries. `builder.recipe_files(topic)` reports the sources used by a topic for provenance hashing. The native input digest also covers the runner, authoring boundary, and embedded raster asset. Gap and audit declarations do not change authoring inputs.

`variants.shifted_handles` supplies an alternative graph allocation for scratch measurement. It is not a production authoring fallback. Failed fields remain measured differences until current native rows support scoped gap declarations.

Reproduction preserves the authored geometry; creation/update timestamps and the ACIS save date can differ. Handle renumbering does not constitute a second feature construction for gap evidence.
