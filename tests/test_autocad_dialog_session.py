"""Interactive dialog dispatch and stall gating use synthetic guest boundaries."""
import base64
import re
from types import SimpleNamespace

from programs import autocad_batch as mod


def test_interactive_dialog_uses_share_and_interactive_principal(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, 'TRANSFER', tmp_path)
    monkeypatch.setattr(mod, 'USER', "synthetic'user")
    for command in (mod.DIALOG_PROBE, mod.dialog_dismissal('Message', 'Invalid drawing: é', 'OK')):
        ps = mod.interactive_dialog(command, tmp_path)
        payload = base64.b64decode(re.search(r"FromBase64String\('([^']+)'\)", ps)[1])
        assert payload.startswith(b'\xef\xbb\xbf')
        body = payload.decode('utf-8-sig')
        assert command in body
        assert "-UserId 'synthetic''user' -LogonType Interactive" in ps
        assert 'New-ScheduledTaskAction' in ps
        assert 'AddSeconds(20)' in ps and 'finally' in ps
        assert 'Unregister-ScheduledTask' in ps
        assert mod.win(tmp_path) in ps
        assert 'Set-Content' in body and 'Move-Item' in body
        assert 'Get-Content -LiteralPath $result -Raw' in ps


def test_dialog_operations_search_descendant_windows():
    for command in (mod.DIALOG_PROBE, mod.dialog_dismissal('Message', 'Invalid drawing', 'OK')):
        assert '$ids -notcontains $top.Current.ProcessId' in command
        assert '[System.Windows.Automation.AutomationElement]::ControlTypeProperty' in command
        assert '[System.Windows.Automation.ControlType]::Window' in command
        assert '$top.FindAll([System.Windows.Automation.TreeScope]::Descendants, $windowCondition)' in command
        assert '@($top) + @(' in command
        assert '$wp.Current.IsModal' in command


def test_dialog_probe_reads_control_classes():
    assert "Current.ClassName -eq 'Static'" in mod.DIALOG_PROBE
    assert "Current.ClassName -eq 'Button'" in mod.DIALOG_PROBE
    assert '[System.Windows.Automation.ControlType]::Text' in mod.DIALOG_PROBE
    assert '[System.Windows.Automation.ControlType]::Button' in mod.DIALOG_PROBE


def test_dialog_dismissal_falls_back_to_win32_click():
    command = mod.dialog_dismissal('Message', 'Invalid drawing', 'OK')
    assert 'TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern' in command
    assert '$invoke.Invoke()' in command
    assert 'DllImport("user32.dll")' in command
    assert 'SendMessage([IntPtr]$b.Current.NativeWindowHandle, 0x00F5' in command


def test_growing_log_never_probes(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, 'TRANSFER', tmp_path)
    monkeypatch.setattr(mod, 'SETTINGS', {'autocad_stall_seconds': 60})
    elapsed = [0]
    monkeypatch.setattr(mod, 'time', SimpleNamespace(
        monotonic=lambda: elapsed[0], sleep=lambda seconds: elapsed.__setitem__(0, elapsed[0] + seconds)))
    source = str(tmp_path / 'synthetic.dwg')
    log = tmp_path / 'acb.log'
    commands = []

    def ps(command):
        commands.append(command)
        log.write_text('START\tsynthetic.dwg\n')
        return 1

    def status(pid):
        with log.open('a') as stream:
            # Partial lines count as growth, too.
            stream.write('progress')
            if elapsed[0] >= 35:
                stream.write('\nOPEN-OK\tsynthetic.dwg\nEND\n')
        return {'exited': elapsed[0] >= 35}

    monkeypatch.setattr(mod, 'powershell', ps)
    monkeypatch.setattr(mod, 'status', status)
    results = mod.run_batch([(source, [])], tmp_path)
    assert results[source]['open'] == 'ok'
    assert len(commands) == 1
