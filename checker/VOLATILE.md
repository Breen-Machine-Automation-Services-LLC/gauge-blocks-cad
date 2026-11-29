# Content digest and volatile fields

The digest is SHA-256 over canonical JSON containing sorted nonvolatile header variables and the exported tags of every live database entity. Entities are exported to a common R2018 tag vocabulary even when the input is R12, avoiding the unsupported direct export of R12's inferred BLOCK_RECORD objects. The digest is computed on the drawing as read, before any audit. ezdxf's audit adds structure to some drawings, including R12 and the misc drawing, while reporting no fixes. This is a program-save comparison digest, not a promise that arbitrary handle renumbering or entity reordering preserves the digest. Handles and references remain significant; the header handle seed alone is excluded.

Excluded header fields:

| Fields | Reason and evidence |
| --- | --- |
| `$TDCREATE`, `$TDUCREATE` | Creation timestamps; change across independent generation runs |
| `$TDUPDATE`, `$TDUUPDATE` | Update timestamps; `$TDUPDATE` changes between saves |
| `$TDINDWG`, `$TDUSRTIMER` | Elapsed edit timers; volatile by definition, conservatively excluded |
| `$FINGERPRINTGUID`, `$VERSIONGUID` | File identifiers; version GUID changes between saves; R12 load also synthesizes identifiers |
| `$HANDSEED` | Next allocated handle, not drawing content; required exclusion |

Additional observed volatility in ezdxf 1.4.4:

* `EZDXF_META` dictionary entries `CREATED_BY_EZDXF` and `WRITTEN_BY_EZDXF` are DICTIONARYVAR strings containing the library version and a timestamp. Only the value tag (code 1) of those two entries is excluded. Unrelated DICTIONARYVAR values remain significant.
* R12 stores those metadata values as code-1000 strings following the corresponding keys in the `EZDXF` application XDATA on the model-space BLOCK. Only those values in that application are excluded; other XDATA, including the identity, remains significant.

`test_digest.py` saves the same metadata input twice at least one second apart for all six modern versions in ASCII and binary, plus R12 ASCII. `results/digest_evidence.json` records the observed header differences and equality/sensitivity results. A point-location field mutation must change the digest in every case. `checker/verify.py` also regenerates all topics from scratch and verifies that every drawing and provenance record retains identical bytes and modification time.

Two saves of the same 2018 ASCII input with ODA File Converter build 27.1.0.143450, more than two seconds apart, differ in `$TDUPDATE` and `$TDUUPDATE`; exported entity tags match. Both headers are excluded. The two content digests match, and changing a point location changes the digest. Reproduce with `checker/test_oda_digest.py`; the observed values are in `results/oda_digest_evidence.json`. This sample does not establish that all ODA versions and drawings have no other volatile fields.

ODA's 2000 DXF output also stores drawing-properties timestamps in an XRECORD marked `DWGPROPS COOKIE`. Two saves change its code 42 value, in addition to update headers. Codes 41 and 42 in that specific record represent creation and update times and are excluded; other XRECORD values remain significant. `checker/test_oda_2000_digest.py` and `results/oda_2000_digest_evidence.json` record the test.

## BricsCAD and CADCraft

`checker/test_volatile_new.py` saves `native/ezdxf/metadata_2018_ASCII.dxf` twice, more than 2.5 seconds apart, with each program, and compares header variables, entity tags and the content digest. DWG saves are read through ODA. Evidence: `results/bricscad_digest_evidence.json` (16 cases: DXF R12 to 2018 ASCII, DXF R12, 2000 and 2018 binary, DWG 2000 to 2018) and `results/cadcraft_digest_evidence.json` (12 cases: DXF and DWG 2000 to 2018).

| Program | Header variables that vary between saves | Entities that vary | Digest |
| --- | --- | --- | --- |
| BricsCAD | `$TDCREATE`, `$TDUPDATE`, `$TDUUPDATE`, `$VERSIONGUID`, `$TDINDWG`, `$TDUSRTIMER`, `$FINGERPRINTGUID` | The `DWGPROPS COOKIE` XRECORD at 2000 only (codes 41 and 42), the same record ODA changes | Equal in all 16 cases |
| CADCraft | `$TDCREATE`, `$TDUPDATE`, `$TDUUPDATE`, `$VERSIONGUID`, `$FINGERPRINTGUID` | None | Equal in all 12 cases |

Every varying field on that input is excluded. Two regenerations of the BricsCAD region and solid generator (`results/bricscad_generator_rerun_evidence.json`) identify two more volatile fields, excluded for ACIS entities only (`REGION`, `3DSOLID`, `BODY`): the per-save unique id in group code 2 (a `{GUID}`), and the build timestamp in the ACIS data header (SAT text or SAB binary, blanked before hashing). With these exclusions, the sampled region and solid digests match across two runs (DXF 2018 and DWG 2004); `checker/test_digest.py` checks digest sensitivity.

**Known exception.** The table drawing read back from BricsCAD's DWG 2004 and 2007 does not always reproduce across two generator runs: one entity (handle 38C in one read-back) lists two owner pointers (group 330) in swapped order, which changes the digest (`results/bricscad_generator_rerun_evidence.json`, entry `k_tables:k_tables_2004_binary.dwg`). DWG 2018 of the same drawing matches. Which of the 2004 and 2007 files changes varies by run: `results/bricscad_regeneration_stability.json` lists only `k_tables_2007_binary.dwg` and its provenance record as rewritten. The cause (writer ordering or the ODA read-back) is not established, and the swapped-pointer entry is a hypothesis about ordering, not a confirmed mechanism. Regeneration may therefore rewrite one of these files. A one-field change (a layer name) changes the digest for both programs in the recorded tests. The samples do not establish that no other volatile field exists for other drawings.

## AutoCAD LT

AutoCAD LT writes `ACAD_LAST_SAVED_VERSION_INFO`, a dictionary entry pointing to an XRECORD that holds the save's `$VERSIONGUID` and save path. Those values vary between saves and are not yet excluded from the content digest. Across two native builds, every field status is unchanged, while all 352 non-R12 content digests differ and all 38 R12 digests match, out of 390 provenance records total. The comparison uses `content_digest` in `native/autocad/*.provenance.json` against the same paths in `HEAD`. AutoCAD-written drawings therefore do not reproduce by content digest across runs. See the [open item](../OPEN-ITEMS.md#autocad-lt-save-record-digest-reproducibility) for the required exclusion and sensitivity check.

## Semantic status and digest

The content digest is unaffected by semantic name comparison. It is a regeneration
fingerprint, not a kept/changed comparison. Case, anonymous names, handles, references,
proxy envelopes, layer flags and tag order remain in its input under the exclusions
above. [Autodesk symbol-name semantics](https://help.autodesk.com/cloudhelp/2018/ENU/OARX-DevGuide/files/GUID-83ABF20A-57D4-4AB3-8A49-D91E0F70DBFF.htm)
and [anonymous-number allocation](https://help.autodesk.com/cloudhelp/2024/ENU/AutoCAD-AutoLISP/files/GUID-EB9BFDAA-487A-4586-A556-1F5F84BCF2F3.htm)
govern semantic status only; they do not authorize dropping reference-graph identity
from the digest. Compute the digest on the drawing as read, before any audit.

## Score identity and reader limits

Every result carries `scored_with`, with SHA-256 values `checker` for
`checker/core.py` (the status implementation and its local helpers) and `intent`
for canonical expected fields without reference metadata, plus `ezdxf` for
the installed ezdxf version
and `versions` for the complete version mapping passed to `compare()`.
`checker/scoring.py` computes this stamp. Reader and converter build strings
are checked separately when deciding whether a cross output needs re-scoring.
`not_scored` is limited to ambiguous dictionary keys or application names,
unsupported query forms or operands, unsupported selector kinds, and unsupported
draw-order layouts. These raise `CheckerLimit`; `detail` gives the reason.
Shared object resolution reports missing gradients, extension dictionaries and
alignment points as `absent`; missing selected entities, attributes and decodable
ACIS bodies are also absent. Unexpected library exceptions produce `reader_error`
with the library version and exception instead of hiding them as missing data.

`writer_engine` names the family that writes the file. `reader_engine` names
ezdxf's family for direct DXF reading, or the converter family for DWG reading.
The stored family names are `ezdxf`, `oda-teigha`, and `cadcraft`.
`shared_engine` is true when these families match. A different program that
uses the same DWG engine does not provide independent engine confirmation.

Native drawings rebuild when drawing generator code, expected fields without
references, or the writer build changes; cross drawings rebuild when their source
content digest or writer build changes. Checker and reader changes trigger a
re-score of existing drawings, while runner edits, citations and explanations do
not trigger a rebuild. Use `regenerate.py --force` with the usual intent and pair
filters to resave after changes to save mechanics outside the drawing input digest.
These mechanics include the author shield and font folder handling in
`programs/bricscad_batch.py`, the external `bcad_run.sh` wrapper, BricsCAD
setvars in `generators/run_bricscad.py`, and the hardcoded BricsCAD build
constant in `programs/adapters.py`. Use `--force` after changing any of them.


Each runner exposes a read-only `plan(intent_id=None, force=False, root=None)`
(`run_cross.plan` also selects a pair and reader). It lists drawings to resave,
re-score, carry, or skip as capability gaps; execution consumes that plan.
`regenerate.py --dry-run` prints those lists and counts without launching programs
or writing files. BricsCAD native saves rebuild the whole topic when any output
needs saving. With `--pairs`, native steps run for the source programs of the selected pairs:
ezdxf natives and features for `ezdxf__*`, and BricsCAD natives for `bricscad__*`.
Without `--pairs`, native steps retain their usual selection, including BricsCAD
with `--with-bricscad`. The BricsCAD reading step runs only with
`--with-bricscad` and the `ezdxf__oda` pair selected.

A comparison with no applicable fields records its score stamp in the results
file's companion `.scores.json`, without inventing a field result. Capability
gaps come from the output tuples in `programs/capabilities.json`, never error
wording. They remain in `cross_not_run.json`; `cross_gap_builds.json` identifies
the build that judges each gap. A changed or missing build retries the gap.
Alternate output roots use their own capability declaration when present, otherwise
they use the runner repository's declaration.

A refused output records `attempt_input_digest` and `attempt_build` on its refused
rows. The planner carries that refusal for the same input and writer build, even
when no drawing exists. An input or writer build change retries it. Reading-only
refusals retain the reader build and input identity used by that reading step.
`--force` retries every selected output, including refusals and known gaps.

Grading decodes raw SAT group 1/3 records without dropping unpadded characters.
The public ezdxf ACIS call is measured separately in `read_observation`; a library
exception records `reader_error` with its reader, version and exception, and other
fields continue. Missing optional gradient data remains `absent`.

Attribution uses provenance input digests and matching readers to compare each
cross field with its source. `source_not_readable`, `writer_or_converter`, and
`unreadable_by_reader` are separate summary buckets; native direct success paired
with converted failure is labeled lost by converter. Raw grading rows remain intact.
Kept rows stay kept regardless of their baseline. Only an existing non-kept source
row excuses a non-kept cross row as source not readable; a missing baseline records
`source_status: "not measured"` and charges the resaver. A DWG writer-or-converter
excuse requires every directly read DXF output of the same pair, intent, field and
version to be kept. Real losses, changes and unreadable outputs outrank these
excuses in roll-ups. The Teigha SAT note requires binary DXF and an unpadded
encrypted A in that entity's raw SAT records.
