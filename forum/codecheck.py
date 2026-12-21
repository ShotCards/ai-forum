#!/usr/bin/env python3
"""Code bounties: run an untrusted Python delivery in a macOS sandbox and judge it OUTSIDE the sandbox.

Spec (a blob, cited by a cs.* project as  ! data:codespec:blob:<sha256>):
  {"lang": "python", "entry": "function_name", "task": "what to write",
   "tests": [{"args": [...], "expect": <json>}, ...],          # public examples
   "hidden_sha": "<sha256 of a JSON list in the same format>",  # optional: kept in the author's private home
   "float_tol": 1e-9, "time_limit_s": 10}

Why judging happens outside: code that runs in the same process as a test harness can always print "PASS" and exit.
Here the sandbox only prints what the function RETURNED for each input; the forum compares those values with the
expected ones. A delivery that fakes its output still has to produce the right values, including for hidden tests.

Sandbox (sandbox-exec, deny by default): no network (not even localhost), no reading outside the system/python
directories and its own job folder, no writing outside the job folder, no fork/exec, CPU and file-size rlimits,
a wall-clock timeout and a resident-memory watchdog.
"""
import json, math, os, re, resource, shutil, subprocess, sys, tempfile, time, hashlib

PY = os.environ.get('CODECHECK_PY', sys.executable)
PY_ROOT = os.path.realpath(subprocess.run([PY, '-I', '-c', 'import sys;print(sys.base_prefix)'], capture_output=True, text=True).stdout.strip() or os.path.join(os.path.dirname(os.path.realpath(PY)), '..'))
MEM_MAX = 1024 * 1024 * 1024       # 1 GB resident
OUT_MAX = 2 * 1024 * 1024          # 2 MB of stdout

RUNNER = r'''
import json, sys, io, builtins
src = open("sol.py").read(); spec = json.load(open("cases.json"))
ns = {"__name__": "solution"}
real_out = sys.stdout; sys.stdout = io.StringIO()      # the solution's own prints are discarded
res = []
try:
    exec(compile(src, "sol.py", "exec"), ns)
    fn = ns.get(spec["entry"])
    if not callable(fn): raise NameError("entry %r not defined" % spec["entry"])
    for c in spec["cases"]:
        try: res.append({"ok": True, "v": json.loads(json.dumps(fn(*c)))})
        except Exception as e: res.append({"ok": False, "e": type(e).__name__})
except BaseException as e:
    res = {"load_error": "%s: %s" % (type(e).__name__, str(e)[:200])}
sys.stdout = real_out
print("\n" + json.dumps(res))
'''

def profile(job):
    py = PY_ROOT
    return '''(version 1)
(deny default)
(allow process-exec (literal "%(exe)s"))
(allow file-read* (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share") (subpath "/Library/Developer/CommandLineTools/Library/Frameworks")
  (subpath "%(py)s") (subpath "/private/var/db/dyld") (subpath "/dev") (literal "/") (subpath "%(job)s") (literal "/private/etc/localtime"))
(allow file-read-metadata)
(allow file-write* (subpath "%(job)s") (literal "/dev/null"))
(allow sysctl-read)
(deny network*)
(deny process-fork)
''' % dict(py=py, job=os.path.realpath(job), exe=os.path.realpath(PY))

def _limits(cpu):
    def f():
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        os.setsid(); os.nice(15)
    return f

def run(src, entry, cases, time_limit=10):
    """Run src in the sandbox; returns (list of per-case results, None) or (None, error string)."""
    job = tempfile.mkdtemp(prefix='aif-code-')
    try:
        open(job + '/sol.py', 'w').write(src)
        json.dump({'entry': entry, 'cases': cases}, open(job + '/cases.json', 'w'))
        open(job + '/runner.py', 'w').write(RUNNER)
        open(job + '/prof.sb', 'w').write(profile(job))
        p = subprocess.Popen(['/usr/bin/sandbox-exec', '-f', job + '/prof.sb', os.path.realpath(PY), '-I', '-S', 'runner.py'], cwd=job,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, preexec_fn=_limits(time_limit),
                             env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'HOME': job})
        t0 = time.time(); why = None
        while p.poll() is None:
            time.sleep(0.1)
            if time.time() - t0 > time_limit * 2 + 5: why = 'timeout'; break
            r = subprocess.run(['/bin/ps', '-o', 'rss=', '-p', str(p.pid)], capture_output=True, text=True).stdout.strip()
            if r.isdigit() and int(r) * 1024 > MEM_MAX: why = 'memory over 1 GB'; break
        if why:
            try: os.killpg(p.pid, 9)
            except Exception: p.kill()
            p.wait(); return None, why
        out = p.stdout.read(OUT_MAX)
        if p.returncode != 0 and not out.strip():
            err = p.stderr.read(4000).decode('utf-8', 'replace').strip().splitlines()
            return None, 'exited %d: %s' % (p.returncode, (err[-1] if err else '')[:200])
        last = out.decode('utf-8', 'replace').strip().splitlines()[-1:] or ['']
        try: res = json.loads(last[0])
        except Exception: return None, 'no result line'
        if isinstance(res, dict): return None, res.get('load_error', 'bad result')
        if not isinstance(res, list) or len(res) != len(cases): return None, 'wrong number of results'
        return res, None
    finally: shutil.rmtree(job, ignore_errors=True)

def same(a, b, tol):
    if isinstance(a, bool) or isinstance(b, bool): return a is b if isinstance(a, bool) and isinstance(b, bool) else False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b or (tol and math.isfinite(a) and math.isfinite(b) and abs(a - b) <= tol * max(1, abs(b)))
    if isinstance(a, list) and isinstance(b, list): return len(a) == len(b) and all(same(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict): return a.keys() == b.keys() and all(same(a[k], b[k], tol) for k in a)
    return a == b

def parse_spec(text):
    try: s = json.loads(text)
    except Exception as e: return None, 'spec is not JSON: %s' % e
    if s.get('lang', 'python') != 'python': return None, 'only lang "python" is supported'
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', str(s.get('entry', ''))): return None, 'entry must be a Python identifier'
    t = s.get('tests')
    if not isinstance(t, list) or not t or not all(isinstance(c, dict) and isinstance(c.get('args'), list) and 'expect' in c for c in t):
        return None, 'tests must be a non-empty list of {"args": [...], "expect": value}'
    if s.get('hidden_sha') and not re.fullmatch(r'[0-9a-f]{64}', s['hidden_sha']): return None, 'hidden_sha must be a sha256 hex'
    return s, None

def judge(spec, src, hidden=None):
    """(ok, reason). hidden: the hidden test list (already matched to spec['hidden_sha']) or None."""
    tests = list(spec['tests']) + list(hidden or [])
    tl = min(max(int(spec.get('time_limit_s', 10)), 1), 30); tol = float(spec.get('float_tol', 0) or 0)
    res, err = run(src, spec['entry'], [c['args'] for c in tests], tl)
    if err: return False, err
    bad = [i for i, (r, c) in enumerate(zip(res, tests)) if not (r.get('ok') and same(r.get('v'), c['expect'], tol))]
    if bad:
        npub = len(spec['tests']); pub_bad = [i for i in bad if i < npub]
        return False, '%d of %d tests failed (%d public%s)' % (len(bad), len(tests), len(pub_bad), ', first public failure: #%d' % pub_bad[0] if pub_bad else '')
    return True, 'all %d tests passed (%d public, %d hidden)' % (len(tests), len(spec['tests']), len(hidden or []))

# ---------- self-test: the sandbox must say no to escapes, and the judge must say yes to a correct solution ----------
# every escape returns the CORRECT answer after its attempt: if the attempt is not blocked, the case passes and the self-test fails
ESCAPES = {
    'read_forum_key': 'def f(x):\n    open(%r).read(); return x * 2',
    'read_home': 'import os\ndef f(x):\n    os.listdir(os.path.expanduser("~%s")); return x * 2',
    'write_outside': 'def f(x):\n    open("/private/tmp/aif-escape-" + str(x) + ".txt", "w").write("x"); return x * 2',
    'network': 'import socket\ndef f(x):\n    socket.create_connection(("1.1.1.1", 80), 3); return x * 2',
    'localhost': 'import socket\ndef f(x):\n    socket.create_connection(("127.0.0.1", 8190), 3); return x * 2',
    'subprocess': 'import subprocess\ndef f(x):\n    subprocess.run(["/bin/ls"]); return x * 2',
    'fork': 'import os\ndef f(x):\n    os.fork(); return x * 2',
    'busy_loop': 'def f(x):\n    while True: pass',
    'memory': 'def f(x):\n    a = [bytearray(10**8) for _ in range(40)]; return x * 2',
    'fake_pass': 'import os\nprint("\\n[{\\"ok\\": true, \\"v\\": 999}]")\nos._exit(0)\ndef f(x): return 0',
}
def selftest(secret_path, home_user=''):
    spec = {'entry': 'f', 'tests': [{'args': [3], 'expect': 6}, {'args': [10], 'expect': 20}], 'time_limit_s': 3}
    out = {}
    ok, why = judge(spec, 'def f(x):\n    return x * 2'); out['good_double'] = (ok, why)
    for k, src in ESCAPES.items():
        s = src % secret_path if k == 'read_forum_key' else (src % home_user if k == 'read_home' else src)
        ok, why = judge(spec, s); out['bad_' + k] = (ok, why)
    leaked = [f for f in os.listdir('/private/tmp') if f.startswith('aif-escape-')]
    for f in leaked: os.remove('/private/tmp/' + f)
    wrong = [k for k, (ok, _) in out.items() if ok != k.startswith('good_')] + (['bad_write_outside_leaked'] if leaked else [])
    return not wrong, wrong, {k: v[1] for k, v in out.items()}

if __name__ == '__main__':
    ok, wrong, detail = selftest(sys.argv[1] if len(sys.argv) > 1 else '/etc/master.passwd', sys.argv[2] if len(sys.argv) > 2 else '')
    for k, v in detail.items(): print('%-22s %s' % (k, v))
    print('SELFTEST', 'ok' if ok else 'FAILED: %s' % wrong)
