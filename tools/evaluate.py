"""Score with the organisers' formula.   python tools/evaluate.py <kit folder> practice|<folder with set*/> [model] [only family]"""
import sys
if __name__=='__main__' and len(sys.argv)<3: sys.exit(__doc__)
import csv, glob, os, sys, statistics as st
from concurrent.futures import ProcessPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,os.path.dirname(H)]
import generator as gen, detector as det
def run(a):
    src,kit,model,cuts,only=a; sys.path.insert(0,kit); import bfb_checker as C; M=det.load(model)
    if isinstance(src,int): rows,lab=gen.make(src,only=only,groups=eval(os.environ.get('SHARED','None')))
    else: rows=list(csv.DictReader(open(src+'/applications.csv',encoding='utf8',newline=''))); lab=[(r['application_id'],r['ring_id']) for r in csv.DictReader(open(src+'/labels.csv',encoding='utf8'))]
    rg={}
    for i,k in lab: rg.setdefault(k,set()).add(i)
    return [C.score_ps02(rg,[dict(application_id=r['application_id'],fraud_score=round(s,4),ring_id=g) for r,(s,g) in zip(rows,det.detect(rows,M,c))]) for c in cuts]
if __name__=='__main__':
    kit,w=sys.argv[1:3]; model=sys.argv[3] if len(sys.argv)>3 else os.path.join(os.path.dirname(H),'models','model.json'); only=(sys.argv[4],) if len(sys.argv)>4 else None
    pr=w=='practice'; src=list(range(5000,5010 if only else 5024)) if pr else sorted(glob.glob(w+'/set*')) or sorted(glob.glob(w+'/*'))[:4]; cuts=[float(x) for x in os.environ['CUTS'].split(',')] if 'CUTS' in os.environ else [None]
    with ProcessPoolExecutor(int(os.environ.get('WORKERS','8'))) as ex: R=list(ex.map(run,[(s,kit,model,cuts,only) for s in src]))
    for k,c in enumerate(cuts):
        v=[r[k] for r in R]; print(os.path.basename(w),only or '','cut',c,'mean %.1f'%st.mean(x[0] for x in v),[round(x[0]) for x in v],*['%s %.2f'%(z.split('_at')[0],st.mean(x[1][z] for x in v)) for z in v[0][1]])
