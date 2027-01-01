"""Builds the PS-02 test set: python tools/make_testset.py [output folder]

5,000 invented loan applications with hidden fraud rings in eight families, plus honest groups that look like rings.
Standard library only, one fixed seed, same files every run. Names are random pairings and every hash is random.
"""
import csv, os, random, sys
from datetime import date, datetime, timedelta

SEED = 'one-person-many-phones-1'
N, DAYS, T0 = 5000, 89, datetime(2026, 7, 6)
D, S, A = 'device_id', 'sim_hash', 'payout_account_hash'
COLS = ['application_id', 'ts', 'name', 'dob', 'pin_code', D, S, A, 'ifsc', 'amount', 'channel']
BLANK = 'd_' + '0' * 16                       # what some browsers send instead of a phone id
WOMEN = ('Sunita Pooja Deepa Anita Meena Lakshmi Asha Rina Geeta Nisha Priya Kavita Rekha Seema Lata Shabnam Usha Zoya '
         'Neha Swati Jyoti Mamta Aarti Farida Kamala Savitri Pushpa Radha Shanti Manju Rukmini Parvati Nazma Bhavna Divya Laxmi Geetanjali Poornima').split()
MEN = ('Amit Ravi Rahul Kiran Suresh Vijay Arjun Farhan Bikash Mohan Imran Sanjay Manoj Gopal Anil Dinesh Harish Naveen Tarun '
       'Vikas Yusuf Ramesh Ajay Rohit Prakash Sandeep Vinod Ashok Karthik Nitin Pankaj Salim Santosh Deepak Mahesh Ganesh Mohammed Sourav Vishwanath Krishnan').split()
LAST = ('Kumar Das Singh Sharma Devi Khan Patel Roy Yadav Nair Reddy Gupta Bora Mondal Verma Joshi Ali Saikia Naik Pillai Rao '
        'Ansari Jadhav Pawar Thakur Mishra Ghosh Barman Gowda Shaikh Chauhan Tiwari Iyer Kulkarni Sahu Paswan Mahato Biswas '
        'Choudhary Banerjee Deshmukh Mukherjee Srivastava Sheikh Subramanian').split()
# one person, several spellings: the ways a clerk or an applicant really writes the same name
PEOPLE = [('Mohammed', 'Muhammad', 'Mohammad', 'Irfan', 'Irphan', 'Shaikh', 'Sheikh'), ('Laxmi', 'Lakshmi', 'Lakshmi', 'Bai', 'Bhai', 'Choudhary', 'Chaudhari'),
          ('Sourav', 'Saurabh', 'Saurav', 'Kumar', 'Kumaar', 'Banerjee', 'Banerji'), ('Vishwanath', 'Viswanath', 'Vishvanath', 'Rao', 'Raao', 'Deshmukh', 'Deshmuk'),
          ('Geetanjali', 'Gitanjali', 'Geetanjli', 'Rani', 'Raani', 'Mukherjee', 'Mukherji'), ('Krishnan', 'Krishnaan', 'Krisnan', 'Mani', 'Mani', 'Subramanian', 'Subramaniam'),
          ('Poornima', 'Purnima', 'Pornima', 'Kumari', 'Kumaari', 'Srivastava', 'Shrivastava')]
CITIES = [110, 122, 141, 160, 201, 208, 226, 243, 302, 313, 334, 360, 380, 395, 400, 411, 425, 440, 452, 462, 482, 492, 500, 517,
          530, 560, 575, 583, 600, 620, 641, 673, 682, 700, 713, 734, 751, 768, 781, 800, 812, 831, 845]
BANKS = ['SBIN', 'HDFC', 'IDIB', 'BARB', 'PUNB', 'UTIB', 'ICIC', 'CNRB', 'UBIN']
R = random.Random(SEED)
HONEST, RINGS = [], []


def hx(): return '%016x' % R.getrandbits(64)
def between(a, b): return R.uniform(a, b)


PINS, BRANCH = {}, {}
for c in CITIES:
    PINS[c] = ['%d%03d' % (c, x) for x in R.sample(range(1, 120), R.randint(6, 16))]
    BRANCH[c] = ['%s0%06d' % (R.choice(BANKS), R.randint(1000, 999999)) for _ in range(R.randint(4, 9))]
CW = [R.choice([1, 1, 2, 3, 5]) for _ in CITIES]


def hour(): return min(23.9, max(0, R.gauss(14.5, 4.2))) if R.random() < .93 else between(0, 24)
def day(d): return T0 + timedelta(days=int(d))
def moment(d=None): return day(R.randrange(DAYS) if d is None else d) + timedelta(minutes=int(60 * hour()))
def later(h): return T0 + timedelta(minutes=int(h * 60))


def born():
    y = int(min(2006, max(1960, R.gauss(1991, 9))))
    if R.random() < .06: return '%d-01-01' % y                 # only the birth year was ever recorded
    return (date(y, 1, 1) + timedelta(days=R.randrange(365))).isoformat()


def amount():
    if R.random() < .05: return R.randrange(1100, 40000, 100)
    if R.random() < .55: return R.choice([1000, 2000, 3000, 5000, 5000, 8000, 10000, 10000, 15000, 20000, 25000, 30000, 50000])
    return min(50000, max(1000, int(R.lognormvariate(9.1, .7) / 500) * 500))


def odd():
    while True:
        x = R.randrange(7300, 46000, 100)
        if x % 500: return x


def name(sex=None): return R.choice({'f': WOMEN, 'm': MEN}.get(sex) or WOMEN + MEN) + ' ' + R.choice(LAST)


def person(t=None, city=None, pin=None):
    city = city or (int(pin[:3]) if pin else R.choices(CITIES, CW)[0])
    ch = R.choices(['android', 'ios', 'web'], [82, 8, 10])[0]
    home = city if R.random() < .9 else R.choice(CITIES)
    return {'ts': t or moment(), 'name': name(), 'dob': born(), 'pin_code': pin or R.choice(PINS[city]),
            D: BLANK if ch == 'web' and R.random() < .35 else 'd_' + hx(), S: hx(), A: hx(),
            'ifsc': R.choice(BRANCH[home]), 'amount': amount(), 'channel': ch}


def phone(q, dev, ch='android'): q[D], q['channel'] = dev, ch
def pay(q, o): q[A], q['ifsc'] = o[A], o['ifsc']
def scattered(m): return [R.choice(PINS[c]) for c in (R.sample(CITIES, m) if m <= len(CITIES) else R.choices(CITIES, k=m))]
def outsiders(m): return [person(pin=p) for p in scattered(m)]


def app_only(q):
    """a member who uses a real phone, so the shared phone id means something"""
    if q['channel'] == 'web' or q[D] == BLANK: phone(q, 'd_' + hx())
    return q


def ring(family, mem, why):
    RINGS.append((family, mem, why))


def spaced(m, first, last):
    """m moments between two times (in hours), roughly even with some wobble, at the hours of day everybody applies"""
    g = (last - first) / m
    return sorted(moment(min(DAYS - 1, (first + g * (i + between(.1, .9))) // 24)) for i in range(m))


# ------------------------------------------------------------------ honest groups that look like rings
SHOPS = []
for size in (74, 58, 47, 39, 31, 24, 18, 14, 11, 9):           # shop or agent phone: every customer keeps their own SIM and account
    pin = R.choice(PINS[R.choice(CITIES)]); dev = 'd_' + hx(); near = [p for p in PINS[int(pin[:3])]]
    a, b = sorted(R.sample(range(DAYS), 2)) if size < 20 else (0, DAYS - 1)
    if b - a < 25: a, b = 10, 70
    for _ in range(size):
        q = person(moment(R.randint(a, b)), pin=pin if R.random() < .75 else R.choice(near)); phone(q, dev); HONEST.append(q)
    SHOPS.append((dev, pin, a, b))

for size in (15, 14, 12, 12, 11, 10, 9, 8, 7, 6):              # self-help group: village women, one group account, weekly meeting day
    pin = R.choice(PINS[R.choice(CITIES)]); o = person(pin=pin); first = R.randrange(7)
    for _ in range(size):
        q = person(moment(first + 7 * R.randrange(12)), pin=pin); q['name'] = name('f'); pay(q, o); app_only(q); HONEST.append(q)

for size in (36, 31, 27, 24, 22, 19, 16, 13):                  # village camp or factory pay day: one place, one branch, one day
    pin = R.choice(PINS[R.choice(CITIES)]); d = R.randrange(DAYS); br = R.choice(BRANCH[int(pin[:3])])
    for _ in range(size):
        q = person(day(d) + timedelta(minutes=R.randint(570, 1020)), pin=pin)
        if R.random() < .85: q['ifsc'] = br
        if R.random() < .3: q['amount'] = 10000
        HONEST.append(q)

for _ in range(170):                                           # family phone: same surname, same PIN
    a = app_only(person()); fam = [a]
    for _ in range(R.choice([1, 1, 1, 2, 2, 3])):
        q = person(pin=a['pin_code']); q['name'] = q['name'].split()[0] + ' ' + a['name'].split()[1]; phone(q, a[D], a['channel'])
        k = R.random()
        if k < .3: pay(q, a)
        if k > .8: q[S] = a[S]
        fam.append(q)
    HONEST.extend(fam)

for _ in range(150):                                           # same customer applying again: name, birthday, PIN and account unchanged
    a = person(moment(R.randrange(70))); HONEST.append(a); t = a['ts']
    for _ in range(R.choice([1, 1, 2, 2, 3, 4])):
        t = t + timedelta(minutes=int(60 * R.expovariate(1 / R.choice([30, 250]))))
        if t > day(DAYS): break
        q = dict(a, ts=t, amount=a['amount'] if R.random() < .4 else amount())
        if R.random() < .2: q[D] = 'd_' + hx(); q['channel'] = 'android'
        if R.random() < .12: q[S] = hx()
        HONEST.append(q)

for f, count in ((S, 65), (D, 45)):                            # recycled SIM or second-hand phone: two strangers, at least six weeks apart
    for _ in range(count):
        x = R.randrange(DAYS - 43); a, q = app_only(person(moment(x))), app_only(person(moment(R.randint(x + 43, DAYS - 1))))
        q[f] = a[f]
        if f == D: q['channel'] = a['channel']
        HONEST.extend([a, q])

for _ in range(25):                                            # namesakes in one town: same name and PIN, unrelated birthdays
    a = person(); q = person(pin=a['pin_code']); q['name'] = a['name']; HONEST.extend([a, q])
for _ in range(14):                                            # twins: same surname, birthday and PIN, different first names
    a = person(); q = person(pin=a['pin_code']); q['dob'] = a['dob']; q['name'] = R.choice([n for n in WOMEN + MEN if n[0] != a['name'][0]]) + ' ' + a['name'].split()[1]
    HONEST.extend([a, q])

# ------------------------------------------------------------------ rings
# 1. rotating chain: neighbours share one id, never the same kind twice running, and no id is used more than twice
for k, m in enumerate((6, 7, 9, 10, 12, 14)):
    span = between(4, 30) * 24; s = between(0, DAYS * 24 - span); mem = [app_only(q) for q in outsiders(m)]; kinds = R.sample([D, S, A], 3)
    for q, h in zip(mem, spaced(m, s, s + span)): q['ts'] = h
    for i in range(1, m):
        f = kinds[i % 3]
        if f == A: pay(mem[i], mem[i - 1])
        else: mem[i][f] = mem[i - 1][f]
        if f == D: mem[i]['channel'] = mem[i - 1]['channel']
    if k in (1, 3, 4):                                         # one member applies from a busy shop phone
        i = next(i for i in range(2, m - 1) if kinds[i % 3] != D and kinds[(i + 1) % 3] != D)
        phone(mem[i], SHOPS[k][0]); shop = ' One member also used a busy shop phone; its SIM and account still tie it to the ring.'
    else: shop = ''
    ring('rotating chain', mem, 'Follow the ids: each application shares a phone, SIM or account with the next, between strangers in different cities.' + shop)

# 2. two crews, one bridge
for a, b in ((4, 5), (6, 5), (7, 8), (9, 7)):
    span = between(2, 6) * 24; gap = between(8, 25) * 24; s = between(0, DAYS * 24 - 2 * span - gap)
    x, y = [app_only(q) for q in outsiders(a)], [app_only(q) for q in outsiders(b)]
    for q, h in zip(x, spaced(a, s, s + span)): q['ts'] = h
    for q, h in zip(y, spaced(b, s + span + gap, s + 2 * span + gap)): q['ts'] = h
    sims = [hx(), hx()]
    for i, q in enumerate(x): phone(q, x[0][D]); q[S] = sims[i % 2]
    for q in y: pay(q, y[0])
    y[R.randrange(b)][S] = sims[0]
    ring('two crews, one bridge', x + y, 'Crew one: one phone and two SIMs for %d strangers. Crew two: one account for %d strangers. One SIM from crew one appears once in crew two.' % (a, b))

# 3. slow drip
for m in (6, 7, 8, 10, 11):
    mem = [app_only(q) for q in outsiders(m)]
    for q, h in zip(mem, spaced(m, 0, DAYS * 24)): q['ts'] = h; pay(q, mem[0])
    ring('slow drip', mem, 'One payout account for %d strangers in %d different cities, about one a week or fortnight. A self-help group would share one PIN.' % (m, m))

# 4. hidden in a shop's queue
for k, m in enumerate((5, 5, 6, 7, 8, 9)):
    dev, pin, a, b = SHOPS[(0, 2, 3, 5, 6, 0)[k]]; d = R.randint(a, b - 6); mem = []
    for i, far in enumerate(scattered(m)):                     # every second member lives in another city
        q = person(moment(R.randint(d, d + 5)), pin=far if i % 2 == 0 else pin); phone(q, dev); mem.append(q)
    half = m if k % 2 == 0 else (m + 1) // 2
    for q in mem[1:half]: pay(q, mem[0])
    for q in mem[half + 1:]: pay(q, mem[half])
    if half < m: mem[half][S] = mem[0][S]
    used = R.sample(range(len(LAST)), m)
    for q, i in zip(mem, used): q['name'] = q['name'].split()[0] + ' ' + LAST[i]
    ring("hidden in a shop's queue", mem, 'Same shop phone as many honest customers, but these %d people with different surnames, half of them from other cities, are paid into %s within six days.' % (m, 'one account' if half == m else 'two accounts, joined by a shared SIM'))


# 5. one person, rewritten
def respell(p):
    f, l = R.choice(p[:3]), R.choice(p[5:]); mid = R.choice(p[3:5])
    return R.choice([f + ' ' + mid + ' ' + l, f + ' ' + l, f + ' ' + mid[0] + ' ' + l, l + ' ' + f, f + ' ' + mid + ' ' + l])


def redate(d):
    y, m, x = map(int, d.split('-'))
    return R.choice(['%d-%02d-%02d' % (y, x, m), '%d-%02d-%02d' % (y + R.choice([-1, 1]), m, x), '%d-%02d-%02d' % (y, m, x + R.choice([10, 1]))])


for p, m in zip(PEOPLE, (4, 5, 5, 6, 7, 8)):
    y, mo = R.randint(1974, 2001), R.randint(2, 12); dob = '%d-%02d-%02d' % (y, mo, R.choice([i for i in range(2, 13) if i != mo])); pin = R.choice(PINS[R.choice(CITIES)])
    span = between(5, 45) * 24; s = between(0, DAYS * 24 - span); mem = []; seen = []
    for i, h in enumerate(spaced(m, s, s + span)):
        q = person(h, pin=pin); app_only(q); q['dob'] = dob if i % 2 == 0 else redate(dob)
        while True:
            q['name'] = respell(p)
            if (q['name'], q['dob']) not in seen: break
        seen.append((q['name'], q['dob'])); mem.append(q)
    ring('one person, rewritten', mem, 'Same PIN, the same name in different spellings, and a birthday that is equal or one slip away, each time with a new phone, SIM and account.')

# 6. one branch, one odd amount
for m in (5, 5, 6, 7, 8, 9, 10, 12):
    br = R.choice(BRANCH[R.choice(CITIES)]); x = odd(); d = R.randrange(1, DAYS - 2); two = m % 2; mem = outsiders(m)
    for i, q in enumerate(mem): q['ts'] = day(d + (i % 2 if two else 0)) + timedelta(minutes=R.randint(560, 1220)); q['ifsc'] = br; q['amount'] = x
    ring('one branch, one odd amount', mem, '%d people from %d cities ask for exactly %d rupees into branch %s on %s. No shared ids.' % (m, m, x, br, 'two days running' if two else 'one day'))

# 7. clockwork script
for m, x, week in zip((6, 7, 8, 11, 14), (12000, odd(), 18000, 25000, 35000), R.sample(range(12), 5)):      # a different week and amount each
    gap = R.choice([7, 11, 13, 17, 19, 23]); s = 24 * 7 * week + between(24, 120); mem = outsiders(m)
    for i, q in enumerate(mem):
        q['ts'] = later(s) + timedelta(minutes=gap * i); q['amount'] = x; q['channel'] = 'web'; q[D] = BLANK if R.random() < .35 else 'd_' + hx()
    ring('clockwork script', mem, 'Web applications for %d rupees exactly every %d minutes, %d in a row, from different cities. No shared ids, apart from the blank web phone id.' % (x, gap, m))

# 8. stepped birthdays
for m, st in ((5, 1), (6, 3), (6, 2), (7, 1), (8, 5), (9, 7)):
    pin = R.choice(PINS[R.choice(CITIES)]); d0 = date(R.randint(1970, 2002), R.randint(1, 10), R.randint(2, 28)); span = between(4, 25) * 24; s = between(0, DAYS * 24 - span); mem = []
    for i, h in enumerate(spaced(m, s, s + span)):
        q = person(h, pin=pin); q['dob'] = (d0 + timedelta(days=st * i)).isoformat(); mem.append(q)
    ring('stepped birthdays', mem, '%d applicants in PIN %s, applying in birthday order, each born exactly %d day(s) after the last. No shared ids.' % (m, pin, st))


def clear(q):
    """an unrelated customer who happens to fit a ring's pattern is redrawn, so the labels stay true to the data"""
    for fam, mem, _ in RINGS:
        a, b = mem[0], mem[-1]
        if fam == 'one branch, one odd amount' and q['ifsc'] == a['ifsc'] and q['amount'] == a['amount']: return False
        if fam == 'clockwork script' and q['amount'] == a['amount'] and q['channel'] == 'web' and abs(q['ts'] - a['ts']) < timedelta(days=2): return False
        if fam == 'stepped birthdays' and q['pin_code'] == a['pin_code'] and abs(date.fromisoformat(q['dob']) - date.fromisoformat(a['dob'])).days < 200: return False
        if fam == 'one person, rewritten' and q['pin_code'] == a['pin_code'] and abs(int(q['dob'][:4]) - int(a['dob'][:4])) < 2: return False
    return True


def build(out):
    honest = [q for q in HONEST if clear(q)]
    total = sum(len(m) for _, m, _ in RINGS)
    while len(honest) + total < N:
        q = person()
        if clear(q): honest.append(q)
    middle = {}                                               # some people write a middle name or initial, the same way every time
    for q in honest + [q for fam, mem, _ in RINGS if fam != 'one person, rewritten' for q in mem]:
        w = q['name'].split(); k = (q['name'], q['dob'])
        if k not in middle: middle[k] = R.choice(['Kumar', 'Rani', 'Prasad', 'K', 'M', 'R']) if R.random() < .12 else ''
        if middle[k] and middle[k] != w[1]: q['name'] = ' '.join([w[0], middle[k], w[1]])
    order = list(range(len(RINGS))); R.shuffle(order)
    rows = [(q, '') for q in honest] + [(q, 'R%02d' % (n + 1)) for n, i in enumerate(order) for q in RINGS[i][1]]
    R.shuffle(rows); os.makedirs(out, exist_ok=True); labels = []

    def save(file, head, data):
        with open(os.path.join(out, file), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f, lineterminator='\n'); w.writerow(head); w.writerows(data)
    for i, (q, r) in enumerate(rows):
        q['application_id'] = 'A%05d' % (i + 1)
        if r: labels.append((q['application_id'], r))
    save('applications.csv', COLS, [[q['ts'].isoformat(timespec='seconds') if c == 'ts' else q[c] for c in COLS] for q, _ in rows])
    save('labels.csv', ['application_id', 'ring_id'], labels)
    save('ring_notes.csv', ['ring_id', 'family', 'size', 'why_it_is_recoverable'],
         [['R%02d' % (n + 1), RINGS[i][0], len(RINGS[i][1]), RINGS[i][2]] for n, i in enumerate(order)])
    print('%d rows, %d rings, %d ring members (%.1f%%)' % (len(rows), len(RINGS), total, 100 * total / len(rows)))


if __name__ == '__main__':
    build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'testcases'))
