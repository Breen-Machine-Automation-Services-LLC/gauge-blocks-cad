"""Explicit pair selections require opt-in flags before any program work."""
from pathlib import Path
import contextlib
import io
import sys
from unittest.mock import patch
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import regenerate


@pytest.mark.parametrize('pair,flag', [
    ('ezdxf__bricscad', '--with-bricscad'),
    ('oda__bricscad', '--with-bricscad'),
    ('autocad__bricscad', '--with-bricscad'),
    ('ezdxf__autocad', '--with-autocad'),
    ('bricscad__autocad', '--with-autocad'),
])
@pytest.mark.parametrize('dry', [[], ['--dry-run']])
def test_explicit_pairs_require_flags(pair, flag, dry):
    err = io.StringIO()
    with patch.object(sys, 'argv', ['regenerate.py', '--pairs', pair] + dry), contextlib.redirect_stderr(err):
        with pytest.raises(SystemExit) as exc:
            regenerate.main()
    assert exc.value.code == 2
    assert pair in err.getvalue() and flag in err.getvalue()


@pytest.mark.parametrize('args,expected', [
    ([], None),
    (['--pairs', 'ezdxf__bricscad', '--with-bricscad'], ['ezdxf__bricscad']),
    (['--pairs', 'ezdxf__autocad', '--with-autocad'], ['ezdxf__autocad']),
    (['--pairs', 'cadcraft__oda', '--with-cadcraft'], ['cadcraft__oda']),
])
def test_dry_run_pair_selection(args, expected):
    from generators import run_cross
    if expected is None:
        expected = [p for p in run_cross.PAIRS if p.split('__')[1] not in ('bricscad', 'autocad') and not p.startswith('cadcraft__')]
    empty = dict(resave=[], rescore=[], carried=[], gaps=[])
    with contextlib.ExitStack() as stack:
        for name in ('regenerate.plan', 'generators.run_features.plan', 'generators.run_bricscad.plan', 'generators.run_autocad.plan', 'generators.run_cadcraft.plan'):
            stack.enter_context(patch(name, return_value=empty))
        planned = stack.enter_context(patch('generators.run_cross.plan', return_value=empty))
        stack.enter_context(patch.object(sys, 'argv', ['regenerate.py', '--dry-run'] + args))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        regenerate.main()
    assert [call.args[0] for call in planned.call_args_list] == expected
