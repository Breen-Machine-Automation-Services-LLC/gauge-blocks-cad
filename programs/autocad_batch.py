"""Drive AutoCAD LT in an interactive guest session, one locked batch at a time."""
import base64
import fcntl
import json
import math
import subprocess
import time
import uuid
from pathlib import Path, PureWindowsPath
from programs.settings import SETTINGS

TRANSFER = Path(SETTINGS.get('autocad_transfer', '/srv/vm-transfer/autocad'))
WINDOWS = SETTINGS.get('autocad_transfer_windows', 'Z:\\')
DOMAIN = SETTINGS.get('autocad_domain', 'autocad')
USER = SETTINGS.get('autocad_user', 'bmas')






def helpers(log):
    return [
        f'(defun acb-log (lst / f s) (setq f (open {quote(log)} "a") s (car lst)) (foreach x (cdr lst) (setq s (strcat s "\\t" x))) (write-line s f) (close f))',
        '(defun acb-check (expect) (setq acb-ok (= (strcase (getvar "DWGNAME")) (strcase expect))) (if acb-ok (acb-log (list "OPEN-OK" expect)) (acb-log (list "OPEN-ERR" expect (getvar "DWGNAME")))))',
        '(defun acb-save (expect out args) (if acb-ok (progn (if (findfile out) (vl-file-delete out)) (apply \'command (append (list "_.SAVEAS") args (list out))) (acb-log (list (if (findfile out) "SAVE-OK" "SAVE-MISSING") expect out))) (acb-log (list "SAVE-SKIP" expect out))))']


def script(tasks, log, logdir):
    lines = ['FILEDIA', '0', 'CMDDIA', '0', 'SDI', '1', '(setvar "LOGFILEPATH" ' + quote(win(logdir)) + ')', 'LOGFILEON']
    h = helpers(win(log))
    for source, outputs in tasks:
        name = Path(source).name
        lines += h + [f'(acb-log (list "START" {quote(name)}))', 'OPEN', win(source).replace('/', '\\')] + h
        lines += [f'(acb-check {quote(name)})']
        for output, spec in outputs:
            fmt, version, encoding = spec
            args = [version] if fmt == 'DWG' else ['DXF', 'Version', version, 'Binary' if encoding == 'binary' else '']
            lines.append(f'(acb-save {quote(name)} {quote(win(output))} \'(' + ' '.join(map(quote, args)) + '))')
    lines += h + ['(acb-log (list "END"))', 'QUIT', 'N']
    return '\r\n'.join(lines) + '\r\n'


def reason(source, logdir):
    stem = Path(source).stem
    for path in sorted(Path(logdir).glob(stem + '*.log')):
        suffix = path.stem[len(stem):]
        if suffix and stem[-1:].isdigit() and suffix[0].isdigit(): continue
        data = path.read_bytes()
        encoding = 'utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else ('utf-16-le' if b'\x00' in data[:100] else 'utf-8')
        lines = data.decode(encoding, errors='replace').splitlines()
        for index, line in enumerate(lines):
            lowered = line.lower()
            if not line.lstrip().startswith('[') and ('error' in lowered or 'invalid' in lowered):
                selected = []
                for part in lines[index:index + 4]:
                    selected.append(part.strip())
                    if 'discarded' in part.lower(): break
                return ' '.join(selected).strip()[:300]
    return 'AutoCAD refused to open'


def parse_log(log, tasks, logdir):
    names = {Path(src).name: src for src, _ in tasks}
    outputs = {win(out).lower(): out for _, outs in tasks for out, _ in outs}
    result = {}; current = None
    if not Path(log).exists(): return result
    for line in Path(log).read_text(errors='replace').splitlines():
        parts = line.split('\t'); event = parts[0]
        if event == 'START' and len(parts) > 1 and parts[1] in names:
            current = names[parts[1]]; result[current] = {'open': None, 'saves': {}, 'hang': False}
        elif current and event == 'OPEN-OK': result[current]['open'] = 'ok'
        elif current and event == 'OPEN-ERR': result[current]['open'] = 'err:' + reason(current, logdir)
        elif current and event in ('SAVE-OK', 'SAVE-MISSING', 'SAVE-SKIP') and len(parts) > 2:
            out = outputs.get(parts[2].replace('\\', '/').lower())
            if out is not None: result[current]['saves'][out] = 'OK' if event == 'SAVE-OK' else event
        elif event == 'END': current = None
    return result


def agent(payload):
    proc = subprocess.run(['virsh', '-c', 'qemu:///session', 'qemu-agent-command', DOMAIN, json.dumps(payload), '--timeout', '30'], capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)['return']


def powershell(command):
    encoded = base64.b64encode(command.encode('utf-16-le')).decode()
    return agent({'execute': 'guest-exec', 'arguments': {'path': 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe', 'arg': ['-NoProfile', '-EncodedCommand', encoded], 'capture-output': True}})['pid']


def status(pid):
    return agent({'execute': 'guest-exec-status', 'arguments': {'pid': pid}})


# Search AutoCAD windows and their descendant windows for modal dialogs.
DIALOG_WINDOWS = r"""Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$ids = @(Get-Process acadlt -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$windows = [System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
foreach ($top in $windows) {
    if ($ids -notcontains $top.Current.ProcessId) { continue }
    $windowCondition = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)
    $candidates = @($top) + @($top.FindAll([System.Windows.Automation.TreeScope]::Descendants, $windowCondition))
    foreach ($w in $candidates) {
    $wp = $null
    if (-not $w.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern, [ref]$wp) -or -not $wp.Current.IsModal) { continue }
    $children = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $texts = @($children | Where-Object { $_.Current.ClassName -eq 'Static' -or $_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Text } | ForEach-Object { $_.Current.Name })
    $buttons = @($children | Where-Object { $_.Current.ClassName -eq 'Button' -or $_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button })
"""
DIALOG_PROBE = DIALOG_WINDOWS + r"""
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    @{title=$w.Current.Name; message=($texts -join ' '); buttons=@($buttons | ForEach-Object { $_.Current.Name }); owner='acadlt'; modal=$true} | ConvertTo-Json -Compress
    return
}
}
"""


def dialog_dismissal(title, message, button):
    literal = lambda value: "'" + value.replace("'", "''") + "'"
    return r'''Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class DialogWin32 {
    [DllImport("user32.dll")]
    public static extern IntPtr SendMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
}
'@
''' + DIALOG_WINDOWS + "\n    if ($w.Current.Name -ne " + literal(title) + " -or ($texts -join ' ') -ne " + literal(message) + ") { return }\n" + "    foreach ($b in $buttons) { if ($b.Current.Name.Replace('&', '') -eq " + literal(button) + r''') {
        $invoke = $null
        if ($b.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$invoke)) {
            $invoke.Invoke()
        } else {
            [void][DialogWin32]::SendMessage([IntPtr]$b.Current.NativeWindowHandle, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)
        }
        break
    } }
    return
}
}
'''


def interactive_dialog(command, work):
    """Run UI Automation on the user's desktop and return JSON through the share."""
    token = 'acb-dialog-' + uuid.uuid4().hex
    script_path = win(Path(work) / (token + '.ps1'))
    result_path = win(Path(work) / (token + '.json'))
    literal = lambda value: "'" + value.replace("'", "''") + "'"
    # The result appears atomically so the guest never reads a partial JSON record.
    body = ("$ErrorActionPreference = 'Stop'\ntry {\n$result = & {\n" + command
            + "\n}\nif (-not $result) { $result = 'null' }\n"
            + "$result | Set-Content -LiteralPath " + literal(result_path + '.tmp')
            + " -Encoding UTF8\nMove-Item -LiteralPath " + literal(result_path + '.tmp')
            + " -Destination " + literal(result_path) + " -Force\n} catch {\n"
            + "'null' | Set-Content -LiteralPath " + literal(result_path + '.tmp')
            + " -Encoding UTF8\nMove-Item -LiteralPath " + literal(result_path + '.tmp')
            + " -Destination " + literal(result_path) + " -Force\n}\n")
    encoded = base64.b64encode(body.encode('utf-8-sig')).decode()
    return ("$ErrorActionPreference='Stop'; $task=" + literal(token)
            + "; $script=" + literal(script_path) + "; $result=" + literal(result_path)
            + "; [IO.File]::WriteAllBytes($script, [Convert]::FromBase64String('" + encoded + "')); "
            + "$a=New-ScheduledTaskAction -Execute 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe' "
            + "-Argument ('-NoProfile -ExecutionPolicy Bypass -File \"' + $script + '\"'); "
            + "$p=New-ScheduledTaskPrincipal -UserId " + literal(USER) + " -LogonType Interactive; "
            + "try { Register-ScheduledTask -TaskName $task -Action $a -Principal $p -Force | Out-Null; "
            + "& ('Start-' + 'ScheduledTask') -TaskName $task; "
            + "$deadline=[DateTime]::UtcNow.AddSeconds(20); "
            + "while (-not (Test-Path -LiteralPath $result) -and [DateTime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 100 }; "
            + "[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false); "
            + "if (Test-Path -LiteralPath $result) { Get-Content -LiteralPath $result -Raw } else { 'null' } "
            + "} finally { Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue; "
            + "Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue; "
            + "Remove-Item -LiteralPath $script,$result,($result + '.tmp') -Force -ErrorAction SilentlyContinue } "
            + "\n# UI operation: " + command.replace('\n', '\n# '))


def probe_dialog(work):
    pid = powershell(interactive_dialog(DIALOG_PROBE, work))
    deadline = time.monotonic() + 30
    while True:
        state = status(pid)
        if state.get('exited'):
            try:
                return json.loads(base64.b64decode(state.get('out-data', '')).decode('utf-8-sig'))
            except (ValueError, UnicodeError):
                return None
        if time.monotonic() >= deadline:
            return None
        time.sleep(1)


def run_batch(tasks, work, tag='acb'):
    work = Path(work); work.mkdir(parents=True, exist_ok=True); TRANSFER.mkdir(parents=True, exist_ok=True)
    all_results = {}; todo = list(tasks); chunk = int(SETTINGS.get('autocad_chunk', 40)); stall = float(SETTINGS.get('autocad_stall_seconds', 120))
    probe_delay = min(float(SETTINGS.get('autocad_dialog_probe_seconds', 15)), stall / 2)
    if chunk < 1 or stall <= 0 or probe_delay <= 0: raise ValueError('Invalid AutoCAD batch settings')
    for key, default in (('autocad_after_dialog_seconds', 30), ('autocad_start_seconds', 90)):
        value = SETTINGS.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError('Invalid ' + key)
    after_dialog = SETTINGS.get('autocad_after_dialog_seconds', 30)
    start = SETTINGS.get('autocad_start_seconds', 90)
    with (TRANSFER / '.autocad.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        while todo:
            batch, todo = todo[:chunk], todo[chunk:]
            log = work / (tag + '.log'); log.unlink(missing_ok=True)
            scr = work / (tag + '.scr'); scr.write_bytes(script(batch, log, work).encode('utf-8'))
            ps = "$e=(Get-ChildItem 'C:\\Program Files\\Autodesk\\AutoCAD LT 2027' -Filter acadlt.exe | Select-Object -First 1).FullName; "
            ps += "$a=New-ScheduledTaskAction -Execute $e -Argument '/b \"" + win(scr) + "\"'; "
            ps += "$p=New-ScheduledTaskPrincipal -UserId '" + USER.replace("'", "''") + "' -LogonType Interactive; "
            ps += "Register-ScheduledTask -TaskName acadrun -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName acadrun; Start-Sleep 5; while (Get-Process acadlt -ErrorAction SilentlyContinue) { Start-Sleep 2 }; Unregister-ScheduledTask -TaskName acadrun -Confirm:$false"
            dialogs = {}
            pid = powershell(ps); last_size = 0; last = time.monotonic(); last_probe = last; launched = last
            dialog_last = None; resolved_at = None
            while True:
                size = log.stat().st_size if log.exists() else 0
                if size != last_size:
                    last_size = size; last = time.monotonic()
                    if dialog_last is not None: dialog_last = last
                parsed_now = parse_log(log, batch, work)
                pending = [src for src, outs in batch if src in parsed_now and src not in dialogs and parsed_now[src]['open'] is None]
                if not parsed_now:
                    # A modal open can prevent the script from writing its first START.
                    pending = [src for src, outs in batch if src not in dialogs][:1]
                if pending and time.monotonic() - max(last, last_probe) >= probe_delay:
                    dialog = probe_dialog(work)
                    last_probe = time.monotonic()
                    if dialog and dialog.get('owner') == 'acadlt' and dialog.get('modal'):
                        title, message = dialog.get('title', ''), dialog.get('message', '')
                        buttons = [b.replace('&', '') for b in dialog.get('buttons', [])]
                        button = 'Yes' if 'cancel this open' in message.lower() and 'Yes' in buttons else 'OK' if 'OK' in buttons else None
                        if button:
                            dialogs[pending[-1]] = {'open': 'err:' + title + ': ' + message, 'saves': {}, 'hang': False}
                            powershell(interactive_dialog(dialog_dismissal(title, message, button), work))
                            last = time.monotonic()
                            dialog_last = last
                state = status(pid)
                resolved = all(src in dialogs or (src in parsed_now and (
                    (parsed_now[src]['open'] or '').startswith('err:') or
                    (parsed_now[src]['open'] == 'ok' and all(out in parsed_now[src]['saves'] for out, _ in outs))))
                    for src, outs in batch)
                now = time.monotonic()
                if resolved and resolved_at is None: resolved_at = now
                if state.get('exited'): break
                if resolved_at is not None:
                    if now - resolved_at >= 10: break
                elif (now - last >= stall or
                      (dialog_last is not None and now - dialog_last >= after_dialog) or
                      (not log.exists() and not dialogs and now - launched >= start)): break
                time.sleep(1)
            parsed = parse_log(log, batch, work); parsed.update(dialogs); all_results.update(parsed)
            no_script = not log.exists() and not dialogs
            unfinished = [(src, outs) for src, outs in batch if src not in parsed or not ((parsed[src]['open'] or '').startswith('err:') or (parsed[src]['open'] == 'ok' and all(out in parsed[src]['saves'] for out, _ in outs)))]
            if unfinished or not state.get('exited'):
                stop_pid = powershell('Stop-Process -Name acadlt -Force -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName acadrun -Confirm:$false -ErrorAction SilentlyContinue')
                deadline = time.monotonic() + 30
                timeout_reason = None
                while not status(stop_pid).get('exited'):
                    if time.monotonic() >= deadline:
                        timeout_reason = 'AutoCAD stop command timed out'
                        break
                    time.sleep(1)
                while not status(pid).get('exited'):
                    if time.monotonic() >= deadline:
                        timeout_reason = timeout_reason or 'AutoCAD launcher did not exit'
                        break
                    time.sleep(1)
                # Canceling an open can stop the script before its next START.
                restart = bool(dialogs) and bool(unfinished) and unfinished[0][0] not in parsed
                if not unfinished:
                    affected = []
                elif timeout_reason:
                    affected = unfinished + todo
                    todo = []
                elif no_script:
                    affected = unfinished
                elif restart:
                    affected = []
                    todo = unfinished + todo
                else:
                    affected = unfinished[:1]
                    todo = unfinished[1:] + todo
                failure_reason = timeout_reason or (
                    'AutoCAD did not run the batch script' if no_script
                    else 'AutoCAD stalled waiting for file')
                for src, outs in affected:
                    entry = all_results.setdefault(src, {'open': None, 'saves': {}, 'hang': False})
                    entry.update(hang=True, reason=failure_reason)
                for pattern in ('*.dwl', '*.dwl2'):
                    for path in work.rglob(pattern): path.unlink(missing_ok=True)
    return all_results




def run_native_session(topic, work):
    """Run one authoring session; return whether folder growth stalled."""
    work = Path(work)
    scr = work / 'native.scr'
    scr.write_bytes(native_script(topic, work).encode('utf-8'))
    ps = "$e=(Get-ChildItem 'C:\\Program Files\\Autodesk\\AutoCAD LT 2027' -Filter acadlt.exe | Select-Object -First 1).FullName; "
    ps += "$a=New-ScheduledTaskAction -Execute $e -Argument '/b \"" + win(scr) + "\"'; "
    ps += "$p=New-ScheduledTaskPrincipal -UserId '" + USER.replace("'", "''") + "' -LogonType Interactive; "
    ps += "Register-ScheduledTask -TaskName acadrun -Action $a -Principal $p -Force | Out-Null; Start-ScheduledTask -TaskName acadrun; Start-Sleep 5; while (Get-Process acadlt -ErrorAction SilentlyContinue) { Start-Sleep 2 }; Unregister-ScheduledTask -TaskName acadrun -Confirm:$false"
    stall = float(SETTINGS.get('autocad_stall_seconds', 120))
    if stall <= 0:
        raise ValueError('Invalid AutoCAD stall setting')
    pid = powershell(ps)
    last_size = -1
    last = time.monotonic()
    while True:
        size = sum(p.stat().st_size for p in (work / 'out').iterdir() if p.is_file())
        if size > last_size:
            last = time.monotonic()
        last_size = size
        if status(pid).get('exited'):
            return False
        if time.monotonic() - last >= stall:
            stop = powershell('Stop-Process -Name acadlt -Force -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName acadrun -Confirm:$false -ErrorAction SilentlyContinue')
            deadline = time.monotonic() + 30
            while not (status(stop).get('exited') and status(pid).get('exited')):
                if time.monotonic() >= deadline:
                    raise TimeoutError('AutoCAD authoring stop timed out')
                time.sleep(1)
            return True
        time.sleep(1)


def run_native(topics, work):
    """Run each topic under the batch lock and report unfinished sessions."""
    work = Path(work)
    TRANSFER.mkdir(parents=True, exist_ok=True)
    failures = {}
    with (TRANSFER / '.autocad.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for topic, intent in topics:
            log = work / 'out' / (topic + '.build.log')
            log.unlink(missing_ok=True)
            for attempt in range(2):
                stalled = run_native_session((topic, intent), work)
                if stalled:
                    for pattern in ('*.dwl', '*.dwl2'):
                        for path in (work / 'out').glob(pattern):
                            path.unlink(missing_ok=True)
                if log.exists():
                    break
            lines = log.read_text(errors='replace').splitlines() if log.exists() else []
            if not log.exists():
                failures[topic] = 'AutoCAD did not start this drawing'
            elif stalled:
                failures[topic] = 'AutoCAD stalled while building this drawing'
            elif 'end' not in lines:
                failures[topic] = 'AutoCAD stopped before finishing this drawing'
    return failures


def native_script(topic, work):
    from generators.authoring_autocad import native_script as render
    return render(topic, work, win)


def quote(value):
    from generators.authoring_common import quote as render
    return render(value)


def win(path):
    from generators.authoring_common import win as render
    return render(path, TRANSFER, WINDOWS)
