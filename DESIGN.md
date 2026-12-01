# BMAS Gauge Blocks: CAD

Open DWG and DXF interchange test files

A public set of drawings for testing how CAD programs read and write DWG and DXF, so that drawings move between
programs without losing anything. Anyone may use it to test or improve a CAD program or library.

## Scope

2D drafting as used for industrial automation schematics and panel layouts. That is expected to cover most common 2D
features. 3D modeling and other domains come in later releases.

## Layers

1. **Intent** (`intent/`). Each test drawing is defined once, independently of any program: its features, the
   invented values, and the expected result of reading it, per the public DXF Reference. Expected values come from the
   intent, never from one program's output. The applicable published DXF Reference or DWG specification governs first. Where published standards
   leave a case unsettled, the intent seeks maximal compatibility using documented application semantics and
   independent read/write evidence. [Autodesk symbol-table semantics](https://help.autodesk.com/cloudhelp/2018/ENU/OARX-DevGuide/files/GUID-83ABF20A-57D4-4AB3-8A49-D91E0F70DBFF.htm)
   supplies name-comparison behavior; the [Open Design Specification](https://static.opendesign.com/files/guestdownloads/OpenDesign_Specification_for_.dwg_files.pdf)
   defines DWG structures. Each field identifies its basis.
2. **Native set** (`native/<program>/`). The same intent built from scratch in each program by that program's
   generator, saved at every format and version it can write. Shows how each program writes the same content; tests
   readers.
3. **Cross set** (`cross/<writer>__<resaver>/`). Each declared source file opened and saved again by its declared re-saver at the
   same format and version. Tests writers. Regenerated automatically and committed, so users do not need every program.
4. **Checker** (`checker/`). Reads any file, extracts the intent's fields, and reports same or differs against the
   intent. DXF is read directly; DWG is read through a named converter, and every result row names the reader used. A
   program's own DWG output is not graded only by that same program's converter.
   Converter-read DWG digests sort the `ACDB_RECOMPOSE_DATA` data handles by integer value; direct DXF reads preserve the written order.
5. **Results** (`results/`). Measured outcomes per program build, kept apart from the drawings so a project can take
   the drawings without the measurements.

The read set excludes a LibreDWG DWG only when every tried independent reader refused it and no reader is left untried. An excluded file's sidecar has a nonempty `independent_readers_refused`, an empty `independent_readers_not_tried`, and no `scored_through` reader. A successful independent read sets `scored_through` and retains earlier refusals; such a file remains in the read set. When AutoCAD LT is disabled, `independent_readers_not_tried` names it, so the file is not excluded as refused by every reader. Retained files outside the read set document native output with reader refusals, without field scores.

## Published JSON

Published JSON contains only finite numbers and no local paths, including in diagnostic text or dictionary keys. Result files, provenance sidecars, and map data use `checker/json_io.py`. The intent and standard inventory writers (`intent/*.py`, `standard/build_inventory.py`, `intent/schema_build.py`, and `map/open_items.py`) do not yet use the shared writer. The shared writer `checker/json_io.write_json` validates the complete payload before changing the destination. Failures identify the output and the value location, including the scored field when present.

## Identity of every file

- `intent_id`: what the drawing means.
- `representation_id`: which of the acceptable encodings of that meaning the file uses. Where the DXF Reference allows
  more than one way to write the same thing (for example center-justified text), each way gets its own representation
  pointing at the same intent and the same expected result. Each intent currently declares one representation; multiple accepted representations remain planned.
- A provenance record per file: program and exact build, format and version, encoding (ASCII or binary DXF), how it was
  made (script and input digest), and the intent and representation ids.
  For AutoCAD LT, BricsCAD, CADCraft, and LibreDWG, the native input digest covers scoring fields, authoring sources, and embedded raster assets.
- File names use no spaces or parentheses (some converters fail silently on them).

## Programs

| Program | Role | Notes |
|---|---|---|
| ezdxf (open-source Python library, MIT) | Native writer of background and feature drawings; reader and re-saver | Files it generated are marked as ezdxf-based |
| ODA File Converter | Reader, converter and re-saver | A target for smooth opening; structured to support ODA development |
| BricsCAD | Native writer, reader, re-saver | Every established topic has a shared AutoLISP source under `generators/autolisp/`; `--with-bricscad` runs a separate native session per topic. Native drawings and measured results cover the established topics |
| CADCraft | Native author of the established topics; reader and re-saver | Command recipes under `generators/cadcraft/`, run by `generators/run_cadcraft.py`; pinned public upstream build |
| AutoCAD (LT) | Native author of the established topics; re-saver of declared inputs; third reader of LibreDWG DWG, with a DWG engine of its own | AutoLISP under `generators/autolisp/`, driven in a Windows VM; a separate session per native drawing, with one run at a time |
| LibreDWG | Native author of the established topics; DWG read attempts use ODA File Converter, then BricsCAD, then AutoCAD LT | Recipes under `generators/libredwg/`, run as separate command-line tools by `generators/run_libredwg.py`; 0.15, GNU release, local build identified by library hash |

The native DXF audit guard requires every repair to match its writer's per-drawing declaration, including a cause identifying the program's own output.

Only pinned public program builds appear in the published results.

The containers, multiline text (MTEXT) variants, and header settings topics currently have ezdxf natives only. New ezdxf topic generators belong in `generators/ezdxf_topics/` to preserve existing topics' input digests.

CADCraft authors the established topics through command recipes in `generators/cadcraft/` because its LISP evaluator lacks the Visual LISP/COM functions used by the shared AutoLISP sources.

The `cadcraft__oda`, `cadcraft__bricscad`, and `cadcraft__autocad` pairs use native CADCraft drawings as inputs, with direct DXF reads and named DWG converters.

The declared `autocad__oda`, `autocad__cadcraft`, and `autocad__bricscad` pairs use native AutoCAD LT drawings as inputs. They measure whether ODA File Converter, CADCraft, and BricsCAD preserve those drawings on re-save, with fields checked against independent intents by ezdxf and a named conversion step for DWG.

## Features, in priority order

Drawn content: text and its justifications, multiline text, attributes and attribute definitions, blocks (nested,
rotated, mirrored, scaled), hatches with islands, wipeouts, polylines (lightweight and old-style with widths and
bulges), dimensions, layouts and page setups, draw order, raster images, tables, regions.

Background content (exists in the drawing but is not drawn), which must also survive conversion and saving:
unused block definitions; many layers in mixed states (on, off, frozen, locked, not plotted, per-viewport freeze and
color overrides); loaded but unused linetypes, text styles and dimension styles; named page setups and plot-style
references; empty layouts; registered applications, extended data and extension dictionaries; scale lists; named
views and coordinate systems; groups.

Encodings: DWG and ASCII DXF at 2000, 2004, 2007, 2010, 2013 and 2018; binary DXF where a program writes it; R12 as
input; text in a pre-2007 code page (accented, Cyrillic, East Asian) and 2007+ UTF-8 versus escaped text.

Features only AutoCAD can produce faithfully (AutoCAD dynamic blocks, proxy objects from AutoCAD vertical products)
remain placeholder rows: AutoCAD LT cannot author dynamic blocks or AEC objects. Native authoring needs full AutoCAD for dynamic blocks and an AEC authoring product for AEC objects.

## Regeneration

One script rebuilds the native and cross sets from the generators. Programs write volatile fields (timestamps, file
identifiers, handle seeds), so the checker computes a content digest that ignores them, and a regenerated file is
committed only when its digest or its program build changes.

## Releases and versions

Results describe the program builds that produced them, so the dataset is released in numbered versions.

- A new release comes out whenever published drawings or results change. The minor version goes up (0.1.0 to 0.2.0)
  for a newly measured program build, new drawings, or a checker change that moves results. The patch version goes up
  (0.1.0 to 0.1.1) for corrections. Changes to documents alone need no release.
- Each release's notes list the exact build of every program measured, and count the fields that improved, worsened or
  stayed the same against the previous release. `compare_build.py` produces these counts.
- Programs are re-measured in batches, when there is a reason such as a fix landing upstream or a new program, not on
  every upstream commit.
- Cite a result with its release tag or the program build, so a reader can tell whether a later fix has changed it.

## Later releases

- First priority: a second, independent reader, LibreDWG, which reads DWG directly without the Open Design Alliance library, so results no longer rest on ezdxf alone or on a conversion step for DWG.
- More than one representation per intent wherever several are acceptable.
- A generator others can point at their own drawings to produce the full native and cross set from them.

## License

Code and data: MIT OR Apache-2.0, at the user's option.

## Derived coverage

Intents state status only for wanted, planned, or blocked requests without drawings. Covered and partial are computed per feature, format, version, and encoding from declared source folders in `programs/pairs.json`, measured declared cross pairs, and `programs/capabilities.json`. Missing runnable pairs are named; impossible outputs do not make a cell partial. Cells for which no declared source folder can receive that format, version, and encoding are no source and do not count against the intent. An intent is covered when all remaining applicable cells are covered.

The [DXF standard inventory](standard/README.md) lists owning Reference pages and
computes dataset coverage from intent selectors and citations, provenance-linked
native ASCII drawing presence, and item-naming future requests. Generator source
witnesses supplement the evidence without deciding status.
