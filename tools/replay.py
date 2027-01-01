"""How early is a ring caught?   python tools/replay.py <folder with set*/> [--instant]

Replays each dataset one day at a time. At the end of each day the detector sees only the applications received so far
and decides on that day's applications before any money leaves. An application placed in a ring is held; the rest are paid.
This assumes loans are paid out once a day. With --instant each loan is decided the moment it arrives, knowing only earlier
applications. That needs one full run per application, so it uses a fixed random sample: 40 ring and 60 honest per dataset."""
import sys
if __name__=='__main__' and len(sys.argv)<2: sys.exit(__doc__)
import csv, glob, os, random, sys, statistics as st
from concurrent.futures import ProcessPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,os.path.dirname(H)]
import detector as det
def run(a):
    d,model=a; M=det.load(model); rows=list(csv.DictReader(open(d+'/applications.csv',encoding='utf8',newline=''))); L={r['application_id']:r['ring_id'] for r in csv.DictReader(open(d+'/labels.csv',encoding='utf8'))}
    t=[det.hours(r['ts']) for r in rows]; first=min(t)//24; day=[int(x//24-first) for x in t]; held=set(); late=set()
    for k in sorted(set(day)):
        seen=[r for r,x in zip(rows,day) if x<=k]; now={r['application_id'] for r,x in zip(rows,day) if x==k}
        f={r['application_id'] for r,(_,g) in zip(seen,det.detect(seen,M)) if g}; held|=f&now; late|=f-now
    late-=held; ring=[r for r in rows if r['application_id'] in L]; hon=[r for r in rows if r['application_id'] not in L]; money=lambda q:sum(float(r['amount']) for r in q)
    G={}
    for r in sorted(ring,key=lambda r:(det.hours(r['ts']),r['application_id'])): G.setdefault(L[r['application_id']],[]).append(r['application_id'])
    nth=[next((i+1 for i,x in enumerate(v) if x in held),None) for v in G.values()]
    return dict(name=os.path.basename(d),apps=sum(r['application_id'] in held for r in ring)/len(ring),rupees=money([r for r in ring if r['application_id'] in held])/money(ring),later=sum(r['application_id'] in late for r in ring)/len(ring),honest=sum(r['application_id'] in held for r in hon)/len(hon),nth=[x for x in nth if x],missed=sum(x is None for x in nth),rings=len(nth))
def sample(d):
    rows=list(csv.DictReader(open(d+'/applications.csv',encoding='utf8',newline=''))); L={r['application_id'] for r in csv.DictReader(open(d+'/labels.csv',encoding='utf8'))}; g=random.Random(1)
    ids=[r['application_id'] for r in rows]; ring=[i for i in ids if i in L]; hon=[i for i in ids if i not in L]
    return [(d,i,1) for i in g.sample(ring,min(40,len(ring)))]+[(d,i,0) for i in g.sample(hon,min(60,len(hon)))]
def once(a):
    d,i,bad,model=a; rows=list(csv.DictReader(open(d+'/applications.csv',encoding='utf8',newline=''))); t=next(det.hours(r['ts']) for r in rows if r['application_id']==i)
    seen=[r for r in rows if det.hours(r['ts'])<=t]; M=det.load(model)
    return d,bad,next(bool(g) for r,(_,g) in zip(seen,det.detect(seen,M)) if r['application_id']==i),float(next(r['amount'] for r in seen if r['application_id']==i))
if __name__=='__main__':
    model=os.path.join(os.path.dirname(H),'models','model.json'); src=sorted(glob.glob(sys.argv[1]+'/set*'))
    if '--instant' in sys.argv:
        with ProcessPoolExecutor(int(os.environ.get('WORKERS','8'))) as ex: Q=list(ex.map(once,[x+(model,) for s in src for x in sample(s)]))
        A=[]
        for s in src:
            ring=[q for q in Q if q[0]==s and q[1]]; hon=[q for q in Q if q[0]==s and not q[1]]
            A.append((sum(q[2] for q in ring)/len(ring),sum(q[3] for q in ring if q[2])/sum(q[3] for q in ring),sum(q[2] for q in hon)/len(hon))); print('%-10s ring applications held on arrival %3.0f%%  ring rupees stopped %3.0f%%  honest held %.2f%%'%((os.path.basename(s),)+tuple(100*x for x in A[-1])))
        print('average: held on arrival %.0f%%, rupees stopped %.0f%%, honest held %.2f%%'%tuple(100*st.mean(x) for x in zip(*A))); sys.exit()
    with ProcessPoolExecutor(int(os.environ.get('WORKERS','8'))) as ex: R=list(ex.map(run,[(s,model) for s in src]))
    for r in R: print('%-6s ring applications held the same day %3.0f%%  ring rupees stopped %3.0f%%  found on a later day %3.0f%%  honest held %.2f%%  first hold at member %s  rings never held in time %d of %d'%(r['name'],100*r['apps'],100*r['rupees'],100*r['later'],100*r['honest'],st.median(r['nth']) if r['nth'] else '-',r['missed'],r['rings']))
    m=lambda k:100*st.mean(r[k] for r in R); print('average: held same day %.0f%%, rupees stopped %.0f%%, honest held %.2f%%'%(m('apps'),m('rupees'),m('honest')))
