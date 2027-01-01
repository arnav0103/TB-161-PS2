"""Echoes: repeated moves, not repeated values.

A careful ring never repeats a phone, a SIM or an account, but whoever runs it still works by a routine. The routine shows as the
same STEP between two applications, again and again in one place: the same gap in minutes, one branch further each day, the same
rise in amount, the same pair of amounts. For every link we take its steps and ask: how much more often does this step occur around
here than its frequency everywhere else would explain? The answer is a scan statistic, the same measure we use for bursts."""
import numpy as np
NAMES=('same gap in minutes','branch number and day move together','same rise in amount','same two amounts close together','amounts add up to the same total','same birthday, different year','same number of days until the return','same kind of identity overlap')
def _ids(*cols): return np.unique(np.stack([np.asarray(c,dtype=np.int64) for c in cols],1),axis=0,return_inverse=True)[1].ravel()
def _code(v): return np.unique(np.asarray(v),return_inverse=True)[1].ravel()
def _surprise(sig,ok,place,okp,first,n):
    """for each link: how far the count of its step in its place exceeds chance; an application starting many links counts once"""
    out=np.zeros(len(sig)); m=ok&okp
    if m.sum()<3: return out
    s,p,a=_code(sig[m]),_code(place[m]),first[m]; S=np.bincount(s).astype(float); K=np.bincount(_code(place[okp]))[_code(place[okp])]; near=np.zeros(len(sig)); near[okp]=K; near=near[m]; total=float(okp.sum())
    g=_ids(s,p); cnt=np.bincount(g)[g].astype(float); u=np.unique(np.stack([g,a],1),axis=0); k=np.bincount(u[:,0])[g].astype(float)
    e=near*(S[s]-cnt+.5)/total; e=np.maximum(e*k/cnt,1e-6); out[m]=np.where((k>=2)&(k>e),k*np.log(k/e)-(k-e),0.); return out
def echoes(d,E):
    if not len(E): return np.zeros((0,8),dtype=np.float32)
    E=np.asarray(E); i,j=E[:,0],E[:,1]; swap=d.t[i]>d.t[j]; a,b=np.where(swap,j,i),np.where(swap,i,j); R=d.rows; n=d.n
    gap=(d.t[b]-d.t[a])*60; day=np.floor(d.t/24).astype(np.int64); dd=day[b]-day[a]; br=np.array(d.codes[0]); bank=_code([r['ifsc'][:4] for r in R]); branch=_code([r['ifsc'] for r in R]); pin=_code([r['pin_code'] for r in R]); area=_code(d.pin3)
    cents=np.round(d.amt*100).astype(np.int64); da=cents[b]-cents[a]; md=_code([x[5:] for x in d.d]); yr=np.array([int(x[:4]) for x in d.d]); dob=np.asarray(d.dob); W=[r['name'].lower().split() for r in R]; fn,sn=_code([w[0] for w in W]),_code([w[-1] for w in W])
    step=br[b]-br[a]; okb=(bank[a]==bank[b])&(br[a]>=0)&(br[b]>=0)&(step!=0)&(np.abs(step)<=20); lo,hi=np.minimum(cents[a],cents[b]),np.maximum(cents[a],cents[b])
    kind=(fn[a]==fn[b])*4+(sn[a]==sn[b])*2+(dob[a]==dob[b]); w=4.; full=np.ones(len(E),bool)
    sig=[[(np.floor(gap/w+o),gap>20) for o in (0,.5)],[(_ids(step,dd),okb)],[(da,da!=0)],[(_ids(lo,hi),(gap<240)&(da!=0))],[(cents[a]+cents[b],(gap<240)&(da!=0))],[(md[a],(md[a]==md[b])&(yr[a]!=yr[b]))],[(np.round(gap/1440),gap>4320)],[(kind,(kind>0)&(kind<6))]]
    places=[(branch[a],branch[a]==branch[b]),(pin[a],pin[a]==pin[b]),(_ids(area,bank)[a],(area[a]==area[b])&(bank[a]==bank[b])),(area[a],area[a]==area[b]),(branch[b],branch[a]==branch[b])][:4]
    return np.stack([np.max([_surprise(np.asarray(s),ok,p,okp,a,n) for s,ok in v for p,okp in places],0) for v in sig],1).astype(np.float32)
def group_facts(C,E,Z):
    """for each group and each kind of echo: the share of members joined to another member by a strong echo, and the typical strength inside"""
    from collections import defaultdict
    adj=defaultdict(list); L=np.log1p(Z)
    for k,(i,j) in enumerate(E):
        if Z[k].max()>1: adj[i].append((j,k)); adj[j].append((i,k))
    X=np.zeros((len(C),16),dtype=np.float32)
    for q,c in enumerate(C):
        S=set(c); best=np.zeros((len(c),8))
        for r,i in enumerate(c):
            w=[k for j,k in adj[i] if j in S]
            if w: best[r]=L[w].max(0)
        X[q,:8]=(best>1.8).mean(0); X[q,8:]=best.mean(0)
    return X
