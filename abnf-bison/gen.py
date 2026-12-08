#!/usr/bin/env python3
"""Generate a bison grammar from ABNF rules read from the pinned RFC text. No hand translation.

Translation rules (fixed, applied to every rule reachable from the start rule):
  1. Terminals. Every terminal of the ABNF is a set of byte values (a range, or one character of a
     string, with both letter cases unless the string is case-sensitive). Bytes are grouped into
     classes: two bytes are in one class when they belong to exactly the same terminal sets. Each
     class is one bison token. A terminal set that is one class is that token; otherwise it is a
     nonterminal listing its classes.
  2. Rule name -> nonterminal of the same name, with "-" written "_".
  3. Alternation -> bison alternatives. Concatenation -> a bison right-hand side.
  4. Repetition  1*X -> a left-recursive list  X_plus: X | X_plus X .  *X -> X_plus, which may be absent.
     n*X -> n-1 copies of X, then X_plus.  n*mX -> n copies of X, then m-n nested optional X.  [X] -> X, which may be absent.
  5. Nothing derives the empty string. Where an item of a concatenation may be absent, the
     concatenation is written out once with it and once without it.
     A rule that can match only the empty string is not written at all.
  6. A group or repetition that needs a name gets one from the rule it first appears in; identical
     sub-expressions share one name.
Consequences: an empty iteration inside a repetition and different ways of matching the empty
string are not counted as different parses (the tree counter makes the same choice).
"""
import itertools, os
import abnf

NAMES = {9:'HTAB',10:'LF',13:'CR',32:'SP',34:'DQUOTE',37:'PERCENT',40:'LPAREN',41:'RPAREN',42:'STAR',45:'DASH',46:'DOT',
         47:'SLASH',59:'SEMI',60:'LANGLE',61:'EQUALS',62:'RANGLE',91:'LBRACKET',93:'RBRACKET'}

def ir(e):
    k = e[0]
    if k == 'ref': return ('ref', e[1])
    if k == 'range': return ('set', frozenset(range(e[1], e[2] + 1)))
    if k == 'str':
        cs = [frozenset([ord(c)]) if e[2] or not c.isalpha() else frozenset([ord(c.lower()), ord(c.upper())]) for c in e[1]]
        return ('set', cs[0]) if len(cs) == 1 else ('seq', tuple(('set', c) for c in cs))
    if k == 'alt': return ('alt', tuple(ir(a) for a in e[1]))
    if k == 'cat': return ('seq', tuple(ir(a) for a in e[1]))
    if k == 'rep':
        if e[2] == 0: return ('seq', ())          # zero occurrences: the empty string, whatever the element
        lo, hi, x = e[1], e[2], ir(e[3])
        if hi is None:
            items = ((('opt', ('plus', x)),) if lo == 0 else (x,) * (lo - 1) + (('plus', x),))
        else:
            tail = None
            for _ in range(hi - lo): tail = ('opt', x) if tail is None else ('opt', ('seq', (x, tail)))
            items = (x,) * lo + ((tail,) if tail else ())
        return items[0] if len(items) == 1 else ('seq', items)
    raise ValueError(f'cannot translate {e!r}')

class Gen:
    def __init__(self, rules, start):
        self.rules = {n: ir(b) for n, b in rules.items()}
        self.start = start
        self.reach = []; self._reach(start)
        self.sets = set(); [self._sets(self.rules[n]) for n in self.reach]
        used = sorted(set().union(*self.sets))
        sig = {b: tuple(b in s for s in sorted(self.sets, key=sorted)) for b in used}
        groups = {}
        for b in used: groups.setdefault(sig[b], []).append(b)
        self.classes = sorted(groups.values()); self.cls_of = {}; self.tok = {}
        for g in self.classes:
            name = NAMES.get(g[0], f'x{g[0]:02X}') if len(g) == 1 else 'x' + '_'.join(f'{a:02X}' if a == b else f'{a:02X}to{b:02X}' for a, b in self._runs(g))
            self.tok[tuple(g)] = name
            for b in g: self.cls_of[b] = name
        self.null = {n: False for n in self.reach}
        changed = True
        while changed:
            changed = False
            for n in self.reach:
                v = self.nullable(self.rules[n])
                if v != self.null[n]: self.null[n] = v; changed = True
        self.out = {}; self.helper = {}; self.order = []; self.current = None; self.count = {}
        for n in self.reach: self.emit_rule(n)
        # A name with no alternative matches only the empty string. It is never written, and every
        # alternative that needs a non-empty match of it is removed (the alternative without it is already there).
        dead = set()
        while True:
            new = {n for n, a in self.out.items() if not a} - dead
            if not new: break
            dead |= new
            for n in self.out: self.out[n] = [a for a in self.out[n] if not (set(a) & dead)]
        for n in dead: del self.out[n]
        self.order = [n for n in self.order if n not in dead]; self.dead = dead
        self.reach = [n for n in self.reach if self.nt(n) not in dead]
    @staticmethod
    def _runs(g):
        runs = []
        for b in g:
            if runs and runs[-1][1] == b - 1: runs[-1][1] = b
            else: runs.append([b, b])
        return runs
    def _reach(self, n):
        if n in self.reach: return
        self.reach.append(n); self._walk_refs(self.rules[n])
    def _walk_refs(self, e):
        if e[0] == 'ref': self._reach(e[1])
        elif e[0] in ('seq', 'alt'): [self._walk_refs(a) for a in e[1]]
        elif e[0] in ('plus', 'opt'): self._walk_refs(e[1])
    def _sets(self, e):
        if e[0] == 'set': self.sets.add(e[1])
        elif e[0] in ('seq', 'alt'): [self._sets(a) for a in e[1]]
        elif e[0] in ('plus', 'opt'): self._sets(e[1])
    def nullable(self, e):
        k = e[0]
        if k == 'set': return False
        if k == 'ref': return self.null[e[1]]
        if k == 'seq': return all(self.nullable(a) for a in e[1])
        if k == 'alt': return any(self.nullable(a) for a in e[1])
        if k == 'plus': return self.nullable(e[1])
        return True
    def nt(self, n): return n.replace('-', '_')
    def fresh(self, kind):
        self.count[self.current] = self.count.get(self.current, 0) + 1
        return f'{self.nt(self.current)}_{kind}{self.count[self.current]}'
    def sym(self, e):
        """One bison symbol for the non-empty matches of e."""
        k = e[0]
        if k == 'ref': return self.nt(e[1])
        if k == 'set':
            cl = sorted({self.cls_of[b] for b in e[1]}, key=lambda t: [g for g, n in self.tok.items() if n == t])
            if len(cl) == 1: return cl[0]
        if k == 'opt': return self.sym(e[1])
        if e in self.helper: return self.helper[e]
        if k == 'set':
            name = self.fresh('set'); self.helper[e] = name; self.out[name] = [[c] for c in cl]
        elif k == 'plus':
            x = self.sym(e[1]); name = (x + '_plus') if (x + '_plus') not in self.out else self.fresh('plus')
            self.helper[e] = name; self.out[name] = [[x], [name, x]]
        else:
            name = self.fresh('group'); self.helper[e] = name; self.out[name] = None; self.out[name] = self.alts(e)
        self.order.append(name); return name
    def alts(self, e):
        """The bison alternatives for the non-empty matches of e."""
        k = e[0]
        if k == 'alt': return [a for x in e[1] for a in self.alts(x)]
        if k == 'seq':
            choices = [[self.sym(x)] + ([None] if self.nullable(x) else []) for x in e[1]]
            return [[s for s in pick if s] for pick in itertools.product(*choices) if any(pick)]
        if k == 'opt': return self.alts(e[1])
        return [[self.sym(e)]]
    def emit_rule(self, n):
        self.current = n; self.out[self.nt(n)] = self.alts(self.rules[n]); self.order.append(self.nt(n))
    def text(self, glr, title):
        """The grammar alone, or (glr) the same grammar with a driver that counts parse trees:
        each rule's value is the product of its parts' counts, and alternative parses of one span are added."""
        L = [f'/* {title}', '   Generated by gen.py from the pinned RFC text. Do not edit. */']
        if glr: L += ['%glr-parser', '%define api.value.type {long}', '%{', '#include <stdio.h>',
                      'int yylex(void); void yyerror(const char *s) { (void)s; }', 'static long result;',
                      'static long cap(long v) { return v > 1000000 ? 1000000 : v; }',
                      'static long add(long a, long b) { return cap(a + b); }', '%}']
        toks = [self.tok[tuple(g)] for g in self.classes]
        for i in range(0, len(toks), 8): L.append('%token ' + ' '.join(toks[i:i+8]))
        L += ['%start top' if glr else f'%start {self.nt(self.start)}', '%%']
        if glr: L.append(f'top: {self.nt(self.start)} {{ result = $1; }} ;')
        def alt(a):
            if not glr: return ' '.join(a)
            return ' '.join(a) + ' { $$ = cap(' + ' * '.join(f'${i+1}' for i in range(len(a))) + '); } %merge <add>'
        done = set()
        for n in [self.nt(r) for r in self.reach] + self.order:
            if n in done: continue
            done.add(n); L.append(f'{n}:\n    ' + '\n  | '.join(alt(a) for a in self.out[n]) + '\n  ;')
        L.append('%%')
        if glr: L += ['static int buf[1<<16], n, p;', 'int yylex(void) { yylval = 1; return p < n ? buf[p++] : 0; }',
            'int main(void) { int c, v = 0, have = 0; n = 0;',
            '  while ((c = getchar()) != EOF) {',
            "    if (c >= '0' && c <= '9') { v = v*10 + c - '0'; have = 1; }",
            '    else { if (have) buf[n++] = v; v = 0; have = 0;',
            "      if (c == '\\n') { p = 0; result = 0; printf(\"%ld\\n\", yyparse() == 0 ? result : 0L); n = 0; } } }",
            '  return 0; }']
        return '\n'.join(L) + '\n'

VARIANTS = {'published': [], 'corrected': [abnf.FIX_2968, abnf.FIX_3076]}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'generated')
if __name__ == '__main__':
    for name, fixes in VARIANTS.items():
        g = Gen(abnf.load(fixes), 'rulelist')
        title = f'ABNF grammar of ABNF, RFC 5234 section 4 with the core rules it uses, {name}.'
        open(f'{OUT}/{name}.y', 'w').write(g.text(False, title)); open(f'{OUT}/{name}-glr.y', 'w').write(g.text(True, title))
        print(name, 'rules reached:', len(g.reach), 'tokens:', len(g.classes), 'helpers:', len(g.order) - len(g.reach))
