"""Check the generated grammars against the tree counter: accepted, rejected or ambiguous, string by string.
The generated grammar is run as a GLR parser, which follows every conflict and counts the parse trees."""
import sys, itertools, subprocess, json, os, re, tempfile
import abnf
import gen as G
def build(name, fixes):
    rules = abnf.load(fixes); g = G.Gen(rules, 'rulelist')
    subprocess.run(['bison', '-Wnone', f'--defines={WORK}/{name}.h', '-o', f'{WORK}/{name}-glr.c', f'{G.OUT}/{name}-glr.y'], check=True)
    subprocess.run(['gcc', '-O2', '-w', '-o', f'{WORK}/{name}-glr', f'{WORK}/{name}-glr.c'], check=True)
    num = {m.group(1): m.group(2) for m in re.finditer(r'^\s+(\w+) = (\d+)', open(f'{WORK}/{name}.h').read(), re.M)}
    return rules, {b: num[t] for b, t in g.cls_of.items()}
def run(name, code, strings):
    text = '\n'.join(' '.join(code.get(ord(c), '999') for c in s) for s in strings) + '\n'
    out = subprocess.run([f'{WORK}/{name}-glr'], input=text, capture_output=True, text=True, check=True).stdout.split()
    assert len(out) == len(strings); return [min(int(x), 2) for x in out]
WORK = tempfile.mkdtemp()
SYM = ['a', '=', '/', ' ', '\r\n', ';', '"', '(', ')', '[', ']', '*', '1', '%', 'x', '-', '.', '<', '>', '\t']
res = {}
for name, fixes in G.VARIANTS.items():
    rules, code = build(name, fixes)
    strings = [''.join(b) + '\r\n' for n in range(1, int(sys.argv[1]) + 1) for b in itertools.product(SYM, repeat=n)]
    strings += [''.join(b) for n in range(1, 5) for b in itertools.product(SYM, repeat=n)]
    got = run(name, code, strings); tally = {0: 0, 1: 0, 2: 0}; diff = []
    for s, g in zip(strings, got):
        c = min(abnf.count(rules, 'rulelist', s)[0], 2); tally[c] += 1
        if c != g: diff.append([repr(s), c, g])
    res[name] = {'strings': len(strings), 'rejected': tally[0], 'one tree': tally[1], 'ambiguous': tally[2], 'disagreements': len(diff), 'first': diff[:8]}
    print(name, json.dumps(res[name]), flush=True)
json.dump(res, open(os.path.join(os.path.dirname(G.OUT), 'evidence', 'check.json'), 'w'), indent=1)
