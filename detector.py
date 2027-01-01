"""Pairs -> link probability -> nested groups -> group probability -> scores."""
import bisect, math, os, re
from collections import Counter, defaultdict
from datetime import datetime
import numpy as np
ID=('payout_account_hash','sim_hash','device_id')
def grams(s): s=' '+s.lower().strip()+' '; return frozenset(s[i:i+2] for i in range(len(s)-1))
def jac(a,b): return len(a&b)/max(1,len(a|b))
def skeleton(w):
    """spelling-proof form of a name word: Shaabana, Shabana and Shabanaa all give SBN"""
    w=''.join(c for c in w.upper() if c.isalpha())
    for a,b in (('SH','S'),('KH','K'),('GH','G'),('PH','F'),('TH','T'),('DH','D'),('BH','B'),('CH','C'),('W','B'),('V','B'),('Z','J'),('EE','I'),('OO','U')): w=w.replace(a,b)
    o=w[:1]+''.join(c for c in w[1:] if c not in 'AEIOUYH'); return ''.join(c for i,c in enumerate(o) if i==0 or c!=o[i-1])
def name_sim(a,b):
    """compare two names word by word, ignoring order and accepting an initial for a full word"""
    if len(a)>len(b): a,b=b,a
    left=list(b); s=0.
    for x in a:
        best=0.;k=-1
        for i,y in enumerate(left):
            v=1. if x==y else .7 if (len(x)==1 or len(y)==1) and x[:1]==y[:1] else .45 if x[:2]==y[:2] and abs(len(x)-len(y))<2 else 0.
            if v>best: best,k=v,i
        s+=best
        if k>=0: left.pop(k)
    return s/max(1,len(a))-.08*(len(b)-len(a))
def dob_close(a,b):
    """same date, day and month swapped, or a single character different"""
    return 1. if a==b else .7 if a[:4]==b[:4] and a[5:7]==b[8:] and a[8:]==b[5:7] else .5 if sum(x!=y for x,y in zip(a,b))==1 else 0.
def hours(s):
    try: x=datetime.fromisoformat(str(s).strip().replace('Z','+00:00')).replace(tzinfo=None)
    except ValueError: x=datetime(2000,1,1)
    return (x-datetime(1970,1,1)).total_seconds()/3600
def clean(r):
    """one spelling for every value, and a harmless stand-in when a field is unreadable"""
    q=dict(r); me=str(r.get('application_id',''))
    try: a=float(str(r.get('amount','')).replace(',',''))
    except ValueError: a=0.
    q['amount']='%g'%a if 0<a<1e12 else '1000'
    try: q['dob']=datetime.fromisoformat(str(r.get('dob','')).strip()[:10]).date().isoformat()
    except ValueError: q['dob']='1900-01-01'
    q['name']=' '.join(str(r.get('name','')).split()) or 'unknown '+me
    for f in ID: q[f]=str(r.get(f) or 'none-'+me)
    for f in ('pin_code','ifsc','channel'): q[f]=str(r.get(f) or '').strip()
    q['ifsc']=q['ifsc'].upper(); return q
KEYS=(('pin_code','amount'),('ifsc','amount'),('pin_code','channel'),('ifsc','channel'),('amount','channel'),('pin_code','dob'),('ifsc','dob'),('ifsc',),('pin_code',),('pin_code','amount','channel'),('ifsc','pin_code'))
def unlikely(k,e):
    """scan statistic (Kulldorff): how far k applications exceed the e that chance would put there"""
    return k*math.log(k/e)-(k-e) if k>e else 0.
class Data:
    def __init__(s,rows):
        rows=[clean(r) for r in rows]; s.rows=rows; s.n=len(rows)
        s.t=np.array([hours(r['ts']) for r in rows])
        s.g=[grams(r['name']) for r in rows]; s.dob=np.array([datetime.fromisoformat(r['dob']).toordinal() for r in rows]); s.amt=np.array([float(r['amount']) for r in rows])
        s.words=[tuple(filter(None,(skeleton(w) for w in r['name'].replace('.',' ').split()))) for r in rows]; s.d=[r['dob'] for r in rows]
        s.pin3=[r['pin_code'][:3] for r in rows]
        s.c={f:Counter(r[f] for r in rows) for f in ID+('ifsc','pin_code','amount','dob','name')}; s.c['pin3']=Counter(s.pin3)
        s.by={f:defaultdict(list) for f in ID+('ifsc','pin_code','amount','dob','name')}
        for i in np.argsort(s.t,kind='stable'):
            for f in s.by: s.by[f][rows[i][f]].append(int(i))
        bank={b:k for k,b in enumerate(sorted({r['ifsc'][:4] for r in rows}))}
        s.codes=([bank[r['ifsc'][:4]]*10**7+int(r['ifsc'][5:]) if r['ifsc'][5:].isdigit() and len(r['ifsc'])<15 else -1 for r in rows],[int(r['pin_code']) if r['pin_code'].isdigit() and len(r['pin_code'])<9 else -1 for r in rows])
        # identifiers bought as one block: far closer to their neighbour than identifiers here normally are
        s.block={}
        for f in ID:
            u=sorted(s.by[f],key=lambda x:(len(x),x)); L=[len(os.path.commonprefix((a,b))) if len(a)==len(b) else 0 for a,b in zip(u,u[1:])]; usual=float(np.quantile(L,.9)) if L else 0; k=0; s.block[f]={}
            for i,x in enumerate(u):
                if i and not L[i-1]>=usual+3: k+=1
                s.block[f][x]=k
        s.inblock={f:defaultdict(list) for f in ID}
        for f in ID:
            for x,k in s.block[f].items(): s.inblock[f][k]+=s.by[f][x]
        # night: the six quietest hours in a row for this file; crowd: how usual this hour is
        s.hr=np.floor(s.t%24).astype(int)%24; h=np.bincount(s.hr,minlength=24)/max(1,s.n); six=[sum(h[(a+k)%24] for k in range(6)) for a in range(24)]; a=int(np.argmin(six)); s.night=np.array([(x-a)%24<6 for x in s.hr]); s.pnight=max(.002,float(s.night.mean()))
        s.big=np.searchsorted(np.sort(s.amt),s.amt,side='left')/max(1,s.n)
        # same human: same dob and nearly the same name
        s.person=list(range(s.n))
        for v in s.by['dob'].values():
            for a in range(len(v)):
                for b in range(a):
                    if rows[v[a]]['name'].lower()==rows[v[b]]['name'].lower() and any(rows[v[a]][f]==rows[v[b]][f] for f in ID): s.person[v[a]]=s.person[v[b]]; break
        s.people={f:{k:len({s.person[i] for i in v}) for k,v in s.by[f].items()} for f in ID}
        s.span={f:{k:s.t[v[-1]]-s.t[v[0]] for k,v in s.by[f].items()} for f in ID}
    def pairs(s):
        E=set()
        for f in ID:
            for v in s.by[f].values():
                for a in range(len(v)):
                    for b in range(a+1,min(len(v),a+25)): E.add((min(v[a],v[b]),max(v[a],v[b])))
        for f,w in (('ifsc',120),('pin_code',72),('dob',2000),('amount',3)):
            for v in s.by[f].values():
                for a in range(len(v)):
                    for b in range(a+1,min(len(v),a+13)):
                        if s.t[v[b]]-s.t[v[a]]>w: break
                        i,j=v[a],v[b]; x,y=s.rows[i],s.rows[j]
                        k=(x['ifsc']==y['ifsc'])+(x['pin_code']==y['pin_code'])+.5*(s.pin3[i]==s.pin3[j])+(x['amount']==y['amount'])+(abs(s.dob[i]-s.dob[j])<32)+(jac(s.g[i],s.g[j])>.6)
                        if k>=1.5: E.add((min(i,j),max(i,j)))
        for v in s.by['dob'].values():
            for a in range(len(v)):
                for b in range(a+1,min(len(v),a+40)):
                    if name_sim(s.words[v[a]],s.words[v[b]])>=.6: E.add((min(v[a],v[b]),max(v[a],v[b])))
        E|=s.rare()
        s.bursts=s.scan()+s.outsiders()+s.ladders()+s.oddities()
        for v in s.bursts:
            for a in range(len(v)):
                for b in range(a+1,min(len(v),a+9)): E.add((min(v[a],v[b]),max(v[a],v[b])))
        for f in ID:
            for v in s.inblock[f].values():
                if len({s.rows[i][f] for i in v})<2: continue
                v=sorted(v,key=lambda i:(s.t[i],i))
                for a in range(len(v)):
                    for b in range(a+1,min(len(v),a+13)): E.add((min(v[a],v[b]),max(v[a],v[b])))
        near=defaultdict(list)
        for i in range(s.n): near[tuple(sorted(s.words[i]))].append(i)
        for v in near.values():
            for a in range(len(v)):
                for b in range(a+1,min(len(v),a+60)):
                    if dob_close(s.d[v[a]],s.d[v[b]]): E.add((v[a],v[b]))
        return sorted(E)
    def scan(s):
        """windows where one combination of place, amount, channel or birthday turns up far more often than chance allows"""
        R=s.rows; N=s.n; whole=max(24.,float(s.t.max()-s.t.min())); ch=Counter(r['channel'] for r in R); s.c['channel']=ch; found=[]
        for key in KEYS:
            g=defaultdict(list)
            for i in np.argsort(s.t,kind='stable'): g[tuple(R[i][f] for f in key)].append(int(i))
            for val,v in g.items():
                if len(v)<3: continue
                rate=N/whole
                for f,x in zip(key,val): rate*=s.c[f][x]/N
                t=[float(s.t[i]) for i in v]; best=[]
                for a in range(len(v)-2):
                    top=(0.,0)
                    for b in range(a+2,min(len(v),a+40)):
                        z=unlikely(b-a+1,rate*(t[b]-t[a]+.5))
                        if z>top[0]: top=(z,b)
                    if top[0]>7: best.append((top[0],a,top[1]))
                used=[False]*len(v)
                for z,a,b in sorted(best,key=lambda q:(-q[0],q[1]))[:60]:
                    if any(used[a:b+1]): continue
                    used[a:b+1]=[True]*(b-a+1); found.append((z,tuple(v[a:b+1])))
        found.sort(key=lambda q:(-q[0],q[1])); return [v for _,v in found[:900]]
    def outsiders(s):
        """people from far apart who all bank at one branch whose other customers are mostly local"""
        by=defaultdict(list); out=[]
        s.home={}; s.local={}
        for b,v in s.by['ifsc'].items():
            k=Counter(s.pin3[i] for i in v); s.local[b]=max(k.values())/len(v)
            for i in v: s.home[i]=k[s.pin3[i]]/len(v)
            if len(v)<4: continue
            most=k.most_common(1)[0][0]; top2=most[:2]
            for w in ([i for i in v if k[s.pin3[i]]<=max(1,.12*len(v))],[i for i in v if s.pin3[i][:2]!=top2],[i for i in v if s.pin3[i]!=most]):
                if not 3<=len(w)<=60: continue
                out.append(tuple(w)); a=[0]                             # and the tightest stretches in time
                g=[s.t[y]-s.t[x] for x,y in zip(w,w[1:])]
                for cutoff in (48,240):
                    c=[w[0]]
                    for q,i in zip(g,w[1:]):
                        if q>cutoff:
                            if len(c)>=3: out.append(tuple(c))
                            c=[]
                        c.append(i)
                    if len(c)>=3: out.append(tuple(c))
        far={b:[i for i in v if s.home[i]<=max(.12,1.01/len(v))] for b,v in s.by['ifsc'].items()}
        usual=float(np.median([len(far[b])/len(v) for b,v in s.by['ifsc'].items() if len(v)>=8] or [1.])); s.alien={b:unlikely(len({s.person[i] for i in w}),max(.5,max(usual,.02)*len(s.by['ifsc'][b]))) for b,w in far.items()}
        more=[]
        for w in out:                                                   # the same people may have applied before
            q=set(w)
            for i in w:
                for f in ID[1:]:
                    k=s.by[f][s.rows[i][f]]
                    if len(k)<=4: q.update(k)
            if len(q)>len(w): more.append(tuple(sorted(q,key=lambda i:(s.t[i],i))))
        return sorted(set(out+more))
    def ladders(s):
        """even steps: applications a fixed time apart, or birth dates a fixed number of days apart, inside one place or amount"""
        s.step={}; found={}
        whole=max(24.,float(s.t.max()-s.t.min()))
        def climb(v,x,tol,least,most,span):
            o=sorted(v,key=lambda i:(x[i],i)); X=[float(x[i]) for i in o]; n=len(o); done=set()
            for a in range(n):
                for b in range(a+1,min(n,a+40)):
                    g=X[b]-X[a]
                    if g<least: continue
                    if g>most: break
                    if (a,b) in done: continue
                    e=tol(g); c=[a,b]; z=0.; k=b
                    while True:
                        want=X[k]+g; j=bisect.bisect_left(X,want-e)
                        if j<=k: j=k+1
                        if j>=n or X[j]>want+e:                          # one beat may be missing
                            want=X[k]+2*g; j=max(k+1,bisect.bisect_left(X,want-e))
                            if len(c)<4 or j>=n or X[j]>want+e: break
                            z-=2.
                        if j+1<n and X[j+1]<=want+e and abs(X[j+1]-want)<abs(X[j]-want): j+=1
                        done.add((k,j)); c.append(j); z-=math.log(min(1.,(n+2)*(2*e+(1 if span>9000 else 0))/span)); k=j
                    if len(c)>=4:
                        z-=math.log(max(2,n))
                        if z>6: yield z,tuple(o[i] for i in c)
        for key in (('pin_code','amount'),('ifsc','amount'),('pin_code',),('ifsc',),('amount',)):
            g=defaultdict(list)
            for i in range(s.n): g[tuple(s.rows[i][f] for f in key)].append(i)
            for v in g.values():
                if 4<=len(v)<=250:
                    for z,c in climb(v,s.t,lambda q:max(.035,min(.5,.012*q)),.02,whole/3,whole): found[c]=max(z,found.get(c,0.))
        for f in ('pin_code','ifsc'):
            for v in s.by[f].values():
                if 4<=len(v)<=250:
                    for z,c in climb(v,s.dob,lambda q:0. if q<20 else 1.,1,800,14000.):
                        o=np.diff(s.t[list(c)]); up=max(np.mean(o>0),np.mean(o<0)); z+=2.*len(c)*(up-.75)
                        if z>6: found[c]=max(z,found.get(c,0.))
        for z,c in s.pulse(whole)+s.walk(whole): found[c]=max(z,found.get(c,0.))
        best=[]; kept=defaultdict(list)                                  # every second or third beat of one rhythm is the same rhythm: keep the full one
        for c,z in sorted(found.items(),key=lambda q:(-len(q[0]),-q[1],q[0])):
            w=set(c)
            if any(len(w&k)>=.75*len(w) for k in kept[c[0]]+kept[c[1]]+kept[c[-1]]): continue
            best.append((c,min(z,40.)))
            for i in w: kept[i].append(w)
        best=sorted(best,key=lambda q:(-q[1],q[0]))[:500]
        for c,z in best:
            for a,b in zip(c,c[1:]):
                k=(min(a,b),max(a,b)); s.step[k]=max(z,s.step.get(k,0.))
            for a,b in zip(c,c[2:]):
                k=(min(a,b),max(a,b)); s.step[k]=max(.8*z,s.step.get(k,0.))
        # second fixed rule: seven or more from one PIN or branch, half an hour or more apart, all at the same interval. People do not queue like that.
        s.beats=set()
        for c,z in best:
            q=np.diff(np.sort(s.t[list(c)])); k=float(np.median(q))
            if len(c)>=7 and z>=18 and k>=.5 and np.mean(np.abs(q-k)<=max(.035,.015*k))>=.8 and min(len({s.rows[i][f] for i in c}) for f in ('pin_code','ifsc'))==1: s.beats.add(tuple(sorted(c)))
        return [tuple(sorted(c,key=lambda i:(s.t[i],i))) for c,_ in best]
    def pulse(s,whole):
        """one clock behind many places: applications at equal gaps anywhere in the file"""
        o=np.argsort(s.t,kind='stable'); t=s.t[o]; n=s.n; tol=.0175; out=[]; seen=set()
        if n<8: return out
        A=[];B=[]
        for lag in range(1,min(n,260)):
            g=t[lag:]-t[:-lag]; k=np.where((g>.03)&(g<74))[0]; A.append(k); B.append(k+lag)
        a=np.concatenate(A); b=np.concatenate(B); g=t[b]-t[a]; last=t[b]
        for _ in range(3):                                              # keep only starts whose next three steps exist too
            want=last+g; j=np.minimum(np.searchsorted(t,want-tol),n-1); ok=np.abs(t[j]-want)<=tol; a,b,g,last=a[ok],b[ok],g[ok],t[j][ok]
        rate=n/whole; each=-math.log(min(.9,rate*2*tol+1e-9)); base=math.log(max(2,n*150))
        for x,y,q in sorted(zip(a.tolist(),b.tolist(),g.tolist())):
            if (x,y) in seen: continue
            c=[x,y]; k=y
            while True:
                want=t[k]+q; j=int(np.searchsorted(t,want-tol))
                if j>=n or t[j]>want+tol: break
                if j+1<n and abs(t[j+1]-want)<abs(t[j]-want): j+=1
                seen.add((k,j)); c.append(j); k=j
            z=(len(c)-2)*each-base
            if z>3: out.append((z,tuple(int(o[i]) for i in c)))
        out.sort(key=lambda q:(-q[0],q[1])); return out[:150]
    def walk(s,whole,win=60.):
        """a value that moves by the same step with each new application: birth date, PIN or branch number"""
        o=np.argsort(s.t,kind='stable').tolist(); out=[]
        for x,most in ((s.dob.tolist(),400),(s.codes[1],30),(s.codes[0],30)):
            by=defaultdict(list); f=Counter(x)
            for r,i in enumerate(o): by[x[i]].append((float(s.t[i]),i))
            seen=set(); T=[float(s.t[i]) for i in o]; b0=0
            for r,i in enumerate(o):
                if x[i]<0: continue
                for q in range(r+1,min(len(o),r+200)):
                    if T[q]-T[r]>win: break
                    j=o[q]; g=x[j]-x[i]
                    if not g or abs(g)>most or x[j]<0 or (i,j) in seen: continue
                    c=[i,j]; z=0.
                    while True:
                        w=by.get(x[c[-1]]+g); now=float(s.t[c[-1]]); k=next((m for u,m in w if now<u<=now+win),None) if w else None
                        if k is None: break
                        seen.add((c[-1],k)); z-=math.log(min(1.,len(w)*win/whole*1.0)) if len(w)*win/whole<1 else 0.; c.append(k)
                    if len(c)>=4:
                        z-=math.log(200)
                        if z>1: out.append((z,tuple(c)))
        out.sort(key=lambda q:(-q[0],q[1])); return out[:300]
    def oddities(s):
        """things that should almost never repeat in a file this size, wherever they appear"""
        N=s.n; out=[]; s.odd=[0.]*N; s.echo=[0.]*N
        def add(v,most=60):
            if not 3<=len(v)<=most: return
            out.append(tuple(v)); c=[v[0]]
            for a,b in zip(v,v[1:]):
                if s.t[b]-s.t[a]>72:
                    if 3<=len(c)<len(v): out.append(tuple(c))
                    c=[]
                c.append(b)
            if 3<=len(c)<len(v): out.append(tuple(c))
        amt=s.by['amount']; size=sorted(len(v) for v in amt.values()); mid=N/max(1,len(size))
        for a,v in amt.items():
            if len(v)<=40 and (float(a)%100 or len(v)<=.6*mid): add(v,40)
        for v in s.by['dob'].values(): add(v,40)
        w=Counter(x for q in s.words for x in set(q)); g=defaultdict(list); order=np.argsort(s.t,kind='stable').tolist()
        for i in order: g[tuple(sorted(s.words[i]))].append(i)
        for k,v in g.items():                                           # a rare set of name words, in any order
            e=N*1.
            for x in k: e*=w[x]/N
            for i in v: s.echo[i]=min(12.,max(0.,math.log(len(v)/max(e,.01)))) if len(v)>1 else 0.
            if len(v)>1 and e<.5*len(v): add(v,40)
        look=defaultdict(list)
        for i in order:
            z=''.join('A' if c.isupper() else 'a' if c.islower() else '9' if c.isdigit() else c for c in s.rows[i]['name']); q=''
            for c in z:
                if not q or c!=q[-1] or c in 'A': q+=c
            look[q if len(q)<12 else re.sub('A+','A',q)].append(i)
        s.look=[0]*N
        for z,(k,v) in enumerate(sorted(look.items())):
            for i in v: s.odd[i]=math.log(N/len(v)); s.look[i]=z
            if len(v)<=.03*N: add(v)
        return sorted(set(out))
    def rare(s):
        E=set(); R=s.rows; N=s.n; add=lambda i,j:E.add((min(i,j),max(i,j)))
        for f in ('ifsc','pin_code'):                                  # same place and same amount, any time apart, when chance would rarely do it
            g=defaultdict(list)
            for i in range(N): g[R[i][f],R[i]['amount']].append(i)
            for (a,b),v in g.items():
                if len(v)>1 and s.c[f][a]*s.c['amount'][b]/N<.6:
                    for x in range(len(v)):
                        for y in range(x+1,min(len(v),x+25)): add(v[x],v[y])
        for v in s.by['pin_code'].values():                            # birth dates stepping by a few days inside one PIN
            v=sorted(v,key=lambda i:s.dob[i])
            for x in range(len(v)):
                for y in range(x+1,min(len(v),x+9)):
                    if s.dob[v[y]]-s.dob[v[x]]>8: break
                    add(v[x],v[y])
        for w in s.codes:                                              # branch codes or PINs counting up within two days
            o=sorted((i for i in range(N) if w[i]>=0),key=lambda i:w[i])
            for x in range(len(o)):
                for y in range(x+1,min(len(o),x+9)):
                    if w[o[y]]-w[o[x]]>5: break
                    if w[o[y]]!=w[o[x]] and abs(s.t[o[x]]-s.t[o[y]])<48: add(o[x],o[y])
        for a,v in s.by['amount'].items():                             # an unusual amount repeated within the hour
            if s.c['amount'][a]>80: continue
            for x in range(len(v)):
                for y in range(x+1,min(len(v),x+13)):
                    if s.t[v[y]]-s.t[v[x]]>1.5: break
                    add(v[x],v[y])
        return E
    def feat(s,E):
        X=[]; ln=math.log; N=s.n; whole=max(24.,float(s.t.max()-s.t.min()))
        s.acct=[len({s.rows[k]['payout_account_hash'] for k in s.by['device_id'][r['device_id']]})/len(s.by['device_id'][r['device_id']]) for r in s.rows]
        for i,j in E:
            x,y=s.rows[i],s.rows[j]; v=[]
            for f in ID:
                if x[f]==y[f]: v+=[1,s.people[f][x[f]],ln(1+s.span[f][x[f]])]
                else: v+=[0,max(s.people[f][x[f]],s.people[f][y[f]]),0]
            r=lambda f:ln(N/s.c[f][x[f]]) if x[f]==y[f] else 0
            g=abs(s.t[i]-s.t[j]); d=abs(int(s.dob[i])-int(s.dob[j]))
            v+=[ln(1+g),r('ifsc'),r('pin_code'),ln(N/s.c['pin3'][s.pin3[i]]) if s.pin3[i]==s.pin3[j] else 0,r('amount'),abs(ln(s.amt[i]/s.amt[j])),jac(s.g[i],s.g[j]),ln(1+d),x['channel']==y['channel'],x['channel']=='web',s.person[i]==s.person[j],x['ifsc'][:4]==y['ifsc'][:4],name_sim(s.words[i],s.words[j]),dob_close(s.d[i],s.d[j]),ln(N/s.c['dob'][x['dob']]) if x['dob']==y['dob'] else 0,sum(x[f]==y[f] for f in ID),sum(x[f]!=y[f] and s.block[f][x[f]]==s.block[f][y[f]] for f in ID)]
            v+=[min(50,abs(c[i]-c[j])) if c[i]>=0 and c[j]>=0 else 50 for c in s.codes]+[min(400,d),s.acct[i],s.acct[j]]+[s.night[i] and s.night[j],min(s.big[i],s.big[j]),s.pin3[i]==s.pin3[j] and x['ifsc']==y['ifsc']]
            m=sum(ln(N/s.c[f][x[f]]) for f in ('ifsc','pin_code','amount','dob','channel') if x[f]==y[f]); v+=[m,m+max(0.,ln(whole/(2*max(g,.25))))]   # match weights added up, as in Fellegi-Sunter
            b=x['ifsc']==y['ifsc']; v+=[s.local[x['ifsc']] if b else 0,max(s.home[i],s.home[j]) if b else 1,x['pin_code'][:2]!=y['pin_code'][:2],s.step.get((i,j),0.),s.alien[x['ifsc']] if b and max(s.home[i],s.home[j])<=max(.12,1.01/s.c['ifsc'][x['ifsc']]) else 0.,x['name'].split()[-1].lower()==y['name'].split()[-1].lower()]
            v+=[s.odd[i] if s.look[i]==s.look[j] else 0,min(s.echo[i],s.echo[j]) if sorted(s.words[i])==sorted(s.words[j]) else 0,float(x['amount'])%100>0 and x['amount']==y['amount']]
            X.append(v)
        return np.array(X,dtype=np.float32).reshape(-1,45)
def comps(n,E,p,th):
    r=list(range(n))
    def f(i):
        while r[i]!=i: r[i]=r[r[i]]; i=r[i]
        return i
    for (i,j),q in zip(E,p):
        if q>=th: r[f(i)]=f(j)
    g=defaultdict(list)
    for i in range(n): g[f(i)].append(i)
    return [tuple(v) for v in g.values() if len(v)>=3]
TH=(.03,.08,.15,.25,.4,.55,.7,.85,.95)
def average_link(n,E,p,th):
    """merge the closest groups first, but only while the average link between them stays strong"""
    import heapq
    W=defaultdict(dict)
    top=defaultdict(int)
    for k in np.argsort(-p,kind='stable'):                                # each application's 15 strongest links are enough
        i,j=E[k]; q=float(p[k])
        if q<=.02: break
        if top[i]<15 or top[j]<15: W[i][j]=W[j][i]=q; top[i]+=1; top[j]+=1
    mem={i:[i] for i in W}; ver=dict.fromkeys(W,0); h=[(-q,i,j,0,0) for i in W for j,q in W[i].items() if i<j]; heapq.heapify(h)
    while h:
        q,i,j,a,b=heapq.heappop(h)
        if -q<th: break
        if i not in mem or j not in mem or ver[i]!=a or ver[j]!=b: continue
        if len(mem[i])<len(mem[j]): i,j=j,i
        mem[i]+=mem.pop(j); wj=W.pop(j); W[i].pop(j,None); wj.pop(i,None)
        for k,w in wj.items(): W[i][k]=W[i].get(k,0)+w; W[k].pop(j,None); W[k][i]=W[i][k]
        ver[i]+=1
        for k,w in W[i].items(): heapq.heappush(h,(-w/min(len(mem[i])*len(mem[k]),4*min(len(mem[i]),len(mem[k]))),i,k,ver[i],ver[k]))
    return [tuple(sorted(v)) for v in mem.values() if len(v)>=3]
def candidates(d,E,p):
    C=set()
    for t in TH: C.update(comps(d.n,E,p,t))
    for t in (.08,.2,.35,.55): C.update(average_link(d.n,E,p,t))
    C.update(tuple(sorted(v)) for v in d.bursts)
    for f in ID:
        for v in d.by[f].values():
            if d.people[f][d.rows[v[0]][f]]>=3: C.add(tuple(sorted(v)))
    return sorted(c for c in C if len(c)<=max(60,.12*d.n))
def surprise(d,c,t):
    """How unlikely is this coincidence? For each column: members sharing the commonest value x log(times more often than chance).
    One signal among many; on its own it does not catch attack types missing from training."""
    m=len(c); ln=math.log; o=[]
    for f in ('ifsc','pin_code','amount','dob'):
        a,q=Counter(d.rows[i][f] for i in c).most_common(1)[0]; o.append(max(0.,(q-1)*ln(q/m/(d.c[f][a]/d.n))) if q>1 else 0.)
    whole=max(1.,float(d.t.max()-d.t.min())); o.append(max(0.,(m-2)*ln(whole/max(.05,float(t[-1]-t[0])))))
    s=sorted(o); return [sum(o),sum(o)/m,s[-1]/m,s[-2]/m,s[-3]/m]
def gfeat(d,C,E,p):
    adj=defaultdict(list); X=[]; ln=math.log; whole=max(24.,float(d.t.max()-d.t.min()))
    for (i,j),q in zip(E,p): adj[i].append((j,q)); adj[j].append((i,q))
    for c in C:
        S=set(c); m=len(c); pe=len({d.person[i] for i in c}); t=np.sort(d.t[list(c)]); g=np.diff(t); v=[m,pe,m/pe]
        for f in ID:
            k=Counter(d.rows[i][f] for i in c); v+=[len(k)/m,max(k.values())/m,sum(q for q in k.values() if q>1)/m]
        for f in ('ifsc','pin_code','amount','channel'):
            k=Counter(d.rows[i][f] for i in c); a,q=k.most_common(1)[0]; v+=[q/m,ln(d.n/d.c[f][a]) if f in d.c else a=='web']
        k=Counter(d.pin3[i] for i in c); v+=[max(k.values())/m]
        # is the group unusually fast for its branch or PIN code?
        a=Counter(d.rows[i]['ifsc'] for i in c).most_common(1)[0][0]; v+=[m/d.c['ifsc'][a]]
        sp=t[-1]-t[0]; v+=[ln(1+sp),ln(1+np.median(g)),ln(1+g.max()),float(np.std(g)/(np.mean(g)+1e-6)),pe/(1+sp/24)]
        inn=[];out=0
        for i in c:
            a=[q for j,q in adj[i] if j in S]; inn.append(sum(sorted(a)[-3:])/3); out=max(out,max([q for j,q in adj[i] if j not in S],default=0))
        v+=[np.mean(inn),np.min(inn),out]
        hub=[max(len(d.by[f][d.rows[i][f]]) for f in ID) for i in c]; own=[max(Counter(d.rows[k][f] for k in c)[d.rows[i][f]] for f in ID) for i in c] if m<=60 else hub
        v+=[np.mean([x>1 for x in own]),np.mean([x/y for x,y in zip(own,hub)]),len({d.rows[i]['name'].lower() for i in c})/m,Counter(d.d[i] for i in c).most_common(1)[0][1]/m]
        z=c if m<=14 else c[::max(1,m//14)]; NS=[(name_sim(d.words[a],d.words[b]),dob_close(d.d[a],d.d[b])) for x,a in enumerate(z) for b in z[:x]]; v+=[np.mean([a for a,_ in NS]),np.mean([b for _,b in NS]),np.mean([a>=.6 and b>0 for a,b in NS])]
        A=np.sort(d.amt[list(c)]); v+=[float((A[int(.8*(m-1))]-A[int(.2*(m-1))])/A[m//2])]
        s=c if m<=14 else c[::max(1,m//14)]; J=[jac(d.g[a],d.g[b]) for x,a in enumerate(s) for b in s[:x]]; v+=[np.mean(J),np.quantile(J,.8)]
        v+=[ln(1+np.std(d.dob[list(c)])),np.std(np.log(d.amt[list(c)])),len({d.rows[i]['name'].split()[-1].lower() for i in c})/m]
        L=list(c); o=np.array(L)[np.argsort(d.t[L],kind='stable')]
        q=np.diff(np.sort(d.dob[L])); v+=[np.mean((q>0)&(q<=5))]
        for w in d.codes: q=np.diff(np.sort([w[i] for i in L])); v+=[np.mean((q>0)&(q<=3))]
        v+=[max(np.mean(np.diff(d.dob[o])>0),np.mean(np.diff(d.dob[o])<0)),max(np.mean(np.diff(d.amt[o])>0),np.mean(np.diff(d.amt[o])<0)),np.mean(np.abs(np.diff(np.diff(d.t[o])))<.002) if m>3 else 0]
        q=Counter((d.rows[i]['ifsc'],d.rows[i]['amount']) for i in c).most_common(1)[0]; v+=[q[1]/m,ln((1+d.c['ifsc'][q[0][0]]*d.c['amount'][q[0][1]])/d.n)]
        own=[Counter(d.rows[i][f] for i in c) for f in ID[:2]]; v+=[max((q for i in c for j,q in adj[i] if j not in S and any(d.rows[i][f]==d.rows[j][f] for f in ID[:2])),default=0)]
        v+=[len({d.rows[i]['payout_account_hash'] for i in c})/len(c),sum(1 for i in c if own[0][d.rows[i]['payout_account_hash']]>=3)/m]
        v+=surprise(d,c,t)
        k=int(sum(d.night[i] for i in c)); v+=[k/m,max(0.,(k-m*d.pnight)*ln(1/d.pnight)) if k>1 else 0.,float(np.mean(d.big[list(c)])),float(np.min(d.big[list(c)]))]
        k=Counter(d.pin3[i] for i in c); a=Counter(d.rows[i]['ifsc'] for i in c).most_common(1)[0]; v+=[len(k)/m,a[1]/m*(1-max(k.values())/m)]
        k=Counter((d.rows[i]['pin_code'],d.d[i]) for i in c).most_common(1)[0][0]; w=[i for i in c if (d.rows[i]['pin_code'],d.d[i])==k]; v+=[len({d.words[i] for i in w})/m]
        z=[]
        for key in KEYS:
            a,k=Counter(tuple(d.rows[i][f] for f in key) for i in c).most_common(1)[0]
            if k<2: z.append((0.,0.)); continue
            e=d.n/whole
            for f,x in zip(key,a): e*=d.c[f][x]/d.n
            w=[d.t[i] for i in c if tuple(d.rows[i][f] for f in key)==a]; z.append((unlikely(k,e*(max(w)-min(w)+.5)),k/m))
        a,b=max(z); v+=[a,a/m,b,sorted(z)[-2][0]/m]
        v+=[max((lambda k:max(k.values())/m if len({d.rows[i][f] for i in c})>2 else 0)(Counter(d.block[f][d.rows[i][f]] for i in c)) for f in ID)]
        k=[Counter(d.rows[i][f] for i in c) for f in ID]; v+=[np.mean([sum(k[z][d.rows[i][f]]>1 for z,f in enumerate(ID)) for i in c]),np.mean([k[0][d.rows[i][ID[0]]]>1 and k[2][d.rows[i][ID[2]]]>1 for i in c]),Counter(d.words[i][-1] if d.words[i] else '' for i in c).most_common(1)[0][1]/m,float(d.dob[list(c)].max()-d.dob[list(c)].min())/365]
        a=Counter(d.rows[i]['ifsc'] for i in c).most_common(1)[0][0]; w=[i for i in c if d.rows[i]['ifsc']==a]      # strangers at a local branch
        v+=[d.alien[a],d.alien[a]*np.mean([d.home[i]<=max(.12,1.01/d.c['ifsc'][a]) for i in w])*len(w)/m,d.local[a],np.mean([d.home[i] for i in w]),len({d.rows[i]['pin_code'][:2] for i in w})/m,len(w)/max(1,sum(d.home[i]<=max(.12,1.01/d.c['ifsc'][a]) for i in d.by['ifsc'][a]))]
        k=Counter(d.look[i] for i in c).most_common(1)[0]; v+=[k[1]/m,k[1]/m*next(d.odd[i] for i in c if d.look[i]==k[0]),np.mean([d.echo[i] for i in c]),Counter(d.d[i][5:] for i in c).most_common(1)[0][1]/m]
        q=np.diff(d.t[o]); k=float(np.median(q)); v+=[np.mean(np.abs(q-k)<=max(.035,.015*k)) if k>.01 else 0.]            # even steps in time and in birth date
        q=np.diff(d.dob[o]); k=float(np.median(q)); v+=[np.mean(np.abs(q-k)<=1) if k else 0.]
        q=np.diff(np.sort(d.dob[L])); k=float(np.median(q)); v+=[np.mean(np.abs(q-k)<=1) if k else 0.]
        v+=[sum(d.step.get((min(x,y),max(x,y)),0.)>0 for x,y in zip(o,o[1:]))/m,max((d.step.get((min(x,y),max(x,y)),0.) for x,y in zip(o,o[1:])),default=0.)]
        X.append(v)
    return np.array(X,dtype=np.float32)
def choose(d,C,q,E,p,cut):
    used=set(); lab=['']*d.n; s=np.zeros(d.n)
    for (i,j),w in zip(E,p): s[i]=max(s[i],w); s[j]=max(s[j],w)
    s=.15*s
    for c,w in zip(C,q):
        for i in c: s[i]=max(s[i],w)
    for k in sorted(range(len(C)),key=lambda k:(-round(q[k],2),-len(C[k]),C[k])):
        if q[k]<cut: break
        if any(i in used for i in C[k]): continue
        used.update(C[k])
        for i in C[k]: lab[i]='G%05d'%C[k][0]
    # rank inside the kept rings first
    return [(min(1.,float(s[i])*.8+(.2 if lab[i] else 0)),lab[i]) for i in range(d.n)]
class Trees:
    """gradient-boosted trees stored as plain numbers"""
    def __init__(s,j): s.base=j['base']; s.tree=[[np.array(c) for c in t] for t in j['trees']]
    def prob(s,X):
        X=np.asarray(X,dtype=np.float64); o=np.full(len(X),s.base); r=np.arange(len(X))
        for f,th,l,rt,val in s.tree:
            k=np.zeros(len(X),dtype=np.int64)
            while True:
                go=l[k]>0
                if not go.any(): break
                k=np.where(go,np.where(X[r,f[k]]<=th[k],l[k],rt[k]),k)
            o+=val[k]
        return 1/(1+np.exp(-np.clip(o,-60,60)))
def facts(d,E):
    """what the network sees for each link: 45 comparisons and 8 echoes (repeated moves, see echo.py)"""
    import echo; return np.hstack([d.feat(E),echo.echoes(d,E)])
def load(path):
    import json, os, gnn
    j=json.load(open(path)); return dict(pair=gnn.Links(os.path.join(os.path.dirname(path),'links.npz')),group=Trees(j['group']),cut=j['cut'])
def detect(rows,M,cut=None):
    # work in application_id order, so the order of the file never changes the answer
    o=sorted(range(len(rows)),key=lambda i:rows[i]['application_id']); out=[None]*len(rows)
    R=[rows[i] for i in o]; ans=_detect(R,M,cut)
    for g in scattered(R):                                                # the one fixed rule, for groups larger than the model has seen
        a,k=Counter(ans[i][1] for i in g).most_common(1)[0]
        if a and k>=.8*len(g): continue                                   # the model already found it
        for i in g: ans[i]=(max(ans[i][0],.9),'S'+str(R[g[0]]['application_id']))
    for i,x in zip(o,ans): out[i]=x
    return out
def scattered(rows,least=25):
    """One bank account collecting loans for 25 or more people from scattered places. Honest groups of that size are local:
    a savings group or an employer. Here no PIN region (first three digits) may hold more than half of the people."""
    by=defaultdict(list); ok=[]; f=ID[0]; size=Counter(len(str(r.get(f) or '')) for r in rows)
    for i,r in enumerate(rows): by[str(r.get(f) or '')].append(i)
    for v,g in sorted(by.items()):
        if len(g)<least or len(set(v))<5 or len(v)!=size.most_common(1)[0][0]: continue      # blank or stand-in value
        if len({(str(rows[i].get('name','')).lower(),str(rows[i].get('dob',''))) for i in g})<least: continue
        if Counter(str(rows[i].get('pin_code',''))[:3] for i in g).most_common(1)[0][1]<=.5*len(g): ok.append(g)
    return ok
def _detect(rows,M,cut):
    d=Data(rows); E=d.pairs()
    if not E: return [(0.,'')]*d.n
    p=M['pair'].prob(facts(d,E),E,d.n); C=candidates(d,E,p)
    q=[max(x,.93) if c in d.beats else x for x,c in zip(M['group'].prob(gfeat(d,C,E,p)),C)] if C else []
    return choose(d,C,q,E,p,M['cut'] if cut is None else cut)
