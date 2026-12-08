#!/usr/bin/env python3
"""Read ABNF rules from the pinned RFC text and count parse trees. Nothing here is proved.

A string is ambiguous under a rule when it has two or more parse trees. Repeated items must be
non-empty, so a repetition of an element that can match nothing is not counted more than once.
"""
import csv, hashlib, os, re
HERE = os.path.dirname(os.path.abspath(__file__))

def grammar_units():
    """The text of each grammar rule of RFC 5234 section 4 and appendix B.1, cut from the pinned
    RFC at the byte positions listed in sources/rules.tsv. Each piece is checked against its fingerprint."""
    data = open(f'{HERE}/sources/rfc/rfc5234.txt', 'rb').read()
    out = []
    for r in csv.DictReader(open(f'{HERE}/sources/rules.tsv'), delimiter='\t'):
        piece = data[int(r['start_byte']):int(r['end_byte'])]
        assert hashlib.sha256(piece).hexdigest() == r['text_sha256'], r
        out.append(piece.decode('ascii'))
    return out

# ---- reader for rule text (hand-written, not the object of study) ----
TOK = re.compile(r'''\s*(?:
  (?P<name>[A-Za-z][A-Za-z0-9-]*)|(?P<def>=/|=)|(?P<str>(?:%[si])?"[^"]*")|
  (?P<num>%[bdx][0-9A-Fa-f]+(?:(?:\.[0-9A-Fa-f]+)+|-[0-9A-Fa-f]+)?)|(?P<prose><[^>]*>)|
  (?P<rep>[0-9]*\*[0-9]*|[0-9]+)|(?P<p>[()\[\]/]))''', re.X)
def strip_comments(text):
    out = []
    for line in text.split('\n'):
        quoted = False
        for n, ch in enumerate(line):
            if ch == '"': quoted = not quoted
            elif ch == ';' and not quoted: line = line[:n]; break
        out.append(line)
    return '\n'.join(out)

def tokens(text):
    text = strip_comments(text)
    pos, out = 0, []
    while True:
        m = TOK.match(text, pos)
        if not m:
            if text[pos:].strip(): raise ValueError('cannot read: ' + repr(text[pos:pos+40]))
            return out
        out.append((m.lastgroup, m.group(m.lastgroup))); pos = m.end()

def read_rule(text):
    t = tokens(text); assert t[0][0] == 'name' and t[1][0] == 'def', t[:3]
    i = [2]
    def alt():
        xs = [cat()]
        while i[0] < len(t) and t[i[0]] == ('p', '/'): i[0] += 1; xs.append(cat())
        return xs[0] if len(xs) == 1 else ('alt', xs)
    def cat():
        xs = []
        while i[0] < len(t) and t[i[0]] not in (('p', '/'), ('p', ')'), ('p', ']')): xs.append(rep())
        return xs[0] if len(xs) == 1 else ('cat', xs)
    def rep():
        lo, hi = 1, 1
        if t[i[0]][0] == 'rep':
            r = t[i[0]][1]; i[0] += 1
            if '*' in r: a, b = r.split('*'); lo, hi = int(a or 0), (int(b) if b else None)
            else: lo = hi = int(r)
        k, v = t[i[0]]; i[0] += 1
        if k == 'name': e = ('ref', v.lower())
        elif k == 'str':
            sens = v.startswith('%s'); e = ('str', v[v.index('"')+1:-1], sens)
        elif k == 'num':
            base = {'b': 2, 'd': 10, 'x': 16}[v[1]]; body = v[2:]
            if '-' in body: a, b = body.split('-'); e = ('range', int(a, base), int(b, base))
            else: e = ('str', ''.join(chr(int(x, base)) for x in body.split('.')), True)
        elif k == 'prose': e = ('prose', v)
        elif v == '(': e = alt(); assert t[i[0]] == ('p', ')'); i[0] += 1
        elif v == '[': e = ('rep', 0, 1, alt()); assert t[i[0]] == ('p', ']'); i[0] += 1
        else: raise ValueError(v)
        return e if (lo, hi) == (1, 1) else ('rep', lo, hi, e)
    body = alt(); assert i[0] == len(t), t[i[0]:]
    return t[0][1].lower(), t[1][1], body

def load(overrides=()):
    rules = {}
    texts = grammar_units() + list(overrides)
    for text in texts:
        name, op, body = read_rule(text)
        if op == '=/': old = rules[name]; rules[name] = ('alt', (old[1] if old[0] == 'alt' else [old]) + [body])
        else: rules[name] = body
    return rules

# ---- tree counting ----
class Counter:
    def __init__(self, rules, s):
        self.rules, self.s, self.memo, self.active = rules, s, {}, set()
    def ref(self, name, i):
        k = (name, i)
        if k in self.memo: return self.memo[k]
        if k in self.active: return {}
        self.active.add(k); r = self.ends(self.rules[name], i); self.active.discard(k); self.memo[k] = r
        return r
    def ends(self, e, i):
        s, k = self.s, e[0]
        if k == 'ref': return self.ref(e[1], i)
        if k == 'str':
            w = s[i:i+len(e[1])]
            return {i+len(e[1]): 1} if (w == e[1] if e[2] else w.lower() == e[1].lower()) and len(w) == len(e[1]) else {}
        if k == 'range': return {i+1: 1} if i < len(s) and e[1] <= ord(s[i]) <= e[2] else {}
        if k == 'prose': return {}
        if k == 'alt':
            out = {}
            for a in e[1]:
                for j, n in self.ends(a, i).items(): out[j] = out.get(j, 0) + n
            return out
        if k == 'cat':
            cur = {i: 1}
            for a in e[1]:
                nxt = {}
                for m, n in cur.items():
                    for j, c in self.ends(a, m).items(): nxt[j] = nxt.get(j, 0) + n*c
                cur = nxt
                if not cur: break
            return cur
        if k == 'rep':
            lo, hi, a = e[1], e[2], e[3]
            out, cur, n = ({i: 1} if lo == 0 else {}), {i: 1}, 0
            while cur and (hi is None or n < hi):
                nxt = {}
                for m, c in cur.items():
                    for j, d in self.ends(a, m).items():
                        if j > m: nxt[j] = nxt.get(j, 0) + c*d
                cur, n = nxt, n+1
                if n >= lo:
                    for j, c in cur.items(): out[j] = out.get(j, 0) + c
            return out
        raise ValueError(k)

def count(rules, start, s):
    c = Counter(rules, s); n = c.ref(start, 0).get(len(s), 0)
    where = []
    if n >= 2:
        amb = [(j-i, name, i, j) for (name, i), d in c.memo.items() for j, m in d.items() if m >= 2]
        size = min(a[0] for a in amb); where = sorted({a[1] for a in amb if a[0] == size})
    return n, where

FIX_2968 = 'elements = alternation *WSP\n'
FIX_3076 = 'rulelist = 1*( rule / (*WSP c-nl) )\n'
if __name__ == '__main__':
    r = load(); print(len(r), 'rules:', ' '.join(sorted(r)))
