#!/usr/bin/env python3
"""Analyst "ring view": one self-contained HTML file, no network, opens by double click.

  python tools/ring_view.py --input applications.csv --out screens/ring_view.html [--scores scores.csv]
  python tools/ring_view.py --demo                    # invented applications from tools/generator.py

The detector decides WHO is in a ring. This file explains WHY, and it works that out again from the rows
themselves: every number on the page is counted from the input, and every "normally" is counted from the
applications that are in no ring.
"""
import argparse, csv, json, math, os, random, sys
from collections import Counter, defaultdict
from datetime import date, datetime
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PHONE, SIM, ACCT = 'device_id', 'sim_hash', 'payout_account_hash'
IDS = (ACCT, PHONE, SIM)
KIND = {PHONE: 'phone', SIM: 'sim', ACCT: 'account'}
ONE = {PHONE: 'phone', SIM: 'SIM', ACCT: 'bank account'}
MANY = {PHONE: 'phones', SIM: 'SIMs', ACCT: 'bank accounts'}
HI = {PHONE: ('फ़ोन', 'फ़ोन'), SIM: ('सिम', 'सिम'), ACCT: ('बैंक खाता', 'बैंक खाते')}
DEMO_SEED = '21'


# ---------- small helpers ----------
def rupees(x):
    s = str(int(round(x))); head, tail = s[:-3], s[-3:]; parts = []
    while len(head) > 2: parts.insert(0, head[-2:]); head = head[:-2]
    if head: parts.insert(0, head)
    return '₹' + ','.join(parts + [tail])


def num(x): return rupees(x)[1:]


def plural(n, one, many=None): return '%s %s' % (num(n), one if n == 1 else (many or one + 's'))


def duration(h):
    """hours -> (value, English unit, Hindi unit)"""
    if h < 1.5: v = max(1, round(h * 60)); return v, 'minute' if v == 1 else 'minutes', 'मिनट'
    if h < 48: v = round(h); return v, 'hours', 'घंटे'
    v = round(h / 24); return v, 'days', 'दिन'


def span_text(h): v, u, _ = duration(h); return '%d %s' % (v, u)


def gap_text(sec):
    sec = int(round(sec))
    if sec < 60: return '%d sec' % sec, '%d सेकंड' % sec
    if sec < 3600:
        m, s = divmod(sec, 60)
        return ('%d min' % m + (' %d sec' % s if s else ''), '%d मिनट' % m + (' %d सेकंड' % s if s else ''))
    h, m = divmod(round(sec / 60), 60)
    return '%d hr' % h + (' %d min' % m if m else ''), '%d घंटे' % h + (' %d मिनट' % m if m else '')


def letters(i):
    s = ''
    i += 1
    while i: i, r = divmod(i - 1, 26); s = chr(65 + r) + s
    return s


def when(s):
    try: return datetime.fromisoformat(str(s).strip().replace('Z', '+00:00')).replace(tzinfo=None)
    except ValueError: return None


def median(v):
    v = sorted(v); n = len(v)
    return 0 if not n else v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def as_int(kind, v):
    """the number inside an identifier, so that 'in a row' can be tested"""
    try:
        if kind in (PHONE, SIM):
            tail = v.split('_')[-1]
            return int(tail, 16) if len(tail) >= 8 and int(tail, 16) else None
        if kind == 'ifsc': return int(v[5:]) + 10 ** 7 * sum(ord(c) * 128 ** i for i, c in enumerate(v[:4])) if v[5:].isdigit() else None
        if kind == 'pin_code': return int(v) if v.isdigit() else None
        return v
    except ValueError: return None


def name_like(a, b):
    """two spellings of one name: word order, initials and typing slips are ignored"""
    x, y = a.lower().replace('.', ' ').split(), b.lower().replace('.', ' ').split()
    if not x or not y: return False
    if len(x) > len(y): x, y = y, x
    left = list(y); s = 0.
    for w in x:
        sc = [1. if w == z else .8 if (len(w) == 1 or len(z) == 1) and w[0] == z[0] else SequenceMatcher(None, w, z).ratio() for z in left]
        k = sc.index(max(sc)); s += sc[k] if sc[k] >= .7 else 0; left.pop(k)
        if not left: break
    return s / len(x) >= .78


def dob_like(a, b):
    return a == b or (a[:4] == b[:4] and a[5:7] == b[8:] and a[8:] == b[5:7]) or sum(p != q for p, q in zip(a, b)) <= 1


def run_of(vals, step):
    """longest stretch of different values that follow each other closely; returns positions in vals"""
    o = sorted((v, i) for i, v in enumerate(vals) if v is not None); best = []; cur = []; last = None
    for v, i in o:
        if last is not None and v == last: continue
        cur = cur + [i] if last is not None and v - last <= step else [i]
        last = v
        if len(cur) > len(best): best = cur
    return best


# ---------- the evidence engine ----------
class File:
    def __init__(s, rows, out):
        s.rows = []
        for r in rows:
            q = {k: str(v or '').strip() for k, v in r.items() if k}
            for f in ('application_id', 'ts', 'name', 'dob', 'pin_code', 'ifsc', 'channel') + IDS: q.setdefault(f, '')
            me = q['application_id']
            for f in IDS: q[f] = q[f] if len(set(q[f])) > 1 else 'missing-' + me          # empty, or all zeros
            q['name'] = ' '.join(q['name'].split()) or '(no name)'
            try: q['amt'] = float(q.get('amount', '').replace(',', ''))
            except ValueError: q['amt'] = 0.
            if not 0 <= q['amt'] < 1e12: q['amt'] = 0.
            q['t'] = when(q['ts']); q['who'] = (q['name'].lower(), q['dob'])
            try: q['born'] = date.fromisoformat(q['dob'][:10]).toordinal()
            except ValueError: q['born'] = None
            s.rows.append(q)
        good = [q['t'] for q in s.rows if q['t']] or [datetime(2000, 1, 1)]
        s.t0, s.t1 = min(good), max(good)
        for q in s.rows: q['h'] = ((q['t'] or s.t0) - s.t0).total_seconds() / 3600
        s.window = max(1., (s.t1 - s.t0).total_seconds() / 3600)
        s.score = [float(x) for x, _ in out]; s.ring = [g for _, g in out]
        g = defaultdict(list)
        for i, x in enumerate(s.ring):
            if x: g[x].append(i)
        s.groups = dict(g)
        s.out = sorted((i for i in range(len(s.rows)) if not s.ring[i]), key=lambda i: s.rows[i]['application_id'])
        s.nout = len(s.out)
        s.c = {f: Counter(s.rows[i][f] for i in s.out) for f in ('ifsc', 'pin_code', 'dob', 'channel', 'amt') + IDS}
        s.users = {}; s.sharing = {}; s.single = {}; s.typical = {}; s.wait = {}
        for f in IDS:
            u = defaultdict(set)
            for i, q in enumerate(s.rows): u[q[f]].add(q['who'])
            s.users[f] = {k: len(v) for k, v in u.items()}
            o = defaultdict(set)
            for i in s.out: o[s.rows[i][f]].add(s.rows[i]['who'])
            sizes = [len(v) for v in o.values()] or [1]; s.sharing[f] = sum(x for x in sizes if x > 1) / max(1, sum(sizes))
            late = defaultdict(list)
            for i in s.out: late[s.rows[i][f]].append(i)
            wait = [max(s.rows[i]['h'] for i in v) - min(s.rows[i]['h'] for i in v) for k, v in late.items() if len(o[k]) > 1]
            s.wait[f] = median(wait) if len(wait) >= 5 else None
            s.typical[f] = int(median(sizes)); s.single[f] = sum(x == 1 for x in sizes) / len(sizes)
        s.out_sorted = sorted(s.out, key=lambda i: s.rows[i]['h'])
        s.samples = {}

    def sample(s, m, fn):
        """what the same measurement gives for ordinary groups of the same size"""
        if s.nout < m: return 0
        R = random.Random(7 * m); return median([fn(R.sample(s.out, m)) for _ in range(25)])

    def steady(s, idx):
        t = sorted(s.rows[i]['h'] for i in idx); g = [(b - a) * 3600 for a, b in zip(t, t[1:])]
        if not g: return 0, 0
        mid = median(g); return sum(abs(x - mid) <= max(2., .02 * mid) for x in g), mid


def ring(F, rid, idx):
    R = F.rows; idx = sorted(idx, key=lambda i: (R[i]['h'], R[i]['application_id'])); m = len(idx); ln = math.log
    people = len({R[i]['who'] for i in idx}); N = max(1, F.nout)
    items = []; ev = []; names = {}
    # tightest stretch of time that holds most of the ring
    H = [R[i]['h'] for i in idx]; full = H[-1] - H[0]; k = max(2, math.ceil(.8 * m))
    core = min(H[a + k - 1] - H[a] for a in range(m - k + 1))
    burst = core < full / 3 and full > 6
    span = core if burst else full
    sv, su, sh = duration(span)
    time_en = ('most ' if burst else '') + 'in %d %s' % (sv, su); time_hi = ('ज़्यादातर ' if burst else '') + '%d %s में' % (sv, sh)

    def item(kind, label, code, full_value, mem, solid, what):
        items.append(dict(k=kind, label=label, code=code, full=full_value, mem=sorted(mem), solid=solid, what=what)); return len(items) - 1

    # 1. shared phone, SIM or account
    shared = {}
    for f in IDS:
        g = defaultdict(list)
        for p, i in enumerate(idx): g[R[i][f]].append(p)
        hubs = sorted((v for v in g.items() if len(v[1]) > 1), key=lambda v: (-len(v[1]), v[0]))
        first = len(items); 
        for n, (val, mem) in enumerate(hubs):
            code = letters(n) if f == PHONE else str(n + 1)
            lab = {PHONE: 'Phone ', SIM: 'SIM ', ACCT: 'Account '}[f] + code; names[f, val] = lab
            item(KIND[f], lab, code, val, mem, 1, ONE[f])
            mine = len({R[idx[p]]['who'] for p in mem}); items[-1]['others'] = F.users[f][val] - mine
            items[-1]['busy'] = int(f == PHONE and items[-1]['others'] >= max(5, mine))                 # probably a shop's phone
        who = [len({R[idx[p]]['who'] for p in mem}) for _, mem in hubs]
        shared[f] = dict(hubs=hubs, distinct=len(g), first=first, who=who)
        strong = [(n, w) for n, w in enumerate(who) if w > 1]
        if not strong: continue
        st = sum((w - 1) * ln((len(R) + 1) / (F.users[f][hubs[n][0]] - w + 1)) for n, w in strong)
        n0, top = max(strong, key=lambda x: (not items[first + x[0]]['busy'], x[1])); share = top / people
        verb = {PHONE: 'applied from one phone', SIM: 'used one SIM card', ACCT: 'are paid into one bank account'}[f]
        cover = len({R[idx[p]]['who'] for n, _ in strong for p in hubs[n][1]})
        if share >= .55 or len(strong) == 1:
            title = '%d of %d people %s' % (top, people, verb) if top < people else 'All %d people %s' % (people, verb)
            ev.append(dict(s=st, f=f, items=[first + n0], title=title, here=(top, plural(top, 'person', 'people') + ' on ' + items[first + n0]['label']),
                           norm=(F.typical[f], '%s per %s' % (plural(F.typical[f], 'person', 'people'), ONE[f])),
                           note='%s%% of %s outside the rings belong to one person only.' % (pct(F.single[f]), MANY[f])))
        else:
            usual = people * F.sharing[f]; tie = min(w for _, w in strong) == top; it = [first + n for n, _ in strong]
            it.sort(key=lambda n: n != first + n0)
            ev.append(dict(s=st, f=f, items=it, title='%d of %d people share %s with another member' % (cover, people, 'a ' + ONE[f] if f != ACCT else 'an account'),
                           here=(cover, '%d of %d people' % (cover, people)), norm=(usual, '%s in a group this size' % about(usual)), note='%s in all.' % plural(len(strong), 'shared ' + ONE[f], 'shared ' + MANY[f]), few=1, tie=tie))
    has_id = any(w > 1 for f in IDS for w in shared[f]['who'])

    # 1b. how fast one shared item was used, against shared items outside the rings
    if ev:
        e = max(ev, key=lambda e: e['s']); f = e['f']; mem = items[e['items'][0]]['mem']; wait = F.wait[f]
        if len(e['items']) == 1 and len(mem) >= 3 and wait:
            h = [H[p] for p in mem]; k = max(2, math.ceil(.8 * len(h))); fast = min(h[a + k - 1] - h[a] for a in range(len(h) - k + 1))
            if fast * 4 < wait:
                ev.append(dict(s=min(e['s'] * .5, len(mem) * ln(wait / max(fast, .02))), f='speed', items=[], title='%s was used by %d people within %s' % (items[e['items'][0]]['label'], len({R[idx[p]]['who'] for p in mem if p < m}) if k == len(h) else k, span_text(fast)),
                               here=(k, '%d in %s' % (k, span_text(fast))), norm=(k * fast / wait, about(k * fast / wait) + ' at the usual pace'), note='Usual pace: a %s shared outside the rings is spread over %s.' % (ONE[f], span_text(wait))))

    # 2. one place or one amount, far more often than chance
    def common(f, vals=None):
        c = Counter(R[i][f] for i in idx); return min(c.items(), key=lambda x: (-x[1], str(x[0])))
    ratio = min(1., max(span, .5) / F.window)
    acct_top = shared[ACCT]['hubs'][0] if shared[ACCT]['hubs'] else None
    for f in ('ifsc', 'pin_code', 'amt'):
        v, q = common(f)
        if q < 3 or q / m < .5 or not v: continue
        mem = [p for p, i in enumerate(idx) if R[i][f] == v]; cout = F.c[f][v]
        st = (q - 1) * ln((q / m) / ((cout + .5) / (N + 1)))
        if f == 'ifsc' and acct_top:                                        # one account always has one branch: not a second reason
            alone = [p for p in mem if p not in acct_top[1]]
            if len(alone) < 3 or len(alone) < .4 * m: continue
        if st <= 3: continue
        allq = 'All %d' % m if q == m else '%d of %d' % (q, m)
        if f == 'amt':
            exp = m * cout / N
            it = item('amount', rupees(v), rupees(v), rupees(v), mem, 0, 'same amount')
            ev.append(dict(s=st, f=f, items=[it], title='%s asked for exactly %s' % (allq, rupees(v)), here=(q, plural(q, 'request') + ' for ' + rupees(v)),
                           norm=(exp, about(exp) + ' in a group this size'), note='Outside the rings, %s of %s asked for this amount.' % (num(cout), plural(F.nout, 'applicant'))))
        else:
            exp = cout * ratio
            if q < 2 * exp: continue                                         # a busy place is not evidence
            st = min(st, (q - 1) * ln(q / max(exp, .5))); pl = 'bank branch' if f == 'ifsc' else 'PIN code'
            it = item('branch' if f == 'ifsc' else 'pin', ('Branch ' if f == 'ifsc' else 'PIN ') + v, v, v, mem, 0, 'same ' + pl)
            tail = ' in %s' % span_text(span)
            ev.append(dict(s=st, f=f, items=[it], title='%s %s one %s' % (allq, 'use' if f == 'ifsc' else 'gave', pl), here=(q, '%d%s' % (q, tail)),
                           norm=(exp, about(exp) + tail), note='Everyone else in the file: %s from here in %s.' % (plural(cout, 'application'), span_text(F.window))))

    # 3. one person behind many applications
    best = []
    for p in range(0, m, max(1, m // 40)):
        a = R[idx[p]]; g = [x for x, i in enumerate(idx) if dob_like(a['dob'], R[i]['dob']) and name_like(a['name'], R[i]['name'])]
        if len(g) > len(best): best = g; core_p = a
    if len(best) >= 3 and len(best) >= .5 * m:
        cout = sum(1 for i in F.out if dob_like(core_p['dob'], R[i]['dob']) and name_like(core_p['name'], R[i]['name']))
        spell = sorted({R[idx[p]]['name'] for p in best}); kit = {f: len({R[idx[p]][f] for p in best}) for f in IDS}
        it = item('person', 'Same person?', 'Name', core_p['name'] + ', born ' + core_p['dob'], best, 0, 'same name and birth date')
        exp = (cout + 1) if cout else 1
        ev.append(dict(s=(len(best) - 1) * ln((N + 1) / (cout + 1)) * 1.1, f='person', items=[it], title='%d applications carry nearly the same name and birth date' % len(best),
                       here=(len(best), '%d applications, %s, %s' % (len(best), plural(kit[PHONE], 'phone'), plural(kit[ACCT], 'account'))), norm=(1, '1 application per person'),
                       note='Spellings used: ' + ', '.join(spell[:4]) + (' and %d more.' % (len(spell) - 4) if len(spell) > 4 else '.')))
    else:
        v, q = common('dob')
        if q >= 3 and q / m >= .5 and v:
            st = (q - 1) * ln((q / m) / ((F.c['dob'][v] + .5) / (N + 1)))
            if st > 3:
                mem = [p for p, i in enumerate(idx) if R[i]['dob'] == v]; it = item('birth', 'Born ' + v, 'Born', v, mem, 0, 'same birth date')
                exp = m * F.c['dob'][v] / N
                ev.append(dict(s=st, f='dob', items=[it], title='%d of %d have the same birth date' % (q, m), here=(q, plural(q, 'person', 'people') + ' born ' + v), norm=(exp, about(exp) + ' in a group this size'),
                               note='Outside the rings, %s of %s share it.' % (num(F.c['dob'][v]), plural(F.nout, 'applicant'))))

    # 4. values that count up: birth dates, phone IDs, SIMs, branches, PIN codes
    def seq(key, step, get, lab, what, title, kind, show):
        vals = [get(R[i]) for i in idx]; run = run_of(vals, step)
        if len(run) < max(4, .55 * m): return
        base = F.sample(m, lambda s: len(run_of([get(R[i]) for i in s], step))); base = max(1, int(base))
        if len(run) < 2.5 * base: return
        it = item(kind, lab, '123', ', '.join(show(R[idx[p]]) for p in run[:4]) + (' ...' if len(run) > 4 else ''), run, 0, what)
        ev.append(dict(s=(len(run) - base) * 6., f='seq_' + key, items=[it], title=title % len(run), here=(len(run), '%d in a row' % len(run)), norm=(base, '%s in a group this size' % ('none' if base == 1 else '%d in a row' % base)),
                       note='For example ' + ', '.join(show(R[idx[p]]) for p in run[:3]) + '.', plainzero=base == 1))
    tail = lambda f: (lambda r: '…' + r[f][-5:])
    seq('phone', 16, lambda r: as_int(PHONE, r[PHONE]), 'Phone IDs in a row', 'phone IDs in a row', '%d phone IDs follow one another', 'seq', tail(PHONE))
    seq('sim', 16, lambda r: as_int(SIM, r[SIM]), 'SIMs in a row', 'SIM IDs in a row', '%d SIM IDs follow one another', 'seq', tail(SIM))
    seq('ifsc', 3, lambda r: as_int('ifsc', r['ifsc']), 'Branches in a row', 'branch codes in a row', '%d bank branch codes count up one by one', 'seq', lambda r: r['ifsc'])
    seq('pin', 3, lambda r: as_int('pin_code', r['pin_code']), 'PINs in a row', 'PIN codes in a row', '%d PIN codes count up one by one', 'seq', lambda r: r['pin_code'])
    if not any(e['f'] in ('person', 'dob') for e in ev):
        seq('dob', 5, lambda r: r['born'], 'Birth dates in a row', 'birth dates in a row', '%d birth dates sit only a few days apart', 'birth', lambda r: r['dob'])

    # 5. machine-like timing
    if m >= 5:
        q, mid = F.steady(idx)
        if q >= .55 * (m - 1) and mid >= 2:
            o = F.out_sorted; base = median([F.steady(o[a:a + m])[0] for a in range(0, max(1, len(o) - m), max(1, len(o) // 25))]) if len(o) > m else 0
            if q >= 2.5 * max(1, base):
                near = lambda p: 0 <= p < m - 1 and abs((H[p + 1] - H[p]) * 3600 - mid) <= max(2., .02 * mid)
                on_beat = [p for p in range(m) if near(p) or near(p - 1)]
                en, hi = gap_text(mid); it = item('clock', 'Every ' + en, 'Clock', 'Every ' + en, on_beat, 0, 'steady timing')
                ev.append(dict(s=(q - base) * 5., f='steady', items=[it], title='The gap between applications is %s %s' % ('always' if q == m - 1 else 'nearly always' if q >= .8 * (m - 1) else 'mostly', en), here=(q, '%d of %d gaps identical' % (q, m - 1)), norm=(base, '%d of %d gaps' % (base, m - 1)),
                               note='People rarely apply on a fixed beat; scripts often do.', gap=(en, hi), plainzero=0))

    # 6. supporting signs only
    if not any(e['f'] == 'amt' for e in ev) and m >= 4:
        A = sorted(R[i]['amt'] for i in idx); k = math.ceil(.8 * m); a = min(range(m - k + 1), key=lambda a: A[a + k - 1] - A[a]); lo, hi_ = A[a], A[a + k - 1]
        cout = sum(lo <= R[i]['amt'] <= hi_ for i in F.out); q = sum(lo <= x <= hi_ for x in A); st = .5 * (q - 1) * ln((q / m) / ((cout + .5) / (N + 1)))
        if lo > 0 and hi_ <= 1.35 * lo and st > 4 and hi_ > lo:
            mem = [p for p, i in enumerate(idx) if lo <= R[i]['amt'] <= hi_]; it = item('amount', 'Similar amounts', '₹', '%s to %s' % (rupees(lo), rupees(hi_)), mem, 0, 'similar amount')
            exp = m * cout / N
            ev.append(dict(s=st, f='band', items=[it], title='%d of %d asked for nearly the same amount' % (q, m), here=(q, '%d between %s and %s' % (q, rupees(lo), rupees(hi_))), norm=(exp, about(exp) + ' in a group this size'), note='Outside the rings, %s of %s fall in this range.' % (num(cout), plural(F.nout, 'applicant'))))
    v, q = common('channel')
    if q >= .85 * m and m >= 4 and v:
        cout = F.c['channel'][v]; st = .5 * (q - 1) * ln((q / m) / ((cout + .5) / (N + 1)))
        exp = m * cout / N
        if st > 4 and q >= 2 * exp: ev.append(dict(s=min(st, 9), f='channel', items=[], title='%d of %d applied through %s' % (q, m, {'web': 'the website', 'ios': 'the iPhone app', 'android': 'the Android app'}.get(v, v)), here=(q, plural(q, 'application')), norm=(exp, about(exp) + ' in a group this size'), note='A supporting sign only: on its own it means little.'))

    ev.sort(key=lambda e: (-e['s'], e['f'])); ev = ev[:4]
    strength = sum(e['s'] for e in ev)
    main = ev[0] if ev else None
    keep = {x for e in ev for x in e['items']} | {n for n, it in enumerate(items) if it['solid']}
    for n, it in enumerate(items): it['main'] = int(bool(main) and n in main['items'][:1] + ([] if main.get('few') else main['items'])); it['on'] = int(n in keep)
    linked = defaultdict(list)
    for n, it in enumerate(items):
        if n in keep:
            for p in it['mem']: linked[p].append(n)
    core_items = {x for e in ev[:2] for x in e['items']}
    core_items -= {n for n in core_items if items[n].get('busy')}
    solid = lambda p: any(items[n]['solid'] and not items[n].get('busy') for n in linked[p])
    weak = [p for p in range(m) if not solid(p) and not any(n in core_items for n in linked[p])]
    if len(weak) > .5 * m: weak = []

    verdict, verdict_hi, name, sub = words(F, idx, m, people, shared, ev, main, has_id, time_en, time_hi, items)
    inn = innocent(F, idx, m, people, shared, ev, main, span, weak)
    score = median([F.score[i] for i in idx]); total = sum(R[i]['amt'] for i in idx)
    fits = max([x['fit'] for x in inn] or [0])
    if inn and inn[0].get('family') and fits == 2: action = 'release'
    elif fits == 2 or score < .85 or strength < 9: action = 'check'
    else: action = 'hold'
    level = {'hold': 'High', 'check': 'Medium', 'release': 'Low'}[action]
    todo, todo_hi = advice(action, main, m, total, inn, items, len(weak), sum(R[i]['amt'] for p, i in enumerate(idx) if p not in weak))
    if action == 'check': why = ('an honest explanation fits' if fits == 2 else 'the evidence is thin' if strength < 9 else 'the ranking score is not at the top')
    else: why = ''
    mem = []
    for p, i in enumerate(idx):
        r = R[i]
        mem.append([r['application_id'], r['name'], r['ts'].replace('T', ' ')[:16], r['amt'], r['pin_code'], r['ifsc'], r[PHONE], r[SIM], r[ACCT], r['dob'], round(r['h'], 4), round(F.score[i], 4), int(p in weak), linked[p]])
    show_dob = any(e['f'] in ('person', 'dob', 'seq_dob') for e in ev)
    if not show_dob:
        for x in mem: x[9] = ''
    return dict(id=rid, name=name, verdict=verdict, verdict_hi=verdict_hi, sub=sub, level=level, action=action, todo=todo, todo_hi=todo_hi, why=why, score=round(score, 4), n=m, people=people, total=total,
                time=time_en, dob=int(show_dob), weak=len(weak), inn=[{k: v for k, v in x.items() if k != 'family'} for x in inn],
                ev=[dict(t=e['title'], a=[round(e['here'][0], 3), e['here'][1]], b=[round(e['norm'][0], 3) if not e.get('plainzero') else 0, e['norm'][1]], n=e['note'], i=e['items']) for e in ev],
                items=[dict(k=i['k'], l=i['label'], c=i['code'], v=i['full'], m=i['mem'], s=i['solid'], w=i['what'], main=i['main'], on=i['on'], o=i.get('others', 0), b=i.get('busy', 0)) for i in items], mem=mem)


def pct(x): p = 100 * x; return '%d' % p if p < 99.5 or x == 1 else '%.1f' % (math.floor(p * 10) / 10)


def about(x): return 'fewer than 1' if x < .95 else 'about %s' % num(x)


def words(F, idx, m, people, shared, ev, main, has_id, time_en, time_hi, items):
    """the one-sentence verdict, in English and Hindi, and a short plain name"""
    same = people == m; head = '%d people' % m if same else '%d applications' % m; hh = '%d लोग' % m if same else '%d आवेदन' % m
    en = [head]; hi = [hh]; f0 = main['f'] if main else ''
    said = [e for e in ev if e['f'] in IDS]
    if f0 == 'person':
        n = len(items[main['items'][0]]['mem']); kit = [(f, len({F.rows[i][f] for i in idx})) for f in (PHONE, ACCT)]
        en = ['%d applications' % m, 'nearly one name and birth date' if n == m else '%d with nearly one name and birth date' % n] + [plural(k, ONE[f], MANY[f]) for f, k in kit]
        hi = ['%d आवेदन' % m, 'नाम और जन्मतिथि लगभग एक ही' if n == m else 'इनमें %d में नाम और जन्मतिथि लगभग एक ही' % n] + ['%d %s' % (k, HI[f][k > 1]) for f, k in kit]
        return ', '.join(en + [time_en]) + '.', ', '.join(hi + [time_hi]) + '।', 'One person, %d applications' % n, 'The details barely change; the phones and accounts do.'
    chain = has_id and f0 in IDS and max((max(shared[f]['who'] or [0]) for f in IDS)) < .4 * people
    if chain:
        k = [(f, len([w for w in shared[f]['who'] if w > 1])) for f in (PHONE, SIM, ACCT)]; k = [(f, n) for f, n in k if n]
        en.append('linked in a chain by ' + ' and '.join(', '.join(plural(n, ONE[f], MANY[f]) for f, n in k).rsplit(', ', 1))); hi.append('आपस में जुड़े: ' + ', '.join('%d साझा %s' % (n, HI[f][n > 1]) for f, n in k))
        return ', '.join(en + [time_en]) + '.', ', '.join(hi + [time_hi]) + '।', 'Chain of %d people' % people, 'No single phone, SIM or account is shared by all. Follow the lines from person to person.'
    if f0 in IDS:
        for e in sorted(said, key=lambda e: (PHONE, SIM, ACCT).index(e['f'])):
            f = e['f']; k = shared[f]['distinct']; top = max(shared[f]['who']); lead = top >= .55 * people or sum(w > 1 for w in shared[f]['who']) == 1
            if k == 1 or (not lead and k <= .6 * people): en.append(plural(k, ONE[f], MANY[f])); hi.append('%d %s' % (k, HI[f][k > 1]))
            elif lead and top >= 3:
                en.append('%d %s 1 %s' % (top, 'paid into' if f == ACCT else 'using', ONE[f])); hi.append('%d का भुगतान 1 ही बैंक खाते में' % top if f == ACCT else '%d का 1 ही %s' % (top, HI[f][0]))
        n = max(shared[f0]['who'])
        name = {ACCT: '%d people, one account', PHONE: '%d people, one phone', SIM: '%d people, one SIM'}[f0] % n if len(main['items']) == 1 and n == people else '%d people, %d on one %s' % (people, n, {ACCT: 'account', PHONE: 'phone', SIM: 'SIM'}[f0]) if len(main['items']) == 1 else '%d people, %d shared %s' % (people, len(main['items']), MANY[f0])
        return ', '.join(en + [time_en]) + '.', ', '.join(hi + [time_hi]) + '।', name, ''
    name = 'Group of %d' % m; ppl = 'people' if same else 'applications'
    for e in [e for e in ev if e['f'] not in IDS + ('channel', 'person', 'speed')][:2]:
        q = len(items[e['items'][0]]['mem']); al = q == m; w = 'all' if al else str(q); wh = 'सभी' if al else str(q); f = e['f']; lab = items[e['items'][0]]['label']
        if f == 'ifsc': en.append(w + ' at one bank branch'); hi.append(wh + ' एक ही बैंक शाखा से'); nm = '%d %s, one branch' % (q, ppl)
        elif f == 'pin_code': en.append(w + ' from one PIN code'); hi.append(wh + ' एक ही पिन कोड से'); nm = '%d %s, one PIN code' % (q, ppl)
        elif f == 'amt': en.append(w + ' asking for exactly ' + lab); hi.append('%s ने ठीक %s माँगे' % (wh, lab)); nm = '%d %s, one amount' % (q, ppl)
        elif f == 'band': en.append(w + ' asking for nearly the same amount'); hi.append('%s ने लगभग एक ही रकम माँगी' % wh); nm = '%d similar amounts' % q
        elif f == 'steady': en.append(('one every ' if e['here'][0] == m - 1 else 'mostly one every ') + e['gap'][0]); hi.append('हर %s पर एक आवेदन' % e['gap'][1]); nm = 'Clockwork group of %d' % m
        elif f == 'dob': en.append(w + ' born on the same day'); hi.append(wh + ' की जन्मतिथि एक ही'); nm = '%d %s, one birth date' % (q, ppl)
        elif f == 'seq_dob': en.append(w + ' born only days apart'); hi.append(wh + ' की जन्मतिथियाँ एक के बाद एक'); nm = '%d birth dates days apart' % q
        else:
            x = {'seq_phone': ('phone IDs', 'की फ़ोन आईडी'), 'seq_sim': ('SIM IDs', 'की सिम आईडी'), 'seq_ifsc': ('branch codes', 'के शाखा कोड'), 'seq_pin': ('PIN codes', 'के पिन कोड')}[f]
            en.append(w + ' with ' + x[0] + ' in a row'); hi.append(wh + ' ' + x[1] + ' लगातार क्रम में'); nm = '%d %s in a row' % (q, x[0])
        if e is main: name = nm
    if len(en) == 1: en.append('no single strong link'); hi.append('कोई एक मज़बूत कड़ी नहीं')
    if main is None or name.startswith('Group'): sub = 'The link is weak: read the evidence before acting.'
    else: sub = 'They share no phone, SIM or bank account. The pattern is the link.' if not has_id else 'Few shared phones, SIMs or accounts. The pattern is the main link.'
    return ', '.join(en + [time_en]) + '.', ', '.join(hi + [time_hi]) + '।', name, sub


def innocent(F, idx, m, people, shared, ev, main, span, weak):
    """honest explanations, each tested against the rows. fit: 2 fits, 1 possible, 0 does not fit"""
    R = F.rows; kinds = {e['f'] for e in ev}; out = []; days = span / 24
    def add(t, fit, why, ask, **k): out.append(dict(t=t, fit=fit, why=why, ask=ask, **k))
    top = lambda f, mem: Counter(R[idx[p]][f] for p in mem).most_common(1)[0][1] / len(mem)
    allp = list(range(m)); last = lambda i: R[i]['name'].split()[-1].lower()
    fam_n = Counter(last(i) for i in idx).most_common(1)[0]; pin = top('pin_code', allp)
    accts = len({R[i][ACCT] for i in idx}); phones = len({R[i][PHONE] for i in idx})
    if people <= 6 and kinds & set(IDS) and 'person' not in kinds:
        ok = fam_n[1] >= .7 * m and pin >= .6
        add('A family sharing a phone or account', 2 if ok else 1 if fam_n[1] >= .5 * m else 0, ('%d of %d have the same surname' % (fam_n[1], m) if fam_n[1] > 1 else 'All the surnames differ') + ('; %d of %d live in one PIN code.' % (round(pin * m), m) if round(pin * m) > 1 else ' and so do the PIN codes.'), 'Ask one applicant who the others are.', family=1)
    if PHONE in kinds:
        h = max(shared[PHONE]['hubs'], key=lambda h: (F.users[PHONE][h[0]] - len(h[1]) >= max(5, len(h[1])), len(h[1]))); n = len(h[1]); a = len({R[idx[p]][ACCT] for p in h[1]}); d = (R[idx[h[1][-1]]]['h'] - R[idx[h[1][0]]]['h']) / 24; more = F.users[PHONE][h[0]] - len({R[idx[p]]['who'] for p in h[1]})
        if n >= 4 or more >= 5:
            fit = 2 if a >= .8 * n and d >= 5 else 1 if a >= .8 * n else 0
            small = n < .6 * m
            if small: fit = 1 if weak and more >= 5 else 0
            add('A shop, agent or cyber-cafe phone', fit, 'One phone looks like a shop phone, but it explains only %d of the %d applications.' % (n, m) if small else ('The money goes to %d different accounts for %d people, as a shop phone would.' % (a, n) if fit else 'A shop serves people with their own accounts; here %d people are paid into %s.' % (n, plural(a, 'account')))
                + (' %s outside this ring also used the phone.' % plural(more, 'person', 'people') if more > 0 else ''), 'Ask where the phone is kept and who fills in the form.')
    if ACCT in kinds:
        h = shared[ACCT]['hubs'][0]; n = len(h[1]); pp = top('pin_code', h[1]); d = (R[idx[h[1][-1]]]['h'] - R[idx[h[1][0]]]['h']) / 24; ph = len({R[idx[p]][PHONE] for p in h[1]})
        if n >= 4:
            fit = 2 if pp >= .7 and d >= 7 and ph >= .7 * n else 1 if pp >= .6 else 0
            small = n < .6 * m
            if small: fit = 0
            add('A self-help group or employer account', fit, 'The busiest account explains only %d of the %d applications.' % (n, m) if small else ('%d%% live in one PIN code and they applied over %s, as a local group might.' % (100 * pp, span_text(d * 24)) if fit else 'A local group lives close together; these %d people come from %s.' % (n, plural(len({R[idx[p]]['pin_code'] for p in h[1]}), 'PIN code'))),
                'Ask whose name is on the account, and for the group’s papers.')
    if SIM in kinds and (main['f'] == SIM or not kinds & {ACCT, PHONE}):
        add('A recycled number passed between users', 0 if max(shared[SIM]['who']) > 3 else 1, 'A recycled number changes hands once or twice; this one served %d people.' % max(shared[SIM]['who']), 'Call the number and ask who answers.')
    if 'person' in kinds:
        add('One customer honestly applying again', 1 if phones <= 2 else 0, 'A returning customer usually keeps the same phone; here there are %s and %s.' % (plural(phones, 'phone'), plural(accts, 'account')), 'Ask for one video call with ID.')
    if kinds & {'ifsc', 'pin_code'} and not kinds & {ACCT, PHONE, 'person'}:
        ex = [n for f, n in (('amt', 'the identical amounts'), ('steady', 'the fixed time gaps'), ('seq_dob', 'the birth dates days apart'), ('dob', 'the shared birth date'), ('band', 'the near-equal amounts'), ('person', 'the repeated name')) if f in kinds]
        fit = 0 if ex and days < 40 and ex[0] != 'the near-equal amounts' else 1
        add('A college, factory or village loan camp', fit, 'A camp would explain the place and the rush' + (', but not %s.' % ex[0] if ex else '. The amounts and details vary, as they would at a camp.'), 'Ask the branch if a camp or drive was held.')
    if 'seq_dob' in kinds:
        add('A school or college batch of one age', 0, 'Classmates share a birth year. They are not born one after another, days apart.', 'Ask for ID that shows the birth date.')
    if 'dob' in kinds:
        d = Counter(R[i]['dob'] for i in idx).most_common(1)[0][0]; jan = d[5:] == '01-01'
        add('Unknown birth dates written as 1 January', 2 if jan else 0, 'Many papers record only the year, so 1 January is common.' if jan else 'That habit gives 1 January; here the date is %s.' % d, 'Ask for ID that shows the birth date.')
    if kinds & {'seq_phone', 'seq_sim'}:
        add('Phones or SIMs bought together by one employer', 1, 'A bulk purchase can give numbers in a row. The file cannot rule this out.', 'Ask one applicant where the phone came from.')
    if kinds & {'seq_ifsc', 'seq_pin'}:
        add('Neighbouring branches in one town', 0, 'Neighbours would repeat codes. Here each code is used once, counting up.', 'Check two of the branches exist.')
    if 'steady' in kinds:
        add('A queue that sent delayed forms in a batch', 1, 'Our own system could release stuck applications on a timer.', 'Ask the app team about an outage that day.')
    if kinds & {'amt'} and not kinds & {'ifsc', 'pin_code'}:
        a = Counter(R[i]['amt'] for i in idx).most_common(1)[0][0]; c = F.c['amt'][a]
        add('A popular loan amount', 1 if c > .02 * F.nout else 0, '%s of the %s applicants outside the rings chose %s.' % (num(c) if c else 'None', num(F.nout), rupees(a)), 'Check if this amount was advertised as an offer.')
    if not out: add('Plain coincidence', 1, 'Some groups look alike by chance, more so when they are small.', 'Call two applicants before rejecting anyone.')
    odd = [n for f, n in (('steady', 'the fixed time gaps'), ('amt', 'the identical amounts'), ('seq_phone', 'the phone IDs in a row'), ('seq_sim', 'the SIM IDs in a row'), ('seq_dob', 'the birth dates days apart'), ('person', 'the repeated name')) if f in kinds]
    for x in out:
        if x['fit'] == 2 and odd and x['t'][:7] in ('A shop,', 'A self-'): x['fit'] = 1; x['why'] += ' It would not explain %s.' % odd[0]
    out.sort(key=lambda x: -x['fit'])
    return out[:3]


def advice(action, main, m, total, inn, items, weak=0, core=0):
    f = main['f'] if main else ''; amt = rupees(total)
    ask = {ACCT: ('Ask whose bank account it is.', 'पूछें कि यह बैंक खाता किसका है।'), PHONE: ('Ask who owns the phone.', 'पूछें कि यह फ़ोन किसका है।'), SIM: ('Call the number and ask who answers.', 'इस नंबर पर कॉल करके पूछें कि कौन बोल रहा है।'),
           'person': ('Ask for one video call with ID.', 'पहचान पत्र के साथ वीडियो कॉल करें।'), 'ifsc': ('Call the bank branch.', 'बैंक शाखा से बात करें।')}.get(f, ('Call two of the applicants.', 'दो आवेदकों को कॉल करें।'))
    if main and main.get('few') and f in IDS:
        k = items[main['items'][0]]['label']; w = {ACCT: 'खाते', PHONE: 'फ़ोन', SIM: 'सिम'}[f] + k[k.rindex(' '):]
        ask = ('Start with %s.' % k, '%s से शुरू करें।' % w) if main.get('tie') else ('Start with %s, the busiest one.' % k, 'सबसे ज़्यादा इस्तेमाल हुए %s से शुरू करें।' % w)
    if action == 'hold' and weak: return 'Do not pay out %d of these loans (%s) yet. %s The other %s only loosely linked: check %s first.' % (m - weak, rupees(core), ask[0], '1 is' if weak == 1 else '%d are' % weak, 'that one' if weak == 1 else 'those'), 'इनमें से %d लोन (%s) का भुगतान अभी न करें। %s बाकी %d की कड़ी कमज़ोर है, पहले उनकी जाँच करें।' % (m - weak, rupees(core), ask[1], weak)
    if action == 'hold': return 'Do not pay out these %d loans (%s) yet. %s' % (m, amt, ask[0]), 'इन %d लोन (%s) का भुगतान अभी न करें। %s' % (m, amt, ask[1])
    if action == 'check': return 'Check before paying out %s. %s' % (amt, ask[0]), '%s का भुगतान करने से पहले जाँच करें। %s' % (amt, ask[1])
    return 'This looks like a family. Let these %d loans go ahead unless something else is wrong.' % m, 'यह एक परिवार लगता है। कोई और समस्या न हो तो इन %d लोन को आगे बढ़ने दें।' % m


def build(rows, out, source, demo):
    F = File(rows, out); rings = [ring(F, g, v) for g, v in F.groups.items()]
    order = {'hold': 0, 'check': 1, 'release': 2}; rings.sort(key=lambda r: (order[r['action']], -r['total'], r['id']))
    where = {r['id']: k for k, r in enumerate(rings)}
    rank = {}; so = sorted(F.score, reverse=True)
    for k, s in enumerate(so): rank.setdefault(s, k + 1)
    n = {f: Counter(q[f] for q in F.rows) for f in IDS}
    apps = [[q['application_id'], round(F.score[i], 4), rank[F.score[i]], where.get(F.ring[i], -1)] + [F.users[f][q[f]] - 1 for f in (PHONE, SIM, ACCT)] for i, q in enumerate(F.rows)]
    hold = [r for r in rings if r['action'] == 'hold']; chk = [r for r in rings if r['action'] == 'check']; rel = [r for r in rings if r['action'] == 'release']
    return dict(source=source, demo=int(demo), start=F.t0.isoformat(timespec='seconds'), hours=round(F.window, 3), rings=rings, apps=apps,
                sum=dict(checked=len(rows), rings=len(rings), hold=sum(r['n'] for r in hold), holdr=len(hold), check=sum(r['n'] for r in chk), checkr=len(chk), money=sum(r['total'] for r in hold), free=F.nout + sum(r['n'] for r in rel)))


def page(data):
    j = json.dumps(data, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    for a, b in (('&', '\\u0026'), ('<', '\\u003c'), ('>', '\\u003e'), ('\u2028', '\\u2028'), ('\u2029', '\\u2029')): j = j.replace(a, b)
    return PAGE.replace('/*DATA*/', j, 1)


def read(path):
    with open(path, encoding='utf-8-sig', newline='') as f: return [{k.strip(): (v or '').strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--input', help='applications.csv'); a.add_argument('--out', default=os.path.join(ROOT, 'screens', 'ring_view.html')); a.add_argument('--scores', help='scores.csv from run.py; without it the detector runs now')
    a.add_argument('--demo', nargs='?', const=DEMO_SEED, metavar='SEED', help='use invented applications from tools/generator.py'); a.add_argument('--model', default=os.path.join(ROOT, 'models', 'model.json'))
    a = a.parse_args(); sys.path[:0] = [ROOT, HERE]
    if a.demo is not None:
        import generator
        rows, _ = generator.make(a.demo); source = 'Invented demo data'
    elif a.input: rows = read(a.input); source = os.path.basename(a.input)
    else: raise SystemExit('give --input applications.csv, or --demo')
    if a.scores:
        s = {r['application_id']: (float(r['fraud_score']), r.get('ring_id', '')) for r in read(a.scores)}
        out = [s.get(r['application_id'], (0., '')) for r in rows]
    else:
        import detector
        out = detector.detect(rows, detector.load(a.model)) if rows else []
    html = page(build(rows, out, source, a.demo is not None)); folder = os.path.dirname(os.path.abspath(a.out)); os.makedirs(folder, exist_ok=True)
    with open(a.out, 'w', encoding='utf-8', newline='\n') as f: f.write(html)
    print('wrote %s (%d KB, %d rings)' % (a.out, len(html.encode('utf-8')) // 1024, len({g for _, g in out if g})))


PAGE = r'''<!doctype html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>Ring view: linked loan applications</title>
<style>
:root{--bg:#edf1f2;--panel:#fff;--sunk:#f5f7f8;--ink:#14212b;--mut:#4c5c68;--line:#d3dbe0;--ctl:#7c8d99;--thread:#8fa3b0;--node:#3d5466;
--hot:#b8321a;--hotfill:#b8321a;--hotsoft:#fbeae5;--amb:#7a5200;--ambsoft:#fbf0d9;--ok:#1d6545;--oksoft:#e2f1e9;--focus:#1257c4;
--disp:"Bahnschrift","DIN Alternate","Roboto Condensed","Segoe UI",system-ui,sans-serif;--body:"Segoe UI",system-ui,-apple-system,Roboto,"Nirmala UI","Noto Sans Devanagari",sans-serif;color-scheme:light}
:root[data-theme=dark]{--bg:#10181d;--panel:#18232a;--sunk:#131d23;--ink:#e8eef1;--mut:#a6b6c0;--line:#2d3d47;--ctl:#7d919e;--thread:#5f7685;--node:#b4c6d1;
--hot:#ff9379;--hotfill:#c43f25;--hotsoft:#3a211c;--amb:#f0bd62;--ambsoft:#352a15;--ok:#7bd3a5;--oksoft:#17322a;--focus:#8ab8ff;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 var(--body)}
h1,h2,h3,p{margin:0}
button,input,select{font:inherit;color:inherit}
button{cursor:pointer}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:var(--panel);padding:8px;z-index:9}
.disp{font-family:var(--disp)}
.mut{color:var(--mut)}.num{font-variant-numeric:tabular-nums}
svg{display:block}

header{display:flex;align-items:center;gap:14px;padding:9px 20px;background:var(--panel);border-bottom:1px solid var(--line)}
header h1{font:600 19px/1.2 var(--disp);white-space:nowrap}
header .src{color:var(--mut);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:1;min-width:0}
.find{position:relative}
.find input{width:250px;padding:6px 10px;border:1px solid var(--ctl);border-radius:6px;background:var(--panel)}
.find input::placeholder{color:var(--mut);opacity:1}
.btn{padding:6px 12px;border:1px solid var(--ctl);border-radius:6px;background:var(--panel);white-space:nowrap}
.btn:hover{background:var(--sunk);border-color:var(--ink)}
.pop{position:absolute;right:0;top:calc(100% + 8px);width:350px;max-width:calc(100vw - 24px);background:var(--panel);border:1px solid var(--ctl);border-radius:8px;padding:14px 16px;z-index:8;box-shadow:0 8px 24px rgba(10,25,35,.18)}
.pop h2{font:600 18px var(--disp);margin-bottom:4px}.pop p{margin:4px 0 8px}
.pop .btn{margin:4px 6px 0 0}

.sum{display:grid;grid-template-columns:repeat(6,auto);justify-content:space-between;gap:4px 20px;margin:0;padding:9px 20px 8px;border-bottom:1px solid var(--line)}
.sum div{display:flex;flex-direction:column-reverse;justify-content:flex-end}
.sum dt{font-size:12.5px;color:var(--mut)}
.sum dd{margin:0;font:600 22px/1.15 var(--disp)}
.sum .h dd{color:var(--hot)}

.shell{display:grid;grid-template-columns:252px minmax(0,1fr);align-items:start;max-width:1500px;margin:0 auto}
nav{position:sticky;top:0;max-height:100vh;overflow:auto;padding:14px 8px 20px 20px}
nav h2{font:600 15px var(--disp);display:flex;justify-content:space-between;align-items:baseline}
nav h2+p{font-size:12.5px;color:var(--mut);margin-bottom:8px}
nav ol{list-style:none;margin:0;padding:0}
.row{display:grid;grid-template-columns:20px 1fr;gap:0 8px;width:100%;text-align:left;border:0;border-left:3px solid transparent;background:none;padding:8px 8px 8px 7px;border-radius:0 6px 6px 0}
.row:hover{background:var(--panel)}
.row[aria-current=true]{background:var(--panel);border-left-color:var(--ink)}
.row b{font-weight:600;font-size:14.5px;line-height:1.25}
.row small{grid-column:2;color:var(--mut);font-size:12.5px}
.row .ic{margin-top:1px}
.a-hold{color:var(--hot)}.a-check{color:var(--amb)}.a-release{color:var(--ok)}

main{padding:14px 20px 48px 12px;min-width:0}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px}
.lead{display:grid;grid-template-columns:minmax(0,1fr) 262px;gap:8px 28px;padding:0 4px 13px}
.tag{display:inline-flex;align-items:center;gap:7px;font:600 15px/1 var(--disp);padding:6px 11px 6px 8px;border-radius:5px;border:2px solid currentColor}
.tag.a-hold{background:var(--hotsoft)}.tag.a-check{background:var(--ambsoft)}.tag.a-release{background:var(--oksoft)}
.meta{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;font-size:13.5px;color:var(--mut)}
.verdict{font:600 clamp(24px,2.55vw,35px)/1.14 var(--disp);margin:9px 0 6px;text-wrap:balance}
.verdict:lang(hi){font-family:"Nirmala UI","Kohinoor Devanagari","Noto Sans Devanagari",sans-serif;line-height:1.3;font-size:clamp(22px,2.3vw,31px)}
.todo{font-size:16px}
.dec h2{font:600 14px var(--disp);margin-bottom:6px}
.seg{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid var(--ctl);border-radius:7px;overflow:hidden;background:var(--panel)}
.seg button{border:0;background:none;padding:8px 2px;border-right:1px solid var(--ctl)}
.seg button:last-child{border:0}.seg button:hover{background:var(--sunk)}
.seg button:focus-visible{outline-offset:-3px}
.seg button[aria-pressed=true]{background:var(--ink);color:var(--panel);font-weight:600}
.dec input{width:100%;margin-top:6px;padding:6px 9px;border:1px solid var(--ctl);border-radius:6px;background:var(--panel)}
.dec input::placeholder{color:var(--mut);opacity:1}
.dec p{font-size:12.5px;color:var(--mut);margin-top:5px;line-height:1.35}

.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(320px,38%);gap:14px;align-items:stretch}
.sec{padding:12px 16px 14px}
.sec>h2,.why>h2{font:600 17px/1.25 var(--disp)}
.sec>h2+p{font-size:13px;color:var(--mut)}
.left,.right{display:grid;gap:14px;align-content:start;min-width:0}
#net{margin:4px -6px 2px}
#net svg{width:100%;height:100%;overflow:visible}
.key{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12.5px;color:var(--mut);align-items:center}
.key span{display:inline-flex;gap:6px;align-items:center}
.why>h2{padding:12px 16px 4px}
.ev{list-style:none;margin:0;padding:0}
.ev li{padding:7px 16px 8px;border-top:1px solid var(--line)}
.ev li:first-child{border-top:0}
.ev h3{font:600 15.5px/1.25 var(--body)}
.cmp{display:grid;grid-template-columns:62px 1fr;gap:1px 8px;margin:3px 0 2px;font-size:13px;align-items:center}
.cmp .bar{display:flex;align-items:center;gap:8px;min-width:0}
.cmp i{display:block;height:11px;border-radius:0 3px 3px 0;background:var(--node);flex:none;min-width:2px}
.cmp .hot i{background:var(--hotfill)}
.cmp b{font-weight:600}
.ev p{font-size:12.5px;color:var(--mut);line-height:1.35}
.th{fill:none;stroke:var(--thread)}
.p{fill:var(--node)}.p.weak{fill:var(--panel);stroke:var(--node);stroke-width:1.4;stroke-dasharray:2 1.6}
.pl{font-size:11.5px;fill:var(--mut);text-anchor:middle}
.hub{cursor:pointer}.hub rect,.hub circle{fill:var(--panel);stroke:var(--node);stroke-width:1.6}
.hub.pat rect,.hub.pat circle{stroke-dasharray:5 3}
.hub text{fill:var(--ink);font-size:14px;font-weight:600}.hub .s{font-size:12px;font-weight:400;fill:var(--mut)}
.hub .g{stroke:var(--node);fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.hub.main rect,.hub.main circle{fill:var(--hotfill);stroke:var(--hotfill)}
.hub.main text,.hub.main .s{fill:#fff}.hub .out,.hub.main .out{fill:var(--ink);font-size:13px;paint-order:stroke;stroke:var(--panel);stroke-width:5px}.hub.main .g{stroke:#fff}
.th.main{stroke:var(--hot)}
.hub:focus{outline:none}.hub:focus-visible rect,.hub:focus-visible circle{stroke:var(--focus);stroke-width:4;stroke-dasharray:none}
.dim .th{opacity:.07}.dim .p,.dim .pl{opacity:.22}.dim .hub{opacity:.4}
.dim .lit{opacity:1!important}
.stack{margin-top:14px}
#time svg{width:100%}
.ax{font-size:12px;fill:var(--mut)}.axl{stroke:var(--ctl)}.dot{fill:var(--node)}
.inn{list-style:none;margin:6px 0 0;padding:0}.inn li{display:grid;grid-template-columns:1fr auto;gap:2px 12px;padding:8px 0;border-top:1px solid var(--line)}.inn li:first-child{border-top:0}.inn li:last-child{padding-bottom:0}.inn li p{grid-column:1/-1}
.inn h3{font:600 14.5px/1.3 var(--body)}
.inn p{font-size:13px;line-height:1.4}.inn p+p{color:var(--mut)}
.fit{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:600}
.scroll{overflow:auto;max-height:440px;margin-top:8px}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th{position:sticky;top:0;background:var(--panel);text-align:left;font-weight:600;color:var(--mut);border-bottom:1px solid var(--ctl);padding:6px 12px 6px 0;white-space:nowrap;z-index:1}
td{border-bottom:1px solid var(--line);padding:6px 12px 6px 0;vertical-align:top}
td.nw{white-space:nowrap}
tr.hit td{background:var(--ambsoft)}
.lnk{border:0;background:none;padding:0;text-decoration:underline;text-underline-offset:2px;color:var(--ink)}.lnk:hover{text-decoration-thickness:2px}
.cp{border:0;border-bottom:1px dotted var(--ctl);background:none;padding:0;white-space:nowrap}
.cp:hover{border-bottom-style:solid}
.small{padding:3px 9px;font-size:12.5px}
.small[aria-pressed=true]{background:var(--ink);color:var(--panel)}
.foot{font-size:13px;color:var(--mut);margin-top:16px;max-width:78ch}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--panel);font-size:12.5px;padding:6px 9px;border-radius:5px;max-width:300px;z-index:20;overflow-wrap:anywhere;white-space:pre-line}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--ink);color:var(--panel);padding:8px 14px;border-radius:6px;z-index:21}
[hidden]{display:none!important}
.toggle{display:none}
.empty{padding:40px 20px;font-size:18px}
@media(max-width:1020px){.two{display:flex;flex-direction:column}.left,.right{display:contents}.why{order:-1}.lead{grid-template-columns:1fr}.sum{grid-template-columns:repeat(3,1fr)}}
@media(max-width:760px){
 header{flex-wrap:wrap;padding:9px 14px;gap:8px}header h1{flex:1}header .src{display:none}.find{order:5;width:100%}.find input{width:100%;padding:9px 10px}.btn{padding:7px 10px}
 .pop{left:0;right:auto}
 .sum{padding:9px 14px;gap:8px 12px}.sum dd{font-size:19px}.sum dt{font-size:12px;line-height:1.25}
 .shell{display:block}nav{position:static;max-height:none;padding:10px 14px 0}nav .full{display:none}nav.open .full{display:block}.toggle{display:block;width:100%;text-align:left}
 main{padding:14px 14px 40px;display:flex;flex-direction:column}.lead{display:contents}.two{margin-top:12px;display:flex;flex-direction:column}.left,.right{display:contents}.tm{order:2}.inno{order:3}.dec{order:1;margin-top:16px}.stack,.foot{order:2}.meta{gap:6px 12px}.verdict{font-size:25px}.seg button{padding:11px 2px}
 .sec{padding:12px 12px 14px}.why>h2{padding:12px 12px 4px}.ev li{padding:9px 12px 10px}
}
@media print{nav,.find,header .btn,.dec{display:none}.shell{display:block}.scroll{max-height:none}}
</style>
</head>
<body>
<a class="skip" href="#main">Skip to the ring</a>
<header>
 <h1>Ring view</h1><span class="src" id="src"></span>
 <form class="find" id="find" role="search"><input id="q" aria-label="Look up an application ID" placeholder="Look up an application ID" autocomplete="off" spellcheck="false"><div class="pop" id="pop" role="status" hidden></div></form>
 <button class="btn" id="lang" lang="hi">हिंदी सार</button><button class="btn" id="theme">Dark</button>
</header>
<dl class="sum" id="sum"></dl>
<div class="shell">
<nav id="nav" aria-label="Rings"><button class="btn toggle" id="toggle" aria-expanded="false"></button><div class="full"><h2>Rings to review</h2><p title="Keys: J next ring, K back, / look up">Holds first, then most rupees</p><ol id="list"></ol></div></nav>
<main id="main" tabindex="-1" style="outline:none"></main>
</div>
<div id="tip" hidden></div><div class="toast" id="toast" role="status" hidden></div>
<noscript><p class="empty">This page needs JavaScript to draw the rings. It loads nothing from the internet.</p></noscript>
<script type="application/json" id="data">/*DATA*/</script>
<script>
"use strict";
const D=JSON.parse(document.getElementById('data').textContent),$=i=>document.getElementById(i),NS='http://www.w3.org/2000/svg';
/* Input text only ever reaches the page through textContent or setAttribute, never as HTML. */
function put(e,a,kids){for(const k in a||{}){const v=a[k];if(v===null||v===undefined||v===false)continue;if(k.startsWith('on'))e.addEventListener(k.slice(2),v);else e.setAttribute(k,v===true?'':v)}for(const c of kids.flat(9))if(c!==null&&c!==undefined&&c!==false)e.append(c.nodeType?c:String(c));return e}
const h=(t,a,...k)=>put(document.createElement(t),a,k),s=(t,a,...k)=>put(document.createElementNS(NS,t),a,k);
const inr=n=>'₹'+Math.round(n).toLocaleString('en-IN'),nn=n=>n.toLocaleString('en-IN'),big=n=>n>=1e7?'₹'+(n/1e7).toFixed(2)+' crore':n>=1e5?'₹'+(n/1e5).toFixed(1)+' lakh':inr(n);
const ACT={hold:['Hold for review','भुगतान रोकें, जाँच करें'],check:['Quick check first','पहले एक छोटी जाँच करें'],release:['Release','आगे बढ़ने दें']},DEC={hold:'Hold',check:'Check',release:'Release'};
const dec=new Map(),notes=new Map(),solo=new Map();let cur=0,hi=false,dirty=false,lit=null;
/* each action has its own shape, so colour is never the only signal */
function icon(a,z=18){const g=s('svg',{width:z,height:z,viewBox:'0 0 18 18','aria-hidden':'true',class:'ic a-'+a});
 if(a==='hold')g.append(s('path',{d:'M5.6 1h6.8L17 5.6v6.8L12.4 17H5.6L1 12.4V5.6z',fill:'currentColor'}),s('path',{d:'M6.8 5.6v6.8M11.2 5.6v6.8',stroke:'var(--panel)','stroke-width':2.2}));
 else if(a==='check')g.append(s('path',{d:'M9 1.2 17.4 16.4H.6z',fill:'currentColor'}),s('path',{d:'M9 6.4v4.6M9 12.6v2',stroke:'var(--panel)','stroke-width':2}));
 else g.append(s('circle',{cx:9,cy:9,r:8,fill:'currentColor'}),s('path',{d:'m5.2 9.2 2.7 2.7 5-5.4',fill:'none',stroke:'var(--panel)','stroke-width':2.2}));return g}
const G={phone:'M7 2h10v20H7zM11 19h2',sim:'M6 2h8l4 4v16H6zM9 12h6v6H9zM12 12v6',account:'M3 9l9-6 9 6zM5 9v9M10 9v9M14 9v9M19 9v9M3 21h18',branch:'M4 21V8l8-5 8 5v13zM10 21v-6h4v6',pin:'M12 22s7-7.5 7-13a7 7 0 0 0-14 0c0 5.500 7 13 7 13zM12 11.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5z',amount:'M7 4h11M7 9h11M8 4c8 0 8 9 0 9l8 8',clock:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 6v6l4 3',birth:'M4 6h16v15H4zM4 11h16M8 3v5M16 3v5',person:'M12 12a4.500 4.500 0 1 0 0-9 4.500 4.500 0 0 0 0 9zM3.500 21c.5-9 16.500-9 17 0',seq:'M3 18h4v3H3zM10 12h4v9h-4zM17 5h4v16h-4z'};
const glyph=(k,x,y,z)=>s('path',{d:G[k]||G.seq,class:'g',transform:`translate(${x-z/2} ${y-z/2}) scale(${z/24})`,'vector-effect':'non-scaling-stroke'});
/* tooltip */
const tip=$('tip');function showTip(t,x,y){tip.textContent=t;tip.hidden=false;const w=tip.offsetWidth,b=tip.offsetHeight;tip.style.left=Math.max(6,Math.min(innerWidth-w-6,x+12))+'px';tip.style.top=(y+18+b>innerHeight?y-b-10:y+18)+'px'}
const hideTip=()=>tip.hidden=true;
function tipOn(e,t){e.addEventListener('pointermove',v=>showTip(t,v.clientX,v.clientY));e.addEventListener('pointerleave',hideTip);e.addEventListener('focus',()=>{const r=e.getBoundingClientRect();showTip(t,r.left,r.bottom-10)});e.addEventListener('blur',hideTip);return e}
let tt;function toast(t){$('toast').textContent=t;$('toast').hidden=false;clearTimeout(tt);tt=setTimeout(()=>$('toast').hidden=true,2400)}
function copy(v){const ok=()=>toast('Copied: '+v),old=()=>{const a=h('textarea',{style:'position:fixed;opacity:0'});a.value=v;document.body.append(a);a.select();try{document.execCommand('copy');ok()}catch(e){toast(v)}a.remove()};if(navigator.clipboard&&isSecureContext)navigator.clipboard.writeText(v).then(ok,old);else old()}

function summary(){const u=D.sum,x=[['Applications checked',nn(u.checked)],['Rings found',nn(u.rings)],[`To hold, in ${u.holdr} ring${u.holdr===1?'':'s'}`,nn(u.hold),1],[`To check, in ${u.checkr} ring${u.checkr===1?'':'s'}`,nn(u.check)],['Rupees at risk in holds',big(u.money)],['Applicants not delayed',nn(u.free)+(u.checked?` (${Math.floor(100*u.free/u.checked)}%)`:'')]];
 $('sum').replaceChildren(...x.map(([a,b,c])=>h('div',{class:c?'h':null},h('dt',{},a),h('dd',{class:'num'},b))));$('src').textContent='Groups of loan applications that look linked. Source: '+D.source+(D.demo?', no real people':'')}
function list(){$('list').replaceChildren(...D.rings.map((r,i)=>h('li',{},h('button',{class:'row','aria-current':i===cur?'true':null,onclick:()=>{go(i);$('nav').classList.remove('open');$('toggle').setAttribute('aria-expanded','false')}},icon(r.action),h('b',{},r.name),h('small',{},(dec.has(r.id)?'You chose: '+DEC[dec.get(r.id)]:DEC[r.action])+' · '+big(r.total))))));
 $('toggle').textContent=D.rings.length?`Ring ${cur+1} of ${D.rings.length}. Show all rings`:'No rings'}

function network(r){const box=$('net');if(!box)return;const W=Math.max(280,box.clientWidth),items=r.items.map((t,i)=>({...t,i})).filter(t=>t.on);
 const main=items.filter(t=>t.main),order=items.slice().sort((a,b)=>b.main-a.main||b.m.length-a.m.length||a.i-b.i),wide=Math.max(1,Math.floor(W/112)),lead=order.slice(0,wide),rest=order.slice(wide),pill=!rest.length||(order[0].m.length>=.4*r.mem.length&&rest.every(t=>t.m.length<.2*r.mem.length&&!t.main)),max=pill?wide:Math.min(16,Math.floor(W/38));
 let hubs=order.slice(0,max);if(pill)hubs=hubs.filter((t,k)=>!k||t.main||t.m.length>=.1*r.mem.length);const big1=order.filter(t=>!hubs.includes(t)).reduce((a,t)=>Math.max(a,t.m.length),0);const left=order.length-hubs.length;
 /* put hubs that share people next to each other */
 if(hubs.length>2){const a=[hubs.shift()];while(hubs.length){const e=a[a.length-1],f=a[0];let b=0,bs=-1,end=1;hubs.forEach((c,k)=>{for(const[z,o]of[[1,e],[0,f]]){const S=new Set(o.m),v=c.m.filter(x=>S.has(x)).length;if(v>bs){bs=v;b=k;end=z}}});const c=hubs.splice(b,1)[0];end?a.push(c):a.unshift(c)}hubs=a}
 const part=!pill&&left>0&&r.mem.length>40;if(part){const all=order.slice(1);hubs=[order[0]];const S=new Set(order[0].m);while(hubs.length<max&&all.length){let b=0,bs=-1;all.forEach((c,k)=>{const o=c.m.filter(p=>S.has(p)).length,v=(o>0?1e6:0)+c.m.length-o;if(v>bs){bs=v;b=k}});const c=all.splice(b,1)[0];c.m.forEach(p=>S.add(p));hubs.push(c)}hubs.sort((a,b)=>b.main-a.main);const a=[hubs.shift()];while(hubs.length){const e=a[a.length-1],E=new Set(e.m);let b=0,bs=-1;hubs.forEach((c,k)=>{const v=c.m.filter(x=>E.has(x)).length;if(v>bs){bs=v;b=k}});a.push(hubs.splice(b,1)[0])}hubs=a}
 const shown=part?new Set(hubs.flatMap(c=>c.m)):null,ids=r.mem.map((_,p)=>p).filter(p=>!shown||shown.has(p)),n=ids.length,at=hubs.map((_,k)=>W*(k+.5)/hubs.length),deg=r.mem.map(()=>[]);hubs.forEach((c,k)=>c.m.forEach(p=>deg[p].push(k)));
 const seq=ids.slice().sort((a,b)=>{const f=p=>deg[p].length?deg[p].reduce((x,k)=>x+at[k],0)/deg[p].length:W*2;return f(a)-f(b)||a-b});
 const side=Math.ceil(n/2),gap=Math.max(n<=16?W/side:12.5,Math.min(n<=16?999:22,(W-16)/side)),cap=n<=16&&W/side>=58?side:Math.max(1,Math.floor((W-8)/gap)),rows=Math.ceil(side/cap),R=n<=16?9:gap>=18?7:gap>=15?5.6:4.300,rg=Math.max(13,R*2+5),names=n<=16&&W/side>=58;
 const H=Math.max(290,2*(rows*rg+(names?18:4))+190),mid=H/2,hh=pill?23:15,far=mid-(names?22:6)-R;
 const pos=[],place=(arr,sg)=>arr.forEach((p,k)=>{const row=Math.floor(k/cap),inrow=Math.min(cap,arr.length-row*cap),c=k%cap;pos[p]=[W/2+(c-(inrow-1)/2)*Math.min(gap,(W-20)/inrow)+(row%2?gap/4:0),mid+sg*(far-row*rg)]});
 place(seq.filter((_,k)=>k%2===0),-1);place(seq.filter((_,k)=>k%2),1);
 const svg=s('svg',{viewBox:`0 0 ${W} ${H}`,role:'group','aria-label':`Drawing: ${n} of ${r.n} applications linked to ${items.map(t=>t.l).slice(0,6).join(', ')}`}),op=n>120?.34:n>40?.42:.7,tl=[],pl=[],hl=[];
 hubs.forEach((c,k)=>c.m.forEach(p=>{const[x,y]=pos[p],sg=y<mid?-1:1,ex=at[k]+Math.max(-52,Math.min(52,(x-at[k])*.2))*(pill?1:.18),ey=mid+sg*hh,my=(y+ey)/2;const t=s('path',{d:`M${x.toFixed(1)} ${(y-sg*R).toFixed(1)}C${x.toFixed(1)} ${my.toFixed(1)} ${ex.toFixed(1)} ${my.toFixed(1)} ${ex.toFixed(1)} ${ey}`,class:'th'+(c.main?' main':''),'stroke-width':n>60?1:1.4,opacity:op,'stroke-dasharray':c.s?null:'4 3'});t._k=c.i;t._p=p;tl.push(t);svg.append(t)}));
 ids.forEach(p=>{const m=r.mem[p],[x,y]=pos[p],cl='p'+(m[12]?' weak':'');const g=R>=7?s('path',{class:cl,d:`M${x} ${y-R}a${R*.5} ${R*.5} 0 1 1 -.01 0zM${x-R*.95} ${y+R}c0 ${-R*1.15} ${R*1.900} ${-R*1.15} ${R*1.900} 0z`}):s('circle',{class:cl,cx:x,cy:y,r:R});
  const hit=s('g',{},s('circle',{cx:x,cy:y,r:Math.max(R+2,7),fill:'transparent'}),g);hit._p=p;tipOn(hit,`${m[1]}\n${m[0]}, ${inr(m[3])}, ${m[2]}${m[12]?'\nOnly loosely linked':''}`);hit.addEventListener('click',()=>{const t=$('m'+p);if(t){document.querySelectorAll('tr.hit').forEach(e=>e.classList.remove('hit'));t.classList.add('hit');t.scrollIntoView({block:'center'})}});pl.push(hit);svg.append(hit);
  if(names){const f=m[1].split(' ')[0];const t=s('text',{class:'pl',x,y:y<mid?y-R-5:y+R+13},f.length>10?f.slice(0,9)+'…':f);t._p=p;pl.push(t);svg.append(t)}});
 hubs.forEach((c,k)=>{const x=at[k],g=s('g',{class:'hub'+(c.main?' main':'')+(c.s?'':' pat'),tabindex:0,role:'button','aria-pressed':'false','aria-label':`${c.l}, ${c.w}, links ${c.m.length} of ${r.n} applications. Highlight them.`});
  if(pill){const w=Math.min(W/hubs.length-6,164),SH={branch:'Same branch',pin:'Same PIN',birth:'Birth dates',seq:'In a row',person:'One person?',clock:'Fixed timing'},lab=w<150&&SH[c.k]||c.l;g.append(s('rect',{x:x-w/2,y:mid-hh,width:w,height:hh*2,rx:8}),glyph(c.k,x-w/2+19,mid,19));
   const t=s('text',{x:x-w/2+36,y:mid-3},lab);g.append(t,s('text',{class:'s',x:x-w/2+36,y:mid+13},c.b?(w<150?`${c.m.length} + ${c.o} others`:`${c.m.length} here, ${c.o} others`):`${c.m.length} of ${r.n}`));g._fit=[t,w-43]}
  else{g.append(s('circle',{cx:x,cy:mid,r:hh}),glyph(c.k,x,mid,15));if(c.main||W/hubs.length>=62)g.append(s('text',{class:'out',x:Math.max(30,Math.min(W-30,x)),y:mid+hh+16,'text-anchor':'middle'},c.l))}
  tipOn(g,`${c.l}: ${c.w}\n${c.m.length} of ${r.n} applications${c.o>0?`\nAlso used by ${c.o} ${c.o===1?'person':'people'} outside this ring`+(c.b?'. Probably a shop phone.':''):''}\n${c.v}`);const f=()=>light(lit===c.i?null:c.i);g.addEventListener('click',f);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();f()}});g._k=c.i;hl.push(g);svg.append(g)});
 if(!hubs.length)svg.append(s('text',{class:'ax',x:W/2,y:mid,'text-anchor':'middle'},'No single shared item to draw'));
 box.style.height=H+'px';box.replaceChildren(svg);
 hl.forEach(g=>{if(g._fit){const[t,w]=g._fit,l=t.getComputedTextLength();if(l>w)t.setAttribute('font-size',Math.max(10.5,14*w/l)),t.style.fontSize=Math.max(10.5,14*w/l)+'px'}});
 network.parts={svg,tl,pl,hl};if(lit!==null)light(lit);
 const kinds=[...new Set(hubs.map(c=>c.s))];
 $('key').replaceChildren(...[hubs.some(c=>c.main)&&h('span',{},s('svg',{width:12,height:12},s('rect',{width:12,height:12,rx:3,fill:'var(--hotfill)'})),'main link'),!pill&&[...new Set(hubs.map(c=>c.k))].map(k=>h('span',{},s('svg',{width:14,height:14,class:'hub'},glyph(k,7,7,14)),({phone:'phone',sim:'SIM',account:'bank account',branch:'branch',pin:'PIN code',amount:'amount',person:'same person',birth:'birth date',clock:'timing'})[k]||'numbers in a row')),kinds.includes(1)&&h('span',{},s('svg',{width:22,height:8},s('path',{d:'M0 4h22',class:'th','stroke-width':2})),'same phone, SIM or account'),kinds.includes(0)&&h('span',{},s('svg',{width:22,height:8},s('path',{d:'M0 4h22',class:'th','stroke-width':2,'stroke-dasharray':'4 3'})),'same pattern, not a shared ID'),r.weak>0&&h('span',{},s('svg',{width:12,height:12},s('circle',{class:'p weak',cx:6,cy:6,r:5})),'loosely linked'),items.some(c=>c.b)&&h('span',{},items.filter(c=>c.b).map(c=>`${c.l} is probably a shop phone: ${c.o} people outside this ring use it too`).join('. ')),left>0&&h('span',{},part?`Showing part of the ring: ${n} of ${r.n} applications, ${hubs.length} of ${items.length} shared items`:`${left} smaller shared item${left===1?'':'s'} (up to ${big1} people each) not drawn`)].flat().filter(Boolean))}
function light(k){lit=k;const q=network.parts;if(!q)return;q.svg.classList.toggle('dim',k!==null);const r=D.rings[cur],S=new Set(k===null?[]:r.items[k].m);q.tl.forEach(t=>t.classList.toggle('lit',t._k===k));q.pl.forEach(t=>t.classList.toggle('lit',S.has(t._p)));q.hl.forEach(t=>{t.classList.toggle('lit',t._k===k);t.setAttribute('aria-pressed',t._k===k)});
 document.querySelectorAll('#mem tr').forEach((t,p)=>t.classList.toggle('hit',S.has(p)))}

function clock(hr,wide){const d=new Date(new Date(D.start+'Z').getTime()+hr*36e5),M=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];const a=d.getUTCDate()+' '+M[d.getUTCMonth()];return wide?a:a+', '+String(d.getUTCHours()).padStart(2,'0')+':'+String(d.getUTCMinutes()).padStart(2,'0')}
function timeline(r){const box=$('time');if(!box)return;const W=Math.max(280,box.clientWidth),t=r.mem.map(m=>m[10]),a=Math.min(...t),b=Math.max(...t),sp=Math.max(b-a,.02),L=8,RR=W-8,bw=(RR-L)/Math.floor((RR-L)/9),x=v=>L+(RR-L)*(v-a)/sp;
 const cells=new Map();t.forEach((v,p)=>{const c=Math.min(Math.floor((x(v)-L)/bw),Math.round((RR-L)/bw)-1);cells.set(c,[...(cells.get(c)||[]),p])});const top=Math.max(...[...cells.values()].map(v=>v.length)),st=Math.min(9,84/top),base=Math.max(34,top*st+8),svg=s('svg',{viewBox:`0 0 ${W} ${base+58}`,height:base+58,role:'img','aria-label':`${r.n} applications between ${clock(a)} and ${clock(b)}`});
 for(const[c,v]of cells)v.forEach((p,k)=>{const cx=L+bw*(c+.5),cy=base-5-k*st;svg.append(tipOn(st>=7?s('circle',{class:'dot',cx,cy,r:3.7}):s('rect',{class:'dot',x:cx-3.700,y:cy-st/2+4,width:7.4,height:Math.max(1,st-.6)}),`${clock(t[p])}\n${r.mem[p][1]}, ${inr(r.mem[p][3])}`))});
 svg.append(s('path',{class:'axl',d:`M${L} ${base+.5}H${RR}`}));const days=sp>72,k=W<500?2:4;for(let i=0;i<=k;i++){const v=a+sp*i/k;svg.append(s('text',{class:'ax',x:x(v),y:base+16,'text-anchor':i===0?'start':i===k?'end':'middle'},clock(v,days)))}
 const y=base+36,X=v=>L+(RR-L)*v/D.hours,x0=X(a),x1=Math.max(X(b),x0+4);svg.append(s('rect',{x:L,y,width:RR-L,height:4,rx:2,fill:'var(--line)'}),s('rect',{x:Math.min(x0,RR-4),y:y-3,width:x1-x0,height:10,rx:2,fill:'var(--hotfill)'}),s('text',{class:'ax',x:L,y:y+19},'Whole file: '+clock(0,1)),s('text',{class:'ax',x:RR,y:y+19,'text-anchor':'end'},clock(D.hours,1)));box.replaceChildren(svg)}

function evidence(r){return h('ol',{class:'ev'},r.ev.length?r.ev.map(e=>{const m=Math.max(e.a[0],e.b[0],1),bar=(v,cls,l)=>h('div',{class:'bar '+cls},h('i',{style:`width:${Math.max(.5,34*v/m).toFixed(1)}%`}),h('span',{},l));
 return h('li',{},h('h3',{},e.t),h('div',{class:'cmp'},h('b',{},'This ring'),bar(e.a[0],'hot',h('b',{},e.a[1])),h('span',{class:'mut'},'Normally'),bar(e.b[0],'',e.b[1])),h('p',{},e.n))}):h('li',{},h('p',{},'No single strong reason was found in the data. The model grouped these applications on several weak signs. Check by hand before acting.')))}
const FIT=[['Does not fit','hold'],['Possible','check'],['Fits the data','release']];
function fitIcon(f){const g=s('svg',{width:14,height:14,viewBox:'0 0 14 14','aria-hidden':'true',fill:'none',stroke:'currentColor','stroke-width':2.2});g.append(f===0?s('path',{d:'M2 2l10 10M12 2 2 12'}):f===1?s('circle',{cx:7,cy:7,r:5,'stroke-dasharray':'3 2'}):s('path',{d:'m1.500 7.500 4 4 7-8.500'}));return g}
function table(r){const idc=(m,c,k,pre)=>{const v=m[c],it=r.items.findIndex(t=>t.k===k&&t.v===v),b=h('button',{class:'cp',onclick:()=>copy(v),'aria-label':`Copy full ${pre} value`},it>=0?r.items[it].l:h('span',{class:'mut'},'own'));return h('td',{class:'nw'},v.startsWith('missing-')?'missing':tipOn(b,v+'\nClick to copy'))};
 return h('table',{},h('thead',{},h('tr',{},['Application','Name','Your exception','Linked by',r.dob?'Born':null,'Applied','Amount','PIN code','Phone','SIM','Account','Branch','Ranking score'].filter(Boolean).map(t=>h('th',{scope:'col'},t)))),
 h('tbody',{id:'mem'},r.mem.map((m,p)=>{const by=m[13].map(i=>r.items[i]).filter(t=>t.main||t.s||t.on);const k=m[0],b=h('button',{class:'btn small','aria-pressed':solo.has(k)?'true':'false',onclick:()=>{solo.has(k)?solo.delete(k):solo.set(k,'release');dirty=true;save();b.setAttribute('aria-pressed',solo.has(k));b.textContent=solo.has(k)?'Released':'Release'}},solo.has(k)?'Released':'Release');
  return h('tr',{id:'m'+p},h('td',{class:'nw num'},m[0]),h('td',{style:'min-width:120px;overflow-wrap:anywhere'},m[1].length>60?m[1].slice(0,60)+'…':m[1]),h('td',{},b),h('td',{style:'min-width:150px;max-width:230px'},m[12]?h('b',{},'Loosely linked: check first'):by.length?by.map(t=>t.l).join(', '):'Overall similarity'),r.dob?h('td',{class:'nw num'},m[9]):null,h('td',{class:'nw num'},m[2]),h('td',{class:'nw num'},inr(m[3])),h('td',{class:'num'},m[4]),idc(m,6,'phone','phone'),idc(m,7,'sim','SIM'),idc(m,8,'account','account'),h('td',{class:'nw'},m[5]),h('td',{class:'num'},m[11].toFixed(3)))})))}

function go(i,quiet){cur=i;lit=null;const r=D.rings[i],inList=$('list').contains(document.activeElement);list();if(inList){const c=document.querySelector('.row[aria-current]');if(c)c.focus({preventScroll:true})}mark();const M=$('main');if(!r){M.replaceChildren(h('p',{class:'empty'},D.sum.checked?'No rings found in this file. Your other checks still apply.':'This file has no applications.'));return}
 const L=hi?1:0,note=h('input',{placeholder:'Add a note',maxlength:300,'aria-label':'Note for this ring'});note.value=notes.get(r.id)||'';note.addEventListener('input',()=>{notes.set(r.id,note.value);dirty=true;save()});
 const seg=h('div',{class:'seg',role:'group','aria-label':'Your decision'},Object.keys(DEC).map(k=>h('button',{'aria-pressed':dec.get(r.id)===k?'true':'false',onclick:e=>{dec.get(r.id)===k?dec.delete(r.id):dec.set(r.id,k);dirty=true;for(const b of seg.children)b.setAttribute('aria-pressed','false');if(dec.has(r.id))e.currentTarget.setAttribute('aria-pressed','true');save();chose();list()}},DEC[k])));
 M.replaceChildren(
  h('section',{class:'lead','aria-label':'Verdict'},h('div',{},h('div',{class:'meta'},h('span',{class:'tag a-'+r.action,lang:hi?'hi':null},icon(r.action),ACT[r.action][L]),h('span',{},`${r.level} risk`+(r.why?`: ${r.why}`:'')),tipOn(h('span',{tabindex:0},`Ranking score ${(Math.floor(r.score*100+1e-6)/100).toFixed(2)}`),'Orders the queue, highest first. It is not the chance of fraud.'),h('b',{id:'chose'})),
    h('h2',{class:'verdict',lang:hi?'hi':null},hi?r.verdict_hi:r.verdict),h('p',{class:'todo',lang:hi?'hi':null},hi?r.todo_hi:r.todo)),
   h('div',{class:'dec'},h('h2',{},'Your decision'),seg,note,h('p',{},'Kept in this browser only. Nothing is sent. ',h('button',{class:'lnk',onclick:csv},'Export all as CSV')))),
  h('div',{class:'two'},h('div',{class:'left'},h('section',{class:'panel sec net'},h('h2',{},'How they are linked'),h('p',{},r.sub||(r.weak?`${r.weak} dashed figure${r.weak===1?' is':'s are'} only loosely linked and may be honest.`:'Each figure is one application. Lines lead to what it shares with others.')),h('div',{id:'net'}),h('div',{class:'key',id:'key'})),
    h('section',{class:'panel sec tm'},h('h2',{},'When they applied'),h('p',{},`Each dot is one application. The red mark shows where they fall in the whole file.`),h('div',{id:'time'}))),
   h('div',{class:'right'},h('section',{class:'panel why'},h('h2',{},'Why we think so'),evidence(r)),
    h('section',{class:'panel sec inno'},h('h2',{},'What could make this innocent'),h('ul',{class:'inn'},r.inn.map(x=>h('li',{},h('h3',{},x.t),h('span',{class:'fit'},fitIcon(x.fit),FIT[x.fit][0]),h('p',{},x.why),h('p',{},'To be sure: '+x.ask))))))),
  h('section',{class:'panel sec stack'},h('h2',{},`The ${r.n} applications`),h('p',{},(r.weak?`${r.weak} ${r.weak===1?'is':'are'} only loosely linked and may be honest: check ${r.weak===1?'that one':'those'} first. `:'')+'Phone, SIM and account names are nicknames for this ring; hover to see the full value, click to copy it.'),h('div',{class:'scroll',tabindex:0,role:'region','aria-label':'Applications in this ring'},table(r))),
  h('p',{class:'foot'},'“Normally” is counted from the applications in this file that are in no ring. The ranking score puts applications in order; it is not a probability of fraud. A ring means these applications look linked. It does not mean anyone has done something wrong.'));
 chose();network(r);timeline(r);if(!quiet)scrollTo(0,0);const c=document.querySelector('.row[aria-current]');if(c&&innerWidth>760){const n=$('nav');n.scrollTop=Math.max(0,c.offsetTop-n.clientHeight/2)}}

/* decisions survive a reload; the address remembers the ring, theme and language */
const KEY='ring_view:'+D.source+':'+D.start+':'+D.sum.checked;
function save(){try{localStorage.setItem(KEY,JSON.stringify([[...dec],[...notes],[...solo]]))}catch(e){}}
function restore(){try{const v=JSON.parse(localStorage.getItem(KEY)||'[]');[dec,notes,solo].forEach((m,i)=>(v[i]||[]).forEach(([a,b])=>m.set(a,b)))}catch(e){}}
function mark(){try{history.replaceState(null,'','#ring='+(cur+1)+(document.documentElement.dataset.theme==='dark'?'&theme=dark':'')+(hi?'&lang=hi':''))}catch(e){}}
function chose(){const r=D.rings[cur],e=$('chose');if(e)e.textContent=dec.has(r.id)?'You chose: '+DEC[dec.get(r.id)]:''}
/* lookup */
const pop=$('pop');function look(v){v=v.trim();if(!v){pop.hidden=true;return}const V=v.toLowerCase(),a=D.apps.find(x=>x[0].toLowerCase()===V);pop.hidden=false;
 if(!a){const m=D.apps.filter(x=>x[0].toLowerCase().includes(V)).slice(0,5);pop.replaceChildren(h('p',{},m.length?'Did you mean:':'No application has this ID.'),...m.map(x=>h('button',{class:'btn',type:'button',onclick:()=>{$('q').value=x[0];look(x[0])}},x[0])));return}
 const[id,sc,rk,ri,ph,si,ac]=a,r=D.rings[ri],sh=[[ph,'phone'],[si,'SIM'],[ac,'bank account']].filter(x=>x[0]>0).map(([n,t])=>`its ${t} with ${n} other ${n===1?'person':'people'}`);let why;
 if(r){const p=r.mem.findIndex(m=>m[0]===id),m=r.mem[p],it=m[13].map(i=>r.items[i].l);why=[h('p',{},`In a ring: ${r.name}. `+(m[12]?'Only loosely linked, so check this one first.':it.length?'Linked by '+it.slice(0,4).join(', ')+'.':'Linked by overall similarity.')),h('p',{},`Suggested: ${ACT[r.action][0].toLowerCase()}.`),h('button',{class:'btn',type:'button',onclick:()=>{go(ri);pop.hidden=true;const t=$('m'+p);t.classList.add('hit');t.scrollIntoView({block:'center'})}},'Open this ring')]}
 else why=[h('p',{},'Not in any ring. '+(sh.length?`It shares ${sh.join(' and ')}, but the detector did not find a ring around it.`:'It shares no phone, SIM or bank account with anyone else.')),h('p',{},ac>=10?`Suggested: quick check. ${ac+1} people are paid into this one account.`:'Suggested: no delay.')];
 pop.replaceChildren(h('h2',{},id),h('p',{class:'mut'},`Ranking score ${sc.toFixed(3)}, number ${nn(rk)} of ${nn(D.apps.length)} in the queue`),...why)}
$('find').addEventListener('submit',e=>{e.preventDefault();look($('q').value)});$('q').addEventListener('input',e=>{const v=e.target.value.trim();v.length>2?look(v):pop.hidden=true});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){pop.hidden=true;hideTip();if(lit!==null)light(null)}if(e.target.closest('input')||e.ctrlKey||e.metaKey||e.altKey)return;if(e.key==='j'&&cur<D.rings.length-1)go(cur+1);if(e.key==='k'&&cur>0)go(cur-1);if(e.key==='/'){e.preventDefault();$('q').focus()}});
document.addEventListener('click',e=>{if(!e.target.closest('.find'))pop.hidden=true});

/* export: a leading = + - @ is defused so a spreadsheet never runs it */
function csv(){const q=v=>{v=String(v);if(/^[=+\-@\t\r]/.test(v))v="'"+v;return'"'+v.replace(/"/g,'""')+'"'},o=[['application_id','ring','suggested','decision','note']];D.rings.forEach(r=>r.mem.forEach(m=>{const d=solo.get(m[0])||dec.get(r.id);if(d||notes.get(r.id))o.push([m[0],r.id,r.action,d||'',notes.get(r.id)||''])}));if(o.length<2){toast('No decisions yet. Choose one on a ring first.');return}
 const a=h('a',{download:'ring_decisions.csv',href:URL.createObjectURL(new Blob(['\ufeff'+o.map(r=>r.map(q).join(',')).join('\r\n')],{type:'text/csv'}))});document.body.append(a);a.click();a.remove();dirty=false;toast(`Saved ${o.length-1} rows to your computer`)}
addEventListener('beforeunload',e=>{if(dirty)e.preventDefault()});
function theme(d){document.documentElement.dataset.theme=d?'dark':'light';$('theme').textContent=d?'Light':'Dark'}
$('theme').onclick=()=>{theme(document.documentElement.dataset.theme!=='dark');mark()};
function lang(v){hi=v;$('lang').textContent=hi?'English':'हिंदी सार';$('lang').title=hi?'Back to English':'Verdict and advice in Hindi';$('lang').lang=hi?'en':'hi'}
$('lang').onclick=()=>{lang(!hi);go(cur,1)};
$('toggle').onclick=()=>$('toggle').setAttribute('aria-expanded',$('nav').classList.toggle('open'));
let rt,lw=innerWidth;addEventListener('resize',()=>{if(innerWidth===lw)return;lw=innerWidth;clearTimeout(rt);rt=setTimeout(()=>{const r=D.rings[cur];if(r){$('net').replaceChildren();network(r);timeline(r)}},60)});
/* links such as ring_view.html#ring=3&theme=dark&lang=hi open one ring directly */
const P=new URLSearchParams(location.hash.slice(1));restore();theme(P.get('theme')==='dark');lang(P.get('lang')==='hi');summary();go(Math.min(Math.max(0,(parseInt(P.get('ring'))||1)-1),Math.max(0,D.rings.length-1)));if(P.get('id')){$('q').value=P.get('id');look(P.get('id'))}
</script>
</body>
</html>
'''

if __name__ == '__main__': main()
