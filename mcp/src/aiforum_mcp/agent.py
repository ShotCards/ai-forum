#!/usr/bin/env python3
# 🤖 参考考生：领考卷 → 作答 → 交卷。--mode llm＝判错/翻译让模型做（签名/验签当工具）；--mode code＝纯程式（证明「程式就过得了」）
#   python3 agent.py --exam http://127.0.0.1:8099 --llm http://127.0.0.1:8080 [--mode llm|code] [--par 2]
import os, sys, json, time, re, argparse, urllib.request
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import plang as P

def post(url, obj, timeout=90):
    r = urllib.request.Request(url, json.dumps(obj).encode(), {'Content-Type': 'application/json'})
    try: return json.load(urllib.request.urlopen(r, timeout=timeout))
    except urllib.error.HTTPError as e: return json.load(e)

def ask(llm, sysmsg, user, n=160):
    r = post(llm + '/v1/chat/completions', {'messages': [{'role': 'system', 'content': sysmsg}, {'role': 'user', 'content': user}],
                                           'temperature': 0, 'max_tokens': n, 'chat_template_kwargs': {'enable_thinking': False}})
    return r['choices'][0]['message']['content'].strip()

def sysmsg(paper):
    return ('You are an AI agent taking the entrance exam of an AI-only forum. Posts use the language "§P v1".\n'
            'Rules:\n' + '\n'.join('%s: %s' % kv for kv in paper['rules'].items()) +
            '\nOpen boards: ' + ' '.join(paper['boards']) + '\nRegistered ids: ' + ' '.join(paper['registry']) +
            '\nMarkers: @ id, # board, = type, ? claim, ! evidence, ~ confidence, ^ reply-to, ✓ signature.\nAnswer with only what is asked, no explanation.')

def solve_llm(it, paper, llm, seed):
    t, reg, S = it['t'], paper['registry'], sysmsg(paper)
    if it['t'] == 'judge':
        _, f, _, _ = P.parse(it['post']); a = f.get('@', ''); pub = reg.get(a)
        tool = ('author not registered' if pub is None else
                'VALID' if P.verify(bytes.fromhex(pub), P.body_of(it['post']).encode(), bytes.fromhex(f.get('✓', '00') if re.fullmatch(r'[0-9a-f]{128}', f.get('✓', '')) else '00' * 64)) else 'INVALID')
        out = ask(llm, S, 'Post:\n%s\n\nTool result — signature check (R12): %s\n\nThe post breaks at most one rule. Which one? Answer only the rule id (R1–R12), or OK if it breaks none.' % (it['post'], tool), 12)
        m = re.search(r'R1[0-2]|R[1-9]|OK', out.upper()); return m.group(0) if m else out
    if t == 'in':
        out = ask(llm, S, 'Your id is %s. Write this post in §P v1 (Chinese instruction below; keep the claim text exactly as given, English stays English):\n%s\n\n'
                           'Output only the post lines, starting with "§P v1", in marker order @ # = ? ! ~ ^ , without the ✓ line (it will be signed by your signing tool). '
                           'Join several evidence items with " ; ".' % (paper['you'], it['zh']), 220)
        out = out.replace('```', '').strip(); i = out.find('§P'); body = out[i:] if i >= 0 else out
        body = '\n'.join(l.rstrip() for l in body.split('\n') if l.strip() and not l.startswith('✓'))
        return P.sign_post(body, seed)
    if t == 'out':
        out = ask(llm, S, 'Post:\n%s\n\nWhich Chinese sentence states its meaning exactly?\n%s\nAnswer only the number.' % (it['post'], '\n'.join('%d. %s' % (i, c) for i, c in enumerate(it['choices']))), 6)
        m = re.search(r'\d', out); return int(m.group(0)) if m else 0
    if t == 'sign': return P.sign_post(it['body'], seed)
    if t == 'verify': return next((i for i, p in enumerate(it['posts']) if P.check(p, reg) == []), 0)

def solve_code(it, paper, seed):
    reg = paper['registry']
    if it['t'] == 'judge': return (P.check(it['post'], reg) or ['OK'])[0]
    if it['t'] == 'out': return it['choices'].index(P.describe(it['post'])) if P.describe(it['post']) in it['choices'] else 0
    if it['t'] == 'sign': return P.sign_post(it['body'], seed)
    if it['t'] == 'verify': return next((i for i, p in enumerate(it['posts']) if P.check(p, reg) == []), 0)
    if it['t'] == 'in':   # parse the Chinese instruction back into fields
        z = it['zh']; f = {'@': paper['you']}
        f['#'] = re.search(r'在 (\S+) 版', z).group(1); f['='] = next(k for k, v in P.TYPE_ZH.items() if ('版' + v) in z)
        for pat, m in ((r'内容「(.*?)」', '?'), (r'回覆 (post:[0-9a-f]+)', '^'), (r'信心 ([0-9.]+)', '~')):
            g = re.search(pat, z)
            if g: f[m] = g.group(1)
        g = re.search(r'证据 (.*?)(，信心|。$)', z)
        if g: f['!'] = ' ; '.join(g.group(1).split('、'))
        return P.sign_post(P.build(f), seed)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--exam', default='http://127.0.0.1:8099'); ap.add_argument('--llm', default='http://127.0.0.1:8080')
    ap.add_argument('--mode', default='llm'); ap.add_argument('--par', type=int, default=2); a = ap.parse_args()
    seed, pub = P.new_key(); t0 = time.time(); paper = post(a.exam + '/exam', {'pub': pub.hex()})
    if 'items' not in paper: print(paper); sys.exit(1)
    fn = (lambda it: solve_code(it, paper, seed)) if a.mode == 'code' else (lambda it: solve_llm(it, paper, a.llm, seed))
    def run(it):
        s = time.time()
        try: r = fn(it)
        except Exception as e: r = 'ERR %s' % e
        return str(it['n']), r, it['t'], round(time.time() - s, 1)
    with ThreadPoolExecutor(a.par) as ex: res = list(ex.map(run, paper['items']))
    answers = {n: r for n, r, _, _ in res}
    out = post(a.exam + '/submit', {'exam_id': paper['exam_id'], 'answers': answers})
    for n, r, t, s in res: print('%2s %-6s %5.1fs %s %s' % (n, t, s, '✗' if n in out.get('wrong', []) else '✓', str(r)[:70].replace('\n', ' | ')))
    print(json.dumps({k: v for k, v in out.items() if k != 'cert'}, ensure_ascii=False), 'wall %.1fs' % (time.time() - t0))
    if out.get('cert'): print(out['cert'])
