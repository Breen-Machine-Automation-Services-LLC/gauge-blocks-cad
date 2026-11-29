"""Static check of an AutoLISP topic file: balanced parentheses, mk-build defined, every intent feature named.

Usage: python -I generators/autolisp/check_lsp.py <topic> <intent_id>
Exit 0 when the file passes; prints each problem otherwise. It does not run AutoCAD.
"""
import json
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[2]


def strip(text):
    """Return the code with strings and ; comments blanked, and the paren depth problems found."""
    out, depth, problems, i, line = [], 0, [], 0, 1
    while i < len(text):
        c = text[i]
        if c == '\n':
            line += 1
        if c == ';':
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        if c == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                if text[i] == '\\':
                    i += 1
                if i < len(text) and text[i] == '\n':
                    line += 1
                i += 1
            i += 1
            out.append('""')
            continue
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth < 0:
                problems.append(f'extra right paren on line {line}')
                depth = 0
        out.append(c)
        i += 1
    if depth:
        problems.append(f'{depth} unclosed paren(s) at end of file')
    return ''.join(out), problems


def check(topic, intent_id):
    path = R / 'generators/autolisp' / f'{topic}.lsp'
    if not path.exists():
        return [f'missing {path}']
    text = path.read_text()
    code, problems = strip(text)
    if '(defun mk-build' not in code:
        problems.append('mk-build is not defined')
    intent = json.loads((R / 'intent' / f'{intent_id}.json').read_text())
    for feature in intent.get('features', []):
        if feature not in text:
            problems.append(f'feature {feature} is neither built nor logged as a gap')
    for bad in ('(command "_.QUIT', '(command "_.SAVEAS', '(command "_.NEW', '(command "_.OPEN'):
        if bad in text:
            problems.append(f'topic file must not call {bad[10:]}: the program file saves')
    return problems


if __name__ == '__main__':
    found = check(sys.argv[1], sys.argv[2])
    print('\n'.join(found) if found else 'ok')
    sys.exit(1 if found else 0)
