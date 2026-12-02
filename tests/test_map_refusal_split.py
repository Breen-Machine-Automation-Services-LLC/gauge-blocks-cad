"""Tests for the map round-trip cell that keeps refusals and field outcomes apart.

Test names carry the requirement ids (M1 to M13) of the change that introduced this behavior.

A round-trip cell on the map's main view counts the source drawings that a
program (or the reader after it) refused to open apart from the features
measured in the drawings that opened. Every expected value below is a literal
taken from the spec, the committed results, or the status vocabulary in
checker/attribution.py (ORDER, BUCKETS); none is computed by the code under
test. Hermetic tests build a tiny repository in a temporary directory and
never write into the real one.
"""
import contextlib
import io
import json
import shutil
from pathlib import Path

import pytest

from map.check_links import page_data

from test_map_views import ROOT, builder, item_rows, write_json
from test_public_wording import real_views

READER = 'ezdxf synthetic-public'
OTHER_READER = 'bricscad synthetic-public'
REFUSER = 'oda synthetic-public'
MISSING = object()

A = 'cross/wa__rs/text_2000_ASCII.dxf'
B = 'cross/wb__rs/text_2000_ASCII.dxf'
A2 = 'cross/wa__rs/text_2018_binary.dxf'

# The refusal split pays no attention to which program feeds a drawing, only to
# which drawings carry a refusal row. All keys a count dictionary holds today
# (checker.attribution.counts: total, every BUCKETS value, not_measured).
COUNT_KEYS = ('total', 'kept', 'changed', 'lost', 'refused', 'capability_gap', 'source_not_readable',
              'writer_or_converter', 'unreadable_by_reader', 'not_measured')
CELL_KEYS = {'status', 'label', 'icon', 'evidence', 'detail_link', 'field_counts', 'refused_drawings',
             'drawings', 'refusals', *COUNT_KEYS}

# Size of map/index.html at base commit e6b9737c (SPEC.md, M6: about 4.49 MB).
BASE_PAGE_BYTES = 4487935
BUDGET_GROWTH_BYTES = 50_000
PAGE_LIMIT_BYTES = 5_000_000

FIRST_SENTENCE = 'Round trip counts distinct measured features across declared pairs.'
NEW_SENTENCE = 'A drawing a reader refused to open is counted apart from the features measured in drawings that opened.'
OTHER_SENTENCES = ('Fully kept requires every observed field and slot to be kept.',
                   'Wholly unscored features are excluded.',
                   'Select a cell for its evidence.')


def counts(**given):
    return {key: given.get(key, 0) for key in COUNT_KEYS}


def row(file, field, status, reader=READER):
    return dict(file=file, intent_id='text', field=field, status=status, expected=7,
                actual=7 if status == 'same' else None, reader=reader, converter=None, shared_engine=False)


def refusal(file, field='open', reader=REFUSER, intent='text'):
    made = dict(file=file, intent_id=intent, status='refused', reader=reader, converter=None,
                shared_engine=False)
    if field is not MISSING:
        made['field'] = field
    return made


def make_root(tmp_path, rows, features=None, second_intent=False):
    """One item (TEXT), one resaver (rs) fed by two writers (wa, wb), plus a program (wa) that resaves nothing."""
    features = features or {'Aligned': ['align']}
    root = tmp_path / 'repo'
    for folder in ('intent', 'native', 'cross', 'results', 'programs', 'standard', 'map'):
        (root / folder).mkdir(parents=True)
    (root / 'map/template.html').write_text((ROOT / 'map/template.html').read_text())
    write_json(root, 'standard/dxf-inventory.json', [dict(
        kind='entity', name='TEXT', reference_url='https://example.invalid/reference/TEXT',
        dataset=dict(status='included', intents=['text', 'other'] if second_intent else ['text'],
                     note='Synthetic inventory'))])
    names = {'wa': 'Writer A', 'wb': 'Writer B', 'rs': 'Resaver'}
    write_json(root, 'programs/capabilities.json', {p: dict(
        name=n, engine=p, outputs=[['DXF', '2000', 'ASCII'], ['DXF', '2018', 'binary']]) for p, n in names.items()})
    write_json(root, 'programs/pairs.json', [dict(writer='wa', resaver='rs', sources='native/wa'),
                                             dict(writer='wb', resaver='rs', sources='native/wb')])
    write_json(root, 'intent/text.json', dict(
        intent_id='text', title='text', representation_id='reference_1', features=list(features),
        feature_fields=features,
        expected=[dict(id=f, value=7, versions=['AC1015', 'AC1032'],
                       selector=dict(kind='query_count', query='TEXT'),
                       reference=dict(url='https://example.invalid/reference/TEXT', basis_type='synthetic'))
                  for ids in features.values() for f in ids]))
    if second_intent:
        # An intent the item's dataset lists but whose expected field belongs to another item (OTHER).
        write_json(root, 'intent/other.json', dict(
            intent_id='other', title='other', representation_id='reference_1', features=['Other'],
            feature_fields={'Other': ['other_field']},
            expected=[dict(id='other_field', value=7, versions=['AC1015', 'AC1032'],
                           selector=dict(kind='query_count', query='OTHER'),
                           reference=dict(url='https://example.invalid/reference/OTHER',
                                          basis_type='synthetic'))]))
    write_json(root, 'results/fixture_checks.json', rows)
    return root


def rt(builder, root, program='rs'):
    return item_rows(builder.main_view_rows(root))['TEXT']['programs'][program]['round_trip']


def is_count(value):
    return isinstance(value, int) and not isinstance(value, bool)


# ------------------------------------------------------ M1 to M4, spec example

@pytest.fixture
def split_cell(builder, tmp_path):
    """Writer A's drawing has only a refusal row; writer B's drawing has an absent row."""
    root = make_root(tmp_path, [refusal(A), row(B, 'align', 'absent')])
    return rt(builder, root)


def test_m3_refusal_does_not_hide_field_loss_status(split_cell):
    """M3: T > 0, so the status is the worst field outcome ('lost'), not 'refused'."""
    assert split_cell['status'] == 'lost'


def test_m4_label_counts_field_outcomes_then_refused_drawings(split_cell):
    """M4 and the spec's first Tests case: the exact label, with today's suffix rule adding 'lost'."""
    assert split_cell['label'] == 'kept 0 of 1 measured feature · lost · 1 of 2 drawings refused'


def test_m1_count_keys_come_from_field_outcomes_only(split_cell):
    """M1: kept 0, total 1 (T == 1), lost 1, refused 0; no refusal feeds a count key."""
    assert {k: split_cell[k] for k in COUNT_KEYS} == counts(total=1, lost=1)


def test_m2_refused_and_cell_drawing_counts(split_cell):
    """M2: R == 1 refused drawing of D == 2 cell drawings, both integers."""
    assert is_count(split_cell['refused_drawings']) and is_count(split_cell['drawings'])
    assert (split_cell['refused_drawings'], split_cell['drawings']) == (1, 2)


def test_unchanged_field_counts_still_count_every_evidence_row(split_cell):
    """'What stays unchanged': field_counts is per-row over all evidence rows, refusal rows included."""
    assert split_cell['field_counts'] == counts(total=2, lost=1, refused=1)


def test_unchanged_evidence_list_keeps_the_refusal_row(split_cell):
    """'What stays unchanged': the evidence list keeps refusal rows for the details panel."""
    assert sorted((r['file'], r['field'], r['status']) for r in split_cell['evidence']) == [
        (A, 'open', 'refused'), (B, 'align', 'absent')]


# --------------------------------------------------------------- M1 detail

def test_m1_feature_with_only_refusal_rows_is_not_measured(builder, tmp_path):
    """M1: a feature whose only scored rows are refusal rows gets no field outcome and does not count in T."""
    rows = [refusal(A), row(B, 'align', 'same')]
    root = make_root(tmp_path, rows, {'Aligned': ['align'], 'Fit': ['fit']})
    cell = rt(builder, root)
    assert {k: cell[k] for k in COUNT_KEYS} == counts(total=1, kept=1)
    assert cell['status'] == 'kept'
    assert cell['label'] == 'kept 1 of 1 measured feature · 1 of 2 drawings refused'


def test_m3_m4_differing_field_outcomes_take_no_reading_suffix(builder, tmp_path):
    """M3 and M4: the worst field outcome by ORDER ('lost' over 'changed'); distinct outcomes add no reading suffix."""
    rows = [refusal(A), row(B, 'align', 'absent'), row(B, 'fit', 'differs')]
    root = make_root(tmp_path, rows, {'Aligned': ['align'], 'Fit': ['fit']})
    cell = rt(builder, root)
    assert cell['status'] == 'lost'
    assert cell['label'] == 'kept 0 of 2 measured features · 1 of 2 drawings refused'
    assert {k: cell[k] for k in COUNT_KEYS} == counts(total=2, lost=1, changed=1)


def test_m4_reading_label_ignores_refusal_rows(builder, tmp_path):
    """M4: the reading label is computed from the evidence rows with refusal rows removed, so the refusing
    reader is not named in the 'unreadable by' path list."""
    rows = [refusal(A, reader=OTHER_READER), row(B, 'align', 'reader_error')]
    cell = rt(builder, make_root(tmp_path, rows))
    assert cell['status'] == 'unreadable by reader'
    assert cell['label'] == ('kept 0 of 1 measured feature · unreadable by ezdxf synthetic-public'
                             ' · 1 of 2 drawings refused')


# -------------------------------------------------------------- all refused

@pytest.mark.parametrize('field', ['open', '', MISSING], ids=['open', 'empty', 'missing'])
def test_m3_m4_every_drawing_refused(builder, tmp_path, field):
    """M3 and M4: T == 0 and R > 0 gives status 'refused' and label 'R of D drawings refused'.
    A refusal row's field may be 'open', empty or missing (Terms: refusal row)."""
    cell = rt(builder, make_root(tmp_path, [refusal(A, field), refusal(B, field)]))
    assert cell['status'] == 'refused'
    assert cell['label'] == '2 of 2 drawings refused'
    assert {k: cell[k] for k in COUNT_KEYS} == counts()
    assert (cell['refused_drawings'], cell['drawings']) == (2, 2)


def test_m4_singular_drawing_when_one_drawing_is_refused(builder, tmp_path):
    """M4: 'drawing' (singular) when D == 1."""
    cell = rt(builder, make_root(tmp_path, [refusal(A)]))
    assert cell['status'] == 'refused'
    assert cell['label'] == '1 of 1 drawing refused'
    assert (cell['refused_drawings'], cell['drawings']) == (1, 1)


def test_m4_singular_suffix_after_measured_features(builder, tmp_path):
    """M4: the suffix also says 'drawing' when D == 1 and T > 0 (one drawing with a refusal row and a field row)."""
    cell = rt(builder, make_root(tmp_path, [refusal(A), row(A, 'align', 'same')]))
    assert cell['label'] == 'kept 1 of 1 measured feature · 1 of 1 drawing refused'


# ------------------------------------------------------------ mixed drawing

@pytest.mark.parametrize('status,field_status,label', [
    ('same', 'kept', 'kept 1 of 1 measured feature · 1 of 1 drawing refused'),
    ('absent', 'lost', 'kept 0 of 1 measured feature · lost · 1 of 1 drawing refused'),
])
def test_mixed_drawing_counts_as_refused_and_keeps_its_field_rows(builder, tmp_path, status, field_status, label):
    """Degenerate inputs: a drawing with a refusal row and a field row is refused for R and its field row
    still counts toward the field outcome."""
    cell = rt(builder, make_root(tmp_path, [refusal(A), row(A, 'align', status, OTHER_READER)]))
    assert cell['status'] == field_status
    assert cell['label'] == label
    assert (cell['refused_drawings'], cell['drawings']) == (1, 1)


def test_mixed_drawing_beside_a_clean_drawing(builder, tmp_path):
    """The mixed-drawing case of the spec's Tests section: R == 1 and the field counts as kept."""
    rows = [refusal(A), row(A, 'align', 'same', OTHER_READER), row(B, 'align', 'same')]
    cell = rt(builder, make_root(tmp_path, rows))
    assert cell['status'] == 'kept'
    assert cell['label'] == 'kept 1 of 1 measured feature · 1 of 2 drawings refused'
    assert {k: cell[k] for k in COUNT_KEYS} == counts(total=1, kept=1)
    assert (cell['refused_drawings'], cell['drawings']) == (1, 2)


def test_m2_several_refusal_rows_on_one_drawing_count_once(builder, tmp_path):
    """M2: R counts refused drawings (distinct files), not refusal rows."""
    rows = [refusal(A, reader=REFUSER), refusal(A, reader=OTHER_READER), row(B, 'align', 'same')]
    cell = rt(builder, make_root(tmp_path, rows))
    assert (cell['refused_drawings'], cell['drawings']) == (1, 2)


def test_m2_drawings_counts_distinct_files_across_both_writers(builder, tmp_path):
    """M2: D is the number of distinct files among the evidence rows, two per writer here."""
    rows = [refusal(A), row(A2, 'align', 'same'), row(B, 'align', 'same'), row(B, 'fit', 'same')]
    cell = rt(builder, make_root(tmp_path, rows, {'Aligned': ['align'], 'Fit': ['fit']}))
    assert (cell['refused_drawings'], cell['drawings']) == (1, 3)


# ------------------------------------------------------- degenerate inputs

def test_degenerate_no_evidence(builder, tmp_path):
    """Degenerate inputs: no evidence rows gives R == D == 0, T == 0, 'not measured'."""
    cell = rt(builder, make_root(tmp_path, [refusal(A), row(B, 'align', 'same')]), program='wa')
    assert cell['evidence'] == []
    assert (cell['status'], cell['label']) == ('not measured', 'not measured')
    assert {k: cell[k] for k in COUNT_KEYS} == counts()
    assert cell['refused_drawings'] == 0 and cell['drawings'] == 0
    assert is_count(cell['refused_drawings']) and is_count(cell['drawings'])


def test_degenerate_all_not_scored(builder, tmp_path):
    """Degenerate inputs: all rows not_scored gives R == 0, T == 0, 'not measured'; the two drawings still count in D."""
    cell = rt(builder, make_root(tmp_path, [row(A, 'align', 'not_scored'), row(B, 'align', 'not_scored')]))
    assert (cell['status'], cell['label']) == ('not measured', 'not measured')
    assert {k: cell[k] for k in COUNT_KEYS} == counts()
    assert (cell['refused_drawings'], cell['drawings']) == (0, 2)


def test_degenerate_refused_row_with_a_field_is_a_field_outcome(builder, tmp_path):
    """Degenerate inputs: a refused row whose field is neither empty nor 'open' stays a field outcome."""
    cell = rt(builder, make_root(tmp_path, [row(A, 'align', 'refused'), row(B, 'align', 'same')]))
    assert cell['status'] == 'refused'
    assert cell['label'] == 'kept 0 of 1 measured feature · refused'
    assert {k: cell[k] for k in COUNT_KEYS} == counts(total=1, refused=1)


def test_degenerate_refused_row_with_a_field_is_not_a_refused_drawing(builder, tmp_path):
    """Degenerate inputs: such a row does not make its drawing a refused drawing (R == 0, D == 2)."""
    cell = rt(builder, make_root(tmp_path, [row(A, 'align', 'refused'), row(B, 'align', 'same')]))
    assert (cell['refused_drawings'], cell['drawings']) == (0, 2)


# --------------------------------------------- cells without any refusal row

@pytest.mark.parametrize('rows,status,label,expected_counts,expected_field_counts', [
    ([row(A, 'align', 'same'), row(B, 'align', 'same')], 'kept', 'kept 1 of 1 measured feature',
     counts(total=1, kept=1), counts(total=2, kept=2)),
    ([row(A, 'align', 'same'), row(B, 'align', 'absent')], 'lost', 'kept 0 of 1 measured feature · lost',
     counts(total=1, lost=1), counts(total=2, kept=1, lost=1)),
    ([row(A, 'align', 'differs'), row(B, 'align', 'same')], 'changed', 'kept 0 of 1 measured feature · changed',
     counts(total=1, changed=1), counts(total=2, kept=1, changed=1)),
], ids=['kept', 'lost', 'changed'])
def test_m4_cell_without_refusal_rows_keeps_todays_status_label_and_counts(
        builder, tmp_path, rows, status, label, expected_counts, expected_field_counts):
    """M4: a cell with no refusal rows has exactly the status, label and count keys it has today."""
    cell = rt(builder, make_root(tmp_path, rows))
    assert cell['status'] == status
    assert cell['label'] == label
    assert {k: cell[k] for k in COUNT_KEYS} == expected_counts
    assert cell['field_counts'] == expected_field_counts


def test_m2_cell_without_refusal_rows_has_zero_refused_drawings(builder, tmp_path):
    """M2: R is 0 and D is the number of cell drawings when nothing is refused."""
    cell = rt(builder, make_root(tmp_path, [row(A, 'align', 'same'), row(B, 'align', 'absent')]))
    assert (cell['refused_drawings'], cell['drawings']) == (0, 2)


def test_m2_exact_key_set_of_a_round_trip_cell(builder, tmp_path):
    """M2 and M9: the cell carries exactly today's keys plus the integers refused_drawings and drawings
    and the boolean refusals."""
    cell = rt(builder, make_root(tmp_path, [row(A, 'align', 'same')]))
    assert set(cell) == CELL_KEYS


# ------------------------------------------------ scope: other cells unchanged

NEW_KEYS = ('refused_drawings', 'drawings', 'refusals')


def test_scope_reads_cell_without_refusal_rows_carries_no_new_keys(builder, tmp_path):
    """M13: a reads cell carries refused_drawings, drawings and refusals only when R > 0. Here the reading
    program (rs) has no refusal row among its reads, so its reads cell has none of the three keys."""
    root = make_root(tmp_path, [refusal(A), row(B, 'align', 'absent')])
    cells = item_rows(builder.main_view_rows(root))['TEXT']['programs']['rs']
    assert not any(key in cells['reads'] for key in NEW_KEYS)


def test_scope_writes_cells_never_carry_the_new_keys(builder, tmp_path):
    """M13: writes cells are unchanged, even with a native refusal row under an intent that expects the item."""
    root = make_root(tmp_path, [refusal(NATIVE_OTHER, intent='text')], second_intent=True)
    write_native_text_sidecar(root)
    writes = program_cells(builder, root, 'wa')['writes']
    assert writes['status'] == 'refused'
    assert not any(key in writes for key in NEW_KEYS)


def test_scope_comparison_view_is_unchanged(builder, tmp_path):
    """Scope: the per-pair comparison view keeps its worst-outcome cell with its slot label and no new keys."""
    root = make_root(tmp_path, [refusal(A), row(B, 'align', 'absent')])
    view = builder.comparison_rows('wa', 'rs', root)
    cell = view['groups'][0]['rows'][0]['round_trip']
    assert cell['status'] == 'refused'
    assert cell['label'] == 'refused: kept 0 of 1 format/version/encoding slots (including not scored)'
    assert 'refused_drawings' not in cell and 'drawings' not in cell


# ----------------------------------------------------------------- real data

def test_real_proxy_entity_cell_for_oda_separates_refusals_from_loss(real_views):
    """Spec Tests, real data: ACAD_PROXY_ENTITY through ODA File Converter is no longer 'refused', says
    'drawings refused', and R equals the distinct LibreDWG proxy DWGs with an 'open' refusal in
    results/cross_libredwg__oda_checks.json (six: versions 2000, 2004, 2007, 2010, 2013, 2018)."""
    cell = item_rows(real_views['main'])['ACAD_PROXY_ENTITY']['programs']['oda']['round_trip']
    results = json.loads((ROOT / 'results/cross_libredwg__oda_checks.json').read_text())
    refused = {r['file'] for r in results if r['field'] == 'open' and r['status'] == 'refused'
               and Path(r['file']).name.startswith('l_proxy_') and r['file'].endswith('.dwg')}
    assert len(refused) == 6
    assert cell['status'] != 'refused'
    assert 'drawings refused' in cell['label']
    assert cell['refused_drawings'] == len(refused) == 6


def test_real_proxy_entity_cell_for_oda_pinned_label_and_counts(real_views):
    """Spec M1 to M4 on the committed data: both proxy features still lose data in the drawings that opened
    (their rows are 'absent', worst field outcome 'lost' for each), 96 distinct drawings carry evidence
    (5 declared pairs into ODA: 18 each from autocad, bricscad, cadcraft and libredwg, 24 from ezdxf),
    and 6 of them are refused."""
    cell = item_rows(real_views['main'])['ACAD_PROXY_ENTITY']['programs']['oda']['round_trip']
    assert len({r['file'] for r in cell['evidence']}) == 96
    assert cell['status'] == 'lost'
    assert cell['label'] == 'kept 0 of 2 measured features · lost · 6 of 96 drawings refused'
    assert {k: cell[k] for k in COUNT_KEYS} == counts(total=2, lost=2)
    assert (cell['refused_drawings'], cell['drawings']) == (6, 96)


# ----------------------------------------------------- M5 and M6: built page

@pytest.fixture(scope='module')
def real_page(tmp_path_factory):
    """map/index.html built from the committed data into a temporary directory (committed inputs linked)."""
    import importlib.util
    root = tmp_path_factory.mktemp('refusal_split_build')
    for name in ('intent', 'native', 'cross', 'results', 'programs', 'standard'):
        (root / name).symlink_to(ROOT / name, target_is_directory=True)
    (root / 'map').mkdir()
    shutil.copy(ROOT / 'map/template.html', root / 'map/template.html')
    spec = importlib.util.spec_from_file_location('refusal_split_map_build', ROOT / 'map/build.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    patch = pytest.MonkeyPatch()
    try:
        patch.setattr(module, 'ROOT', root)
        with contextlib.redirect_stdout(io.StringIO()):
            module.main()
    finally:
        patch.undo()
    return (root / 'map/index.html').read_bytes()


def test_m5_method_line_gains_the_refusal_sentence_after_its_first(real_page):
    """M5: the new sentence follows the method line's first sentence."""
    page = real_page.decode('utf-8')
    assert FIRST_SENTENCE + ' ' + NEW_SENTENCE in page


def test_m5_new_sentence_appears_once(real_page):
    """M5: the method line gains exactly one sentence."""
    assert real_page.decode('utf-8').count(NEW_SENTENCE) == 1


def test_m5_existing_method_sentences_stay(real_page):
    """M5: the existing first sentence stays as it is, and the rest of the main view's method line stays."""
    page = real_page.decode('utf-8')
    assert FIRST_SENTENCE in page
    assert all(sentence in page for sentence in OTHER_SENTENCES)


def test_m6_page_stays_within_the_size_budget(real_page):
    """M6: at most 50 KB larger than the base-commit page (4487935 bytes) and under 5 MB."""
    assert len(real_page) <= BASE_PAGE_BYTES + BUDGET_GROWTH_BYTES
    assert len(real_page) < PAGE_LIMIT_BYTES


# ----------------------------------- M8: an intent's refusals count only for items it expects

NOT_EXPECTED_A = 'cross/wa__rs/other_2000_ASCII.dxf'
NATIVE_TEXT = 'native/wa/text_2000_ASCII.dxf'
NATIVE_OTHER = 'native/wa/other_2000_ASCII.dxf'


def write_native_text_sidecar(root):
    write_json(root, NATIVE_TEXT + '.provenance.json', dict(
        intent_id='text', representation_id='reference_1', program='wa', build='synthetic-public',
        format='DXF', version='2000', encoding='ASCII', content_digest='text-wa-2000-DXF', ezdxf_based=False))


def program_cells(builder, root, program):
    return item_rows(builder.main_view_rows(root))['TEXT']['programs'][program]


def test_m8_refusal_of_an_intent_that_does_not_expect_the_item_is_not_evidence(builder, tmp_path):
    """M8: the item is listed under two intents; a refusal row of the one that expects no matching field
    is not in the item's evidence, so the round-trip cell has R == 0 and D counts only the other drawing."""
    rows = [row(A, 'align', 'same'), refusal(NOT_EXPECTED_A, intent='other')]
    cell = rt(builder, make_root(tmp_path, rows, second_intent=True))
    assert NOT_EXPECTED_A not in {r['file'] for r in cell['evidence']}
    assert (cell['refused_drawings'], cell['drawings']) == (0, 1)
    assert cell['status'] == 'kept'
    assert cell['label'] == 'kept 1 of 1 measured feature'


def test_m8_refusal_of_the_intent_that_expects_the_item_still_counts(builder, tmp_path):
    """M8: the same refusal row, carried by the intent that does expect the item's field, counts (R == 1)."""
    rows = [row(A, 'align', 'same'), refusal(NOT_EXPECTED_A, intent='text')]
    cell = rt(builder, make_root(tmp_path, rows, second_intent=True))
    assert (cell['refused_drawings'], cell['drawings']) == (1, 2)
    assert cell['label'] == 'kept 1 of 1 measured feature · 1 of 2 drawings refused'


def test_m8_refusal_of_an_unexpecting_intent_alone_leaves_the_cell_not_measured(builder, tmp_path):
    """M8: with no other evidence, such a refusal gives R == D == 0 and 'not measured', not 'refused'."""
    cell = rt(builder, make_root(tmp_path, [refusal(NOT_EXPECTED_A, intent='other')], second_intent=True))
    assert (cell['status'], cell['label']) == ('not measured', 'not measured')
    assert (cell['refused_drawings'], cell['drawings']) == (0, 0)


def test_m8_writes_cell_ignores_a_native_refusal_of_an_unexpecting_intent(builder, tmp_path):
    """M8: a native drawing refused for an intent that does not expect the item leaves the writes cell
    'native drawing', not 'refused'."""
    root = make_root(tmp_path, [refusal(NATIVE_OTHER, intent='other')], second_intent=True)
    write_native_text_sidecar(root)
    writes = program_cells(builder, root, 'wa')['writes']
    assert (writes['status'], writes['label']) == ('native drawing', 'native drawing')


def test_m8_writes_cell_still_refused_when_the_expecting_intent_is_refused(builder, tmp_path):
    """M8 control: the same native refusal under the intent that expects the item keeps the writes cell 'refused'."""
    root = make_root(tmp_path, [refusal(NATIVE_OTHER, intent='text')], second_intent=True)
    write_native_text_sidecar(root)
    assert program_cells(builder, root, 'wa')['writes']['status'] == 'refused'


def test_m8_reads_cell_ignores_a_refusal_for_an_unexpecting_intent(builder, tmp_path):
    """M8: a refusal row by the reader for an intent that does not expect the item leaves the reads cell
    'not measured'."""
    rows = [refusal(NOT_EXPECTED_A, intent='other', reader='rs synthetic-public')]
    reads = program_cells(builder, make_root(tmp_path, rows, second_intent=True), 'rs')['reads']
    assert (reads['status'], reads['label']) == ('not measured', 'not measured')


def test_m8_reads_cell_counts_a_refusal_of_the_expecting_intent(builder, tmp_path):
    """M8 control: the same reader refusal under the intent that expects the item still counts toward the
    item (M8). It is the cell's only reads evidence, so M13 sets the status 'refused' with the label
    'refused: 1 of 1 drawing'."""
    rows = [refusal(NOT_EXPECTED_A, intent='text', reader='rs synthetic-public')]
    reads = program_cells(builder, make_root(tmp_path, rows, second_intent=True), 'rs')['reads']
    assert (reads['status'], reads['label']) == ('refused', 'refused: 1 of 1 drawing')


def test_m8_real_header_item_has_no_refusals_through_oda(real_views):
    """M8, real data: $XEDIT (a header item listed under 23 intents, expected by none of them) has a
    round-trip cell for oda that is 'not measured' with R == 0 and D == 0."""
    cell = item_rows(real_views['main'])['$XEDIT']['programs']['oda']['round_trip']
    assert (cell['status'], cell['label']) == ('not measured', 'not measured')
    assert (cell['refused_drawings'], cell['drawings']) == (0, 0)
    assert cell['evidence'] == []


def test_m8_real_proxy_item_keeps_its_refusals_and_drawing_count(real_views):
    """M8, real data: the proxy topic expects ACAD_PROXY_ENTITY fields and is the only intent its dataset
    lists, so R stays 6 and D stays 96."""
    cell = item_rows(real_views['main'])['ACAD_PROXY_ENTITY']['programs']['oda']['round_trip']
    assert (cell['refused_drawings'], cell['drawings']) == (6, 96)


# ------------------------------------------------ M9: refusal mark data and rendering

@pytest.mark.parametrize('rows,expected', [
    ([refusal(A), row(B, 'align', 'absent')], True),
    ([refusal(A), row(B, 'align', 'same')], True),
    ([refusal(A), row(A, 'align', 'same', OTHER_READER)], True),
    ([refusal(A), refusal(B)], False),
    ([refusal(A)], False),
    ([row(A, 'align', 'same'), row(B, 'align', 'absent')], False),
    ([row(A, 'align', 'not_scored'), row(B, 'align', 'not_scored')], False),
    ([], False),
], ids=['lost', 'kept', 'mixed-drawing', 'all-refused', 'one-refused', 'no-refusal', 'not-scored', 'no-evidence'])
def test_m9_refusals_is_true_exactly_when_drawings_are_refused_and_status_is_not_refused(
        builder, tmp_path, rows, expected):
    """M9: `refusals` is a boolean, true exactly when R > 0 and the status is not 'refused'. The refused-status
    cases ('all-refused', 'one-refused') are false."""
    cell = rt(builder, make_root(tmp_path, rows))
    assert cell['refusals'] is expected


def test_m9_status_and_icon_are_unchanged_by_the_mark(builder, tmp_path):
    """M9: the mark leaves the square's status and icon alone (kept keeps the check mark)."""
    cell = rt(builder, make_root(tmp_path, [refusal(A), row(B, 'align', 'same')]))
    assert (cell['status'], cell['icon'], cell['refusals']) == ('kept', '\u2713', True)


def test_m9_reads_and_writes_cells_carry_no_refusals_key(builder, tmp_path):
    """M9 and M13: a reads cell without refusal rows among its reads and a writes cell carry no `refusals`."""
    cells = program_cells(builder, make_root(tmp_path, [refusal(A), row(B, 'align', 'absent')]), 'rs')
    assert 'refusals' not in cells['reads'] and 'refusals' not in cells['writes']


LEGEND_TEXT = 'some drawings refused to open'


def test_m9_main_view_legend_has_the_mark_entry(real_page):
    """M9: the main view's legend gains an entry worded 'some drawings refused to open' (page script, not data)."""
    page = real_page.decode('utf-8')
    script = page[page.index('</style>'):]
    assert script.count(LEGEND_TEXT) >= 1
    main_branch = script[script.index('DATA.main_view'):]
    assert LEGEND_TEXT in main_branch[:6000]


def template_text():
    return (ROOT / 'map/template.html').read_text()


def test_m9_mark_is_a_bottom_left_corner_triangle_distinct_from_self(real_page):
    """M9 rendering: a CSS rule whose selector names the `refusals` class draws a corner triangle at the
    bottom-left (bottom and left offsets, a border triangle), in the critical (refused) color, and is a
    different rule from the top-right `.self` mark."""
    import re
    css = template_text()
    rules = [(sel, body) for sel, body in re.findall(r'([^{}]*refusals[^{}]*)\{([^}]*)\}', css.split('</style>')[0])]
    assert rules, 'no CSS rule names the refusals class'
    assert all('.self' not in sel for sel, _ in rules)
    body = ';'.join(b for _, b in rules)
    assert re.search(r'bottom:\s*-?\d', body) and re.search(r'left:\s*-?\d', body)
    assert 'border-' in body, body
    assert 'var(--critical' in body, body


def test_m9_square_applies_the_refusals_class_from_cell_data():
    """M9 rendering: the script reads the cell's `refusals` flag and adds the class to the square."""
    script = template_text().split('</style>', 1)[1]
    assert '.refusals' in script
    assert 'refusals' in script.split('function square', 1)[1].split('\n', 1)[0]


# ------------------------------------------------ M10: some drawings refused, none measured

@pytest.mark.parametrize('rows,label,counts_pair', [
    ([refusal(A), row(B, 'align', 'not_scored')], 'not measured \u00b7 1 of 2 drawings refused', (1, 2)),
    ([refusal(A), refusal(B), row(A2, 'align', 'not_scored')], 'not measured \u00b7 2 of 3 drawings refused', (2, 3)),
], ids=['one-of-two', 'two-of-three'])
def test_m10_some_drawings_refused_none_measured(builder, tmp_path, rows, label, counts_pair):
    """M10: T == 0 and 0 < R < D gives status 'not measured', the label 'not measured · R of D drawings
    refused', and the refusal mark on."""
    cell = rt(builder, make_root(tmp_path, rows))
    assert cell['status'] == 'not measured'
    assert cell['label'] == label
    assert cell['refusals'] is True
    assert (cell['refused_drawings'], cell['drawings']) == counts_pair
    assert {k: cell[k] for k in COUNT_KEYS} == counts()


def test_m10_every_drawing_refused_stays_refused(builder, tmp_path):
    """M10: T == 0 and R == D > 0 stays 'refused' with the label 'R of D drawings refused' and no mark."""
    cell = rt(builder, make_root(tmp_path, [refusal(A), refusal(B)]))
    assert (cell['status'], cell['label'], cell['refusals']) == ('refused', '2 of 2 drawings refused', False)


def test_m10_real_block_cell_through_oda(real_views):
    """M10, real data: BLOCK through oda is the cell with T == 0 and 0 < R < D: 36 refused of 610 drawings
    (independent probe of the committed results: cross drawings into oda from the six intents that expect a
    BLOCK field; none of the BLOCK fields sits under a measured feature)."""
    cell = item_rows(real_views['main'])['BLOCK']['programs']['oda']['round_trip']
    assert cell['status'] == 'not measured'
    assert cell['label'] == 'not measured \u00b7 36 of 610 drawings refused'
    assert cell['refusals'] is True
    assert (cell['refused_drawings'], cell['drawings']) == (36, 610)
    assert cell['total'] == 0


def test_m9_real_arc_cell_through_autocad_is_kept_with_the_mark(real_views):
    """M9, real data: ARC through AutoCAD LT keeps both measured features (all rows same) while 6 of its 87
    drawings were refused, so it is 'kept' with the mark on (independent probe of the committed results)."""
    cell = item_rows(real_views['main'])['ARC']['programs']['autocad']['round_trip']
    assert (cell['status'], cell['refusals']) == ('kept', True)
    assert (cell['refused_drawings'], cell['drawings']) == (6, 87)
    assert cell['label'] == 'kept 2 of 2 measured features \u00b7 6 of 87 drawings refused'


def test_m9_real_proxy_cell_through_oda_carries_the_mark(real_views):
    """M9, real data: ACAD_PROXY_ENTITY through oda has R 6 and status 'lost', so the mark is on."""
    cell = item_rows(real_views['main'])['ACAD_PROXY_ENTITY']['programs']['oda']['round_trip']
    assert cell['refusals'] is True


# ------------------------------------------------------------------- M11: docs

def doc(name):
    return (ROOT / name).read_text()


def test_m11_readme_drops_the_worst_outcome_bullet():
    """M11: README.md no longer says the map shows only the worst round-trip outcome."""
    text = doc('README.md')
    assert 'shows only the worst round-trip outcome' not in text
    assert 'show-only-the-worst-outcome' not in text


def test_m11_open_item_is_removed_and_nothing_links_its_anchor():
    """M11: OPEN-ITEMS.md has no 'Map round-trip cells show only the worst outcome' heading, and no tracked
    text file links its anchor."""
    assert 'Map round-trip cells show only the worst outcome' not in doc('OPEN-ITEMS.md')
    anchor = 'map-round-trip-cells-show-only-the-worst-outcome'
    for path in ROOT.rglob('*.md'):
        if any(part in ('.git', '.map-round', 'node_modules') for part in path.relative_to(ROOT).parts):
            continue
        assert anchor not in path.read_text(), path


@pytest.mark.parametrize('key', ['refused_drawings', 'drawings', 'refusals'])
def test_m11_testing_doc_names_the_round_trip_cell_keys(key):
    """M11: map/TESTING.md documents the round-trip cell's `refused_drawings`, `drawings` and `refusals` keys."""
    assert '`' + key + '`' in doc('map/TESTING.md')


# ------------------------------------------------- R5: the committed page is tested

def committed_page():
    return (ROOT / 'map/index.html').read_bytes()


def test_r5_committed_page_has_the_m5_sentence_once():
    """R5 and M5: the committed map/index.html carries the new method sentence once after the first sentence."""
    page = committed_page().decode('utf-8')
    assert page.count(NEW_SENTENCE) == 1
    assert FIRST_SENTENCE + ' ' + NEW_SENTENCE in page


def test_r5_committed_page_is_within_the_m6_budget():
    """R5 and M6: the committed page is at most 50,000 bytes above the base page and under 5,000,000 bytes."""
    size = len(committed_page())
    assert size <= BASE_PAGE_BYTES + BUDGET_GROWTH_BYTES
    assert size < PAGE_LIMIT_BYTES


def test_r5_committed_page_data_equals_a_fresh_build(real_page):
    """R5 and M7: the data embedded in the committed map/index.html equals the data of a fresh build from
    the committed inputs (no earlier test in the suite compares the two)."""
    assert page_data(committed_page().decode('utf-8')) == page_data(real_page.decode('utf-8'))


# ---------------------------------------- M12: label when the worst field outcome is refused

def test_m12_refused_field_outcome_keeps_the_measured_feature_count(builder, tmp_path):
    """M12: one open refusal (drawing A) and one refused row on a real field (drawing B): T == 1, status
    'refused', and the label keeps the M4 form; the existing suffix rule adds 'refused' because the single
    measured feature's outcome is refused. The mark is off (status is 'refused')."""
    cell = rt(builder, make_root(tmp_path, [refusal(A), row(B, 'align', 'refused')]))
    assert cell['status'] == 'refused'
    assert cell['label'] == 'kept 0 of 1 measured feature \u00b7 refused \u00b7 1 of 2 drawings refused'
    assert cell['refusals'] is False
    assert {k: cell[k] for k in COUNT_KEYS} == counts(total=1, refused=1)
    assert (cell['refused_drawings'], cell['drawings']) == (1, 2)


def test_m12_bare_label_needs_no_measured_feature_even_when_every_drawing_is_refused(builder, tmp_path):
    """M12: with T > 0 and R == D (one drawing holding an open refusal and a refused real-field row) the
    label is still the M4 form, not the bare 'R of D drawings refused'."""
    cell = rt(builder, make_root(tmp_path, [refusal(A), row(A, 'align', 'refused', OTHER_READER)]))
    assert cell['status'] == 'refused'
    assert cell['label'] == 'kept 0 of 1 measured feature \u00b7 refused \u00b7 1 of 1 drawing refused'


# --------------------------------------------- M13: reads cells whose evidence is refusals

RS = 'rs synthetic-public'
READS_KEYS = {'status', 'label', 'icon', 'evidence', 'detail_link', 'reader_error'}


def reads_cell(builder, tmp_path, rows):
    return program_cells(builder, make_root(tmp_path, rows), 'rs')['reads']


def test_m13_every_reads_row_a_refusal_gives_refused(builder, tmp_path):
    """M13: every reads evidence row is a refusal row: status 'refused', label 'refused: R of D drawings',
    the three keys present (R == D), and no other key added."""
    cell = reads_cell(builder, tmp_path, [refusal(A, reader=RS), refusal(B, reader=RS)])
    assert cell['status'] == 'refused'
    assert cell['label'] == 'refused: 2 of 2 drawings'
    assert (cell['refused_drawings'], cell['drawings']) == (2, 2)
    assert cell['refusals'] is False
    assert set(cell) == READS_KEYS | set(NEW_KEYS)
    assert cell['reader_error'] == 0


def test_m13_singular_drawing_in_the_refused_reads_label(builder, tmp_path):
    """M13: 'drawing' when D == 1."""
    cell = reads_cell(builder, tmp_path, [refusal(A, reader=RS)])
    assert (cell['status'], cell['label']) == ('refused', 'refused: 1 of 1 drawing')
    assert (cell['refused_drawings'], cell['drawings']) == (1, 1)


def test_m13_refused_reads_cell_keeps_its_evidence(builder, tmp_path):
    """M13: the refusal rows stay in the reads cell's evidence list."""
    cell = reads_cell(builder, tmp_path, [refusal(A, reader=RS), refusal(B, reader=RS)])
    assert sorted(r['file'] for r in cell['evidence']) == [A, B]


def test_m13_mixed_reads_evidence_keeps_todays_status_and_label_with_suffix_and_mark(builder, tmp_path):
    """M13: some but not all reads rows are refusal rows: today's status ('measured') and label, then
    ' \u00b7 R of D drawings refused'; refusals true."""
    cell = reads_cell(builder, tmp_path, [refusal(A, reader=RS), row(B, 'align', 'same', RS)])
    assert cell['status'] == 'measured'
    assert cell['label'] == 'measured \u00b7 1 of 2 drawings refused'
    assert (cell['refused_drawings'], cell['drawings'], cell['refusals']) == (1, 2, True)


def test_m13_mixed_reads_evidence_with_a_read_failure_keeps_that_status(builder, tmp_path):
    """M13: a reads cell that is 'reader_error' today stays so (label 'read failed: <reader>') and gains the
    suffix and the mark."""
    cell = reads_cell(builder, tmp_path, [refusal(A, reader=RS), row(B, 'align', 'reader_error', RS)])
    assert cell['status'] == 'reader_error'
    assert cell['label'] == 'read failed: ' + RS + ' \u00b7 1 of 2 drawings refused'
    assert (cell['refused_drawings'], cell['drawings'], cell['refusals']) == (1, 2, True)
    assert cell['reader_error'] == 1


def test_m13_reads_cell_without_refusal_rows_is_byte_identical_to_today(builder, tmp_path):
    """M13: no refusal rows: today's status, label and key set."""
    cell = reads_cell(builder, tmp_path, [row(A, 'align', 'same', RS), row(B, 'align', 'absent', RS)])
    assert (cell['status'], cell['label']) == ('measured', 'measured')
    assert set(cell) == READS_KEYS


def test_m13_refusal_by_another_reader_is_not_reads_evidence_of_this_program(builder, tmp_path):
    """M13: a refusal row whose reader is a different program is not in this program's reads, so the reads
    cell stays 'not measured' with today's keys."""
    cell = reads_cell(builder, tmp_path, [refusal(A, reader=REFUSER)])
    assert (cell['status'], cell['label']) == ('not measured', 'not measured')
    assert set(cell) == READS_KEYS


@pytest.mark.parametrize('item,program,r,d', [('ARC', 'oda', 6, 6), ('3DSOLID', 'autocad', 10, 10)])
def test_m13_real_reads_cells_whose_evidence_is_only_refusals(real_views, item, program, r, d):
    """M13, real data (independent probe of the committed results: reads rows of the program among the
    intents that expect a field of the item, no converter evidence): every reads row is an open refusal,
    so the cell is 'refused'."""
    cell = item_rows(real_views['main'])[item]['programs'][program]['reads']
    assert cell['status'] == 'refused'
    assert cell['label'] == f'refused: {r} of {d} drawings'
    assert (cell['refused_drawings'], cell['drawings']) == (r, d)


@pytest.mark.parametrize('item,r,d', [('3DSOLID', 6, 8), ('TABLE', 7, 15), ('LAYER', 78, 79)])
def test_m13_real_reads_cells_with_converter_loss_and_refusals_stay_lost_by_converter(real_views, item, r, d):
    """M13 (conductor answer 2), real data: every reads row of these oda cells is an open refusal, but the
    cells also have converter evidence, so they stay 'lost by converter' (refusal never hides converter loss),
    gain the suffix and carry the mark. R counts refused drawings among the reads rows; D counts distinct
    files among the reads rows plus the converter evidence (6 + 2, 7 + 8, 78 + 1 from the probe)."""
    cell = item_rows(real_views['main'])[item]['programs']['oda']['reads']
    assert cell['status'] == 'lost by converter'
    assert cell['label'].startswith('lost by converter: ')
    assert cell['label'].endswith(f' \u00b7 {r} of {d} drawings refused')
    assert (cell['refused_drawings'], cell['drawings'], cell['refusals']) == (r, d, True)


@pytest.mark.parametrize('item,status,label_end,r,d', [
    ('ARC', 'measured', 'measured \u00b7 6 of 514 drawings refused', 6, 514),
    ('ACAD_PROXY_ENTITY', 'measured', 'measured \u00b7 4 of 378 drawings refused', 4, 378),
    ('3DSOLID', 'reader_error', ' \u00b7 6 of 214 drawings refused', 6, 214),
])
def test_m13_real_mixed_reads_cells_through_ezdxf(real_views, item, status, label_end, r, d):
    """M13, real data: ezdxf's reads cells hold refusal rows beside measured rows, so the status stays and the
    label gains the suffix with the mark on."""
    cell = item_rows(real_views['main'])[item]['programs']['ezdxf']['reads']
    assert cell['status'] == status
    assert cell['label'].endswith(label_end)
    assert (cell['refused_drawings'], cell['drawings'], cell['refusals']) == (r, d, True)


def test_m13_real_main_view_reads_status_counts(real_views):
    """M13, real data: counts of main-view reads cells by status, from an independent probe of the committed
    results. 'measured' is 43 (139 before M13 minus the 96 whose only evidence was refusals); 'refused' is 96;
    'lost by converter' is 3 (3DSOLID, TABLE, LAYER through oda); 3 are 'reader_error'."""
    from collections import Counter
    counted = Counter(cells['reads']['status'] for row in item_rows(real_views['main']).values()
                      for cells in row['programs'].values())
    assert counted['measured'] == 43
    assert counted['refused'] == 96
    assert counted['lost by converter'] == 3
    assert counted['reader_error'] == 3


def test_m13_converter_evidence_with_all_refusal_reads_rows_stays_lost_by_converter(builder, tmp_path):
    """M13 (conductor answer 2), hermetic: program rs has only a refusal among its own reads rows (drawing A),
    while another reader's direct read of drawing B is clean and its read through rs is lost (converter
    evidence). The cell is 'lost by converter', gains ' \u00b7 1 of 2 drawings refused' (D counts the reads rows
    plus the converter evidence) and carries the mark."""
    other = 'ezdxf synthetic-public'
    rows = [refusal(A, reader=RS),
            row(B, 'align', 'same', other),
            dict(row(B, 'align', 'absent', other), converter=RS)]
    cell = reads_cell(builder, tmp_path, rows)
    assert cell['status'] == 'lost by converter'
    assert cell['label'] == 'lost by converter: ' + RS + ' \u00b7 1 of 2 drawings refused'
    assert (cell['refused_drawings'], cell['drawings'], cell['refusals']) == (1, 2, True)
