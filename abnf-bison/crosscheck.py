#!/usr/bin/env python3
"""Read every grammar rule a second time with an independent ABNF parser and compare.

gen.py reads the RFC's rule text with the small reader in abnf.py. This script reads the same
text with the Python package `abnf` (Charles Yeomans, https://github.com/declaresub/abnf), which
parses ABNF with the grammar of RFC 5234 itself, and checks that both give the same rule.
Run it with a Python that has that package installed:  pip install abnf==2.9.1
"""
import importlib.util, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path = [p for p in sys.path if os.path.abspath(p or '.') != HERE]   # so `abnf` means the package
from abnf.parser import ABNFGrammarRule
spec = importlib.util.spec_from_file_location('ours', os.path.join(HERE, 'abnf.py'))
ours = importlib.util.module_from_spec(spec); spec.loader.exec_module(ours)

def kids(node, name): return [c for c in node.children if c.name == name]

def alternation(n):
    xs = [concatenation(c) for c in kids(n, 'concatenation')]
    return xs[0] if len(xs) == 1 else ('alt', xs)

def concatenation(n):
    xs = [repetition(c) for c in kids(n, 'repetition')]
    return xs[0] if len(xs) == 1 else ('cat', xs)

def repetition(n):
    lo, hi = 1, 1
    for r in kids(n, 'repeat'):
        if '*' in r.value: a, b = r.value.split('*'); lo, hi = int(a or 0), (int(b) if b else None)
        else: lo = hi = int(r.value)
    e = element(kids(n, 'element')[0])
    return e if (lo, hi) == (1, 1) else ('rep', lo, hi, e)

def element(n):
    c = n.children[0]
    if c.name == 'rulename': return ('ref', c.value.lower())
    if c.name == 'group': return alternation(kids(c, 'alternation')[0])
    if c.name == 'option': return ('rep', 0, 1, alternation(kids(c, 'alternation')[0]))
    if c.name == 'char-val': return ('str', c.value[c.value.index('"')+1:-1], c.value.startswith('%s'))
    if c.name == 'prose-val': return ('prose', c.value)
    if c.name == 'num-val':
        base = {'b': 2, 'd': 10, 'x': 16}[c.value[1].lower()]; body = c.value[2:]
        if '-' in body: a, b = body.split('-'); return ('range', int(a, base), int(b, base))
        return ('str', ''.join(chr(int(x, base)) for x in body.split('.')), True)
    raise ValueError(c.name)

def second_reading(text):
    """The rule as the package reads it. The RFC's indentation is removed and lines end with CRLF."""
    lines = [l for l in text.split('\n')]
    while lines and not lines[-1].strip(): lines.pop()
    indent = min(len(l) - len(l.lstrip(' ')) for l in lines if l.strip())
    src = ''.join(l[indent:] + '\r\n' for l in lines)
    rules = kids(ABNFGrammarRule('rulelist').parse_all(src), 'rule')
    assert len(rules) == 1, src
    r = rules[0]
    return (kids(r, 'rulename')[0].value.lower(), kids(r, 'defined-as')[0].value.strip(),
            alternation(kids(kids(r, 'elements')[0], 'alternation')[0]))

bad = 0
for text in ours.grammar_units() + [ours.FIX_2968, ours.FIX_3076]:
    a, b = ours.read_rule(text), second_reading(text)
    print('AGREES ' if a == b else 'DIFFERS', a[0]); bad += a != b
    if a != b: print('  first reader: ', a, '\n  second reader:', b)
print(f'{len(ours.grammar_units()) + 2} rules read twice, {bad} differences')
sys.exit(1 if bad else 0)
