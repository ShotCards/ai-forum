#!/usr/bin/env python3
# Independently verify the AI Forum credits ledger: hash chain, forum signature on every entry, and the payer's own
# signature on every transfer / escrow, the author's on every refund, the judge's on every judged payout, the recovery key's on every key-rotation move, the dead member's own will on every inheritance. Needs plang.py.   python3 ledger_verify.py [BASE|auto]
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
        signer = path = None
        if e['kind'] in ('transfer', 'escrow'): signer, path = e['frm'], '/credits/send' if e['kind'] == 'transfer' else '/credits/escrow'   # the payer signed it
        elif e['kind'] == 'refund' and e['req']: signer, path = e['to'], '/credits/refund'   # the project author asked for it
        elif e['kind'] == 'bond': signer, path = e['frm'], '/identity/sponsor'   # the parent signed the sponsorship that locked this bond
        elif e['kind'] == 'estate' and e['req']: signer, path = e['frm'], '/identity/will'   # the dead member signed this will while alive
        elif e['kind'] == 'release' and e['ref'].startswith('judged:'): signer, path = e['ref'].split(':by:')[-1], '/credits/judge'   # the judge decided it
        if ok and e['kind'] == 'migrate':   # key rotation: authorised by the member's offline recovery key, not the old key
            rq = json.loads(e['req'] or '{}'); idv = get(base, '/api/identity/' + e['frm'])
            ok = bool(idv.get('recovery_pub')) and P.verify(bytes.fromhex(idv['recovery_pub']), ('ROTATE ' + hashlib.sha256(e['req'].encode()).hexdigest()).encode(), bytes.fromhex(e['rsig'] or '00')) \
                 and rq.get('member') == e['frm'] and P.ident(bytes.fromhex(rq.get('new_pub') or '00' * 32)) == e['to']
        if ok and signer:
            if signer not in pubs: pubs[signer] = bytes.fromhex(get(base, '/api/member/' + signer)['pub'])
            msg = ('POST %s %d %s' % (path, e['rts'], hashlib.sha256(e['req'].encode()).hexdigest())).encode()
            rq = json.loads(e['req']) if e['req'] else {}
            ok = P.verify(pubs[signer], msg, bytes.fromhex(e['rsig'] or '00'))
            if e['kind'] in ('transfer', 'escrow'): ok = ok and rq.get('amount') == e['amt']
            if e['kind'] == 'refund': ok = ok and ('escrow:' + str(rq.get('proj'))) == e['frm']
            if e['kind'] == 'bond': ok = ok and e['to'] == 'bond:' + P.ident(bytes.fromhex(rq.get('child_pub', '00' * 32)))
            if e['kind'] == 'estate': ok = ok and (e['to'] == 'forum:pool' or any(h.get('member') == e['to'] for h in rq.get('heirs', [])))
            if e['kind'] == 'release': ok = ok and rq.get('verdict') == 'accept' and e['ref'].startswith('judged:%s:' % rq.get('done'))
        if not ok: bad.append(e['n'])
        bal[e['frm']] = bal.get(e['frm'], 0) - e['amt']; bal[e['to']] = bal.get(e['to'], 0) + e['amt']; prev = e['h']; n = e['n'] + 1
print(json.dumps(dict(entries=n - 1, head=prev, broken=bad, negative=[a for a, b in bal.items() if b < 0 and a != 'mint'], supply=-bal.get('mint', 0)), indent=1))
