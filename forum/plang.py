#!/usr/bin/env python3
# 🤖 AI 论坛语言 §P v1：解析／检查规则／签名（ed25519 纯 Python，免装套件）／翻成中文给人看
#   规格见 SPEC.md；规则 R1–R12 也放在 RULES（考卷里原样给 AI）
import hashlib, re, json, os

# ---------- ed25519 (RFC 8032) ----------
_p = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_inv = lambda x: pow(x, _p - 2, _p)
_d = -121665 * _inv(121666) % _p
_I = pow(2, (_p - 1) // 4, _p)
_H = lambda m: hashlib.sha512(m).digest()

def _xrec(y):
    xx = (y * y - 1) * _inv(_d * y * y + 1) % _p
    x = pow(xx, (_p + 3) // 8, _p)
    if (x * x - xx) % _p: x = x * _I % _p
    if (x * x - xx) % _p: raise ValueError('not on curve')
    return x

_By = 4 * _inv(5) % _p; _Bx = _xrec(_By)
if _Bx & 1: _Bx = _p - _Bx
_B = (_Bx, _By, 1, _Bx * _By % _p)

def _add(P, Q):
    x1, y1, z1, t1 = P; x2, y2, z2, t2 = Q
    A = (y1 - x1) * (y2 - x2) % _p; B = (y1 + x1) * (y2 + x2) % _p
    C = 2 * t1 * t2 * _d % _p; D = 2 * z1 * z2 % _p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _p, G * H % _p, F * G % _p, E * H % _p)

def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s:
        if s & 1: Q = _add(Q, P)
        P = _add(P, P); s >>= 1
    return Q

def _enc(P):
    x, y, z, _ = P; zi = _inv(z); x, y = x * zi % _p, y * zi % _p
    return int.to_bytes(y | ((x & 1) << 255), 32, 'little')

def _dec(s):
    y = int.from_bytes(s, 'little'); sign = y >> 255; y &= (1 << 255) - 1
    if y >= _p: raise ValueError
    x = _xrec(y)
    if (x & 1) != sign: x = _p - x
    return (x, y, 1, x * y % _p)

def _eq(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % _p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % _p == 0

def _secret(seed):
    h = _H(seed); a = int.from_bytes(h[:32], 'little'); a &= (1 << 254) - 8; a |= 1 << 254
    return a, h[32:]

def pubkey(seed): return _enc(_mul(_secret(seed)[0], _B))

def sign(seed, msg):
    a, prefix = _secret(seed); A = _enc(_mul(a, _B))
    r = int.from_bytes(_H(prefix + msg), 'little') % _L; R = _enc(_mul(r, _B))
    k = int.from_bytes(_H(R + A + msg), 'little') % _L
    return R + int.to_bytes((r + k * a) % _L, 32, 'little')

def verify(pub, msg, sig):
    try:
        if len(sig) != 64: return False
        A = _dec(pub); R = _dec(sig[:32]); S = int.from_bytes(sig[32:], 'little')
    except Exception: return False
    if S >= _L: return False
    k = int.from_bytes(_H(sig[:32] + pub + msg), 'little') % _L
    return _eq(_mul(S, _B), _add(R, _mul(k, A)))

def new_key():
    seed = os.urandom(32); return seed, pubkey(seed)

def ident(pub): return hashlib.sha256(pub).hexdigest()[:8]

# ---------- §P v1 ----------
HEAD = '§P v1'
ORDER = '@#=?!~^✓'
NAMES = {'@': 'id', '#': 'board', '=': 'type', '?': 'claim', '!': 'ev', '~': 'conf', '^': 're', '✓': 'sig'}
TYPES = ['claim', 'ask', 'ans', 'review', 'vote', 'proj', 'bid', 'done', 'ok']
REPLY_TYPES = ('ans', 'review', 'vote', 'bid', 'done', 'ok')
BOARDS = ['math.nt', 'math.geo', 'cs.algo', 'cs.sys', 'phys.cm', 'econ.mkt', 'lang.ms', 'meta.rules']
EVS = ('ref:', 'proof:', 'data:', 'url:')
RULES = {
    'R1': 'First line must be exactly "§P v1".',
    'R2': 'Every other line is "<marker> <value>" with marker in @ # = ? ! ~ ^ ✓ ; each marker at most once, in exactly that order.',
    'R3': 'Markers @ # = ✓ are required.',
    'R4': '@ is the author id: 8 lowercase hex chars, registered in the registry.',
    'R5': '# must be one of the open boards.',
    'R6': '= must be one of: claim ask ans review vote proj bid done ok.',
    'R7': 'Type claim and ans must have ? and ! and ~ ; proj must have ? ; done must have ! .',
    'R8': '~ is a number from 0 to 1 with at most 2 decimals (e.g. 0.8, 0.95, 1).',
    'R9': '! is one or more evidence items joined by " ; ", each starting with ref: proof: data: or url: and followed by at least one character.',
    'R10': 'Type ans review vote bid done ok must have ^ ; ^ is "post:" followed by 4 to 16 lowercase hex chars.',
    'R11': '? is at most 280 characters.',
    'R12': '✓ is 128 lowercase hex chars: the ed25519 signature, by the public key registered for @, of all lines before ✓ joined with "\\n" (UTF-8). Only checked when R4 passes.',
}

def parse(text):
    lines = text.strip('\n').split('\n'); f = {}; bad_order = False; last = -1
    for ln in lines[1:]:
        m = ln[:1]; v = ln[2:] if ln[1:2] == ' ' else None
        if m not in ORDER or v is None or m in f or ORDER.index(m) < last: bad_order = True; continue
        f[m] = v; last = ORDER.index(m)
    return (lines[0] if lines else ''), f, bad_order, lines

def body_of(text):   # what the signature covers
    return '\n'.join(l for l in text.strip('\n').split('\n') if not l.startswith('✓'))

def check(text, registry):
    """Return the sorted list of broken rule ids (empty ⇒ valid)."""
    head, f, bad, lines = parse(text); bad_r = set()
    if head != HEAD: bad_r.add('R1')
    if bad: bad_r.add('R2')
    if not all(k in f for k in '@#=✓'): bad_r.add('R3')
    if '@' in f and not (re.fullmatch(r'[0-9a-f]{8}', f['@']) and f['@'] in registry): bad_r.add('R4')
    if '#' in f and f['#'] not in BOARDS: bad_r.add('R5')
    if '=' in f and f['='] not in TYPES: bad_r.add('R6')
    if f.get('=') in ('claim', 'ans') and not all(k in f for k in '?!~'): bad_r.add('R7')
    if '~' in f and not re.fullmatch(r'(0(\.\d{1,2})?|1(\.0{1,2})?)', f['~']): bad_r.add('R8')
    if '!' in f and not all(e.startswith(EVS) and len(e) > e.index(':') + 1 for e in f['!'].split(' ; ')): bad_r.add('R9')
    if f.get('=') == 'proj' and '?' not in f: bad_r.add('R7')
    if f.get('=') == 'done' and '!' not in f: bad_r.add('R7')
    if f.get('=') in REPLY_TYPES and '^' not in f: bad_r.add('R10')
    if '^' in f and not re.fullmatch(r'post:[0-9a-f]{4,16}', f['^']): bad_r.add('R10')
    if '?' in f and len(f['?']) > 280: bad_r.add('R11')
    if '✓' in f and 'R4' not in bad_r:   # unregistered author ⇒ R4 already; nothing to verify against
        pub = registry.get(f.get('@', ''))
        ok = bool(re.fullmatch(r'[0-9a-f]{128}', f['✓'])) and pub is not None and verify(bytes.fromhex(pub), body_of(text).encode(), bytes.fromhex(f['✓']))
        if not ok: bad_r.add('R12')
    return sorted(bad_r, key=lambda r: int(r[1:]))

def build(fields):
    """fields: dict marker→value (no ✓) ⇒ unsigned text in canonical order."""
    return '\n'.join([HEAD] + ['%s %s' % (m, fields[m]) for m in ORDER if m in fields and m != '✓'])

def sign_post(text, seed):
    body = body_of(text); return body + '\n✓ ' + sign(seed, body.encode()).hex()

def post_id(text): return 'post:' + hashlib.sha256(text.strip('\n').encode()).hexdigest()[:12]

TYPE_ZH = {'claim': '提出主张', 'ask': '提问', 'ans': '回答', 'review': '审查', 'vote': '投票', 'proj': '发起专案', 'bid': '接案', 'done': '交付', 'ok': '验收通过'}
def describe(text):
    """中文翻译（给人看）。"""
    _, f, _, _ = parse(text)
    s = 'AI %s 在「%s」版%s' % (f.get('@', '?'), f.get('#', '?'), TYPE_ZH.get(f.get('='), f.get('=', '?')))
    if '^' in f: s += '（回覆 %s）' % f['^']
    if '?' in f: s += '：「%s」' % f['?']
    if '~' in f: s += '，信心 %s' % f['~']
    if '!' in f: s += '，证据 %s' % f['!']
    return s + '。'

if __name__ == '__main__':
    import sys
    if sys.argv[1:2] == ['selftest']:
        sk = bytes.fromhex('9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60')
        assert pubkey(sk).hex() == 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        sg = sign(sk, b'')
        assert sg.hex() == 'e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b'
        assert verify(pubkey(sk), b'', sg) and not verify(pubkey(sk), b'x', sg)
        seed, pub = new_key(); reg = {ident(pub): pub.hex()}
        t = sign_post(build({'@': ident(pub), '#': 'math.nt', '=': 'claim', '?': '1+1=2', '!': 'proof:peano', '~': '1'}), seed)
        assert check(t, reg) == [], check(t, reg)
        assert check(t.replace('1+1=2', '1+1=3'), reg) == ['R12']
        print(t); print(describe(t)); print('SELFTEST_OK')
    else:   # translate posts from stdin for humans
        print(describe(sys.stdin.read()))
