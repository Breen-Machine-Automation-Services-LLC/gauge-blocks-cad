"""Classify a missing harness answer separately from a program refusal."""


def is_hang(row):
    detail = row.get('detail', '') if isinstance(row, dict) else row
    return isinstance(detail, str) and any(
        f'{name} hung or did not reach the file' in detail
        for name in ('BricsCAD', 'AutoCAD', 'LibreDWG'))
