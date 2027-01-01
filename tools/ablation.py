"""What does each stage add?   python tools/ablation.py <kit folder> <folder with set*/> [model]
ids     join applications that share any phone, SIM or account (no learning)
links   the graph network alone, then join every link above one half
full    the whole detector: many candidate groups, each judged as a whole"""
import sys
if __name__=='__main__' and len(sys.argv)<3: sys.exit(__doc__)
import csv, glob, os, sys, statistics as st
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,os.path.dirname(H)]
import detector as det
def run(a):
    f,kit,model=a; sys.path.insert(0,kit); import bfb_checker as C
    rows=sorted(csv.DictReader(open(f+'/applications.csv',encoding='utf8',newline='')),key=lambda r:r['application_id']); rg=defaultdict(set)
    for r in csv.DictReader(open(f+'/labels.csv',encoding='utf8')): rg[r['ring_id']].add(r['application_id'])
    M=det.load(model); d=det.Data(rows); E=d.pairs(); p=M['pair'].prob(det.facts(d,E),E,d.n); same=np.array([any(rows[i][k]==rows[j][k] for k in det.ID) for i,j in E],dtype=float); out={}
    for n,w in (('ids',same),('links',p)):
        lab=['']*d.n; s=np.zeros(d.n)
        for (i,j),x in zip(E,w): s[i]=max(s[i],x); s[j]=max(s[j],x)
        for c in det.comps(d.n,E,w,.5):
            for i in c: lab[i]='G%d'%c[0]
        out[n]=[(float(x),g) for x,g in zip(s,lab)]
    out['full']=det.detect(rows,M)
    return {n:C.score_ps02(rg,[dict(application_id=r['application_id'],fraud_score=round(s,4),ring_id=g) for r,(s,g) in zip(rows,v)])[0] for n,v in out.items()}
if __name__=='__main__':
    kit,W=sys.argv[1:3]; model=sys.argv[3] if len(sys.argv)>3 else os.path.join(os.path.dirname(H),'models','model.json')
    with ProcessPoolExecutor(int(os.environ.get('WORKERS','6'))) as ex: R=list(ex.map(run,[(f,kit,model) for f in sorted(glob.glob(W+'/set*'))]))
    for n in ('ids','links','full'): print('%-6s mean %.1f'%(n,st.mean(r[n] for r in R)),[round(r[n]) for r in R])
