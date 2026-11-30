"""Guarded dispatch for selector extensions."""
from . import container_entity, mtext_content, header_value

SELECTORS = {'container_entity': container_entity, 'mtext_content': mtext_content,
             'header_value': header_value}
OLD_KINDS = {'identity', 'query_count', 'insert_attributes', 'linetype_pattern',
             'complex_pattern', 'table', 'block', 'layer_count', 'layout_count',
             'viewport_freeze', 'viewport_color', 'object', 'xdata', 'xrecord', 'group', 'feature_attr'}
if OLD_KINDS & SELECTORS.keys():
    raise ValueError('Overlapping selector kinds: ' + repr(OLD_KINDS & SELECTORS.keys()))

class SelectedMissing(KeyError):
    """The explicitly selected item is missing."""

class ReaderError(Exception):
    """An extension fails outside its declared missing-item boundary."""

class Handler:
    def __init__(self, module):
        self.module = module

    def call(self, method, *args):
        from checker.core import CheckerLimit
        try:
            return getattr(self.module, method)(*args)
        except (SelectedMissing, CheckerLimit):
            raise
        except Exception as error:
            raise ReaderError(f'{type(error).__name__}: {error}') from error

    def extract(self, doc, selector):
        return self.call('extract', doc, selector)

    def semantic_equal(self, doc, field, actual):
        return self.call('semantic_equal', doc, field, actual)

def lookup(kind):
    if kind in SELECTORS:
        return Handler(SELECTORS[kind])
    return None
