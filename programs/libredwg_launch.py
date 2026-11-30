"""Constrain tool inputs and terminate complete process groups on timeout."""
from dataclasses import dataclass
from pathlib import Path
import os
import signal
import subprocess
import time

@dataclass
class LaunchResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False

class Launcher:
    def now(self):
        return time.monotonic()

    def run(self, argv, cwd, env, timeout):
        cwd = Path(cwd).resolve()
        source = Path(__file__).resolve().parents[1] / 'generators/libredwg'
        # Options take paths only for output and the final authored input.
        for arg in argv[1:]:
            if '/' in str(arg) or str(arg).endswith(('.json', '.dwg', '.dxf', '.dwgadd')):
                path = (cwd / arg).resolve()
                if not path.is_relative_to(cwd) and not path.is_relative_to(source):
                    raise ValueError('recipe_error: foreign input path ' + str(arg))
        process = subprocess.Popen(list(map(str, argv)), cwd=cwd, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, errors="replace", start_new_session=True)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
            return LaunchResult(process.returncode, stdout, stderr)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            return LaunchResult(process.returncode, stdout, stderr, True)
