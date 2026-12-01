"""Artifact-check round (SPEC.md, "Artifact-check round (conductor, 2026-12-01)").

Q1: one closed classification of sidecar digest kinds, `checker.digest_kind.digest_kind`.
Q2: `programs.autocad_batch.run_batch` diagnoses a batch that never logs.

Signature chosen for Q1 (the spec fixes only `digest_kind(meta) -> str` and says a
missing or empty reader raises `ValueError` "naming the sidecar", but a call that only
gets `meta` cannot know the sidecar's name): `digest_kind(meta, sidecar=None)`. When
`sidecar` is given, the ValueError message must contain it; the tests pass it as a
string path. Without it the message must still say `digest_reader`.

Source scans read text only. `checker/check_artifacts.py` is never imported (it runs the
whole artifact check and launches AutoCAD at import).
"""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from programs import autocad_batch as batch

ROOT = Path(__file__).resolve().parents[1]
SIDECAR = 'native/libredwg/a_text_2004_binary.dwg.provenance.json'
SELF_READ_WITH_SHA = 'libredwg 3.0.0-test (libredwg.so sha256 0123abcd) (self-read)'


# ---------------------------------------------------------------- Q1: digest_kind

def _kind(reader, **extra):
    from checker.digest_kind import digest_kind
    meta = {'content_digest': 'x'}
    if reader is not None:
        meta['digest_reader'] = reader
    return digest_kind(meta, **extra)


def test_raw_bytes_form():
    assert _kind('sha256 file bytes') == 'raw bytes'


def test_self_read_form():
    assert _kind('libredwg 3.0.0-test (self-read)') == 'libredwg self-read'


def test_self_read_whose_build_string_contains_sha256():
    # The exact defect: the build string carries `sha256`, the form is still a self-read.
    assert 'sha256' in SELF_READ_WITH_SHA
    assert _kind(SELF_READ_WITH_SHA) == 'libredwg self-read'


@pytest.mark.parametrize('reader', ['oda 25.12', 'ezdxf 1.3.0', 'libredwg 3.0.0-test',
                                    'libredwg 3.0.0 (libredwg.so sha256 ab) (converter)'])
def test_other_named_readers_are_reader(reader):
    assert _kind(reader) == 'reader'


def test_sha256_text_in_other_reader_is_not_raw_bytes():
    assert _kind('libredwg sha256 0123abcd') == 'reader'
    assert _kind('sha256 file bytes (extra)') == 'reader'
    assert _kind('oda sha256 file bytes') == 'reader'


def test_kinds_are_a_closed_set():
    seen = {_kind(r) for r in ('sha256 file bytes', SELF_READ_WITH_SHA, 'oda 1')}
    assert seen == {'raw bytes', 'libredwg self-read', 'reader'}


@pytest.mark.parametrize('reader', ['', None])
def test_missing_or_empty_reader_raises_naming_sidecar(reader):
    with pytest.raises(ValueError) as caught:
        _kind(reader, sidecar=SIDECAR)
    assert SIDECAR in str(caught.value)


def test_missing_reader_without_sidecar_still_raises_valueerror():
    with pytest.raises(ValueError) as caught:
        _kind(None)
    assert 'digest_reader' in str(caught.value)


SOURCE_DIRS = ('checker', 'generators', 'programs')
# A substring or membership test whose right side mentions digest_reader.
SUBSTRING_TEST = re.compile(r"\bin\s+[^\n#]*digest_reader")


def _scanned_files():
    # Paths containing the clean-room word are never opened.
    return [p for d in SOURCE_DIRS for p in sorted((ROOT / d).rglob('*.py'))
            if 'cadcraft' not in p.as_posix().lower() and p.name != 'digest_kind.py']


def test_substring_pattern_catches_the_known_bad_forms():
    for line in ("'sha256' in meta.get('digest_reader', '')",
                 "if 'sha256' in meta['digest_reader']:",
                 "'self' in meta.get('digest_reader', '')"):
        assert SUBSTRING_TEST.search(line), line
    assert not SUBSTRING_TEST.search("if 'digest_reader' not in m:")


def test_no_module_tests_a_substring_of_digest_reader():
    offenders = []
    for path in _scanned_files():
        for number, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
            if SUBSTRING_TEST.search(line):
                offenders.append(f'{path.relative_to(ROOT).as_posix()}:{number}: {line.strip()}')
    assert not offenders, offenders


@pytest.mark.parametrize('name', ['checker/check_artifacts.py', 'checker/refused_outputs.py'])
def test_callers_reference_digest_kind(name):
    assert 'digest_kind' in (ROOT / name).read_text()


# ---------------------------------------------------------------- Q2: run_batch

DIALOG = {'title': 'AutoCAD LT Message', 'message': 'Drawing file is not valid',
          'buttons': ['OK'], 'owner': 'acadlt', 'modal': True}
NEW_REASON = 'AutoCAD did not run the batch script'
OLD_REASON = 'AutoCAD stalled waiting for file'


class Guest:
    """Fake guest: powershell/status/probe_dialog with a manual clock, no VM."""

    def __init__(self, monkeypatch, tmp_path, dialog=None, log_text=None, chunk=40):
        self.elapsed = [0]
        self.dialog = dialog
        self.log_text = log_text   # None: AutoCAD never creates the log
        self.commands = []
        self.probe_times = []
        self.dismissed = False
        self.stopped = False
        self.log = tmp_path / 'acb.log'
        monkeypatch.setattr(batch, 'TRANSFER', tmp_path)
        monkeypatch.setattr(batch, 'SETTINGS', {'autocad_stall_seconds': 60, 'autocad_chunk': chunk})
        monkeypatch.setattr(batch, 'time', SimpleNamespace(
            monotonic=lambda: self.elapsed[0],
            sleep=lambda s: self.elapsed.__setitem__(0, self.elapsed[0] + s)))
        monkeypatch.setattr(batch, 'powershell', self.powershell)
        monkeypatch.setattr(batch, 'status', self.status)
        monkeypatch.setattr(batch, 'probe_dialog', self.probe)

    def powershell(self, command):
        self.commands.append(command)
        if 'DialogWin32' in command:
            self.dismissed = True
        elif 'Stop-Process' in command:
            self.stopped = True
        elif 'Register-ScheduledTask -TaskName acadrun' in command and self.log_text is not None:
            self.log.write_text(self.log_text)
        return len(self.commands)

    def status(self, pid):
        # The launcher (first command) ends once the dialog is dismissed or AutoCAD is stopped.
        return {'exited': pid != 1 or self.dismissed or self.stopped}

    def probe(self, work):
        self.probe_times.append(self.elapsed[0])
        dialog, self.dialog = self.dialog, None   # one dialog, dismissed once
        return dialog


def test_no_log_and_modal_dialog_is_attributed_to_first_source(tmp_path, monkeypatch):
    guest = Guest(monkeypatch, tmp_path, dialog=DIALOG)
    first, second = str(tmp_path / 'one.dwg'), str(tmp_path / 'two.dwg')
    results = batch.run_batch([(first, []), (second, [])], tmp_path)
    row = results[first]
    assert row['open'].startswith('err:')
    assert 'Drawing file is not valid' in row['open'] and 'AutoCAD LT Message' in row['open']
    assert row['hang'] is False
    assert any('DialogWin32' in c and 'Drawing file is not valid' in c for c in guest.commands)
    assert not (results.get(second) or {}).get('open', '') or 'Drawing file is not valid' not in results[second]['open']


def test_no_log_probe_runs_after_probe_delay(tmp_path, monkeypatch):
    guest = Guest(monkeypatch, tmp_path)
    batch.run_batch([(str(tmp_path / 'one.dwg'), [])], tmp_path)
    assert guest.probe_times, 'probe never ran for a batch with no log'
    assert guest.probe_times[0] >= 15   # autocad_dialog_probe_seconds default; stall/2 is 30


def test_no_log_and_no_dialog_is_hang_with_new_reason(tmp_path, monkeypatch):
    Guest(monkeypatch, tmp_path)
    first, second = str(tmp_path / 'one.dwg'), str(tmp_path / 'two.dwg')
    results = batch.run_batch([(first, []), (second, [])], tmp_path)
    for source in (first, second):
        assert results[source]['hang'] is True
        assert results[source]['reason'] == NEW_REASON
        assert results[source]['open'] is None


def test_log_exists_without_start_keeps_generic_stall_reason(tmp_path, monkeypatch):
    Guest(monkeypatch, tmp_path, log_text='')
    source = str(tmp_path / 'one.dwg')
    results = batch.run_batch([(source, [])], tmp_path)
    assert results[source]['hang'] is True
    assert results[source]['reason'] == OLD_REASON


def test_log_with_start_and_dialog_still_attributed_to_started_source(tmp_path, monkeypatch):
    guest = Guest(monkeypatch, tmp_path, dialog=DIALOG, log_text='START\tone.dwg\n')
    source = str(tmp_path / 'one.dwg')
    results = batch.run_batch([(source, [])], tmp_path)
    assert results[source]['open'] == 'err:AutoCAD LT Message: Drawing file is not valid'
    assert results[source]['hang'] is False
    assert guest.dismissed


def test_log_with_complete_run_keeps_todays_results(tmp_path, monkeypatch):
    out = tmp_path / 'one_out.dwg'
    guest = Guest(monkeypatch, tmp_path)   # patches TRANSFER, which win() reads
    guest.log_text = ('START\tone.dwg\nOPEN-OK\tone.dwg\n'
                      f'SAVE-OK\tone.dwg\t{batch.win(out)}\nEND\n')
    source = str(tmp_path / 'one.dwg')
    results = batch.run_batch([(source, [(str(out), ('DWG', 'ac1032', None))])], tmp_path)
    assert results[source] == {'open': 'ok', 'saves': {str(out): 'OK'}, 'hang': False}
    assert not guest.probe_times or not guest.dismissed


# ---------------------------------------------------------------- Q3: adapter detail

def _hang_detail(tmp_path, monkeypatch, **extra):
    from programs.adapters import AutoCad
    from programs.outcomes import is_hang
    monkeypatch.setattr(batch, 'TRANSFER', tmp_path)
    source = tmp_path / 's.dxf'
    source.write_text('input')
    dest = tmp_path / 'd.dxf'

    def fake(tasks, work, tag):
        return {src: {'open': None, 'saves': {}, 'hang': True, **extra} for src, _ in tasks}

    monkeypatch.setattr(batch, 'run_batch', fake)
    monkeypatch.setattr('programs.adapters.privacy.assert_clean', lambda p: None)
    detail = AutoCad().save_many([(source, dest, 'DXF', '2018', 'ASCII')])[dest]
    return detail, is_hang


def test_hang_reason_reaches_the_row_and_stays_a_hang(tmp_path, monkeypatch):
    detail, is_hang = _hang_detail(tmp_path, monkeypatch, reason=NEW_REASON)
    assert detail == 'AutoCAD hung or did not reach the file: ' + NEW_REASON
    assert is_hang(detail)


def test_hang_without_reason_keeps_todays_detail(tmp_path, monkeypatch):
    detail, is_hang = _hang_detail(tmp_path, monkeypatch)
    assert detail == 'AutoCAD hung or did not reach the file'
    assert is_hang(detail)
