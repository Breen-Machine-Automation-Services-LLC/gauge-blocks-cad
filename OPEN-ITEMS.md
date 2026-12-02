# Open items

## LibreDWG drawing inputs not yet in the digest

Raster staging borrowed from `generators/authoring_bricscad.py`, the tool launcher,
and the recipe JSON writer remain outside the LibreDWG drawing-input digest.
Classification checks in `generators/run_libredwg.py` can also delete a drawing
judged a writer failure. These are residual limitations of the drawing-input split.

## Reproduce DWG 2007 container acceptance across readers

Investigate the reported case where DWG 2007 output opens in its writer but is refused by another reader. The 2007 container differs from other versions. This repository has no measured refusal row for that pair, so the report is an unverified reproduction request, not a defect attributed to a program. Add a minimal synthetic input, exact public builds, reader error, and per-version acceptance rows. Acceptance requires reproducing or closing the report with measured evidence.

## Compare Fit and Aligned text through DXF and DWG

Investigate the report that one reader interprets Fit and Aligned text differently in DXF and DWG. There is no measured row for that reader in this repository. Use the text intent with both alignment points, height, width factor, rotation, and horizontal and vertical justification. Record exact builds and both result rows before attributing a defect. Acceptance requires a format comparison with an independent DWG reader.

## Independently read ODA-written DWG

The DWG rows in `results/checks.json` identify ODA as converter and `self_read: true`. Add an independent DWG reader with an exact public build, preserve the self-read evidence, and compare both readers against the intents. Acceptance requires independent rows for every ODA-written DWG.

## Investigate measured ezdxf to ODA field changes

`results/checks.json` contains the measured evidence below. These are field observations, not proof that the writer is defective; DWG observations use ODA self-read. Preserve writer, reader, converter, build, format, and version when reproducing each row.

| Topic | Differing | Missing | Fields | Evidence row file |
| --- | ---: | ---: | --- | --- |
| background_blocks | 0 | 1 | Missing embedded identity in R12 DWG | `cross/ezdxf__oda/blocks_R12_ASCII.dwg` |
| background_layers | 100 | 49 | 100 linetype-name capitalization differences (Continuous versus CONTINUOUS); 24 missing viewport freeze and 24 missing viewport color fields; one missing R12 DWG identity | `cross/ezdxf__oda/layers_2000_ASCII.dxf` |
| background_metadata | 0 | 1 | Missing embedded identity in R12 DWG | `cross/ezdxf__oda/metadata_R12_ASCII.dwg` |
| background_named | 0 | 1 | Missing embedded identity in R12 DWG | `cross/ezdxf__oda/named_R12_ASCII.dwg` |
| background_styles | 0 | 1 | Missing embedded identity in R12 DWG | `cross/ezdxf__oda/styles_R12_ASCII.dwg` |

Representative measured rows in `results/checks.json`: `cross/ezdxf__oda/layers_R12_ASCII.dxf`, field `ZEV_000.linetype`, expected `Continuous`, actual `CONTINUOUS`; `cross/ezdxf__oda/layers_2000_ASCII.dxf`, fields `vp.freeze` and `vp.color`, actual absent; `cross/ezdxf__oda/blocks_R12_ASCII.dwg`, field `identity`, actual absent (ODA self-read).

Acceptance requires a minimized reproduction for each feature, an independent interpretation of the DXF Reference, and before/after measured rows. Total: 100 differing and 53 missing fields.

## AutoCAD dynamic blocks

Blocked on a program that can author dynamic blocks. AutoCAD LT is a native author and re-saver but cannot author them; full AutoCAD is needed. See `intent/future_dynamic_blocks.json`. Author invented dynamic-block evaluation data and test preservation. Record exact public builds and measured evidence. Acceptance requires a native input, sidecar, reader-named results, and populated map cells.

## AutoCAD AEC proxy objects

Blocked on an AEC authoring product. AutoCAD LT is a native author and re-saver but cannot author AEC objects. See `intent/future_aec_proxy.json`. Author invented AEC objects and test class, payload, and proxy preservation. Record exact public builds and measured evidence. Acceptance requires a native input, sidecar, reader-named results, and populated map cells.

## Re-saves of native AutoCAD LT drawings

Observation: `results/cross_autocad__oda_checks.json`, `results/cross_autocad__cadcraft_checks.json`, and `results/cross_autocad__bricscad_checks.json` measure the `autocad__oda`, `autocad__cadcraft`, and `autocad__bricscad` pairs from native AutoCAD LT inputs. These check whether other programs keep what AutoCAD LT writes, using ezdxf against the original intents. A mismatch can already exist in the native source, and reader errors leave preservation unresolved. Acceptance: compare each mismatch with its native source read and obtain an independent read before attributing loss to a re-saver.

## AutoCAD drawing-load acceptance

Observation: opening and re-saving ezdxf and BricsCAD inputs is measured in `results/cross_ezdxf__autocad_checks.json` and `results/cross_bricscad__autocad_checks.json`; refused inputs have field `open`, status `refused`, and a diagnostic in `detail`. Saved fields are compared with the intents by ezdxf, with ODA conversion for DWG. This does not independently establish the content present in the AutoCAD session. See `intent/future_acceptance.json`. Verify that a successful open actually loads the intended drawing content. Record exact public builds and measured evidence. Acceptance requires a native input, sidecar, reader-named results, and populated map cells.

## BricsCAD and CADCraft measurements

Each entry below is a measured observation with its evidence row in `results/`. None of them names a program defective: the DXF rows use ezdxf as the direct reader, the DWG rows name their converter, and an expected value comes from the intent. Reproduce with the exact builds in `programs/CAPABILITIES.md` (BricsCAD V26 26.2.07-1, CADCraft a70b9b02, ODA 27.1.0.143450, ezdxf 1.4.4).

## CADCraft DWG 2007 refused by both converters for one drawing

Observation: CADCraft writes a DWG 2007 for `native/ezdxf/e_objects_2007_ASCII.dxf` for which ODA File Converter produces no output (refused rows `cross/ezdxf__cadcraft/e_objects_2007_ASCII.dwg` and `e_objects_2007_binary.dwg` in `results/cross_ezdxf__cadcraft_checks.json`, field `open`). BricsCAD also refuses to open it (`results/dwg2007_second_reader.json`: BricsCAD `E_FAIL`, ODA no output); the 2004 and 2010 files from the same input read in both. The other 2007 files from CADCraft read. The refused drawing is not kept in the repository. This is one measured case of the DWG 2007 container report above, with the writer identified. Both readers use ODA libraries, so it is one engine's verdict. Acceptance: a third DWG reader's result for the same drawing, and the minimized entity that triggers it.

## Per-viewport layer settings after resaving

Observation: the direct DXF rows distinguish layer overrides from the viewport's frozen-layer list. All versions below refer to the measured versions in `results/cross_ezdxf__<program>_checks.json`.

| Re-saver | `vp.freeze` | `vp.color` | `F168_viewport_frozen.frozen_layers` |
| --- | --- | --- | --- |
| BricsCAD | Absent from 2000 through 2018 | Absent from 2000 through 2018 | Empty at 2000; matches from 2004 through 2018 |
| CADCraft | Empty at 2000; matches from 2004 through 2018 | Matches from 2000 through 2018 | Empty at 2000; matches from 2004 through 2018 |
| ODA | Absent from 2000 through 2018 | Absent from 2000 through 2018 | Empty at 2000; matches from 2004 through 2018 |
| AutoCAD LT | Empty at 2000; matches from 2004 through 2018 | Matches from 2000 through 2018 | Empty at 2000; matches from 2004 through 2018 |

Evidence: `layers_2000_ASCII.dxf` and `n_misc_2000_ASCII.dxf` under each `cross/ezdxf__<program>/` folder, compared with their later-version rows. ASCII and binary DXF agree wherever both are writable. AutoCAD DWG rows still show `vp.freeze` and `vp.color` absent through ODA conversion, even where direct DXF matches. Acceptance: a minimized input and an independent reading of how the DXF Reference stores each setting, with separate direct DXF and converted DWG evidence.

## AutoCAD refusal of R12 anonymous dimension blocks

Observation: AutoCAD refuses the dimensions and nested-blocks R12 ASCII DXF inputs with "Invalid anonymous block *D1" and "drawing discarded". Evidence: `results/cross_ezdxf__autocad_checks.json`, files `cross/ezdxf__autocad/d_dimensions_R12_ASCII.dxf` and `g_blocks_R12_ASCII.dxf`, field `open`, status `refused`, diagnostic in `detail`. Raw BLOCK records in `native/ezdxf/d_dimensions_R12_ASCII.dxf` name `*D1` through `*D6` and give each block group 70 a value of 0. This is a file observation, not a finding that the flags caused the refusal. Native AutoCAD dimensions and nested-block drawings have readable R12 output in `results/native_autocad_checks.json`; native authoring does not resolve the refusal of the ezdxf inputs. Acceptance: minimize the input, establish the applicable block-flag rule, and measure AutoCAD acceptance with only that representation changed.

## AutoCAD object-drawing dictionary entries

Observation: entries selected by `F70_plain.description`, `F71_marker.description`, `F71_marker.acad_marker`, `F72_xrecord.tags`, and `F73_dictionaryvar.value` are absent at 2013 and 2018 in ASCII DXF, binary DXF, and DWG read through ODA. `F70_plain.end` still matches, so the rows do not show the whole drawing lost. At 2007 the descriptions are empty; at 2010 they match. Marker tags differ in direct DXF at 2007 and 2010 but match through the DWG conversion. Evidence: `results/cross_ezdxf__autocad_checks.json`, `cross/ezdxf__autocad/e_objects_2013_ASCII.dxf` and the corresponding version, encoding, and format rows. Native authoring separately marks these visual-style, XRECORD, and dictionary-variable fields as LT capability gaps in `results/native_autocad_checks.json`; that does not establish the cause of their removal from re-saved inputs. Acceptance: minimized dictionary entries with version-specific AutoCAD observations and an independent DWG read before attributing the DWG loss to its writer.

## ezdxf reads of AutoCAD ACIS data

Observation: ezdxf reports `reader_error` for regions and solids at DXF 2007 and 2010, and for solids at DXF 2013, in both ASCII and binary output. Evidence: `results/cross_bricscad__autocad_checks.json`, `cross/bricscad__autocad/k_regions_solids_2007_ASCII.dxf` and the corresponding rows, fields `F152_region.acis_body_count`, `F154_solid3d.acis_body_count`, and `F154_solid3d.acis_bbox_size`. The diagnostic is a parsing error in `detail`. This leaves preservation unknown to this reader. Acceptance: a minimized ACIS payload, an independent read, and a successful ezdxf read against the intent; keep reader failures distinct from measured loss.

## CADCraft: scale list entries and polyline widths

Observation: in the CADCraft resave, scale-list entries are absent from the DWG (`cross/ezdxf__cadcraft/named_2000_ASCII.dwg`, fields `scale.name`, `scale.paper_units`, `scale.drawing_units`, ODA reader only) and from the DXF of the misc drawing (`cross/ezdxf__cadcraft/n_misc_2000_ASCII.dxf`, fields `N_1_TO_37.name`, `.paper_units`, `.drawing_units`); the 2D polyline with widths and bulges has no readable vertices (`F160_polyline2d_width_bulge.vertices` absent, 18 rows in all, DXF and DWG). Redraw order of the sorted-entities dictionary differs (`cross/ezdxf__cadcraft/i_dictionaries_2000_ASCII.dwg`, `F130_sortents_a.redraw_order`, 18 rows), hatch loop flags change (`b_geometry_2000_ASCII.dwg`, `F23_hatch_flags7_22.loop_flags` expected `[7, 22]`, actual `[3, 2]`), and the attribute text generation flag changes (`h_attributes_2000_ASCII.dwg`, `F120_attrib_textmirror.text_generation_flag` 2 to 0). The DWG rows rest on ODA as the only reader; a BricsCAD read of the same DWG would separate writer from reader.

## ezdxf reads of BricsCAD binary DXF ACIS data before 2013

Observation: the checker's ezdxf read of a BricsCAD-written binary DXF at 2000 to 2010 yields no ACIS body for the region and solid (`results/native_bricscad_checks.json`, `native/bricscad/k_regions_solids_2004_binary.dxf`, fields `F152_region.acis_body_count`, `F154_solid3d.acis_body_count`, `F154_solid3d.acis_bbox_size`, status `absent`, reader ezdxf direct). The same files converted to ASCII DXF by ODA and read by ezdxf give `same` for all three fields (rows with converter `oda ... (binary DXF to ASCII DXF)`), and the ASCII DXF from BricsCAD reads in ezdxf. The decoded ACIS header text of the binary file reads `Open Design Aliance AIS Builder` against `Open Design Alliance ACIS Builder` in the ASCII twin. Cause: ezdxf 1.4.4's decoder for encrypted SAT text (`ezdxf/tools/crypt.py`, `decode`) drops the character after each `^`; BricsCAD's binary writer does not add the padding character ezdxf expects.

## ODA conversion of the BricsCAD plain table

Observation: converting `native/bricscad/k_tables_2010_binary.dxf` (and 2013, 2018) from binary to ASCII DXF through ODA gives plain-table cell text `['A1', 'A2', 'B2', 'A3', 'B3']` against the expected six values (rows with converter `oda ... (binary DXF to ASCII DXF)`, field `F151_table_plain.table_cell_text`); the BricsCAD files read directly give all six. BricsCAD's own drawn block for that table also lacks B1, so ODA's result matches the drawn block rather than the cell data. Acceptance: confirm with a table authored where the title row is not merged.

## BricsCAD DXF R12

Observation: BricsCAD writes table, region and solid content as INSERT or POLYLINE at R12 (`results/native_bricscad_observations.json`), and uppercases layer names (`cross/ezdxf__bricscad/a_text_R12_ASCII.dxf`, `F01_text_aligned.layer` expected `F01_text_aligned`, actual `F01_TEXT_ALIGNED`). Semantic name comparison marks 134 R12 layer rows `same`; two other layer rows are absent. Whether upper case is required of R12 names is a Reference question, not settled here.

## Table drawing digest reproducibility at DWG 2004 and 2007

The `ACDB_RECOMPOSE_DATA` XRECORD contains a handle list whose order can vary in converter read-back. The evidence shows swapped group 330 pointers in handle `38C` (`results/bricscad_generator_rerun_evidence.json`, entry `k_tables:k_tables_2004_binary.dwg`). Converter DWG reads sort the list by integer handle value, so table drawing DWG read-back digests reproduce. See `checker/VOLATILE.md`, known exception.

ODA File Converter's DXF output of the BricsCAD table drawing can vary between runs, including `cross/bricscad__oda/k_tables_2004_binary.dxf`. Direct DXF reads keep the record as written, so the variation remains in the content digest.

## AutoCAD LT native authoring gaps

Observation: `results/native_autocad_checks.json`, field `gap`, records refused custom visual styles (`F70_plain.description`, `F71_marker.description`, `F71_marker.acad_marker`), XRECORDs (`F72_xrecord.tags`, `F132_xdict_line.extension_record`), dictionary variables (`F73_dictionaryvar.value`), MINSERT counts (`F105_insert_minsert.row_count` and `.column_count`), custom proxy entity payloads (`F180_proxy_entity.opaque_values`, `F181_proxy_entity_b.opaque_values`), and background `identity`. `results/native_autocad_observations.json`, field `gaps`, also records proxy objects, other XRECORD owners, and the rejected plot-style table reference. The corresponding `SYNTH_OBJ_REF.opaque_values`, metadata `xrecord` and `dictionaryvar`, and plots `current_style_sheet` rows have no attached gap. The plot-style issue concerns the installed environment, which has no usable table for the invented name. These counts therefore understate the authoring limits. Acceptance: attach every relevant observation to its scored field, retain explicit unsupported cases, and use a capable native author for features LT cannot create.

## AutoCAD native embedded identity

Observation: background `identity` is absent and marked as a gap in `results/native_autocad_checks.json`. Build observations in `results/native_autocad_observations.json`, `gaps`, report that LT refuses extended data on the model-space BLOCK entity. The current generator and checker need a supported identity location, such as the model-space block record, with an independent check of the saved tags. Acceptance: preserve the intended identifiers in a supported location and read them back without weakening the intent.

## AutoCAD LT DXF save refusals with a solid

Observation: `results/native_autocad_checks.json`, regions-and-solids field `open`, has status `refused` and detail `AutoCAD LT: Unable to save to drawing` for DXF 2000, 2004, 2007, 2010, R12, in ASCII and binary encodings. These are save failures during native authoring, distinct from refused cross-set opens. Evidence: `results/native_autocad_observations.json`, `generator_steps.k_regions_solids`, and the refused result filenames. Acceptance: minimize the drawing with and without its solid, record native save behavior for each requested version and encoding, and retain explicit refusal rows where saving is unsupported.

## AutoCAD native viewport frozen layers and color reads

Observation: direct native DXF frozen-layer fields `vp.freeze` and `F168_viewport_frozen.frozen_layers` differ at DXF 2000 in `results/native_autocad_checks.json`. Raw VIEWPORT tags in `native/autocad/layers_2000_ASCII.dxf` and `n_misc_2000_ASCII.dxf` hold the frozen-layer handle in group 341; ezdxf's viewport reader consumes group 331. The binary layers file also reports a reader error for `vp.color`, with an AttributeError in `detail`; the ASCII color row matches. These are reader limits, not evidence that AutoCAD omitted the frozen-layer setting. Acceptance: read the version-specific handle form and binary color data against the intent, with minimized raw-tag evidence and a regression check.

## AutoCAD native R12 layer lookup

Observation: `results/native_autocad_checks.json` reports absent `F36_linetype_dashed_ltscale.layer`, `F160_polyline2d_width_bulge.layer`, and `.vertices` at R12. The raw native ASCII files contain the shortened names `F36_LINETYPE_DASHED_LTSCAL` and `F160_POLYLINE2D_WIDTH_BULG`, including the latter on a POLYLINE. The saved names are shorter than the intent names, so the checker's name lookup misses existing content. Acceptance: distinguish downgrade name changes from missing entities, establish the applicable naming rule, and check the saved geometry without assuming a general R12 name-length limit from these examples.

## AutoCAD native solid body reads and conversion

Observation: `results/native_autocad_checks.json`, fields `F154_solid3d.acis_body_count` and `.acis_bbox_size`, reports absent bodies in direct native DXF with detail `ACIS entity has no decodable body`. The solid entity count matches in those direct reads. Converted DWG and converted binary DXF rows also show a differing `.count` and absent bodies, so conversion adds another unresolved limit. Evidence: corresponding `k_regions_solids` rows and `results/native_autocad_observations.json`, `modelspace_entities_by_file`. These native observations differ from the cross-set ACIS parsing errors above. Acceptance: independently read the native solid and each converted output, retain the raw payload, and establish whether each failure lies in the author, converter, or reader.

## ODA reads of the AutoCAD native plain table

Observation: `results/native_autocad_checks.json`, field `F151_table_plain.table_cell_text`, omits B1 in some DWG and binary DXF rows converted by ODA; direct native DXF reads match. The converter and filenames identify the affected versions. This resembles the BricsCAD table conversion observation but needs its own reproduction. Acceptance: compare cell data and the drawn table block in native and converted output, then confirm the result with an independent reader.

## AutoCAD native forms that differ from the intent

Observation: non-gap rows in `results/native_autocad_checks.json` show differing hatch `loop_flags` for the solid hatch styles, radial dimension `dimtype`, wipeout and image `boundary_path`, and plots `empty`. AutoCAD writes its own boundary flags, an explicit text-position flag on the radial dimension, a normalized wipeout boundary, image clip coordinates measured from the image's top edge with a pixel-center offset, and the layout's own paper-space viewport. These observations describe alternate forms; the rows alone do not establish equivalent rendering. Acceptance: minimize each form, check the applicable semantics and rendered result independently, and distinguish equivalent representations from actual changes without copying saved values into the intent.

## Native BricsCAD authoring gaps and layer override reads

Observation: `results/native_bricscad_observations.json`, `gaps`, and the `gap` fields in `results/native_bricscad_checks.json` record these capability gaps:

- Proxy entities and objects (`l_proxy`): `entmakex` returns nil for the unregistered classes and `ACAD_PROXY_OBJECT`, while creating `ACAD_PROXY_ENTITY` ends the session.
- Viewport twist (`n_misc`): the viewport has no `TwistAngle` property, group 51 modification returns nil, `VIEWTWIST` is read-only, and `DVIEW` ends immediately in a script.

Acceptance: retain explicit capability gaps and use a capable native author for these features.

Observation: BricsCAD writes the `layers` DXF 2000 per-viewport layer color override as an `ACAD_PROXY_OBJECT`; ezdxf 1.4.4 raises `AttributeError: 'DXFTagStorage' object has no attribute 'tags'` when reading it. `results/native_bricscad_checks.json` records three `reader_error` rows for `vp.color`. Acceptance: independently read the override against the intent and supply an ezdxf fix or report with minimized evidence.

## Native CADCraft command gaps

Observation: `native/cadcraft/gaps.json` records unavailable `box`, `imageclip`, and `imageadjust` commands; missing REGAPP, DICTADD, and ENTMAKEX functions; and rejected `entmake` forms for dictionary, XRECORD, dictionary-variable, proxy, and old-style polyline content. `results/native_cadcraft_checks.json` attaches measured gaps to the following fields. Counts are raw rows across direct DXF and converted DWG reads.

| Field | Gap rows | Reason in measured rows |
| --- | ---: | --- |
| `F142_image_clip_rect.boundary_path` | 18 | unknown command `imageclip` |
| `F143_image_clip_poly.boundary_path` | 18 | unknown command `imageclip` |
| `F144_image_adjust.brightness` | 18 | unknown command `imageadjust` |
| `F144_image_adjust.contrast` | 18 | unknown command `imageadjust` |
| `F144_image_adjust.fade` | 18 | unknown command `imageadjust` |
| `F154_solid3d.acis_bbox_size` | 18 | unknown command `box` |
| `F154_solid3d.acis_body_count` | 18 | unknown command `box` |
| `F154_solid3d.count` | 18 | unknown command `box` |
| `F160_polyline2d_width_bulge.vertices` | 18 | CADCraft entmake returns nil: (entmake '((0 . "SEQEND"))) |
| `F161_polyline2d_closed.flags` | 18 | CADCraft entmake returns nil: (entmake '((0 . "SEQEND"))) |
| `F180_proxy_entity.opaque_values` | 18 | CADCraft entmake returns nil: (entmake '((0 . "SYNTH_WIDGET") (8 . "F180_proxy_entity"))) |
| `F181_proxy_entity_b.opaque_values` | 18 | CADCraft entmake returns nil: (entmake '((0 . "SYNTH_GADGET") (8 . "F181_proxy_entity_b"))) |
| `F70_plain.description` | 12 | no function definition: DICTADD |
| `F71_marker.acad_marker` | 12 | no function definition: DICTADD |
| `F71_marker.description` | 12 | no function definition: DICTADD |
| `F72_xrecord.tags` | 18 | no function definition: DICTADD |
| `F73_dictionaryvar.value` | 18 | no function definition: DICTADD |
| `SYNTH_OBJ_REF.opaque_values` | 18 | no function definition: DICTADD |
| `ZEV_APP.name` | 18 | no function definition: REGAPP |
| `current_style_sheet` | 18 | no function definition: DICTADD |
| `dictionaryvar` | 18 | no function definition: DICTADD |
| `identity` | 108 | no function definition: REGAPP |
| `page_setup_name` | 18 | no function definition: DICTADD |
| `paper_height` | 18 | no function definition: DICTADD |
| `paper_width` | 18 | no function definition: DICTADD |
| `xdata` | 18 | no function definition: REGAPP |
| `xrecord` | 18 | no function definition: ENTMAKEX |

Acceptance: retain explicit gaps until a supported command route authors each intended value and named readers confirm it, without deriving expectations from saved files.

## Native CADCraft group reactors

Observation: CADCraft's own `named_*.dxf` output writes GROUP members without a persistent reactor back to the group; ezdxf audit repairs this relationship, and `native/cadcraft/audit.json` declares the repair while the drawings remain as written.

## Native CADCraft embedded identity

Observation: `results/native_cadcraft_checks.json`, field `identity`, has 108 gap rows across all six background topics, with reason `no function definition: REGAPP`. `native/cadcraft/gaps.json` declares this gap for all 20 topics, but the feature topics have no attached identity result rows. The declarations do not establish a scored identity gap in every topic. Direct ezdxf inspection of all 240 native CADCraft DXF files finds no `ZEV_IDENTITY` REGAPP table entry. The identity route cannot register the intended application table entry. Acceptance: create the REGAPP entry, preserve the independent intent and representation IDs in a supported location, and score identity in every topic.

## Native CADCraft saved fields

Observation: non-gap rows in `results/native_cadcraft_checks.json` differ or are absent for the following authored features. These are comparisons with independent intents, not proof that the writer caused every difference; DWG includes ODA conversion. The command recipes in `generators/cadcraft/` specify the authored values.

| Field | Status | Raw rows |
| --- | --- | ---: |
| `F04_attdef_multiline.has_embedded_mtext` | differs | 3 |
| `F04_attrib_multiline.has_embedded_mtext` | differs | 3 |
| `F107_wipeout_in_block.boundary_path` | differs | 18 |
| `F111_anonymous_block.block_circle_radius` | absent | 18 |
| `F111_anonymous_block.name` | absent | 18 |
| `F115_attrib_verify.flags` | differs | 18 |
| `F116_attrib_preset.flags` | differs | 18 |
| `F120_attrib_textmirror.text_generation_flag` | differs | 18 |
| `F130_sortents_a.redraw_order` | differs | 18 |
| `F131_sortents_block_a.redraw_order` | differs | 18 |
| `F132_xdict_line.extension_record` | absent | 18 |
| `F150_table_merged_title.table_cell_text` | differs | 2 |
| `F152_region.acis_body_count` | absent | 18 |
| `F152_region.count` | differs | 18 |
| `F168_viewport_frozen.frozen_layers` | differs | 2 |
| `F20_hatch_solid_style0.loop_flags` | differs | 18 |
| `F20_hatch_solid_style1.loop_flags` | differs | 18 |
| `F20_hatch_solid_style2.loop_flags` | differs | 18 |
| `F23_hatch_flags7_22.loop_flags` | differs | 18 |
| `N_1_TO_37.drawing_units` | absent | 18 |
| `N_1_TO_37.name` | absent | 18 |
| `N_1_TO_37.paper_units` | absent | 18 |
| `N_5_TO_2.drawing_units` | absent | 18 |
| `N_5_TO_2.name` | absent | 18 |
| `N_5_TO_2.paper_units` | absent | 18 |
| `scale.drawing_units` | absent | 18 |
| `scale.name` | absent | 18 |
| `scale.paper_units` | absent | 18 |
| `vp.color` | differs | 18 |
| `vp.freeze` | differs | 2 |

Acceptance: minimize each changed or absent feature, compare direct DXF with named DWG conversion reads, and establish the applicable semantics and an independent rendering or read before attributing loss. Keep alternate hatch flags and normalized boundaries distinct from missing content.

## AutoCAD LT refusal of CADCraft DXF

Observation: `results/cross_cadcraft__autocad_checks.json`, field `open`, records 13 refused DXF outputs: 2 geometry files and 11 blocks files. The blocks diagnostic names WIPEOUT. The rows record these filenames and diagnostics:

| File in `cross/cadcraft__autocad/` | Diagnostic |
| --- | --- |
| `b_geometry_2000_ASCII.dxf` | AutoCAD refused to open: The following error was encountered while reading in HATCH starting at line 1588: Premature end of object Invalid or incomplete DXF input -- drawing discarded. |
| `b_geometry_2000_binary.dxf` | AutoCAD refused to open: The following error was encountered while reading in HATCH starting at byte address 7723: Premature end of object Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2000_binary.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at byte address 15755: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2004_ASCII.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at line 3164: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2004_binary.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at byte address 15855: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2007_ASCII.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at line 3188: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2007_binary.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at byte address 15903: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2010_ASCII.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at line 3212: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2010_binary.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at byte address 15951: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2013_ASCII.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at line 3212: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2013_binary.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at byte address 15951: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2018_ASCII.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at line 3212: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |
| `g_blocks_2018_binary.dxf` | AutoCAD refused to open: The following error was encountered while reading in WIPEOUT starting at byte address 15951: Xdata wasn't read Invalid or incomplete DXF input -- drawing discarded. |

The same CADCraft source filenames have direct ezdxf field reads in `results/native_cadcraft_checks.json` and measured ODA and BricsCAD re-saves in `results/cross_cadcraft__oda_checks.json` and `results/cross_cadcraft__bricscad_checks.json`. These readers open all 13 sources; changed fields remain recorded separately. Successful re-save does not establish that every intended entity loads.

Acceptance: isolate the minimized entity group codes that trigger each HATCH and WIPEOUT refusal, with exact public AutoCAD LT build and diagnostics, and compare the same minimized inputs in ezdxf, ODA, and BricsCAD.

## Other drawing programs

Observation: native and cross result filenames in `results/` cover the programs listed in `programs/CAPABILITIES.md`; they provide no measurements for other drawing programs. Acceptance: add a public build and declared capabilities for each proposed program, author synthetic native drawings where supported, and publish provenance and reader-named results for its declared pairs. Independent reading remains a separate requirement.


## AutoCAD LT save-record digest reproducibility

Observation: the `ACAD_LAST_SAVED_VERSION_INFO` dictionary entry points to an XRECORD containing the save's `$VERSIONGUID` and save path. The digest includes these varying values. Between v0.3.0 and v0.4.0, all 352 non-R12 digests differ; all 38 R12 digests match, out of 390 provenance records total. Evidence: `content_digest` in `native/autocad/*.provenance.json` compared between the v0.3.0 and v0.4.0 tags, and [digest limitations](checker/VOLATILE.md#autocad-lt).

Acceptance: exclude only this record's varying values so two AutoCAD runs from unchanged inputs give equal content digests. Add a test proving a one-field content change still changes the digest; unrelated XRECORD content remains significant.

## Containers, MTEXT variants, and header settings: open edges

- SEQEND placement cannot detect an INSERT that retains ATTRIB but loses only SEQEND because ezdxf synthesizes SEQEND on load; raw-tag evidence is needed.
- `$HANDLING` is deferred to a separate intent because it needs its own applicability and serialized-value contract.
- `feature_o_containers`, `feature_r_mtext_variants`, and `feature_w_header_settings` have native drawings from ezdxf only. AutoLISP (BricsCAD, AutoCAD LT), CADCraft and LibreDWG recipes for them follow.

## LibreDWG native authoring

Viewport layer color override (`vp.color`) has no verified authoring recipe. Its
measured differences remain plain differences, without a capability-gap mark.
The native runner lists every unexplained row in its observations. See [LibreDWG reader refusals](programs/CAPABILITIES.md#libredwg) for the measured counts by reader.

Follow-ups for scoring and published evidence:

- Reader build identities: Include ODA and BricsCAD build identities in reader-refusal freshness so a reader upgrade schedules a new independent read.
- Binary DXF loss attribution: Define attribution when direct binary DXF loses a value but ODA's conversion reports it as same. Conversion can substitute defaults, so a same converted result alone does not prove preservation.
- Required refusal readers: Decide whether retained DWG refusal provenance must require both ODA and BricsCAD explicitly. Current matching accepts any nonempty declared reader set with exactly matching refusal rows.
- Recipe changes and retained drawing bytes: Decide whether a changed recipe must replace native bytes when LibreDWG's self-read content digest is unchanged. Current publication retains bytes for an unchanged semantic digest.

## Map round-trip cells show only the worst outcome

A program's round-trip cell on the map combines every writer that feeds it and shows one outcome, the worst. For proxy entities through ODA File Converter, the cell reads "kept 0 of 2 measured features · refused": ODA refuses LibreDWG's proxy DWGs (`results/cross_libredwg__oda_checks.json`, field `open`), which AutoCAD LT opens. The same cell also holds measured proxy-data loss from other writers' drawings, which the single outcome hides. Show each outcome present in a cell, or split refusals from field outcomes, so neither masks the other.

## Route intent and standard writers through the shared JSON writer

Result files, provenance sidecars, and map data use `checker/json_io.py`. Route the remaining intent and standard inventory writers (`intent/*.py`, `standard/build_inventory.py`, `intent/schema_build.py`, and `map/open_items.py`) through `checker/json_io.write_json` so they also validate finite numbers and reject local paths before replacing an output.
