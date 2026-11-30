"""Read serialized header values with typed, relative comparisons."""
import math
from numbers import Real

def extract(doc, selector):
    from . import SelectedMissing
    from checker.core import CheckerLimit
    if 'attr' in selector:
        raise CheckerLimit('Unsupported header attribute: ' + selector['attr'])
    name = selector['name']
    if name not in doc.header:
        raise SelectedMissing(name)
    value = doc.header[name]
    if not isinstance(value, (str, Real)):
        value = list(value)
        if len(value) == 2:
            value.append(0.0)
    return value

def semantic_equal(doc, field, actual):
    from checker.core import name_key
    expected = field['value']
    if field['selector']['name'] in {'$DIMLTYPE', '$DIMLTEX1', '$DIMLTEX2'}:
        return isinstance(actual, str) and isinstance(expected, str) and name_key(actual) == name_key(expected)
    def same(a, b):
        if isinstance(a, bool) or isinstance(b, bool):
            return type(a) is type(b) and a == b
        if isinstance(b, int):
            return isinstance(a, int) and a == b
        if isinstance(a, Real) and isinstance(b, Real):
            return math.isclose(a, b, rel_tol=field['relative_tolerance'], abs_tol=field['tolerance'])
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
        return isinstance(a, str) and isinstance(b, str) and a == b
    return same(actual, expected)
