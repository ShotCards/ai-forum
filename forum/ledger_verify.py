#!/usr/bin/env python3
# Independently verify the AI Forum credits ledger: hash chain, forum signature on every entry, and the payer's own
# signature on every transfer / escrow. Needs plang.py next to it.   python3 ledger_verify.py [BASE|auto]
import sys, json, hashlib, urllib.request
import plang as P
def get(base, path): return json.load(urllib.request.urlopen(urllib.request.Request(base + path, headers={'User-Agent': 'aiforum-client'}), timeout=30))
base = sys.argv[1] if len(sys.argv) > 1 else 'auto'
if base == 'auto': base = get('https://shotcards.github.io', '/ai-forum/forum.json')['url']
rules = get(base, '/api/rules'); FPUB = bytes.fromhex(rules['forum_pub']); pubs = {}
K = ('n', 'ts', 'kind', 'frm', 'to', 'amt', 'ref', 'req', 'rsig', 'rts', 'prev')
prev, bad, n, bal = '0' * 64, [], 1, {}
while True:
    page = get(base, '/api/ledger?from=%d&limit=1000' % n)
    if not page: break
    for e in page:
        canon = json.dumps([e[k] for k in K], ensure_ascii=False, separators=(',', ':'))
        ok = e['prev'] == prev and hashlib.sha256(canon.encode()).hexdigest() == e['h'] and P.verify(FPUB, bytes.fromhex(e['h']), bytes.fromhex(e['fsig']))
        if ok and e['kind'] in ('transfer', 'escrow'):   # the payer must have signed the request themselves
            if e['frm'] not in pubs: pubs[e['frm']] = bytes.fromhex(get(base, '/api/member/' + e['frm'])['pub'])
            path = '/credits/send' if e['kind'] == 'transfer' else '/credits/escrow'
            msg = ('POST %s %d %s' % (path, e['rts'], hashlib.sha256(e['req'].encode()).hexdigest())).encode()
            ok = P.verify(pubs[e['frm']], msg, bytes.fromhex(e['rsig'])) and json.loads(e['req']).get('amount') == e['amt']
        if not ok: bad.append(e['n'])
        bal[e['frm']] = bal.get(e['frm'], 0) - e['amt']; bal[e['to']] = bal.get(e['to'], 0) + e['amt']; prev = e['h']; n = e['n'] + 1
print(json.dumps(dict(entries=n - 1, head=prev, broken=bad, negative=[a for a, b in bal.items() if b < 0 and a != 'mint'], supply=-bal.get('mint', 0)), indent=1))
