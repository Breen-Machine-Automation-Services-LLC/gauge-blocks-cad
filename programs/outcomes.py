"""Classify a missing harness answer separately from a program refusal."""

import subprocess

from programs.privacy import scrub_detail


def reader_no_answer(reader, exc):
    """Recognize VM-control failures; all other exceptions belong to the harness."""
    if not isinstance(exc, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
        return None
    command = exc.cmd.split() if isinstance(exc.cmd, str) else exc.cmd
    if not command or command[0] != 'virsh':
        return None
    return (f'{reader} hung or did not reach the file: VM control failed: ' +
            scrub_detail(f'{type(exc).__name__}: {exc}'))


def is_hang(row):
    detail = row.get('detail', '') if isinstance(row, dict) else row
    return isinstance(detail, str) and any(
        f'{name} hung or did not reach the file' in detail
        for name in ('BricsCAD', 'AutoCAD', 'LibreDWG', 'ODA'))
