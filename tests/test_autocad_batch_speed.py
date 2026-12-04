"""AutoCAD batch waits end as soon as AutoCAD has answered, using a fake AutoCAD on a fake clock.

The fake behaves like the real program: log lines appear only at the fake times AutoCAD would write
them, a modal dialog blocks the script until the driver dismisses it, and the launcher reports
exited only when the script ends by itself or the driver sends the stop command.
"""
import hashlib
import math
from types import SimpleNamespace

import pytest

from programs import autocad_batch as mod

STOP = ('Stop-Process -Name acadlt -Force -ErrorAction SilentlyContinue; '
        'Unregister-ScheduledTask -TaskName acadrun -Confirm:$false -ErrorAction SilentlyContinue')
DIALOG_TITLE = 'AutoCAD Message'
DIALOG_MESSAGE = 'Invalid drawing. Cancel this open?'
HARD_LIMIT = 3000


class World:
    """One fake AutoCAD session sequence. launches[i] lists the events of launch i.

    Event keys: at (seconds after launch) or after_dismiss (seconds after the dialog is dismissed),
    then one of log (text appended), dialog (title, message), exit (script ends, launcher exits).
    """

    def __init__(self, tmp_path, launches, tag='run', hang_stop=False):
        self.work = tmp_path
        self.log = tmp_path / (tag + '.log')
        self.launches = launches
        self.hang_stop = hang_stop
        self.now = 0.0
        self.launch_times = []
        self.stops = []
        self.dismissals = []
        self.probes = 0
        self.dialog = None
        self.pending = []
        self.exited = set()
        self.current = None
        self.powershell_calls = 0

    # fake clock
    def monotonic(self):
        assert self.now < HARD_LIMIT, 'fake clock ran away: the driver never stopped waiting'
        return self.now

    def sleep(self, seconds):
        self.advance(seconds)

    def advance(self, seconds):
        self.now += seconds
        self.apply()

    def apply(self):
        if self.current is None or self.current in self.exited:
            return
        for event in list(self.pending):
            if event[0] == 'abs' and event[1] > self.now: continue
            if event[0] == 'gated': continue
            self.pending.remove(event)
            self.fire(event[2])

    def fire(self, spec):
        if 'log' in spec:
            with self.log.open('a') as stream: stream.write(spec['log'])
        if 'dialog' in spec: self.dialog = spec['dialog']
        if spec.get('exit'): self.exited.add(self.current)

    # fake guest
    def powershell(self, command):
        self.powershell_calls += 1
        if command.startswith('Stop-Process'):
            self.stops.append(self.now)
            if not self.hang_stop:
                self.exited.add(self.current)
            return 1000 + len(self.stops)
        if command == 'UI-DISMISS':
            if self.dialog:
                self.dialog = None
                self.dismissals.append(self.now)
                for event in list(self.pending):
                    if event[0] == 'gated':
                        self.pending.remove(event)
                        self.pending.append(('abs', self.now + event[1], event[2]))
            return 2000
        assert 'acadrun' in command and 'Register-ScheduledTask' in command, command
        index = len(self.launch_times)
        assert index < len(self.launches), 'driver launched AutoCAD more often than the scenario allows'
        self.launch_times.append(self.now)
        self.current = index + 1
        self.dialog = None
        self.pending = []
        for spec in self.launches[index]:
            if 'after_dismiss' in spec: self.pending.append(('gated', spec['after_dismiss'], spec))
            else: self.pending.append(('abs', self.now + spec['at'], spec))
        self.apply()
        return self.current

    def status(self, pid):
        if isinstance(pid, int) and pid >= 1000:
            return {'exited': (not self.hang_stop) if pid < 2000 else True}
        return {'exited': pid in self.exited}

    def probe_dialog(self, work):
        self.probes += 1
        self.advance(2)  # a real probe takes a moment
        if self.dialog is None: return None
        title, message = self.dialog
        return {'title': title, 'message': message, 'buttons': ['&Yes', '&No'], 'owner': 'acadlt', 'modal': True}

    def interactive_dialog(self, command, work):
        return 'UI-DISMISS' if command != mod.DIALOG_PROBE else 'UI-PROBE'


@pytest.fixture(autouse=True)
def transfer_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, 'TRANSFER', tmp_path)


def install(monkeypatch, tmp_path, launches, settings=None, **kwargs):
    world = World(tmp_path, launches, **kwargs)
    monkeypatch.setattr(mod, 'TRANSFER', tmp_path)
    merged = {'autocad_stall_seconds': 120}
    merged.update(settings or {})
    monkeypatch.setattr(mod, 'SETTINGS', merged)
    monkeypatch.setattr(mod, 'time', SimpleNamespace(monotonic=world.monotonic, sleep=world.sleep))
    monkeypatch.setattr(mod, 'powershell', world.powershell)
    monkeypatch.setattr(mod, 'status', world.status)
    monkeypatch.setattr(mod, 'probe_dialog', world.probe_dialog)
    monkeypatch.setattr(mod, 'interactive_dialog', world.interactive_dialog)
    return world


def task(tmp_path, name, outputs=1):
    outs = [(str(tmp_path / f'{name}-out{n}.dxf'), ('DXF', '2018', 'ASCII')) for n in range(outputs)]
    return (str(tmp_path / f'{name}.dxf'), outs)


def win_out(output):
    return mod.win(output)


def saves_log(name, outs, event='SAVE-OK'):
    return ''.join(f'{event}\t{name}.dxf\t{win_out(out)}\n' for out, _ in outs)


def opened_with_saves(name, outs):
    return f'START\t{name}.dxf\nOPEN-OK\t{name}.dxf\n' + saves_log(name, outs)


def refused_dialog_launch(name, extra=()):
    return [{'at': 2, 'log': f'START\t{name}.dxf\n'}, {'at': 3, 'dialog': (DIALOG_TITLE, DIALOG_MESSAGE)}, *extra]


# ---------------------------------------------------------------- S1


def test_s1_dismissed_dialog_resolves_single_task_at_once(tmp_path, monkeypatch):
    refused = task(tmp_path, 'refused')
    world = install(monkeypatch, tmp_path, [refused_dialog_launch('refused')])
    results = mod.run_batch([refused], tmp_path, 'run')
    assert results == {refused[0]: {'open': 'err:' + DIALOG_TITLE + ': ' + DIALOG_MESSAGE, 'saves': {}, 'hang': False}}
    assert world.now < 55, 'waited for the stall timeout after the only task was resolved'
    assert world.stops, 'AutoCAD was left running after the batch was resolved'
    assert 10 <= world.stops[0] - world.dismissals[0] < 14, 'grace is 10 s after resolution'
    assert len(world.launch_times) == 1


def test_s1_open_err_in_log_resolves_batch_at_once(tmp_path, monkeypatch):
    refused = task(tmp_path, 'refused', outputs=2)
    events = [{'at': 2, 'log': 'START\trefused.dxf\n'},
              {'at': 10, 'log': 'OPEN-ERR\trefused.dxf\tDrawing1.dwg\n' + saves_log('refused', refused[1], 'SAVE-SKIP')}]
    world = install(monkeypatch, tmp_path, [events])  # AutoCAD never reaches END or QUIT
    results = mod.run_batch([refused], tmp_path, 'run')
    assert results[refused[0]] == {'open': 'err:AutoCAD refused to open',
                                   'saves': {out: 'SAVE-SKIP' for out, _ in refused[1]}, 'hang': False}
    assert world.now < 35
    assert 10 <= world.stops[0] - 10 < 14, 'stop 10 s after the OPEN-ERR at 10 s'
    assert len(world.stops) == 1 and len(world.launch_times) == 1


def test_s1_opened_file_with_all_saves_resolves_batch_at_once(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened', outputs=3)
    log = ('START\topened.dxf\nOPEN-OK\topened.dxf\n'
           + saves_log('opened', opened[1][:1], 'SAVE-OK') + saves_log('opened', opened[1][1:2], 'SAVE-MISSING')
           + saves_log('opened', opened[1][2:], 'SAVE-SKIP'))
    events = [{'at': 2, 'log': 'START\topened.dxf\n'}, {'at': 8, 'log': log[len('START\topened.dxf\n'):]}]
    world = install(monkeypatch, tmp_path, [events])  # QUIT never takes effect
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]] == {'open': 'ok', 'saves': {opened[1][0][0]: 'OK', opened[1][1][0]: 'SAVE-MISSING',
                                                         opened[1][2][0]: 'SAVE-SKIP'}, 'hang': False}
    assert world.now < 35
    assert 18 <= world.stops[0] < 22
    assert len(world.stops) == 1


def test_s1_mixed_batch_waits_for_every_task(tmp_path, monkeypatch):
    refused = task(tmp_path, 'refused')
    opened = task(tmp_path, 'opened')
    events = [{'at': 2, 'log': 'START\trefused.dxf\nOPEN-ERR\trefused.dxf\tDrawing1.dwg\n'},
              {'at': 4, 'log': saves_log('refused', refused[1], 'SAVE-SKIP')},
              {'at': 30, 'log': opened_with_saves('opened', opened[1])}]
    world = install(monkeypatch, tmp_path, [events])
    results = mod.run_batch([refused, opened], tmp_path, 'run')
    assert results[refused[0]]['open'].startswith('err:') and results[opened[0]]['open'] == 'ok'
    assert not results[refused[0]]['hang'] and not results[opened[0]]['hang']
    assert 40 <= world.now < 55, 'must end once the last task resolves plus the 10 s grace'
    assert 40 <= world.stops[0] < 44
    assert len(world.stops) == 1


def test_s1_stop_wait_is_thirty_seconds(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened')
    events = [{'at': 2, 'log': opened_with_saves('opened', opened[1])}]
    world = install(monkeypatch, tmp_path, [events], hang_stop=True)
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]]['open'] == 'ok' and not results[opened[0]]['hang']
    assert len(world.stops) == 1
    assert 30 <= world.now - world.stops[0] < 33


def test_s1_script_that_ends_itself_is_not_stopped(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened')
    events = [{'at': 2, 'log': opened_with_saves('opened', opened[1]) + 'END\n', 'exit': True}]
    world = install(monkeypatch, tmp_path, [events])
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]]['open'] == 'ok'
    assert world.stops == []


def test_s1_resolved_batch_that_exits_within_grace_is_not_stopped(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened')
    events = [{'at': 2, 'log': 'START\topened.dxf\nOPEN-OK\topened.dxf\n'},
              {'at': 8, 'log': saves_log('opened', opened[1])},
              {'at': 14, 'log': 'END\n', 'exit': True}]  # QUIT takes six seconds after the last save
    world = install(monkeypatch, tmp_path, [events])
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]] == {'open': 'ok', 'saves': {opened[1][0][0]: 'OK'}, 'hang': False}
    assert world.stops == []
    assert world.now < 20


def test_s1_resolved_batch_that_never_exits_is_stopped_after_ten_seconds(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened')
    events = [{'at': 2, 'log': 'START\topened.dxf\nOPEN-OK\topened.dxf\n'},
              {'at': 8, 'log': saves_log('opened', opened[1])}]
    world = install(monkeypatch, tmp_path, [events])
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]]['open'] == 'ok' and not results[opened[0]]['hang']
    assert len(world.stops) == 1
    assert 18 <= world.stops[0] < 22, 'stop no earlier than 10 s after the last save, and well before the stall'
    assert world.now < 30


def test_s1_unresolved_batch_with_growing_log_is_not_cut_short(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened', outputs=3)
    first, second, third = opened[1]
    events = [{'at': 2, 'log': 'START\topened.dxf\nOPEN-OK\topened.dxf\n'},
              {'at': 25, 'log': saves_log('opened', [first])},
              {'at': 55, 'log': saves_log('opened', [second])},
              {'at': 85, 'log': saves_log('opened', [third]) + 'END\n', 'exit': True}]
    world = install(monkeypatch, tmp_path, [events])
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]] == {'open': 'ok', 'saves': {first[0]: 'OK', second[0]: 'OK', third[0]: 'OK'}, 'hang': False}
    assert world.stops == [] and len(world.launch_times) == 1
    assert world.now >= 85


def test_s1_unresolved_idle_batch_still_ends_at_stall_with_same_results(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened', outputs=2)
    events = [{'at': 2, 'log': 'START\topened.dxf\nOPEN-OK\topened.dxf\n' + saves_log('opened', opened[1][:1])}]
    world = install(monkeypatch, tmp_path, [events])
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]] == {'open': 'ok', 'saves': {opened[1][0][0]: 'OK'}, 'hang': True,
                                  'reason': 'AutoCAD stalled waiting for file'}
    assert world.now >= 120
    assert len(world.stops) == 1


# ---------------------------------------------------------------- S2


def second_launch_succeeds(name, outs):
    return [{'at': 2, 'log': opened_with_saves(name, outs) + 'END\n', 'exit': True}]


def test_s2_quiet_after_dismissed_dialog_restarts_the_rest(tmp_path, monkeypatch):
    refused = task(tmp_path, 'refused')
    rest = task(tmp_path, 'rest')
    world = install(monkeypatch, tmp_path, [refused_dialog_launch('refused'), second_launch_succeeds('rest', rest[1])])
    results = mod.run_batch([refused, rest], tmp_path, 'run')
    assert results[refused[0]] == {'open': 'err:' + DIALOG_TITLE + ': ' + DIALOG_MESSAGE, 'saves': {}, 'hang': False}
    assert results[rest[0]] == {'open': 'ok', 'saves': {rest[1][0][0]: 'OK'}, 'hang': False}
    assert len(world.launch_times) == 2 and len(world.stops) == 1
    assert world.now < 75, 'waited for the full stall after the dismissed dialog'
    assert world.stops[0] - world.dismissals[0] >= 30, 'default quiet period after a dialog is 30 s'


def test_s2_uses_the_configured_quiet_period(tmp_path, monkeypatch):
    refused = task(tmp_path, 'refused')
    rest = task(tmp_path, 'rest')
    world = install(monkeypatch, tmp_path, [refused_dialog_launch('refused'), second_launch_succeeds('rest', rest[1])],
                    settings={'autocad_after_dialog_seconds': 8})
    results = mod.run_batch([refused, rest], tmp_path, 'run')
    assert results[rest[0]]['open'] == 'ok' and not results[rest[0]]['hang']
    assert 8 <= world.stops[0] - world.dismissals[0] < 20
    assert world.now < 50


def test_s2_log_growth_after_dismissal_resets_the_quiet_timer(tmp_path, monkeypatch):
    refused = task(tmp_path, 'refused')
    rest = task(tmp_path, 'rest')
    events = refused_dialog_launch('refused', extra=[
        {'after_dismiss': 20, 'log': 'START\trest.dxf\n'},
        {'after_dismiss': 45, 'log': 'OPEN-OK\trest.dxf\n'},
        {'after_dismiss': 60, 'log': saves_log('rest', rest[1]) + 'END\n', 'exit': True}])
    world = install(monkeypatch, tmp_path, [events])
    results = mod.run_batch([refused, rest], tmp_path, 'run')
    assert results[rest[0]] == {'open': 'ok', 'saves': {rest[1][0][0]: 'OK'}, 'hang': False}
    assert results[refused[0]]['open'].startswith('err:')
    assert world.stops == [] and len(world.launch_times) == 1


def test_s2_stall_rule_still_applies_when_it_comes_first(tmp_path, monkeypatch):
    refused = task(tmp_path, 'refused')
    rest = task(tmp_path, 'rest')
    world = install(monkeypatch, tmp_path, [refused_dialog_launch('refused'), second_launch_succeeds('rest', rest[1])],
                    settings={'autocad_stall_seconds': 20, 'autocad_after_dialog_seconds': 1000})
    results = mod.run_batch([refused, rest], tmp_path, 'run')
    assert results[rest[0]]['open'] == 'ok' and not results[rest[0]]['hang']
    assert 20 <= world.stops[0] - world.dismissals[0] < 25


# ---------------------------------------------------------------- S3


def test_s3_no_script_detected_at_default_start_seconds(tmp_path, monkeypatch):
    first, second = task(tmp_path, 'first'), task(tmp_path, 'second')
    world = install(monkeypatch, tmp_path, [[]])  # AutoCAD opens but never runs the script
    results = mod.run_batch([first, second], tmp_path, 'run')
    for src, _ in (first, second):
        assert results[src] == {'open': None, 'saves': {}, 'hang': True, 'reason': 'AutoCAD did not run the batch script'}
    assert len(world.stops) == 1 and len(world.launch_times) == 1
    assert 90 <= world.now < 105


def test_s3_uses_the_configured_start_seconds(tmp_path, monkeypatch):
    only = task(tmp_path, 'only')
    world = install(monkeypatch, tmp_path, [[]], settings={'autocad_start_seconds': 20})
    results = mod.run_batch([only], tmp_path, 'run')
    assert results[only[0]]['hang'] and results[only[0]]['reason'] == 'AutoCAD did not run the batch script'
    assert 20 <= world.now < 35


def test_s3_log_that_exists_is_not_ended_by_start_rule(tmp_path, monkeypatch):
    opened = task(tmp_path, 'opened', outputs=2)
    events = [{'at': 5, 'log': 'START\topened.dxf\n'},
              {'at': 40, 'log': 'OPEN-OK\topened.dxf\n'},
              {'at': 80, 'log': saves_log('opened', opened[1][:1])},
              {'at': 110, 'log': saves_log('opened', opened[1][1:]) + 'END\n', 'exit': True}]
    world = install(monkeypatch, tmp_path, [events], settings={'autocad_start_seconds': 20})
    results = mod.run_batch([opened], tmp_path, 'run')
    assert results[opened[0]] == {'open': 'ok', 'saves': {out: 'OK' for out, _ in opened[1]}, 'hang': False}
    assert world.stops == [] and world.now >= 110


def test_s3_idle_log_is_governed_by_stall_rule_only(tmp_path, monkeypatch):
    stuck = task(tmp_path, 'stuck')
    world = install(monkeypatch, tmp_path, [[{'at': 5, 'log': 'START\tstuck.dxf\n'}]],
                    settings={'autocad_start_seconds': 20})
    results = mod.run_batch([stuck], tmp_path, 'run')
    assert results[stuck[0]]['hang'] and results[stuck[0]]['reason'] == 'AutoCAD stalled waiting for file'
    assert world.now >= 120


def test_s3_does_not_apply_after_a_dismissed_dialog(tmp_path, monkeypatch):
    refused, rest = task(tmp_path, 'refused'), task(tmp_path, 'rest')
    # The modal open blocks the very first START, so no log exists after the dismissal.
    events = [{'at': 3, 'dialog': (DIALOG_TITLE, DIALOG_MESSAGE)}]
    world = install(monkeypatch, tmp_path, [events, second_launch_succeeds('rest', rest[1])],
                    settings={'autocad_start_seconds': 20, 'autocad_after_dialog_seconds': 1000})
    results = mod.run_batch([refused, rest], tmp_path, 'run')
    assert results[refused[0]]['open'].startswith('err:') and not results[refused[0]]['hang']
    assert results[rest[0]]['open'] == 'ok' and not results[rest[0]]['hang']
    assert world.dismissals and len(world.launch_times) == 2
    assert world.stops[0] - world.launch_times[0] >= 120 - 1, 'only the stall rule may end this launch'


# ---------------------------------------------------------------- S4


@pytest.mark.parametrize('key', ['autocad_after_dialog_seconds', 'autocad_start_seconds'])
@pytest.mark.parametrize('bad', [0, 0.0, -1, -0.5, True, False, '30', None, math.nan])
def test_s4_bad_values_raise_before_any_launch(tmp_path, monkeypatch, key, bad):
    only = task(tmp_path, 'only')
    world = install(monkeypatch, tmp_path, [second_launch_succeeds('only', only[1])], settings={key: bad})
    with pytest.raises(ValueError, match=key):
        mod.run_batch([only], tmp_path, 'run')
    assert world.powershell_calls == 0


@pytest.mark.parametrize('key, good', [
    ('autocad_after_dialog_seconds', 1), ('autocad_after_dialog_seconds', 0.5),
    ('autocad_after_dialog_seconds', 30), ('autocad_after_dialog_seconds', 90.0),
    # The fake writes its first log line at 2 s, so start values stay above that.
    ('autocad_start_seconds', 5), ('autocad_start_seconds', 2.5),
    ('autocad_start_seconds', 30), ('autocad_start_seconds', 90.0)])
def test_s4_good_values_are_accepted(tmp_path, monkeypatch, key, good):
    only = task(tmp_path, 'only')
    install(monkeypatch, tmp_path, [second_launch_succeeds('only', only[1])], settings={key: good})
    assert mod.run_batch([only], tmp_path, 'run')[only[0]]['open'] == 'ok'


def test_s4_absent_keys_use_defaults(tmp_path, monkeypatch):
    only = task(tmp_path, 'only')
    install(monkeypatch, tmp_path, [second_launch_succeeds('only', only[1])])
    assert 'autocad_after_dialog_seconds' not in mod.SETTINGS and 'autocad_start_seconds' not in mod.SETTINGS
    assert mod.run_batch([only], tmp_path, 'run')[only[0]]['open'] == 'ok'


def test_s4_example_settings_carry_both_keys():
    import json
    from programs.settings import ROOT
    example = json.loads((ROOT / 'settings.example.json').read_text())
    assert example['autocad_after_dialog_seconds'] == 30
    assert example['autocad_start_seconds'] == 90


# ---------------------------------------------------------------- unchanged behavior


def test_script_text_and_launch_command_are_unchanged(tmp_path, monkeypatch):
    refused, opened = task(tmp_path, 'refused', 2), task(tmp_path, 'opened')
    seen = []
    world = install(monkeypatch, tmp_path, [[]])
    done = opened_with_saves('refused', refused[1]) + opened_with_saves('opened', opened[1]) + 'END\n'
    world.launches[0] = [{'at': 1, 'log': done, 'exit': True}]
    real = world.powershell
    monkeypatch.setattr(mod, 'powershell', lambda command: (seen.append(command), real(command))[1])
    mod.run_batch([refused, opened], tmp_path, 'run')
    text = (tmp_path / 'run.scr').read_bytes().decode('utf-8')
    assert text == mod.script([refused, opened], tmp_path / 'run.log', tmp_path)
    placeholder = lambda value: value.replace(mod.win(tmp_path), 'W')
    assert hashlib.sha256(placeholder(text).encode()).hexdigest() == SCRIPT_SHA256
    assert hashlib.sha256(placeholder(seen[0]).encode()).hexdigest() == LAUNCH_SHA256


def test_stop_command_text_is_unchanged(tmp_path, monkeypatch):
    # Reached today only through the stall path, so this passes now and must keep passing.
    only = task(tmp_path, 'only')
    seen = []
    world = install(monkeypatch, tmp_path, [[{'at': 5, 'log': 'START\tonly.dxf\n'}]])
    real = world.powershell
    monkeypatch.setattr(mod, 'powershell', lambda command: (seen.append(command), real(command))[1])
    mod.run_batch([only], tmp_path, 'run')
    assert STOP in seen


SCRIPT_SHA256 = 'cce6ac001e1c9963ffbb30ff347bdedc43d97b7e6402d3674edc692f6d786a45'
LAUNCH_SHA256 = '8d3f0b01e049d97d9f1a7ae9a4b3117d9be7725e57c636c2a711d5484cfdc6b9'
