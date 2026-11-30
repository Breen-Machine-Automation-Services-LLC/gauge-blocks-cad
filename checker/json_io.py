"""Serialize published JSON with finite numbers and useful error locations."""
import json
import math
from pathlib import Path


def dumps(value, *, path, **kwargs):
    """Reject non-finite values before serialization, naming the output and field."""
    def inspect(node, location, field=None):
        if isinstance(node, dict):
            field = node.get('field', field)
            for key, child in node.items():
                inspect(child, f'{location}.{key}', field)
        elif isinstance(node, (list, tuple)):
            for index, child in enumerate(node):
                inspect(child, f'{location}[{index}]', field)
        elif isinstance(node, float) and not math.isfinite(node):
            label = f', field {field}' if field is not None else ''
            raise ValueError(f'{path}{label}: non-finite number at {location}')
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
