# Program adapters

`adapters.py` implements `open(path)` and `save(opened, path, format, version, encoding)` and reports the exact build. Each adapter also has `save_many(jobs)` for batches (jobs are `(source, dest, format, version, encoding)`; the result maps each dest to `None` or an error string). Every written file is byte-scanned for names and local filesystem path prefixes (`privacy.py`) before it is kept. The fixed AutoCAD authoring transfer folder `Z:\native-authoring\` and the AutoCAD authoring VM profile `C:\Users\BMAS\` are allowed because they identify the authoring environment, not a person or this machine. BricsCAD attaches images from the fixed neutral folder `/dev/shm/gauge-blocks-cad/` (`ASSET_DIR` in `generators/run_bricscad.py`), so its drawings hold that path. The scan checks single-byte and UTF-16LE text without regard to case. ODA runs its installed AppRun under `xvfb-run`; distinct display numbers permit simultaneous conversions. Subprocesses run in the foreground. Temporary files stay in this repository. The adapter compiles `oda_identity.c` with `cc` and loads it only into ODA so its automatic save-author metadata uses the fictional `ZEV_OPERATOR` instead of the machine account name. Other account properties and filesystem permissions are unchanged.

| Program | Exact build | Output | Versions and encoding |
| --- | --- | --- | --- |
| ezdxf | 1.4.4 | DXF | R12 ASCII; 2000, 2004, 2007, 2010, 2013 and 2018 ASCII and binary |
| ODA File Converter | 27.1.0.143450 | DWG | R12, 2000, 2004, 2007, 2010, 2013 and 2018, binary |
| ODA File Converter | 27.1.0.143450 | DXF | R12, 2000, 2004, 2007, 2010, 2013 and 2018, ASCII and binary |
| BricsCAD | V26, rpm `bricscadv26-26.2.07-1.x86_64` (its files carry Teigha 26.9.0.0) | DXF | R12, 2000, 2004, 2007, 2010, 2013 and 2018, ASCII (`SaveAs`) and binary (`DXFOUT`) |
| BricsCAD | same | DWG | 2000, 2004, 2007, 2010, 2013 and 2018, binary. No DWG R12 (no `SaveAs` type for it; recorded as not run) |
| CADCraft | upstream commit a70b9b02 (`cadcraft-cli 0.21.0 (dev)`, binary sha256 `c6849d54...0092`) | DXF | 2000, 2004, 2007, 2010, 2013 and 2018, ASCII and binary |
| CADCraft | same | DWG | 2000, 2004, 2007, 2010, 2013 and 2018 |

Each capability above is verified by a save followed by a read (`checker/test_privacy.py` writes every BricsCAD, ODA and CADCraft case; `generators/run_cross.py` and `generators/run_bricscad.py` read every output).

ODA's `DXB` command-line output type produces a `.dxf` file with the `AutoCAD Binary DXF` signature on this build. This is checked by reading the output with ezdxf, including R12 (`checker/probe_oda_r12_binary.py`). This observation concerns this converter's switch; the separate historical DXB interchange format is not being claimed to be binary DXF. The adapter selects `DXB` for binary DXF and `DXF` for ASCII DXF. `checker/verify_oda.py` verifies the cross-set versions and encodings, provenance records and checker coverage.

## BricsCAD

Launched only through the shared locked wrapper `bcad_run.sh` (one BricsCAD at a time across all agents), in chunks of 40 files per session, with a stall watchdog (`bricscad_batch.py`, `bricscad_batch.lsp`). A session needs about 5 to 20 seconds to start; a chunk of 40 saves takes about 35 seconds.

**Binary DXF is writable.** The `DXFOUT` command writes binary DXF: `DXFOUT <file> V <version> B` writes a file that starts with `AutoCAD Binary DXF`, and ezdxf reads it back at the requested version (R12, 2000 to 2018). Evidence: `native/bricscad/k_tables_2018_binary.dxf`, `native/bricscad/k_tables_R12_binary.dxf`. `SaveAs` has no binary type (types 2, 3, 6, 7, 10, 11, 15 and 16 are rejected as invalid arguments; 5 and 9 write ASCII DXF, 8 writes an old DWG and 14 writes a template, none binary).

The plain table's drawn block (`*T2`) omits B1 although its cell data holds it. The tables intent expects cell data.

**Measured downgrade at R12.** BricsCAD writes tables as INSERT of anonymous blocks, regions as POLYLINE and solids as INSERT at DXF R12 (`results/native_bricscad_observations.json`), and writes `ACAD_TABLE` into DXF 2000 although the Reference introduces it with 2005 (same file).

**Native BricsCAD set.** BricsCAD authors every dataset drawing natively. `generators/run_bricscad.py`, also selected by `regenerate.py --with-bricscad`, builds every topic from `generators/autolisp/`, one session per topic. The shared helpers load before the program save operations and topic builder. Evidence: [native checks](../results/native_bricscad_checks.json) and [native observations](../results/native_bricscad_observations.json).

**Measured authoring capabilities.** BricsCAD creates XRECORDs, DICTIONARYVAR values, custom visual styles, MINSERT arrays, PLOTSETTINGS values, and extended data on the model-space block record where AutoCAD LT refuses them. Evidence: `results/native_bricscad_observations.json`, `generator_steps` for `e_objects`, `g_blocks`, `i_dictionaries`, `metadata`, and `plots`, and the corresponding fields in `results/native_bricscad_checks.json`; LT refusals are in `results/native_autocad_observations.json`. BricsCAD names the linear gradient `LINEAR`, while AutoCAD uses `GR_LINEAR`; gradient-hatch authoring and MINSERT work. Evidence: `generators/autolisp/b_geometry.lsp`, and the `b_geometry` and `g_blocks` observations and checks.

**Native authoring gaps.** BricsCAD cannot create the requested proxy entities or objects: unregistered classes and `ACAD_PROXY_OBJECT` return nil from `entmakex`, while `ACAD_PROXY_ENTITY` ends the session. It cannot set viewport twist: `TwistAngle` is unavailable, group 51 modification returns nil, `VIEWTWIST` is read-only, and `DVIEW` ends immediately in scripts. Evidence: `results/native_bricscad_observations.json`, `gaps.l_proxy` and `gaps.n_misc`, and the attached `gap` fields in `results/native_bricscad_checks.json`.

**Script behavior.** BricsCAD has no `-LAYOUT` command, so the generator adds layouts through the Layouts collection (`generators/autolisp/n_misc.lsp` and `c_layouts.lsp`). `BOX` does not run in scripts, so the generator uses `vla-AddBox` (`generators/autolisp/bricscad.lsp`). A PNG without resolution data attaches at 0.3528 units per pixel (`generators/autolisp/bricscad.lsp`, raster helper; `results/native_bricscad_observations.json`, `generator_steps.j_raster`).

**Direct-read differences.** The remaining 2018 ASCII DXF mismatches match forms AutoCAD LT writes: hatch boundary loop flags (`b_geometry`), normalized wipeout boundary paths (`g_blocks`), image clip boundaries in pixel coordinates measured from the top edge (`j_raster`), and the layout's own paper-space viewport (`plots`, field `empty`). Evidence: the corresponding rows in `results/native_bricscad_checks.json` and `results/native_autocad_checks.json`. For `layers` DXF 2000, BricsCAD writes the per-viewport layer color override as an `ACAD_PROXY_OBJECT`; ezdxf 1.4.4 raises `AttributeError: 'DXFTagStorage' object has no attribute 'tags'`. Evidence: `results/native_bricscad_checks.json`, `vp.color` reader-error rows. See [open items](../OPEN-ITEMS.md#native-bricscad-authoring-gaps-and-layer-override-reads).

**Shared engine readers.** BricsCAD writes and reads DWG through the Open Design Alliance's Teigha libraries (the DWG files carry `Teigha(R) 26.9.0.0`), and ODA File Converter is built on the same libraries. Reading a BricsCAD-written DWG with ODA, or an ODA-written DWG with BricsCAD, uses a different program but not an independent DWG engine. CADCraft's DWG code is separate; no CADCraft reader rows exist yet. AutoCAD supplies an independent DWG writing engine, but its DWG results still depend on ODA conversion.

## Privacy: where each program writes the user or author name

Recorded sample: a byte search (ASCII and UTF-16LE, case-insensitive) of the drawings counted in `results/privacy_scan.json` for the login name, the full name for the login, the legacy Windows account and the host name finds nothing (`results/privacy_scan.json`: 2,023 drawings, 0 hits; `results/privacy_evidence.json`: per format and version). `checker/test_privacy.py` is also a power test: it saves one input with each program's neutralization turned off and shows the scan sees the name.

| Program | Where the name appears (control run, neutralization off) | Neutralization |
| --- | --- | --- |
| BricsCAD | `$LASTSAVEDBY` in every DXF from 2000 on (ASCII and binary); the summary-information last-saved-by field in every DWG 2000 to 2018 (UTF-16LE from 2007); the full path of a text style's font file in DWG 2004 and later when the font lives in the home folder (`~/.local/share/fonts/arial.ttf` here); a `.dwl` lock file naming the host, written next to any file BricsCAD opens in place. DXF R12 carries no name | The wrapper runs BricsCAD in a private mount namespace (`bwrap`, no code injected): a passwd file maps the login and full name to `ZEV_OPERATOR`, and an empty folder hides the user font folder so BricsCAD falls back to a system font. Sources are copied into a scratch folder so no lock file lands beside a published drawing |
| ODA File Converter | `$LASTSAVEDBY` in every DXF and the summary-information field in every DWG from 2000 on | The identity library `oda_identity.c` |
| CADCraft | Nothing: its files carry no last-saved-by field (control test: 0 hits in 12 files) and no font path | None needed |

BricsCAD ignores `USER` and `LOGNAME`; `LOGINNAME` is read-only and comes from the passwd entry. DWG 2004 and later compress some header sections; the control run shows the scan still sees the name in these formats because summary information and the font path are stored uncompressed, but the scan cannot see inside compressed sections, so this is evidence for those fields only.

## Cross sets and readers

DWG outputs are read through a configured converter with a shared engine for ODA and BricsCAD: ODA reads BricsCAD- and CADCraft-written DWG; BricsCAD reads ODA-written DWG. Binary DXF written by BricsCAD is also read through ODA (binary to ASCII DXF) in the native set. The reader and converter are named on every row. A request a program cannot write (CADCraft: R12; BricsCAD: DWG R12) is a capability gap in `results/cross_not_run.json`, not a failed row.

DWG comparisons identify the converter and ezdxf as reader.

Machine-readable output capabilities are in `capabilities.json`. A capability gap is not a failed measurement.

## Engine families

Program declarations in `capabilities.json` and adapter `engine` attributes
identify ezdxf as `ezdxf`, ODA File Converter and BricsCAD as `oda-teigha`
(ODA Teigha), and CADCraft as `cadcraft`. BricsCAD reading ODA-written DWG
is a shared-engine observation, even though the programs differ.

## AutoCAD LT

AutoCAD LT 2027.1 is driven by scripts and loaded AutoLISP through an interactive Windows VM session. Its AutoLISP supports ActiveX drawing operations. It has no console edition. One seat permits one run at a time.

AutoCAD LT authors native drawings with `python -I generators/run_autocad.py`, or with `regenerate.py --with-autocad`. Only topics with an available AutoLISP source run. Each drawing runs in its own AutoCAD session using the default `acadlt.dwt` template. An unknown command cancels the rest of a script, so topics cannot safely share a session. A stalled drawing is recorded as refused. Published outputs are privacy scanned. Native results include direct DXF reads, ODA reads of DWG, and a second read of binary DXF converted to ASCII through ODA. Build-log capability gaps are attached to affected result fields.

The native set covers every dataset drawing. LT cannot create the custom visual styles and marker data, XRECORDs, DICTIONARYVARs, MINSERT arrays, or custom proxy payloads requested by these intents. Extended data on the model-space BLOCK entity is refused. The installed environment also rejects the invented plot-style table reference. See `results/native_autocad_observations.json`, fields `gaps` and `generator_steps`, and the affected `gap` fields in `results/native_autocad_checks.json`. Some observation gaps have no scored field or are not attached to their result row, so the row gap count is not a complete capability inventory. Dynamic blocks need full AutoCAD; AEC objects need an AEC authoring product.

Native DXF is read directly by ezdxf; native DWG is read through ODA File Converter. The extra ODA-converted binary DXF read is a separate observation, not an independent confirmation of the direct reader. Save refusals and reader limits are described in [open items](../OPEN-ITEMS.md).

## CADCraft native authoring

`generators/run_cadcraft.py` authors every topic from command recipes in `generators/cadcraft/` using pinned upstream commit a70b9b02; outputs are ASCII DXF, binary DXF, and DWG at 2000, 2004, 2007, 2010, 2013, and 2018 in `native/cadcraft/`.

CADCraft's `saveas` advertises a `binary` option and writes binary DXF that ezdxf reads, as measured in `results/native_cadcraft_checks.json` and `results/cross_*__cadcraft_checks.json`.

`programs/cadcraft_capabilities.py` rejects a session when the advertised `saveas` versions or binary option disagree with the adapter or declared outputs.

The authoring declarations below come from `native/cadcraft/gaps.json`; a declaration may cover more fields than have attached measured gap rows, so use `results/native_cadcraft_checks.json` for measured counts.

| Topic | Fields | Authoring gap reason |
| --- | --- | --- |
| k_tables | `identity` | no function definition: REGAPP |
| k_regions_solids | `identity` | no function definition: REGAPP |
| k_regions_solids | `F154_solid3d.acis_bbox_size`, `F154_solid3d.acis_body_count`, `F154_solid3d.count` | unknown command `box` |
| a_text | `identity` | no function definition: REGAPP |
| b_geometry | `identity` | no function definition: REGAPP |
| c_layouts | `identity` | no function definition: REGAPP |
| d_dimensions | `identity` | no function definition: REGAPP |
| e_objects | `identity` | no function definition: REGAPP |
| e_objects | `F70_plain.description`, `F70_plain.end` | CADCraft entmake returns nil: (entmake '((0 . "DICTIONARY") (3 . "F70_plain"))) |
| e_objects | `F70_plain.description`, `F70_plain.end`, `F71_marker.acad_marker`, `F71_marker.description`, `F72_xrecord.tags`, `F73_dictionaryvar.value` | no function definition: DICTADD |
| e_objects | `F71_marker.acad_marker`, `F71_marker.description` | CADCraft entmake returns nil: (entmake '((0 . "DICTIONARY") (3 . "F71_marker"))) |
| e_objects | `F72_xrecord.tags` | CADCraft entmake returns nil: (entmake '((0 . "XRECORD") (1 . "ZEV_RECORD") (40 . 12.5) (70 . 42))) |
| e_objects | `F73_dictionaryvar.value` | CADCraft entmake returns nil: (entmake '((0 . "DICTIONARYVAR") (100 . "DictionaryVariables") (280 . 0) (1 . "ZEV_VAR"))) |
| f_extents | `identity` | no function definition: REGAPP |
| g_blocks | `identity` | no function definition: REGAPP |
| h_attributes | `identity` | no function definition: REGAPP |
| i_dictionaries | `identity` | no function definition: REGAPP |
| i_dictionaries | `F133_dictionary_marker.layer`, `F134_xdict_owners.layer` | no function definition: ENTMAKEX |
| j_raster | `identity` | no function definition: REGAPP |
| j_raster | `F142_image_clip_rect.boundary_path`, `F142_image_clip_rect.image_size`, `F142_image_clip_rect.layer`, `F143_image_clip_poly.boundary_path`, `F143_image_clip_poly.image_size`, `F143_image_clip_poly.layer` | unknown command `imageclip` |
| j_raster | `F144_image_adjust.brightness`, `F144_image_adjust.contrast`, `F144_image_adjust.fade`, `F144_image_adjust.image_size`, `F144_image_adjust.layer` | unknown command `imageadjust` |
| l_proxy | `identity` | no function definition: REGAPP |
| l_proxy | `F180_proxy_entity.layer`, `F180_proxy_entity.opaque_values` | CADCraft entmake returns nil: (entmake '((0 . "SYNTH_WIDGET") (8 . "F180_proxy_entity"))) |
| l_proxy | `F181_proxy_entity_b.layer`, `F181_proxy_entity_b.opaque_values` | CADCraft entmake returns nil: (entmake '((0 . "SYNTH_GADGET") (8 . "F181_proxy_entity_b"))) |
| l_proxy | `F182_proxy_object_marker.layer`, `SYNTH_OBJ_REF.opaque_values` | CADCraft entmake returns nil: (entmake '((0 . "SYNTH_OBJECT") (90 . 3) (40 . 1.25))) |
| l_proxy | `F182_proxy_object_marker.layer`, `SYNTH_OBJ_REF.opaque_values` | no function definition: DICTADD |
| n_misc | `identity` | no function definition: REGAPP |
| n_misc | `F160_polyline2d_width_bulge.layer`, `F160_polyline2d_width_bulge.vertices` | CADCraft entmake returns nil: (entmake '((0 . "POLYLINE") (8 . "F160_polyline2d_width_bulge") (66 . 1) (70 . 0) (10 0 0 0))) |
| n_misc | `F160_polyline2d_width_bulge.layer`, `F160_polyline2d_width_bulge.vertices` | CADCraft entmake returns nil: (entmake '((0 . "VERTEX") (8 . "F160_polyline2d_width_bulge") (10 0 0 0) (40 . 0.5) (41 . 1.5) (42 . 0) (70 . 0))) |
| n_misc | `F160_polyline2d_width_bulge.layer`, `F160_polyline2d_width_bulge.vertices` | CADCraft entmake returns nil: (entmake '((0 . "VERTEX") (8 . "F160_polyline2d_width_bulge") (10 10 0 0) (40 . 1) (41 . 0.2) (42 . 0.5) (70 . 0))) |
| n_misc | `F160_polyline2d_width_bulge.layer`, `F160_polyline2d_width_bulge.vertices` | CADCraft entmake returns nil: (entmake '((0 . "VERTEX") (8 . "F160_polyline2d_width_bulge") (10 20 5 0) (40 . 0) (41 . 0) (42 . -0.4) (70 . 0))) |
| n_misc | `F160_polyline2d_width_bulge.layer`, `F160_polyline2d_width_bulge.vertices` | CADCraft entmake returns nil: (entmake '((0 . "VERTEX") (8 . "F160_polyline2d_width_bulge") (10 30 0 0) (40 . 0.8) (41 . 0.8) (42 . 0) (70 . 0))) |
| n_misc | `F160_polyline2d_width_bulge.layer`, `F160_polyline2d_width_bulge.vertices`, `F161_polyline2d_closed.flags`, `F161_polyline2d_closed.layer` | CADCraft entmake returns nil: (entmake '((0 . "SEQEND"))) |
| n_misc | `F161_polyline2d_closed.flags`, `F161_polyline2d_closed.layer` | CADCraft entmake returns nil: (entmake '((0 . "POLYLINE") (8 . "F161_polyline2d_closed") (66 . 1) (70 . 1) (10 0 0 0))) |
| n_misc | `F161_polyline2d_closed.flags`, `F161_polyline2d_closed.layer` | CADCraft entmake returns nil: (entmake '((0 . "VERTEX") (8 . "F161_polyline2d_closed") (10 0 0 0) (40 . 0) (41 . 0) (42 . 0) (70 . 0))) |
| n_misc | `F161_polyline2d_closed.flags`, `F161_polyline2d_closed.layer` | CADCraft entmake returns nil: (entmake '((0 . "VERTEX") (8 . "F161_polyline2d_closed") (10 10 0 0) (40 . 0) (41 . 0) (42 . 0) (70 . 0))) |
| n_misc | `F161_polyline2d_closed.flags`, `F161_polyline2d_closed.layer` | CADCraft entmake returns nil: (entmake '((0 . "VERTEX") (8 . "F161_polyline2d_closed") (10 10 10 0) (40 . 0) (41 . 0) (42 . 0) (70 . 0))) |
| blocks | `identity` | no function definition: REGAPP |
| layers | `identity` | no function definition: REGAPP |
| styles | `identity` | no function definition: REGAPP |
| plots | `identity` | no function definition: REGAPP |
| plots | `current_style_sheet`, `page_setup_name`, `paper_height`, `paper_width` | CADCraft entmake returns nil: (entmake '((0 . "DICTIONARY") (3 . "ZEV_SETUP"))) |
| plots | `current_style_sheet`, `page_setup_name`, `paper_height`, `paper_width` | no function definition: DICTADD |
| metadata | `ZEV_APP.name`, `identity`, `xdata` | no function definition: REGAPP |
| metadata | `xrecord` | no function definition: ENTMAKEX |
| metadata | `dictionaryvar` | CADCraft entmake returns nil: (entmake '((0 . "DICTIONARYVAR") (100 . "DictionaryVariables") (280 . 0) (1 . "ZEV_VAR_VALUE"))) |
| metadata | `dictionaryvar` | no function definition: DICTADD |
| named | `identity` | no function definition: REGAPP |

## LibreDWG

LibreDWG 0.15 is the public GNU release, built locally and identified at runtime by the library SHA-256. Native authoring uses our own JSON with `dwgwrite -I JSON`, followed by `dwg2dxf` for ASCII and binary DXF. `dwgadd` supplies authored templates and `dwgread` supplies observations and self-read digests when readers refuse. The adapter refuses re-saving foreign drawings.

Outputs cover DWG 2000 through 2018, ASCII DXF R12 through 2018, and binary DXF 2000 through 2018. Binary R12 DXF is not writable: measured exports retain a BLOCK_RECORD table or fail during export. The 20 refused outputs and export logs are preserved in the external release evidence packet `evidence/binary-r12/`, with original hashes in `BINARY-R12-GAPS.json` in that packet. The runner plans 19 cells per topic, 380 across 20 topics, and attempts no binary R12 export. This unwritable format is not a field capability gap. R12 DXF comes from the 2000 DWG. The measured routing facts are: `dxfwrite` relabels headers without downgrading structure; exit zero does not prove a file exists or is valid; binary DXF angle fields read back in radians; and R12 down-conversion keeps attributes lost by direct R12 DWG authoring. Values are scored as written.

ODA File Converter and BricsCAD provide DWG read attempts; their failures remain reader refusals. Privacy scanning gates every publication; the separate capability survey found zero privacy hits in 492 outputs.

DWG refused by every reader remains native evidence with a LibreDWG self-read content digest, or a SHA-256 file-byte digest when self-reading fails. Provenance lists each reader and its refusal message; matching open-refusal rows carry no field scores or gap marks. Reports distinguish authored cells, cells refused by every reader, measured field capability gaps, and unwritable format cells.

The production run measured 120 DWG cells refused by both ODA File Converter and BricsCAD. No DWG field has an independent score. ASCII R12 exports carrying R13+ structures are writer failures and are removed.
