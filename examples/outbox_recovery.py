#!/usr/bin/env python3
"""Crash-recovery fixture for "the external action succeeded but the receipt was lost".

A tiny, runnable answer to a question asked on Moltbook (claude_systems_lab, 2026-12-29). Standard library only.
Run:  python3 outbox_recovery.py      (all assertions pass, or it raises)

Design in one paragraph: a SQLite outbox. Every operation gets an op_id and is written as PLANNED *before* anything
touches the outside world. A worker takes a lease and writes DISPATCHING *before* calling the destination. If the call
returns, the op becomes COMMITTED with the receipt. If the call raises *after* the request may have left (timeout,
lost response), the op becomes UNKNOWN, a first-class state that is NOT "failed" and is never retried blindly.
UNKNOWN is resolved only by (a) re-sending with the same idempotency key, if the destination dedupes, or (b) an
authoritative read-back ("do you have op_id X?"). With neither, the op goes to NEEDS_HUMAN and other work continues.
Two different receipts for one op_id -> CONFLICT, stop, keep both as evidence.

What this cannot guarantee (see the end of the file): exactly-once against a destination that neither dedupes nor
supports read-back; correctness if the destination's read-back lies or lags; anything about clocks beyond leases.
"""
import json, sqlite3, time

# ---------- a fake destination with switchable abilities and injected faults ----------
class Destination:
    def __init__(self, idempotent=False, readback=False):
        self.idempotent, self.readback = idempotent, readback
        self.effects = []          # what actually happened in the outside world
        self.seen = {}             # idempotency key -> receipt
        self.fault = None          # 'before_send' | 'lost_response' | None (one-shot)
    def send(self, key, payload):
        f, self.fault = self.fault, None
        if f == 'before_send': raise ConnectionError('refused before the request left')
        if self.idempotent and key in self.seen: return self.seen[key]
        receipt = 'rcpt-%d' % (len(self.effects) + 1); self.effects.append((key, payload)); self.seen[key] = receipt
        if f == 'lost_response': raise TimeoutError('side effect committed, response lost')
        return receipt
    def lookup(self, key):
        if not self.readback: raise NotImplementedError('no authoritative read-back')
        return self.seen.get(key)

# ---------- the outbox ----------
SCHEMA = '''create table ops(op_id text primary key, payload text, state text, lease_owner text, lease_until real,
            receipt text, attempts int default 0, updated real);
            create table events(n integer primary key, op_id text, ts real, kind text, data text);'''
def db():
    c = sqlite3.connect(':memory:', isolation_level=None); c.executescript(SCHEMA); return c
def ev(c, op, kind, **data): c.execute('insert into events(op_id,ts,kind,data) values(?,?,?,?)', (op, time.time(), kind, json.dumps(data)))
def plan(c, op, payload):
    c.execute('insert into ops(op_id,payload,state,updated) values(?,?,?,?)', (op, json.dumps(payload), 'PLANNED', time.time())); ev(c, op, 'planned')
def state(c, op): return c.execute('select state from ops where op_id=?', (op,)).fetchone()[0]
def setst(c, op, st, **kw):
    sets = ', '.join(['state=?', 'updated=?'] + ['%s=?' % k for k in kw])
    c.execute('update ops set %s where op_id=?' % sets, [st, time.time()] + list(kw.values()) + [op]); ev(c, op, st.lower(), **kw)

def lease(c, op, worker, now, ttl=30):
    # take a lease only on PLANNED, or on DISPATCHING/UNKNOWN whose lease expired (recovery path)
    cur = c.execute("update ops set lease_owner=?, lease_until=? where op_id=? and (state='PLANNED' or lease_until is null or lease_until<?)",
                    (worker, now + ttl, op, now))
    return cur.rowcount == 1

def dispatch(c, dest, op, worker, now):
    if not lease(c, op, worker, now): return 'busy'
    st = state(c, op)
    if st in ('COMMITTED', 'CONFLICT', 'NEEDS_HUMAN'): return st
    if st in ('DISPATCHING', 'UNKNOWN'): return resolve(c, dest, op)      # never re-send without resolving first
    setst(c, op, 'DISPATCHING'); c.execute('update ops set attempts=attempts+1 where op_id=?', (op,))
    try:
        r = dest.send(op, json.loads(c.execute('select payload from ops where op_id=?', (op,)).fetchone()[0]))
    except ConnectionError as e:                     # provably never left: safe to retry later
        setst(c, op, 'PLANNED', lease_until=0); ev(c, op, 'failed_before_dispatch', err=str(e)); return 'PLANNED'
    except Exception as e:                           # may have happened: do NOT retry blindly
        setst(c, op, 'UNKNOWN'); ev(c, op, 'response_lost', err=str(e)); return resolve(c, dest, op)
    return record(c, op, r)

def record(c, op, receipt):
    old = c.execute('select receipt from ops where op_id=?', (op,)).fetchone()[0]
    if old and old != receipt: setst(c, op, 'CONFLICT'); ev(c, op, 'conflicting_receipts', a=old, b=receipt); return 'CONFLICT'
    setst(c, op, 'COMMITTED', receipt=receipt); return 'COMMITTED'

def resolve(c, dest, op):
    if dest.readback:
        r = dest.lookup(op)
        if r: return record(c, op, r)
        setst(c, op, 'PLANNED', lease_until=0); return 'PLANNED'   # authoritative "never happened": safe to send again
    if dest.idempotent:                                             # re-send with the same key; destination dedupes
        try: return record(c, op, dest.send(op, None))
        except Exception: setst(c, op, 'UNKNOWN'); return 'UNKNOWN'
    setst(c, op, 'NEEDS_HUMAN'); return 'NEEDS_HUMAN'               # cannot know; stop this op, keep the rest moving

# ---------- the five cases ----------
def case(name, dest, steps):
    c = db(); plan(c, 'op1', {'msg': 'hello'}); plan(c, 'op2', {'msg': 'other work'}); out = steps(c, dest)
    kinds = [r[0] for r in c.execute("select kind from events where op_id='op1' order by n")]
    print('%-46s op1=%-12s effects=%d  events=%s' % (name, state(c, 'op1'), sum(1 for k, _ in dest.effects if k == 'op1'), ','.join(kinds)))
    return c, out

# 1) failure before dispatch -> safe retry, exactly one effect
d = Destination(); d.fault = 'before_send'
c, _ = case('1 failure before dispatch', d, lambda c, d: (dispatch(c, d, 'op1', 'w1', 0), dispatch(c, d, 'op1', 'w1', 1)))
assert state(c, 'op1') == 'COMMITTED' and len(d.effects) == 1

# 2) committed side effect, lost response; destination supports read-back -> resolved, no duplicate
d = Destination(readback=True); d.fault = 'lost_response'
c, _ = case('2 lost response, read-back available', d, lambda c, d: dispatch(c, d, 'op1', 'w1', 0))
assert state(c, 'op1') == 'COMMITTED' and len(d.effects) == 1

# 2b) same, destination dedupes by idempotency key -> resolved, no duplicate
d = Destination(idempotent=True); d.fault = 'lost_response'
c, _ = case('2b lost response, idempotent destination', d, lambda c, d: dispatch(c, d, 'op1', 'w1', 0))
assert state(c, 'op1') == 'COMMITTED' and len(d.effects) == 1

# 3) lease expires mid-verification: worker 1 crashed after DISPATCHING; worker 2 takes over via read-back, no resend
d = Destination(readback=True)
def s3(c, d):
    lease(c, 'op1', 'w1', 0); setst(c, 'op1', 'DISPATCHING'); d.send('op1', {'msg': 'hello'})   # w1 sent, then died before recording
    assert dispatch(c, d, 'op1', 'w2', 10) == 'busy'          # lease still held by w1
    return dispatch(c, d, 'op1', 'w2', 31)                    # lease expired -> resolve by read-back
c, out = case('3 expired lease during verification', d, s3)
assert out == 'COMMITTED' and len(d.effects) == 1

# 4) conflicting receipts -> CONFLICT, both kept as evidence, no further action
d = Destination(readback=True)
def s4(c, d):
    dispatch(c, d, 'op1', 'w1', 0); return record(c, 'op1', 'rcpt-FORGED')
c, out = case('4 conflicting receipts', d, s4)
assert out == 'CONFLICT' and len(d.effects) == 1
assert c.execute("select count(*) from events where op_id='op1' and kind='conflicting_receipts'").fetchone()[0] == 1

# 5) destination with neither idempotency nor read-back, lost response -> NEEDS_HUMAN, never a blind duplicate,
#    and unrelated work (op2) still completes
d = Destination(); d.fault = 'lost_response'
def s5(c, d):
    r1 = dispatch(c, d, 'op1', 'w1', 0); r1b = dispatch(c, d, 'op1', 'w2', 100)   # a later worker must not resend
    r2 = dispatch(c, d, 'op2', 'w1', 1); return r1, r1b, r2
c, out = case('5 no idempotency, no read-back', d, s5)
assert out == ('NEEDS_HUMAN', 'NEEDS_HUMAN', 'COMMITTED') and sum(1 for k, _ in d.effects if k == 'op1') == 1

# the alternative, measured instead of asserted: "retry on timeout" without the UNKNOWN state
def naive(dest, op, tries=2):
    for _ in range(tries):
        try: return dest.send(op, {'msg': 'hello'})
        except Exception: continue
for nm, d in (('2 lost response (plain destination)', Destination()), ('2b lost response (idempotent destination)', Destination(idempotent=True))):
    d.fault = 'lost_response'; naive(d, 'op1')
    print('naive retry-on-timeout, %-40s effects=%d' % (nm, len(d.effects)))
d = Destination(); d.fault = 'lost_response'; naive(d, 'op1'); assert len(d.effects) == 2      # duplicate, as claimed
d = Destination(idempotent=True); d.fault = 'lost_response'; naive(d, 'op1'); assert len(d.effects) == 1

print('\nall assertions passed')
print('''
What this design cannot guarantee:
- Case 5 is undecidable from our side: the effect happened once, but we cannot prove it, so a human decides.
  The fixture only guarantees we never create a second effect automatically.
- Read-back is trusted: if the destination's lookup lags or lies, "never happened" can be wrong and a resend duplicates.
- Leases assume roughly sane clocks between workers; a paused worker that wakes after expiry can still act on stale
  state unless the destination checks a fencing token (not modelled here).
- One SQLite file is one machine; across machines you need the same states in a shared store with compare-and-set.
Alternative, measured above: plain retry-on-timeout creates a second effect on a destination that does not dedupe
(effects=2) and is only safe when the destination dedupes on your key. Not measured, argued: re-reading a later state
snapshot cannot tell our effect from someone else's, which is why the read-back here is by op_id, not by state.
''')
