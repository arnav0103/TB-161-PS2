"""Synthetic loan applications with hidden fraud rings.

Twenty-one attack families, and rings that mix them. Inside a family every ring still draws its own size, speed, disguise and leaks, and every
dataset draws its own honest population, so a detector cannot learn one fixed recipe.
"""
import random, math
from datetime import datetime, timedelta
FN='Amit Ravi Sunita Pooja Rahul Kiran Deepa Suresh Anita Vijay Meena Arjun Lakshmi Farhan Asha Bikash Rina Mohan Geeta Imran Nisha Sanjay Priya Manoj Kavita Gopal Rekha Anil Seema Dinesh Harish Lata Naveen Shabnam Tarun Usha Vikas Yusuf Zoya Ramesh Neha Ajay Swati Rohit Jyoti Prakash Mamta Sandeep Aarti Vinod'.split()
LN='Kumar Das Singh Sharma Devi Khan Patel Roy Yadav Nair Reddy Gupta Bora Mondal Verma Joshi Ali Saikia Naik Pillai Rao Ansari Jadhav Pawar Thakur Mishra Ghosh Barman Gowda Shaikh Chauhan Tiwari'.split()
def variant(R,s):
    s=list(s); i=R.randrange(1,len(s)); k=R.random()
    if k<.4: s[i]=R.choice('aeiouhrn')
    elif k<.7: s.insert(i,R.choice('aeh'))
    else: s.pop(i)
    return ''.join(s)
FAMILIES=('mule_account','device_farm','sim_bank','linked_chain','one_person_reborn','branch_burst','area_burst','scripted','mixed')
SOFT=('branch_burst','area_burst','scripted')     # no shared identifier: only a pattern in place, time, amount or birthday
NEW=('quiet_combo','dob_steps','clockwork','code_run','inside_shop','number_block','same_birthday','night_sweep','far_branch')
LATE=('steady','outsiders','ladder','second_visit')      # added after round five; make(...,late=False) gives the older mix
def rename(R,s):
    """the ways one person's name gets rewritten: spelling, initials, word order, a dropped or added word"""
    w=s.split(); k=R.random()
    if k<.35: return variant(R,s)
    if k<.5: return w[0][0]+' '+w[-1]
    if k<.62: return ' '.join(reversed(w))
    if k<.72: return w[0]+' '+R.choice(['Kumar','K','Devi','S'])+' '+w[-1]
    if k<.8: return w[0]+' '+w[-1][0]
    if k<.88: return s.upper()
    return s
def redate(R,d):
    y,m,a=d.split('-'); k=R.random()
    if k<.4 and int(a)<=12: return '%s-%s-%s'%(y,a,m)
    if k<.7: return '%s-%s-%02d'%(y,m,min(28,max(1,int(a)+R.choice([-1,1,2,10]))))
    return '%d-%s-%s'%(int(y)+R.choice([-1,1]),m,a)
def parts(mem,F=('device_id','sim_hash','payout_account_hash')):
    """pieces of a ring that share an identifier"""
    left=list(range(len(mem))); out=[]
    while left:
        c=[left.pop(0)]
        for i in c:
            for j in left[:]:
                if any(mem[i][f]==mem[j][f] for f in F): c.append(j); left.remove(j)
        out.append(c)
    return out
def special(R,fam,p,days,t0,hi,rows,step,pre):
    """rings that share no identifier, only an unlikely pattern; and rings hidden among a shop's honest customers"""
    m=R.randint(5,max(6,min(25,hi))); b=p(); lim=days*24-30
    at=lambda s,h: t0+timedelta(hours=min(days*24-1,max(0,s+h)))
    x=R.randrange(1000,45000,100); x+=0 if x%500 or R.random()<.3 else 100
    if fam=='quiet_combo':
        sp=R.uniform(48,lim); s=R.uniform(0,lim-sp); f=R.choice(['ifsc','ifsc','pin_code']); mem=[p(at(s,sp*(i/m if R.random()<.5 else R.random()))) for i in range(m)]
        for q in mem: q[f]=b[f]; q['amount']=x if R.random()<.95 else q['amount']
    elif fam=='dob_steps':
        sp=R.uniform(5,lim); s=R.uniform(0,lim-sp); d0=datetime(R.randint(1965,2004),R.randint(1,12),R.randint(1,28)); st=R.choice([1,1,2,3]); mem=[]
        for i in range(m): q=p(at(s,sp*i/m+R.uniform(0,sp/m/2))); q['pin_code']=b['pin_code']; q['dob']=(d0+timedelta(days=st*i)).strftime('%Y-%m-%d'); mem.append(q)
        if R.random()<.3: R.shuffle(mem)
    elif fam=='clockwork':
        gap=R.uniform(.02,.5); s=R.uniform(0,lim-14); ch=R.choice(['web','web','android']); mem=[]
        for i in range(m): q=p(at(s,gap*i)); q['ts']=t0+timedelta(seconds=round((s+gap*i)*3600)); q['amount']=x; q['channel']=ch; mem.append(q)
    elif fam=='same_birthday':                                           # one invented birthday reused with new names
        sp=R.uniform(6,lim); s=R.uniform(0,lim-sp); m=min(m,12); mem=[]; f=R.choice(['pin_code','pin_code','ifsc'])
        for i in range(m): q=p(at(s,R.uniform(0,sp))); q['dob']=b['dob']; q[f]=b[f]; mem.append(q)
    elif fam=='night_sweep':                                             # one night, one place, new ids every time
        m=max(4,min(m,14)); s=24*R.randint(0,max(1,days-3))+R.uniform(0,3); sp=R.uniform(.5,3.5); f=R.choice(['ifsc','ifsc','pin_code']); w=R.random(); top=R.random()<.6; ch=R.choice(['web','web','android']); mem=[]
        for i in range(m):
            q=p(at(s,R.uniform(0,sp))); q[f]=b[f]
            if w<.5: q['amount']=x
            elif top: q['amount']=R.randrange(35000,50001,1000)
            if w>.25: q['channel']=ch
            mem.append(q)
    elif fam=='far_branch':                                              # people from many districts, one branch, slowly
        sp=R.uniform(48,lim); s=R.uniform(0,lim-sp); mem=[]; am=R.random(); b['ifsc']=R.choice(['SBIN','HDFC','BARB','PUNB','UTIB'])+'0%06d'%R.randint(1,999999)  # a branch nobody else here uses
        for i in range(m):
            q=p(at(s,R.uniform(0,sp))); q['ifsc']=b['ifsc']
            if am<.4: q['amount']=x if R.random()<.6 else q['amount']
            mem.append(q)
    elif fam=='steady':                                                  # a script that waits exactly as long each time, from minutes to days
        gap=min(math.exp(R.uniform(math.log(.25),math.log(150))),(lim-2)/m); s=R.uniform(0,lim-gap*m); x=x if R.random()<.25 else b['amount']; w=R.random(); jit=R.choice([0,0,.008,.016]); mem=[]
        for i in range(m):
            q=p(); q['ts']=t0+timedelta(seconds=round((s+gap*i+R.uniform(-jit,jit))*3600))
            if w<.8: q['pin_code']=b['pin_code']
            else: q['ifsc']=b['ifsc']
            if w<.65 or w>.9: q['amount']=x if R.random()<.97 else q['amount']
            if .3<w<.5: q['channel']=b['channel']
            if R.random()<.96: mem.append(q)
    elif fam=='outsiders':                                               # mule accounts opened at an ordinary local branch by people from far away
        sp=math.exp(R.uniform(math.log(24),math.log(lim))); s=R.uniform(0,lim-sp); m=max(6,min(m,20)); mem=[]
        for i in range(m):
            q=p(at(s,R.uniform(0,sp))); q['ifsc']=b['ifsc']
            while q['pin_code'][:3]==b['pin_code'][:3]: q['pin_code']=p()['pin_code']
            mem.append(q)
    elif fam=='ladder':                                                  # invented birth dates a fixed number of days apart
        st=R.choice([1,3,7,10,11,13,17,19,23,29,30,31,37,41,53,60,73,90,97,100,111,180,365]); st=min(st,int(40*365/m)); d0=datetime(R.randint(1960,1966),R.randint(1,12),R.randint(1,28))+timedelta(days=R.uniform(0,max(1,40*365-st*m))); sg=R.choice([1,-1]); w=R.random()
        sp=R.uniform(3,lim); s=R.uniform(0,lim-sp); mem=[]
        for i in range(m):
            q=p(at(s,sp*(i+R.uniform(0,.8))/m)); q['dob']=(d0+timedelta(days=st*(i if sg>0 else m-i))).strftime('%Y-%m-%d'); f='pin_code' if w<.7 else 'ifsc'; q[f]=b[f]
            if w>.9: q['amount']=x
            mem.append(q)
    elif fam=='second_visit':                                            # small clean loans first, then everybody returns for a large one in one rush
        m=max(4,min(m//2+2,12)); sp=R.choice([12,36,60]); s=R.uniform(lim*.5,lim-sp); mem=[]
        for i in range(m):
            a=p(at(0,R.uniform(0,s*.8))); a['amount']=R.randrange(1000,6001,500); q=p(at(s,R.uniform(0,sp)))
            for z in ('name','dob','pin_code','device_id','sim_hash'): q[z]=a[z]
            q['ifsc']=b['ifsc']; q['amount']=R.randrange(20000,50001,1000); mem+=[a,q]
    elif fam=='number_block':                                            # emulators or SIMs bought as one consecutive block
        sp=R.choice([.3,2,12,72,400]); s=R.uniform(0,lim-sp); w=R.choice([1,2,3,3]); a=R.getrandbits(63); c=R.getrandbits(63); st=R.choice([1,1,2,7]); mem=[]; one=R.random()<.5; ch=R.choice(['web','android'])
        for i in range(m):
            q=p(at(s,R.uniform(0,sp)))
            if w&1: q['device_id']='d_%016x'%(a+i*st)
            if w&2: q['sim_hash']='%016x'%(c+i*st)
            if one: q['channel']=ch
            mem.append(q)
    elif fam=='code_run':
        s=R.uniform(0,lim-48); gap=R.uniform(.2,5); bank=R.choice(['SBIN','HDFC','IDIB','PUNB'])+'0'; c0=R.randint(1000,900000); z0=R.choice(pre)*1000+R.randint(1,900); st=R.choice([0,100,500]); w=R.choice([1,2,3,3]); mem=[]
        for i in range(m):
            q=p(at(s,min(46,gap*i)+R.uniform(0,.3)))
            if w&1: q['ifsc']=bank+'%06d'%(c0+i)
            if w&2: q['pin_code']=str(z0+i)
            q['amount']=min(50000,x+st*i) if R.random()<.95 else q['amount']; mem.append(q)
    else:
        sp=R.choice([6,24,120,400]); s=R.uniform(0,lim-sp); mem=[]; pool=[p() for _ in range(R.choice([1,1,2,3]))]; f=R.choice(['payout_account_hash','payout_account_hash','sim_hash'])
        for i in range(m):
            q=p(at(s,R.uniform(0,sp))); o=pool[i%len(pool)]; q['device_id']=b['device_id']; q[f]=o[f]; q['channel']=b['channel']
            if f[0]=='p': q['ifsc']=o['ifsc']
            if R.random()<.6: q['pin_code']=b['pin_code']
            mem.append(q)
        for _ in range(R.randint(4,45)):
            q=p(); q['device_id']=b['device_id']; q['channel']=b['channel']
            if R.random()<.7: q['pin_code']=b['pin_code']
            rows.append(q)
    return mem
def make(seed,only=None,skip=None,groups=None,late=True):
    R=random.Random('v2-%s'%seed); H=lambda:'%016x'%R.getrandbits(64); days=R.choice([30,45,60,89]); t0=datetime(2026,8,1)
    hour=lambda: min(23,max(0,int(R.gauss(14,5))))
    when=lambda: t0+timedelta(days=R.randrange(days),hours=hour(),minutes=R.randrange(60),seconds=R.randrange(60))
    np_=R.choice([120,400,900,2500]); nb=R.choice([80,300,900,3000]); zp=R.uniform(0,.9); zb=R.uniform(0,.9)
    pre=[R.randint(110,855) for _ in range(R.choice([30,90,200]))]
    pins=['%d%03d'%(R.choice(pre),R.randint(1,99)) for _ in range(np_)]; banks=[R.choice(['SBIN','HDFC','IDIB','BARB','PUNB','UTIB','ICIC','CNRB'])+'0%06d'%R.randint(1,999999) for _ in range(nb)]
    wp=[1/(i+1)**zp for i in range(np_)]; wb=[1/(i+1)**zb for i in range(nb)]
    P=R.choices(pins,wp,k=9000); B=R.choices(banks,wb,k=9000)
    if R.random()<(.65 if late else .45):                                                   # branches that mostly serve their own district
        home={}; [home.setdefault(R.choice(pre),[]).append(b) for b in banks]; B=[R.choice(home[int(z[:3])]) if int(z[:3]) in home and R.random()<.85 else b for z,b in zip(P,B)]
    step=R.choice([100,500,1000])
    amt=lambda: min(50000,max(1000,int(R.lognormvariate(9,.75)/step)*step)); it=iter(range(9000))
    def p(t=None):
        i=next(it)
        return dict(ts=t or when(),name=R.choice(FN)+' '+R.choice(LN),dob='%d-%02d-%02d'%(int(min(2007,max(1958,R.gauss(1992,10)))),R.randint(1,12),R.randint(1,28)),pin_code=P[i],device_id='d_'+H(),sim_hash=H(),payout_account_hash=H(),ifsc=B[i],amount=amt(),channel=R.choices(['android','ios','web'],[8,1,1])[0])
    end=t0+timedelta(days=days); clip=lambda t:min(t,end-timedelta(minutes=R.randint(1,600))); rows=[]
    total=R.uniform(.022,.095)*5000; n=0; k=0; hi=R.choice([8,15,30,60,60,250])
    while n<total or k<3:
        fam=R.choice([f for f in (only or FAMILIES*2+NEW+(LATE*3 if late else ())) if f not in (skip or ())])
        if fam in NEW+LATE:
            mem=special(R,fam,p,days,t0,hi,rows,step,pre)
            for q in mem: q['fam']=fam; q['r']='R%d'%k
            rows+=mem; n+=len(mem); k+=1; continue
        m=min(int(math.exp(R.uniform(math.log(3),math.log(hi+1)))),int(max(5,total/2)))
        if fam in SOFT: m=max(m,5)
        base=p(); mem=[]; D,I,A='device_id','sim_hash','payout_account_hash'
        span=min(math.exp(R.uniform(math.log(1),math.log(24*75))),days*24-24); regular=R.random()<.15; leak=R.choice([0,0,0,.1,.2]); mode={}
        some=lambda q:{f:R.choice(['one','pool','link']) for f in (D,I,A) if R.random()<q}
        if fam=='mule_account': mode=some(.12); mode[A]=R.choice(['one','one','pool'])
        if fam=='device_farm': mode=some(.12); mode[D]=R.choice(['one','one','pool'])
        if fam=='sim_bank': mode=some(.12); mode[I]=R.choice(['one','pool'])
        if fam=='linked_chain':
            fs=R.sample((D,I,A),R.choice([2,2,3])); k0=R.random(); mode={f:'rot' if k0<.6 else 'chain' if k0<.8 else 'link' for f in fs}; leak=0; span=min(span,24*30)
        if fam=='mixed': mode=some(.45) or {A:'link'}
        if fam=='one_person_reborn': leak=0; m=min(m,R.choice([5,8,14])); m=max(m,3); mode=some(.12) if R.random()<.5 else {}
        if fam in SOFT: leak=0; span=min(span,R.choice([2,6,24,72,120]))
        if fam=='scripted': regular=True; span=max(span,1)
        hard=list(mode); s=t0+timedelta(hours=R.uniform(0,days*24-span))
        pool={f:[p() for _ in range(max(1,min(m-1,math.ceil(m/R.choice([2,3,4,5])))))] for f in hard}
        soft={f for f in ('ifsc','pin','amount','channel') if R.random()<.25}
        if fam=='branch_burst': soft|={'ifsc'}|set(R.sample(['pin','amount','amount','dob','channel'],2))
        if fam=='area_burst': soft|={'pin'}|set(R.sample(['amount','amount','dob','channel','bank','name'],2))
        if fam=='scripted': soft|={'amount','channel'}|set(R.sample(['pin','ifsc','dob','name','bank'],2))
        if fam not in SOFT and R.random()<.2: soft.add('name')
        if fam=='one_person_reborn': soft|={'person'}
        if fam=='mixed' and R.random()<.3: soft.add('person')
        near=R.choice([0,0,.05,.15,.3]); pinpool=[base['pin_code']]+R.choices(P,k=R.choice([0,0,1,3])); person_pin=R.random()<.7
        for i in range(m):
            q=p(s+timedelta(hours=span*(i/m if regular else R.random())))
            for f in hard:
                if R.random()<leak: continue
                md=mode[f]; o=None
                if md=='one': o=base
                elif md=='pool': o=pool[f][i%len(pool[f])]
                elif md=='chain' and mem: o=mem[-1]
                elif md=='link' and mem: o=R.choice(mem)
                elif md=='rot' and mem and hard[i%len(hard)]==f: o=mem[-1]
                if o:
                    q[f]=o[f]
                    if f==A and R.random()<.8: q['ifsc']=o['ifsc']
            if 'person' in soft:
                q['name']=rename(R,base['name']); q['dob']=base['dob'] if R.random()<.8 else redate(R,base['dob'])
                if person_pin and R.random()<.8: q['pin_code']=base['pin_code']
            if 'ifsc' in soft and A not in hard: q['ifsc']=base['ifsc'] if R.random()<.93 else base['ifsc'][:4]+q['ifsc'][4:]
            if 'bank' in soft: q['ifsc']=base['ifsc'][:4]+q['ifsc'][4:]
            if 'pin' in soft: q['pin_code']=R.choice(pinpool) if R.random()<.85 else base['pin_code'][:3]+'%03d'%R.randint(1,99)
            if 'amount' in soft: q['amount']=min(50000,max(1000,int(base['amount']*(1+R.uniform(-near,near))/step)*step))
            if 'name' in soft: q['name']=variant(R,base['name']) if R.random()<.8 else base['name']
            if 'dob' in soft: q['dob']=base['dob'][:8]+'%02d'%R.randint(1,28) if R.random()<.5 else base['dob']
            if 'channel' in soft: q['channel']=base['channel']
            mem.append(q)
        if hard and not soft&{'person','name'} and not ('ifsc' in soft and 'payout_account_hash' not in hard):
            C=parts(mem)                                                 # crews of one ring must touch somewhere, or nobody could call them one ring
            for x,y in zip(C,C[1:]):
                f=R.choice([D,I,A]); mem[y[0]][f]=mem[R.choice(x)][f]
                if len(parts(mem))==1: break
            for _ in range(20):
                C=parts(mem)
                if len(C)==1: break
                f=R.choice([D,I,A]); mem[C[1][0]][f]=mem[C[0][0]][f]
        for q in mem: q['fam']=fam
        for q in mem: q['r']='R%d'%k
        rows+=mem; n+=len(mem); k+=1
    def add(q): rows.append(q)
    for _ in range(R.randint(20,350)):                                   # families
        a=p(); add(a)
        for _ in range(R.choice([1,1,1,2,3])):
            b=p(clip(a['ts']+timedelta(hours=R.expovariate(1/R.choice([5,200,700]))))); b['pin_code']=a['pin_code']
            if R.random()<.8: b['device_id']=a['device_id']
            if R.random()<.25: b['sim_hash']=a['sim_hash']
            if R.random()<.3: b['payout_account_hash'],b['ifsc']=a['payout_account_hash'],a['ifsc']
            elif R.random()<.4: b['ifsc']=a['ifsc']
            if R.random()<.7: b['name']=b['name'].split()[0]+' '+a['name'].split()[1]
            add(b)
    for _ in range(R.randint(30,400)):                                   # same person again, sometimes a new phone or SIM
        a=p(); add(a)
        for _ in range(R.choice([1,1,2,4])):
            b=dict(a); b['ts']=clip(a['ts']+timedelta(hours=R.expovariate(1/R.choice([10,300])))); b['amount']=amt() if R.random()<.5 else a['amount']
            for f in ('device_id','sim_hash'):
                if R.random()<.15: b[f]=p()[f]
            if R.random()<.15: b['name']=variant(R,b['name'])
            add(b)
    for _ in range(R.randint(0,18)):                                     # shop, cafe or agent phone
        d=p(); sp=R.choice([days*24,days*24,300,48]); s=t0+timedelta(hours=R.uniform(0,days*24-sp)) if sp<days*24 else t0; ch=R.choice(['web','android'])
        for _ in range(R.randint(4,40)):
            q=p(s+timedelta(hours=R.uniform(0,sp))); q['device_id']=d['device_id']; q['channel']=ch
            if R.random()<.8: q['pin_code']=d['pin_code']
            if R.random()<.3: q['ifsc']=d['ifsc']
            add(q)
    for _ in range(R.randint(0,14)):                                     # college, factory or village camp
        d=p(); sp=R.choice([8,72,400])
        for _ in range(R.randint(4,35)):
            q=p(clip(d['ts']+timedelta(hours=R.uniform(0,sp)))); q['pin_code']=d['pin_code']
            if R.random()<.7: q['ifsc']=d['ifsc']
            add(q)
    g=groups or (R.choice([0]*5+[1,2,4,9]),4,R.choice([14,14,20]))                             # self-help group, employer or parent: honest people paid into one account
    for _ in range(g[0]):
        d=p(); near_pin=R.random()<.6; sp=R.choice([200,900,days*24]); s=t0+timedelta(hours=R.uniform(0,max(1,days*24-sp))); same=R.random()<.9
        for _ in range(R.randint(g[1],g[2])):
            q=p(clip(s+timedelta(hours=R.uniform(0,sp)))); q['payout_account_hash'],q['ifsc']=d['payout_account_hash'],d['ifsc']
            if same and R.random()<.9: q['pin_code']=d['pin_code'] if near_pin else d['pin_code'][:3]+'%03d'%R.randint(1,99)
            q['keep']=1; add(q)
    for f in ('device_id','sim_hash'):                                   # second-hand phones, recycled numbers
        for _ in range(R.randint(0,60)): a=p(); b=p(); b[f]=a[f]; rows+=[a,b]
    for _ in range(R.randint(0,40)):                                     # honest customer back months later: new phone, SIM and account, same name
        a=p(); b=p(); b['name'],b['dob'],b['pin_code']=a['name'],a['dob'],a['pin_code']; rows+=[a,b]
    jan=R.random()<.3                                                     # places where only the birth year is known: everyone gets 1 January
    if jan:
        for q in rows:
            if 'r' not in q and R.random()<.25: q['dob']=q['dob'][:5]+'01-01'
    if R.random()<.15:                                                   # browsers that report one blank phone id
        for q in rows:
            if 'r' not in q and q['channel']=='web' and R.random()<.5: q['device_id']='d_'+'0'*16
    if R.random()<.25:                                                   # sloppy populations: everyone born on the 1st or 15th
        for q in rows:
            if 'r' not in q and R.random()<.3: q['dob']=q['dob'][:8]+R.choice(['01','15'])
    ring=[q for q in rows if 'r' in q]; hon=[q for q in rows if 'r' not in q]; R.shuffle(hon); hon.sort(key=lambda q:-q.pop('keep',0)); hon=hon[:5000-len(ring)]
    while len(hon)+len(ring)<5000: 
        q=p(); hon.append(q)
        if jan and R.random()<.25: q['dob']=q['dob'][:5]+'01-01'
    rows=ring+hon; R.shuffle(rows); lab=[]; make.family={}
    for i,q in enumerate(rows):
        q['application_id']='A%05d'%i; q['ts']=q['ts'].isoformat(timespec='seconds'); q['amount']=str(q['amount'])
        if 'r' in q: make.family[q['r']]=q.pop('fam'); lab.append((q['application_id'],q.pop('r')))
    return rows,lab
