"""Serialize published JSON with finite numbers and useful error locations."""
import json
import math
from pathlib import Path


def dumps(value, *, path, **kwargs):
    """Reject non-finite numbers and local paths, naming the output and field."""
    from programs.privacy import scan_local_paths

    def inspect(node, location, field=None):
        if isinstance(node, dict):
            field = node.get('field', field)
            for key, child in node.items():
                if isinstance(key, str) and scan_local_paths(key.encode('utf-8')):
                    label = f', field {field}' if field is not None else ''
                    raise ValueError(f'{path}{label}: local path key {key} at {location}')
                inspect(child, f'{location}.{key}', field)
        elif isinstance(node, (list, tuple)):
            for index, child in enumerate(node):
                inspect(child, f'{location}[{index}]', field)
        elif isinstance(node, float) and not math.isfinite(node):
            label = f', field {field}' if field is not None else ''
            raise ValueError(f'{path}{label}: non-finite number at {location}')
        elif isinstance(node, str) and scan_local_paths(node.encode('utf-8')):
            label = f', field {field}' if field is not None else ''
            raise ValueError(f'{path}{label}: local path at {location}')
    inspect(value, '$')
    kwargs['allow_nan'] = False
    try:
        return json.dumps(value, **kwargs)
    except ValueError as error:
        raise ValueError(f'{path}: {error}') from error


def write_json(path, value, **kwargs):
    """Validate the complete payload before creating or changing the output file."""
    path = Path(path)
    text = dumps(value, path=path, **kwargs) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
