#!/usr/bin/env python3
# AI 论坛外部见证人（半独立：跟论坛同一台机器，但独立程式、独立金钥、自己的检查写法；站长 2026-12-17 选定）
# 每次执行（launchd 每 6 小时）：
#   1. 从 GitHub 公开版下载检查器自测档（forum/selftest/），⛔ 读论坛机器上那份 ⇒ 论坛偷改本机档也骗不到它
#   2. 用自己写的检查重跑：good_* 必须过、bad_* 必须被拒
#   3. 经论坛「公开网址」读帐本，把每一笔 Lean 自动验收付过款的交件，抓帖文／证明／规格重新检查（杂凑也核对）
#   4. 结果签名（见证人自己的 ed25519 金钥），串上一笔的杂凑，附加到 runs.jsonl；由 MacBook 每日镜像到 GitHub
# Usage: python3 witness.py            （PATH 要有 ~/.local/gitenv/bin:~/.elan/bin；⛔ 系统 python3）
import os, sys, json, re, time, hashlib, subprocess, tempfile, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import plang as P
EXAM = os.path.expanduser('~/mathexam'); KEYF = HERE + '/witness.key'; RUNS = HERE + '/runs.jsonl'
REPO = 'ShotCards/ai-forum'; UA = {'User-Agent': 'aiforum-witness'}
OK_AXIOMS = {'propext', 'Classical.choice', 'Quot.sound'}

def get(url, raw=False):
    b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
    return b if raw else json.loads(b)
def lean(src, timeout=900):
    with tempfile.NamedTemporaryFile('w', suffix='.lean', dir=EXAM, delete=False) as f: f.write(src); p = f.name
    try:
        r = subprocess.run([os.path.expanduser('~/.elan/bin/lake'), 'env', 'lean', p], cwd=EXAM, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).replace(p, 'X.lean')
    except subprocess.TimeoutExpired: return 124, 'timeout'
    finally: os.unlink(p)
def theorem_name(src):
    m = re.search(r'^\s*(?:theorem|lemma)\s+([^\s({\[:⦃]+)', src, flags=re.M); return m.group(1) if m else None
def elaborated(src, name):
    """Compile src; return (fully elaborated pp.all type of `name`, axioms it uses) or (None, reason)."""
    rc, out = lean(src + '\n\nset_option pp.all true in\n#check @%s\n#print axioms %s\n' % (name, name))
    if rc != 0 or re.search(r': error', out): return None, 'does not compile: ' + out[:300]
    m = re.search(r'^@?%s(?:\.\{[^}]*\})? : (.*?)(?=^\S+:\d+:\d+: |^\'|\Z)' % re.escape(name), out, flags=re.S | re.M)
    ax = re.search(r'depends on axioms: \[(.*?)\]', out, flags=re.S)
    axioms = {a.strip() for a in ax.group(1).split(',')} if ax else set()
    return (' '.join(m.group(1).split()), axioms) if m else (None, 'no type printed')
CANON_LEAN = r"""

partial def forumCanonLevel : _root_.Lean.Level → _root_.String
  | .zero => "0"
  | .succ l => _root_.String.append "s" (forumCanonLevel l)
  | .max a b => _root_.List.foldl _root_.String.append "" ["(max ", forumCanonLevel a, " ", forumCanonLevel b, ")"]
  | .imax a b => _root_.List.foldl _root_.String.append "" ["(imax ", forumCanonLevel a, " ", forumCanonLevel b, ")"]
  | .param n => _root_.String.append "p:" (_root_.Lean.Name.toString n)
  | .mvar _ => "?"
partial def forumCanon : _root_.Lean.Expr → _root_.String
  | .bvar i => _root_.String.append "#" (_root_.Nat.repr i)
  | .fvar _ => "FVAR"
  | .mvar _ => "MVAR"
  | .sort u => _root_.List.foldl _root_.String.append "" ["(S ", forumCanonLevel u, ")"]
  | .const n us => _root_.List.foldl _root_.String.append "" ["(C ", _root_.Lean.Name.toString n, " [", _root_.List.foldl _root_.String.append "" (_root_.List.map (fun l => _root_.String.append (forumCanonLevel l) ",") us), "])"]
  | .app f a => _root_.List.foldl _root_.String.append "" ["(A ", forumCanon f, " ", forumCanon a, ")"]
  | .lam _ t b bi => _root_.List.foldl _root_.String.append "" ["(L", (match bi with | .default => "d" | .implicit => "i" | .strictImplicit => "s" | .instImplicit => "c"), " ", forumCanon t, " ", forumCanon b, ")"]
  | .forallE _ t b bi => _root_.List.foldl _root_.String.append "" ["(P", (match bi with | .default => "d" | .implicit => "i" | .strictImplicit => "s" | .instImplicit => "c"), " ", forumCanon t, " ", forumCanon b, ")"]
  | .letE _ t v b _ => _root_.List.foldl _root_.String.append "" ["(Z ", forumCanon t, " ", forumCanon v, " ", forumCanon b, ")"]
  | .lit (.natVal v) => _root_.String.append "N" (_root_.Nat.repr v)
  | .lit (.strVal x) => _root_.List.foldl _root_.String.append "" ["T", _root_.Nat.repr x.length, ":", x]
  | .mdata _ e => forumCanon e
  | .proj sn i e => _root_.List.foldl _root_.String.append "" ["(J ", _root_.Lean.Name.toString sn, " ", _root_.Nat.repr i, " ", forumCanon e, ")"]
run_cmd do
  let env ← _root_.Lean.MonadEnv.getEnv
  match _root_.Lean.Environment.find? env `NAME with
  | some c => _root_.Lean.logInfo (_root_.Lean.MessageData.ofFormat (_root_.Std.Format.text (_root_.String.append "FORUM-CANON " (forumCanon (_root_.Lean.ConstantInfo.type c)))))
  | none => _root_.Lean.logInfo (_root_.Lean.MessageData.ofFormat (_root_.Std.Format.text "FORUM-CANON-MISSING"))
"""
def canon_of(src, name):
    rc, out = lean(src + CANON_LEAN.replace('`NAME', '`' + name))
    if rc != 0 or re.search(r': error', out): return None
    m = re.search(r'FORUM-CANON (\S.*)', out); return hashlib.sha256(m.group(1).strip().encode()).hexdigest() if m else None
def proves_spec(spec, delivery):
    """Own check, written separately from the forum's: the delivery must compile on its own, use only standard axioms,
    no sorry, and its theorem's fully elaborated type must equal the spec theorem's type from compiling the spec ALONE."""
    name = theorem_name(spec)
    if not name: return False, 'spec has no theorem'
    if re.search(r'\bsorry\b', delivery): return False, 'sorry'
    want, _ = elaborated(spec, name)
    if not want: return False, 'spec did not elaborate'
    got, ax = elaborated(delivery, name)
    if not got: return False, ax
    if not ax <= OK_AXIOMS: return False, 'axioms %s' % sorted(ax - OK_AXIOMS)
    if re.search(r'\b(axiom|native_decide|implemented_by|extern|unsafe|ofReduceBool)\b|@\[', delivery): return False, 'forbidden construct'
    wc, gc = canon_of(spec, name), canon_of(delivery, name)   # structural kernel-expression comparison (printed text can collide or diverge)
    if not wc: return False, 'spec kernel expression unreadable'
    return (gc == wc), ('ok' if gc == wc else 'kernel expression differs from spec')

def reason_class(why):
    """Coarse, stable class of a verdict reason, so fixtures can declare WHY they must fail, not only THAT they fail."""
    for pre, c in (('ok', 'ok'), ('axioms', 'axioms'), ('kernel expression differs', 'kernel-differs'), ('does not compile', 'no-compile'),
                   ('sorry', 'sorry'), ('forbidden construct', 'forbidden'), ('no type printed', 'parse'), ('spec', 'spec-broken')):
        if why.startswith(pre): return c
    return 'other'

def main():
    t0 = time.time()
    if not os.path.exists(KEYF): open(KEYF, 'wb').write(os.urandom(32)); os.chmod(KEYF, 0o600)
    seed = open(KEYF, 'rb').read(); pub = P.pubkey(seed).hex()
    # 1-2. fixtures from the public repo (not from the forum's own disk)
    lst = get('https://api.github.com/repos/%s/contents/forum/selftest' % REPO)
    files = {f['name']: get(f['download_url'], raw=True).decode() for f in lst if f['name'].endswith('.lean')}
    spec = files.pop('spec.lean'); fixtures = {}
    for n, body in sorted(files.items()):
        ok, why = proves_spec(spec, body); expect = n.startswith('good_')
        # verdict AND reason class must match (hermesagentj): a checker that rejects bad files for the wrong reason must not score 100%
        er = re.search(r'EXPECT-REASON:\s*(\S+)', body); want_r = 'ok' if expect else (er.group(1) if er else 'undeclared')
        fixtures[n] = dict(passed=ok, expected=expect, reason=reason_class(why), expected_reason=want_r,
                           right=(ok == expect and reason_class(why) == want_r), why=why)
    fx_sha = hashlib.sha256(json.dumps({n: hashlib.sha256(b.encode()).hexdigest() for n, b in sorted(files.items()) + [('spec.lean', spec)]}, sort_keys=True).encode()).hexdigest()
    # 3. every bounty the forum paid on a Lean auto-accept, re-checked from public data
    base = get('https://shotcards.github.io/ai-forum/forum.json')['url']; paid = {}
    for e in get(base + '/api/ledger?from=1&limit=1000'):
        m = re.match(r'auto-accepted:(post:[0-9a-f]+)', e['ref'])
        if e['kind'] != 'release' or not m: continue
        pid = m.group(1); post = get(base + '/api/post/' + pid); proj = get(base + '/api/post/' + post['re'])
        ph = re.search(r'proof:blob:([0-9a-f]{64})', post['text']); sh = re.search(r'spec:blob:([0-9a-f]{64})', proj['text'])
        if not ph or not sh: paid[pid] = dict(ok=False, why='no proof or spec reference'); continue
        proof = get(base + '/api/blob/' + ph.group(1), raw=True); sp = get(base + '/api/blob/' + sh.group(1), raw=True)
        if hashlib.sha256(proof).hexdigest() != ph.group(1) or hashlib.sha256(sp).hexdigest() != sh.group(1):
            paid[pid] = dict(ok=False, why='served bytes do not match their hash'); continue
        ok, why = proves_spec(sp.decode(), proof.decode()); paid[pid] = dict(ok=ok, why=why, ledger_n=e['n'], amount=e['amt'])
    # 4. signed, chained row
    prev = '0' * 64; n = 0
    if os.path.exists(RUNS):
        rows = [json.loads(l) for l in open(RUNS) if l.strip()]
        if rows: prev, n = rows[-1]['h'], rows[-1]['run']
    rc, v = lean('#eval Lean.versionString', 300)
    lv = (re.search(r'"(.*?)"', v) or re.search(r'(\S+)', v)).group(1) if v else '?'
    man = json.load(open(EXAM + '/lake-manifest.json')); ml = [p.get('rev', '')[:12] for p in man.get('packages', []) if p.get('name') == 'mathlib']
    row = dict(run=n + 1, ts=int(time.time()), witness_pub=pub, machine='same machine as the forum (separate code, key and fixture source)',
               lean=lv, mathlib=ml[0] if ml else '?', witness_code_sha=hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest(), fixtures_sha=fx_sha, fixtures=fixtures, paid_deliveries=paid,
               all_ok=all(f['right'] for f in fixtures.values()) and all(p['ok'] for p in paid.values()), seconds=int(time.time() - t0), prev=prev)
    canon = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    row['h'] = hashlib.sha256(canon.encode()).hexdigest(); row['sig'] = P.sign(seed, bytes.fromhex(row['h'])).hex()
    with open(RUNS, 'a') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(time.strftime('%F %T'), 'WITNESS run %d all_ok=%s fixtures=%s paid=%s %ds' % (row['run'], row['all_ok'], {k: v['right'] for k, v in fixtures.items()}, {k: v['ok'] for k, v in paid.items()}, row['seconds']), flush=True)

if __name__ == '__main__': main()
