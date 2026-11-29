"""Kernel locks keep native provenance stable throughout a runner's work."""
from contextlib import contextmanager, ExitStack
from functools import wraps
from contextvars import ContextVar
import fcntl
import inspect
import os
import tempfile
from pathlib import Path


_owned = ContextVar('native_folder_locks', default=())


@contextmanager
def folder_lock(folder, shared=False):
    folder = Path(folder).resolve()
    key = (os.getpid(), str(folder))
    if any(held == key and (exclusive or shared) for held, exclusive in _owned.get()):
        yield
        return
    directory = folder.parent.parent / '.runner-locks'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (folder.parent.name + '-' + folder.name + '.lock')
    # Each holder owns a separate kernel lock so crash leftovers cannot name a live holder.
    fd, name = tempfile.mkstemp(prefix=path.name + f'.pid-{os.getpid()}-', dir=directory)
    owner = Path(name)
    with os.fdopen(fd, 'w') as identity, path.open('a+') as stream:
        fcntl.flock(identity, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            try:
                fcntl.flock(stream, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
            except BlockingIOError:
                holders = []
                for candidate in directory.glob(path.name + '.pid-*'):
                    if candidate == owner:
                        continue
                    try:
                        with candidate.open() as other:
                            try:
                                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            except BlockingIOError:
                                holders.append(candidate.name.split('.pid-', 1)[1].split('-', 1)[0])
                    except FileNotFoundError:
                        continue
                raise SystemExit(f'{folder}: locked by holder pid {", ".join(holders) or "unknown (holder exited)"}') from None
            token = _owned.set((*_owned.get(), (key, not shared)))
            try:
                yield
            finally:
                _owned.reset(token)
                fcntl.flock(stream, fcntl.LOCK_UN)
        finally:
            owner.unlink(missing_ok=True)


def native_run(writer):
    """Lock before planning and retain ownership through the final provenance write."""
    def decorate(function):
        signature = inspect.signature(function)
        @wraps(function)
        def locked(*args, **kwargs):
            root = signature.bind(*args, **kwargs).arguments.get('root')
            root = Path(root) if root is not None else function.__globals__.get('R', function.__globals__.get('ROOT'))
            with folder_lock(root / 'native' / writer):
                return function(*args, **kwargs)
        return locked
    return decorate


def cross_run(function):
    signature = inspect.signature(function)
    @wraps(function)
    def locked(*args, **kwargs):
        bound = signature.bind(*args, **kwargs).arguments
        root = bound.get('source_root') or bound.get('root') or function.__globals__['R']
        folder = function.__globals__['PAIRS'][bound['pair']][0]
        with folder_lock(Path(root) / folder, shared=True):
            return function(*args, **kwargs)
    return locked


@contextmanager
def cross_sources(root, pairs, declarations):
    with ExitStack() as stack:
        for folder in sorted({declarations[pair][0] for pair in pairs}):
            stack.enter_context(folder_lock(Path(root) / folder, shared=True))
        yield
