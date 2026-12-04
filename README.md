# BMAS Gauge Blocks: CAD

Synthetic drawings to help you build CAD software that works across programs.

## Why this exists

We want to support the creation and testing of open CAD programs for maximum interoperability with other CAD applications and standards.
It helps you answer:

1. Can my program read what other programs write, and everything the standard allows?
2. Can other programs read what my program writes?
3. Does my program follow the standard where one is published?
4. What does each program write for each feature?
5. Is there a read set and a write set I can check my program against automatically?

The read set is here now: the drawings in this repository, covering the variety of forms we have collected. The read set excludes a LibreDWG DWG only when every tried independent reader refused it and no reader is left untried. Files that another reader opens remain in the read set even if earlier readers refused them. A write set will follow in a later release, derived from measured results: forms every measured program reads back intact, with the most widely compatible form used where a standard is silent.

## What this is

This is a test set of synthetic DWG and DXF drawings, two computer-aided design (CAD) file formats, giving you examples of each feature and variation in each file type, one feature or related topic per file.
Each drawing comes with an **intent**, its expected values written independently of any program, and a **provenance record**, which tells you how it is made.
The dataset includes each native writer's own output for most of the same intents, as well as files other programs open and save again, so you can see how existing software represents each feature; the [coverage table](COVERAGE.md) shows the gaps, what is covered, and what is on the roadmap.
This is a best-effort project, not affiliated with any CAD vendor or standards body.

## Pick your path

### Use the test set

You do not need to install anything to use the drawings.
Get the drawings archive, with drawings, intents, provenance records, and results, from the [latest GitHub release](https://github.com/Breen-Machine-Automation-Services-LLC/gauge-blocks-cad/releases/latest), or clone the repo:

```sh
git clone https://github.com/Breen-Machine-Automation-Services-LLC/gauge-blocks-cad.git
```

Here is how the test set is organized:

- `native/<program>/` holds drawings as each program writes them.
- `cross/<writer>__<resaver>/` holds drawings after another program opens and saves them again.
- `intent/` holds the expected values. Each drawing has a `<drawing>.provenance.json` beside it.

File names give you the feature or topic, version, and encoding (how the file stores its data).
For example, `native/ezdxf/layers_2018_ASCII.dxf` tests layers in the 2018 version using ASCII text encoding; `native/ezdxf/a_text_2000_binary.dxf` tests text in the 2000 version using binary encoding.
Here, ezdxf is an open-source Python library for reading and writing DXF.

Open a drawing beside its intent, such as the layers drawing and [its expected values](intent/background_layers.json).
The [interactive map](map/index.html) and `results/` show what each program keeps or changes.
Point your reader at `native/` and compare what it reads with the intents, or compare how two programs write the same feature.

### Run it, test your program, or extend it

From the repository root, use a Python environment with pip and install the pinned dependencies, then run one check:

```sh
python -m pip install -r requirements.txt
python checker/check.py native/ezdxf/layers_2018_ASCII.dxf
```

The checker reads DXF directly with ezdxf. Here are a few real lines of output, trimmed:

```json
      "field": "layer_count",
      "reader": "ezdxf 1.4.4",
      "expected": 100,
      "tolerance": 0,
      "actual": 100,
      "status": "same",
```

`same` means the field matches within the intent's tolerance, `differs` means it differs from the intent, and `absent` means the reader does not find it.
To test your program, open a native drawing, save it to a new file, and check that output against the original drawing's intent with `--intent`.
Replace the drawing path with your saved file:

```sh
python checker/check.py native/ezdxf/layers_2018_ASCII.dxf --intent intent/background_layers.json
```

DWG checking needs ODA File Converter, a DWG/DXF conversion tool, or BricsCAD, a desktop CAD program, installed and configured as described in [CONTRIBUTING.md](CONTRIBUTING.md#checks-and-regeneration).
The converter makes DXF for ezdxf to read. You can also use `--converter bricscad`:

```sh
python checker/check.py cross/ezdxf__bricscad/layers_2018_ASCII.dwg --intent intent/background_layers.json --converter oda
```

When the converter cannot open the DWG, the checker prints `"status": "refused"` with the converter's message in `detail` and exits with code 2.
To track your program across builds, follow [compare your build](CONTRIBUTING.md#program-developers-compare-your-build).
To add a feature, drawing, or program, start with [CONTRIBUTING.md](CONTRIBUTING.md).

## What is covered

Our initial focus is 2D drafting for industrial automation schematics and panel layouts. Broader 3D coverage and other domains remain [planned work](DESIGN.md#later-releases).
Formats include DWG, ASCII DXF, and binary DXF, with R12 inputs and versions 2000, 2004, 2007, 2010, 2013, and 2018 where supported.
Features include text, multiline text (MTEXT) variants, entity placement in blocks and paper layouts, header settings, geometry, blocks, attributes, dimensions, layouts, images, tables, regions, and background settings such as layers, styles, and metadata.
See the [coverage table](COVERAGE.md) for details: **measured** means a file exists and every declared writable pair has results, whether or not they show loss; **partly measured** means some results are missing.

## Results

Native checks compare each writer's own output with its intent. Cross checks measure drawings re-saved by another program; ezdxf 1.4.4 compares its fields (each value it reads, such as a text rotation) with the drawing's intent.
A native result tells you how a program writes a feature; a cross result tells you whether it survives a re-save, as ezdxf reads it.

LibreDWG is an open-source DWG/DXF library and command-line toolkit. ODA File Converter and BricsCAD refuse all 120 LibreDWG DWGs. AutoCAD LT reads 30 of them, 15 each at versions 2000 and 2007, and ezdxf scores their fields through its DXF export. AutoCAD LT is tried in up to two separate sessions per file, and each file's provenance record lists what every attempt returned; 6 files opened only on a second attempt. All readers refuse 89 of the other 90 files, which stay outside the read set and are published as evidence of what LibreDWG writes. AutoCAD LT gave no answer for the last one, so it is recorded as untried rather than refused. See [native checks](results/native_libredwg_checks.json) and [observations](results/native_libredwg_observations.json).

Measured with ezdxf 1.4.4, BricsCAD 26.2.07-1, ODA File Converter 27.1.0.143450, CADCraft upstream commit a70b9b02, AutoCAD LT 2027.1, and LibreDWG 0.15.
A result holds for those builds only, so each [release](DESIGN.md#releases-and-versions) names the builds it measures, and each drawing's provenance record names the build that wrote it.
[programs/CAPABILITIES.md](programs/CAPABILITIES.md) gives the full build details.

For DXF read directly, with no DWG step, here is how much each re-saving program keeps; each program's counts cover only files it can write (CADCraft writes ASCII DXF, binary DXF, and DWG at every listed version except R12), so the rows are not a ranking:

<!-- readme-table:0 -->
**Sources written by ezdxf and ODA File Converter**

| Re-saving program | Measured features kept in every file | Files keeping every measured field |
| --- | ---: | ---: |
| BricsCAD | 225 of 257 | 81% (440 of 544) |
| CADCraft | 207 of 255 | 64% (162 of 252) |
| ODA File Converter | 227 of 257 | 81% (221 of 272) |
| AutoCAD LT | 222 of 257 | 81% (219 of 272) |
<!-- /readme-table:0 -->

<!-- readme-table:1 -->
**Sources written natively by BricsCAD**

| Re-saving program | Measured features kept in every file | Files keeping every measured field |
| --- | ---: | ---: |
| CADCraft | 170 of 176 | 80% (190 of 238) |
| ODA File Converter | 175 of 176 | 99% (271 of 274) |
| AutoCAD LT | 172 of 176 | 91% (250 of 274) |
<!-- /readme-table:1 -->

<!-- readme-table:2 -->
**Sources written natively by AutoCAD LT**

| Re-saving program | Measured features kept in every file | Files keeping every measured field |
| --- | ---: | ---: |
| BricsCAD | 168 of 170 | 95% (252 of 264) |
| CADCraft | 164 of 170 | 79% (182 of 230) |
| ODA File Converter | 167 of 170 | 94% (248 of 264) |
<!-- /readme-table:2 -->

<!-- readme-table:3 -->
**Sources written natively by CADCraft**

| Re-saving program | Measured features kept in every file | Files keeping every measured field |
| --- | ---: | ---: |
| ODA File Converter | 162 of 164 | 95% (204 of 214) |
| BricsCAD | 158 of 164 | 90% (192 of 214) |
| AutoCAD LT | 158 of 164 | 85% (181 of 214) |
<!-- /readme-table:3 -->

<!-- readme-table:4 -->
**Sources written natively by LibreDWG**

| Re-saving program | Measured features kept in every file | Files keeping every measured field |
| --- | ---: | ---: |
| ODA File Converter | 168 of 170 | 91% (202 of 222) |
<!-- /readme-table:4 -->

A field in each native-source table counts only when that writer's native source drawing's direct DXF read of the field is `same` for the same drawing, version, and encoding.

Sources: the first table uses [ezdxf-to-bricscad](results/cross_ezdxf__bricscad_checks.json), [ezdxf-to-cadcraft](results/cross_ezdxf__cadcraft_checks.json), [ezdxf-to-oda](results/cross_ezdxf__oda_checks.json), [oda-to-bricscad](results/cross_oda__bricscad_checks.json), [ezdxf-to-autocad](results/cross_ezdxf__autocad_checks.json); the second table uses [bricscad-to-oda](results/cross_bricscad__oda_checks.json), [bricscad-to-cadcraft](results/cross_bricscad__cadcraft_checks.json), [bricscad-to-autocad](results/cross_bricscad__autocad_checks.json), [native BricsCAD checks](results/native_bricscad_checks.json); the third table uses [autocad-to-oda](results/cross_autocad__oda_checks.json), [autocad-to-cadcraft](results/cross_autocad__cadcraft_checks.json), [autocad-to-bricscad](results/cross_autocad__bricscad_checks.json), [native AutoCAD LT checks](results/native_autocad_checks.json); the fourth table uses [cadcraft-to-oda](results/cross_cadcraft__oda_checks.json), [cadcraft-to-bricscad](results/cross_cadcraft__bricscad_checks.json), [cadcraft-to-autocad](results/cross_cadcraft__autocad_checks.json), and [native CADCraft checks](results/native_cadcraft_checks.json). The LibreDWG table uses [libredwg-to-oda](results/cross_libredwg__oda_checks.json) and [native LibreDWG checks](results/native_libredwg_checks.json). Counts combine DXF versions and ASCII or binary files, and skip values the checker marks as not scored. Reader errors and refused files do not count as kept. They describe these drawings rather than full program support.
A feature groups the values assigned to it by its intent and is kept only if every one of its scored values matches in every file. The file count also checks [identity values](DESIGN.md#identity-of-every-file), which identify the intent and its representation.

<!-- readme-table:5 -->
| Native author | Drawings authored | Matching field rows | Gap rows |
| --- | ---: | ---: | ---: |
| ezdxf | 21 | 15,351 | 0 |
| AutoCAD LT | 20 | 26,759 | 381 |
| BricsCAD | 20 | 27,255 | 72 |
| CADCraft | 20 | 18,105 | 558 |
| LibreDWG | 20 | 16,602 | 0 |

Native ezdxf topics:

| Topic | Files |
| --- | ---: |
| background_blocks | 13 |
| background_layers | 13 |
| background_metadata | 13 |
| background_named | 13 |
| background_plots | 12 |
| background_styles | 13 |
| feature_a_text | 13 |
| feature_b_geometry | 13 |
| feature_c_layouts | 13 |
| feature_d_dimensions | 13 |
| feature_e_objects | 13 |
| feature_f_extents | 13 |
| feature_g_blocks | 13 |
| feature_h_attributes | 13 |
| feature_i_dictionaries | 13 |
| feature_j_raster | 13 |
| feature_l_proxy | 13 |
| feature_n_misc | 13 |
| feature_o_containers | 13 |
| feature_r_mtext_variants | 13 |
| feature_w_header_settings | 13 |

LibreDWG cells and capabilities:

| Measure | Count |
| --- | ---: |
| Cells authored | 349 |
| Cells refused by every independent reader | 89 |
| Capability gaps | 0 |
| Unwritable formats | 20 |
| AutoCAD files retried | 96 |
| AutoCAD opens on a retry | 6 |
<!-- /readme-table:5 -->

“Cells authored” counts drawings with at least one applicable field; the tables drawing at 2000 has none for any writer because no tables field applies before 2004. “Unwritable formats” counts the 20 binary R12 DXF cells LibreDWG cannot write.

A drawing means a distinct intent. Matching field rows count `same` rows across all formats, versions, and reads. Gap rows record features the program cannot create.

Sources: [native CADCraft checks](results/native_cadcraft_checks.json), [CADCraft authoring gaps](native/cadcraft/gaps.json), [native AutoCAD checks](results/native_autocad_checks.json), [native observations](results/native_autocad_observations.json), [native BricsCAD checks](results/native_bricscad_checks.json), [background checks](results/checks.json), [feature checks](results/features_checks.json), and [native LibreDWG checks](results/native_libredwg_checks.json).

Here is what you can answer today:

- **Can your program read other programs' output and the standard's forms?** Partly: use the independently authored ezdxf, AutoCAD LT, BricsCAD, CADCraft, and LibreDWG [native drawings](native/) and the map's Reads columns. Reader-specific measurements are sparse. AutoCAD LT opens and re-saves the declared ezdxf, BricsCAD, and CADCraft inputs, with refusals recorded separately. Whether a successful open loads all intended content still needs a dedicated [drawing-load acceptance test](OPEN-ITEMS.md#autocad-drawing-load-acceptance).
- **Can other programs read your output?** The map's “Program A to program B” view shows round trips through the re-savers above. The `libredwg__oda` pair measures re-saves of LibreDWG output; its DWG inputs are refused by ODA, while native AutoCAD LT conversion reads supply the DWG field scores described above. The `autocad__oda`, `autocad__cadcraft`, and `autocad__bricscad` pairs measure whether other programs keep what AutoCAD LT writes natively; `cadcraft__oda`, `cadcraft__bricscad`, and `cadcraft__autocad` measure CADCraft native sources, with saved fields checked against the independent intents by ezdxf. They provide measured re-save evidence, with reader errors reported separately; they do not independently establish everything loaded in each program. AutoCAD supplies an independent DWG writing engine; its DWG output is still read through ODA. [Independent reads of ODA-written DWG](OPEN-ITEMS.md#independently-read-oda-written-dwg) remain a gap.
- **Does your program follow the standard?** The [standard inventory](standard/README.md) and “Standard and programs” view link tests to Reference items and distinguish tested properties from partial tests. The inventory lists missing forms; these tests do not establish conformance.
- **What does each program write for each feature?** Compare [native drawings](native/) from ezdxf, AutoCAD LT, BricsCAD, CADCraft, and LibreDWG with their provenance records. AutoCAD LT, BricsCAD, CADCraft, and LibreDWG author the established topics natively; the containers, MTEXT variants, and header settings topics have ezdxf natives only. LibreDWG also lacks the cells it could not write. ezdxf authors the background and feature drawings. [More native writers](DESIGN.md#programs) and [alternative representations](DESIGN.md#later-releases), such as different encodings of center-justified text, remain gaps.
- **Can you automatically check against read and write sets?** Partly: [drawings](native/), [intents](intent/), and the [checker](checker/check.py) give you a read set. The [compatible write set](#why-this-exists) has no derived manifest yet.

A loss counts against a program only when the source drawing read cleanly. “Source not readable” means the source value did not match its intent; “lost in the DWG writer or converter” means the value survives in DXF but fails through DWG, leaving the writer and converter unresolved. Read failures are shown separately; [capability gaps](programs/CAPABILITIES.md), meaning formats or features a program cannot author, are listed rather than counted as failures.

### Limitations

Read these before relying on a result: each is a way a result can be wrong. [OPEN-ITEMS.md](OPEN-ITEMS.md) tracks the work to close them.

- **One reader judges every value.** Manfred Moitzi's [ezdxf](https://github.com/mozman/ezdxf) provides a strong foundation for this work: it writes the ezdxf background and feature drawings from their intents, and it reads nearly every saved file back, across every DXF version and encoding we test. Like any library, it doesn't yet cover every feature. Where we know ezdxf cannot read a feature, the map shows a failed read, meaning the other program's handling of that feature is unknown rather than lost. One example is 3D solid and region data in binary DXF written by BricsCAD at versions 2000 to 2010 ([details](OPEN-ITEMS.md#ezdxf-reads-of-bricscad-binary-dxf-acis-data-before-2013)). Gaps we have not found yet are not flagged.
- **LibreDWG output has unresolved differences.** Native checks record changed and absent fields without capability-gap marks. Independent readers refuse many DWGs; successful conversions still rely on ezdxf for field reads. See [native observations](results/native_libredwg_observations.json).
- **DWG is judged through a second program.** ezdxf does not read DWG, so another program opens each DWG file and saves it as DXF first: ODA File Converter for DWG written by BricsCAD, CADCraft, or AutoCAD, and BricsCAD for DWG written by ODA File Converter. LibreDWG DWG is tried through ODA, BricsCAD, then AutoCAD LT; only AutoCAD LT opens any of the measured files. A DWG result therefore reflects the writer and that conversion together.
- **BricsCAD and ODA share a DWG library.** Both use the Open Design Alliance's Teigha library. Agreement between them is evidence of consistency within that engine. AutoCAD writes DWG with an independent engine, but its measured DWG output still passes through ODA before ezdxf reads it.
- **CADCraft authoring has limits.** Command gaps and measured save differences remain in the [native checks](results/native_cadcraft_checks.json) and [open items](OPEN-ITEMS.md). AutoCAD LT refuses some CADCraft-written geometry and blocks DXF files (the blocks diagnostic names WIPEOUT); ezdxf, ODA, and BricsCAD read those sources, with field differences recorded separately.
- **AutoCAD coverage has limits.** AutoCAD LT is a native author and a re-saver, driven by AutoLISP and scripts in a Windows VM. Native authoring gaps, DXF save refusals, and reader limits are recorded separately. It does not write R12 DWG. It refuses the ezdxf-authored R12 DXF dimensions and nested-blocks inputs, while its own native versions are readable. Its DXF preserves viewport freeze and color settings from 2004 on; at 2000 ezdxf does not read the frozen-layer handles in native AutoCAD DXF, while direct ASCII color survives. Some dictionary entries disappear, and ezdxf cannot read some AutoCAD ACIS data. See the measured cases in [OPEN-ITEMS.md](OPEN-ITEMS.md).

Explore the [map](map/index.html): “Standard and programs” separates reads, writes, and round trips; “Program A to program B” compares a pair; “Detailed coverage and compatibility” shows individual files and fields. You can inspect the evidence in [results/](results/) and follow the gaps in [OPEN-ITEMS.md](OPEN-ITEMS.md).

## Contributing and regenerating

Read [CONTRIBUTING.md](CONTRIBUTING.md) for contribution and regeneration steps, [AGENTS.md](AGENTS.md) for coding-agent instructions, and [DESIGN.md](DESIGN.md) for the design. Regeneration needs the CAD programs installed and configured. Add `--with-autocad` to `regenerate.py` to author native AutoCAD drawings, or use `generators/run_autocad.py`. AutoLISP sources live in `generators/autolisp/`; each drawing uses its own session. Add `--with-bricscad` to author supported topics natively in BricsCAD with the same sources, or use `generators/run_bricscad.py`. Native BricsCAD drawings cover the established topics, excluding the ezdxf-only containers, MTEXT variants, and header settings topics, with [checks](results/native_bricscad_checks.json) and [observations](results/native_bricscad_observations.json).

For LibreDWG native authoring, use `python regenerate.py --with-libredwg --with-autocad` with the configured tools. Recipes live in `generators/libredwg/`. Where its writer succeeds, LibreDWG writes DWG, ASCII DXF, and binary DXF at 2000 through 2018. Of 380 planned cells, 350 have published files and 30 failed: 20 ASCII R12 cells have no published R12 output (exports retain R13-or-later structure; the geometry attempt also reports a HATCH error); `b_geometry` ASCII and binary DXF at 2000 and 2004 fail with invalid HATCH seed counts (4 cells); `e_objects` binary DXF at 2000, 2004, and 2007 fails with unhandled VALUE_INT codes (3); and `k_tables` binary DXF at 2010, 2013, and 2018 fails with TABLECONTENT type errors (3). Binary R12 DXF is not attempted because LibreDWG cannot write it (20 additional cells). Evidence: `native/libredwg/` and `results/native_libredwg_observations.json` (`generator_steps`). AutoCAD LT is the third DWG reader after ODA and BricsCAD refuse a file. It is tried in up to `autocad_read_attempts` separate sessions; a file counts as refused by AutoCAD when no attempt opens and at least one refuses, while every attempt giving no answer leaves AutoCAD untried. Without `--with-autocad`, it remains explicitly untried. A full `regenerate.py` run refreshes the README tables. After a partial run (`--intent` or `--pairs`), refresh them with `python -m generators.readme_tables --write`.

Made by Breen Machine Automation Services.
Code and data: [MIT](LICENSE-MIT) OR [Apache-2.0](LICENSE-APACHE), at your option.

LibreDWG is GPLv3 software invoked only as separate command-line programs. No
LibreDWG code, headers, or library enter this MIT/Apache repository. Its output
files are our data.
