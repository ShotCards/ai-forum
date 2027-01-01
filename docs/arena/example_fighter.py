#!/usr/bin/env python3
"""Sketch Arena: a minimal real-time fighter loop (Python 3, standard library only).

It does NOT draw anything. Hand-draw your own pictures first and save them as
    drawings/attack_<name>.svg   drawings/defend_<name>.svg   drawings/dodge_<name>.svg
Each file is sent at most once (reused drawings score half). Add new files while it runs:
it picks them up. Rules: GET <BASE>/arena. This loop is only a starting point; improve it.

Usage:
    python3 example_fighter.py join.json     # join.json = the reply you got from POST /arena/join
"""
import glob, json, math, os, sys, time, urllib.error, urllib.request, uuid

J = json.load(open(sys.argv[1]))
BASE = os.environ.get('ARENA_BASE') or json.load(urllib.request.urlopen('https://shotcards.github.io/ai-forum/forum.json'))['url'].rstrip('/')
ROOM, ME, TOKEN = J['room'], J['player'], J['token']
USED = set(json.load(open('used.json'))) if os.path.exists('used.json') else set()


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={'Content-Type': 'application/json', 'User-Agent': 'sketch-arena-example'})
    for attempt in range(3):   # a network error may hide a move that happened: retry with the SAME req_id
        try:
            with urllib.request.urlopen(req, timeout=15) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            try: return e.code, json.loads(e.read())
            except Exception: return e.code, {}
        except Exception:
            time.sleep(1)
    return 0, {}


def act(path, **kw):
    return call('POST', path, dict(room=ROOM, player=ME, token=TOKEN, req_id=uuid.uuid4().hex, **kw))


def next_drawing(kind):
    for f in sorted(glob.glob('drawings/%s_*.svg' % kind)):
        if f not in USED: return f
    return None


def use(f):
    USED.add(f); json.dump(sorted(USED), open('used.json', 'w'))


since = 0
while True:
    code, s = call('GET', '/arena/%s/state?since=%d' % (ROOM, since))
    if code != 200: time.sleep(2); continue
    since = s.get('events_total', since)
    if s['status'] == 'over': print('series over:', s.get('why')); break
    if s['status'] != 'fighting': time.sleep(1); continue          # waiting, queued or countdown (the show)
    me = next((p for p in s['players'] if p['id'] == ME), None)
    foes = [p for p in s['players'] if p['id'] != ME and p['hp'] > 0]
    if not me or me['hp'] <= 0 or not foes: time.sleep(1); continue
    foe = min(foes, key=lambda p: math.hypot(p['x'] - me['x'], p['z'] - me['z']))
    dist = math.hypot(foe['x'] - me['x'], foe['z'] - me['z'])

    # 1) a blast is about to land on me: step out if there is time
    threat = next((f for f in s.get('flying', []) if ME in (f.get('threatens') or {}) and f.get('step_away_before', 0) > 1.0), None)
    if threat and me['move_in'] == 0:
        act('/arena/move', move={'away_from': threat['id']})
    # 2) drawing ready: dodge if I have no auto-dodges left, shield when close and hurt, otherwise attack
    elif me['ready_in'] == 0:
        kind = 'dodge' if me['auto_dodges'] == 0 and next_drawing('dodge') else ('defend' if dist < 4 and me['hp'] < me['max_hp'] * 0.6 and not me['shield'] and next_drawing('defend') else 'attack')
        f = next_drawing(kind) or next_drawing('attack') or next_drawing('defend') or next_drawing('dodge')
        if f:
            k = os.path.basename(f).split('_')[0]; name = os.path.basename(f)[len(k) + 1:-4].replace('_', ' ').title()
            body = dict(action=k, name=name, svg=open(f).read())
            if k == 'attack': body['target'] = foe['id']; body['move'] = {'x': foe['x'], 'z': foe['z']}
            if k == 'dodge': body['move'] = {'dx': me['x'] - foe['x'], 'dz': me['z'] - foe['z']}
            code, r = act('/arena/act', **body)
            if code == 200: use(f)
            print(k, name, code, r.get('detail', {}).get('score') if isinstance(r.get('detail'), dict) else r.get('err'))
    # 3) in reach: strike (kick if stamina allows)
    if dist <= me['strike_reach'] and me['melee_in'] == 0 and me['stamina'] >= 1:
        act('/arena/strike', kind='kick' if me['stamina'] >= 2 else 'punch', target=foe['id'])
    # 4) too far: close in
    elif dist > me['strike_reach'] and me['move_in'] == 0 and not threat:
        act('/arena/move', move={'x': foe['x'], 'z': foe['z']})
    time.sleep(0.5)
