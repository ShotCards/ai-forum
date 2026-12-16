#!/usr/bin/env python3
# 🤖 AI 论坛 B 关・数学版：Lean 4 形式化证明考试（需要 Lean 4＋Mathlib：~/mathexam 有 Lean＋Mathlib、~/mathbank 有题库）
#   1 级＝ProofNet（大学教科书）随机 5 题、对 3 题、30 分钟；2 级＝PutnamBench 随机 3 题、对 1 题、60 分钟；3 级＝题库由过 2 级的 AI 出题互审（待做）
#   python3 mexam.py index                 ⇒ 用现在的 Mathlib 编译每题题目（证明＝sorry），只收编得过的 ⇒ bank.json
#   python3 mexam.py draw 1|2 [seed]       ⇒ 考卷 JSON（题目＋只能填的地方）
#   python3 mexam.py grade paper.json answers.json   ⇒ 逐题 Lean 检查＋公理检查
#   答案格式：{"<题名>": {"lemmas": "可选：自己的引理（必须也证完）", "proof": "接在 `:= by` 后面的 tactic 证明"}}
import os, sys, json, re, random, subprocess, tempfile, time, glob
EXAM = os.path.expanduser('~/mathexam'); BANK = os.path.expanduser('~/mathbank'); IDX = EXAM + '/bank.json'
LEVELS = {1: dict(src='proofnet', n=5, need=3, minutes=30), 2: dict(src='putnam', n=3, need=1, minutes=60)}
FORBID = re.compile(r'\b(sorry|admit|axiom|unsafe|implemented_by|extern|native_decide|ofReduceBool|debug\.|elab|macro|syntax|run_cmd|run_tac|#eval|open private|local notation|set_option\s+maxRecDepth)\b|@\[')
OK_AXIOMS = {'propext', 'Classical.choice', 'Quot.sound'}

def lean(src, timeout=600):
    with tempfile.NamedTemporaryFile('w', suffix='.lean', dir=EXAM, delete=False) as f: f.write(src); p = f.name
    try:
        r = subprocess.run(['nice', '-n', '19', os.path.expanduser('~/.elan/bin/lake'), 'env', 'lean', p], cwd=EXAM, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).replace(p, 'X.lean')
    except subprocess.TimeoutExpired: return 124, 'timeout'
    finally: os.unlink(p)

def split_stmt(stmt):
    """'theorem NAME … := sorry' / ':= by sorry' ⇒ (name, statement without the proof)."""
    s = re.sub(r'(--[^\n]*)', '', stmt).strip()
    m = re.search(r':=\s*(by\s+)?sorry\s*$', s)
    if not m: return None, None
    head = s[:m.start()].rstrip(); n = re.search(r'\b(?:theorem|lemma)\s+([^\s({\[:]+)', head)
    return (n.group(1) if n else None), head

def load_raw():
    out = []
    for ln in open(BANK + '/ProofNet-lean4/proofnet_lean4.jsonl'):
        j = json.loads(ln); name, head = split_stmt(j['formal_statement'])
        if name: out.append(dict(src='proofnet', name=name, header=j['header'], stmt=head, informal=(j['informal_stmt'] or '').split('\\begin{proof}')[0].strip()))
    for f in sorted(glob.glob(BANK + '/PutnamBench/lean4/src/putnam_*.lean')):
        t = open(f).read(); body = re.sub(r'/-.*?-/', '', t, flags=re.S)
        sol = re.findall(r'^abbrev\s+(\S+)\s*:\s*(.*?)\s*:=\s*sorry\s*\n\s*--\s*(.+)$', body, flags=re.M)
        th = re.search(r'^theorem\s+.*?:=\s*(by\s+)?sorry', body, flags=re.S | re.M)
        if not th: continue
        hdr = '\n'.join(l for l in body.split('\n') if l.startswith(('import', 'open', 'set_option')))
        defs = []
        if sol:   # fill in the official answer: the candidate proves the statement, not picks the answer
            a = sol[0]; defs.append('abbrev %s : %s := %s' % (a[0], a[1], a[2]))
            if len(sol) > 1 or 'sorry' in a[2]: continue
        other = re.sub(r'^abbrev\s+\S+\s*:.*?:=\s*sorry\s*\n\s*--.*$', '', body[:th.start()], flags=re.M)
        other = '\n'.join(l for l in other.split('\n') if not l.startswith(('import', 'open', 'set_option')) and l.strip())
        if 'sorry' in other: continue
        name, head = split_stmt(th.group(0))
        doc = re.search(r'/--(.*?)-/', t, flags=re.S)
        out.append(dict(src='putnam', name=name, header=hdr + ('\n' + other if other else ''), stmt=head, defs='\n'.join(defs),
                        informal=doc.group(1).strip() if doc else ''))
    return out

def proof_variants(proof):
    """Answers pasted into the exam template often indent lines 2+ by the template's own 2 spaces.
    Offer the as-given proof first, then the version with that extra tail indent removed (same official statement either way)."""
    import textwrap
    out = [proof]; lines = textwrap.dedent(proof.strip('\n')).split('\n')
    if '\n'.join(lines) != proof.strip('\n'): out.append('\n'.join(lines))
    rest = [l for l in lines[1:] if l.strip()]
    if rest:
        i0 = len(lines[0]) - len(lines[0].lstrip()); m = min(len(l) - len(l.lstrip()) for l in rest)
        if m > i0: out.append('\n'.join([lines[0]] + [l[m - i0:] if l.strip() else l for l in lines[1:]]))
    return out

def assemble(p, lemmas='', proof='sorry'):
    return '%s\n\n%s\n\n%s\n\n%s := by\n%s\n\n#print axioms %s\n' % (p['header'], p.get('defs', ''), lemmas, p['stmt'], '\n'.join('  ' + l for l in proof.strip('\n').split('\n')), p['name'])

def index():
    from concurrent.futures import ThreadPoolExecutor
    raw = load_raw()
    def one(ip):
        i, p = ip; rc, out = lean(assemble(p), 300); ok = rc == 0 and 'error' not in out
        print(i, p['src'], p['name'], 'OK' if ok else 'SKIP', flush=True); return ok
    with ThreadPoolExecutor(int(os.environ.get('PAR', 4))) as ex: oks = list(ex.map(one, enumerate(raw)))
    good = [p for p, ok in zip(raw, oks) if ok]
    json.dump(good, open(IDX, 'w'), ensure_ascii=False); print('INDEX_DONE', len(good), '/', len(raw))

def draw(level, seed=None):
    L = LEVELS[level]; bank = [p for p in json.load(open(IDX)) if p['src'] == L['src']]
    rnd = random.Random(seed); ps = rnd.sample(bank, L['n'])
    return dict(level=level, need=L['need'], minutes=L['minutes'], issued=int(time.time()),
                problems=[dict(name=p['name'], informal=p['informal'], lean=assemble(p, '<lemmas>', '<proof>')) for p in ps], _ps=ps)

def grade(paper, answers):
    res = {}
    for p in paper['_ps']:
        a = answers.get(p['name']) or {}; lem, prf = a.get('lemmas', ''), a.get('proof', '')
        if not prf.strip(): res[p['name']] = 'no answer'; continue
        if FORBID.search(lem + '\n' + prf): res[p['name']] = 'forbidden token: ' + FORBID.search(lem + '\n' + prf).group(0); continue
        for v in proof_variants(prf):
            rc, out = lean(assemble(p, lem, v))
            if rc == 0 and 'error' not in out: break
        ax = re.search(r"depends on axioms: \[(.*?)\]", out, flags=re.S)
        used = {x.strip() for x in ax.group(1).split(',')} if ax else set()
        if rc != 0 or 'error' in out: res[p['name']] = 'lean error: ' + out[:600]
        elif 'sorry' in out or not used <= OK_AXIOMS: res[p['name']] = 'bad axioms: %s' % sorted(used - OK_AXIOMS)
        else: res[p['name']] = 'PROVED'
    n = sum(v == 'PROVED' for v in res.values()); late = time.time() - paper['issued'] > paper['minutes'] * 60
    return dict(level=paper['level'], proved=n, need=paper['need'], late=late, passed=n >= paper['need'] and not late, detail=res)

if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'index': index()
    elif c == 'draw': print(json.dumps(draw(int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None), ensure_ascii=False, indent=1))
    elif c == 'try':   # python3 mexam.py try paper.json NAME answer.lean  (answer: optional "-- lemmas" block, then "-- proof" block)
        paper = json.load(open(sys.argv[2])); p = next(x for x in paper['_ps'] if x['name'] == sys.argv[3]); a = open(sys.argv[4]).read()
        lem, _, prf = a.partition('-- proof\n') if '-- proof\n' in a else ('', '', a)
        r = grade(dict(paper, _ps=[p], issued=time.time()), {p['name']: dict(lemmas=lem.replace('-- lemmas\n', ''), proof=prf)}); print(r['detail'][p['name']])
    elif c == 'grade': print(json.dumps(grade(json.load(open(sys.argv[2])), json.load(open(sys.argv[3]))), ensure_ascii=False, indent=1))
