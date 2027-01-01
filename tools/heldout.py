"""Held-out test: train on all attack families but one, test on the missing one.   python tools/heldout.py <kit folder> <work folder> [families]

Uses only our own generator, because other authors' data may contain the same attack under another name.
Rings that mix several attacks ('mixed') are left out every time as well, and so is any close relative (TWIN below).
To keep this affordable each model here is one network trained on 60 datasets, not four trained on 514, and needs an NVIDIA graphics card.
For each family it prints the score when the family was in training and when it was not, on the same ten datasets."""
import sys
if __name__=='__main__' and len(sys.argv)<3: sys.exit(__doc__)
import json, os, subprocess, sys, statistics as st
from concurrent.futures import ProcessPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,os.path.dirname(H)]
import generator as gen
TWIN=dict(dob_steps='ladder',clockwork='steady',far_branch='outsiders')      # two versions of one trick: left out together, tested together
from evaluate import run
if __name__=='__main__':
    kit,W=sys.argv[1:3]; F=sys.argv[3].split(',') if len(sys.argv)>3 else [f for f in gen.FAMILIES if f!='mixed']+list(gen.NEW)+['second_visit']; os.makedirs(W+'/none',exist_ok=True); w=os.environ.get('WORKERS','8'); out=[]
    def train(skip,path):
        if not os.path.exists(path+'/model.json'): subprocess.run([sys.executable,H+'/train.py',W+'/none',path],check=True,env={'NETS':'1','EPOCHS':'30',**os.environ,'FAMILY':skip,'WORKERS':w},stdout=subprocess.DEVNULL)
    train('',W+'/all')
    for f in F:
        # 'mixed' rings blend several attacks, so they are left out together with the family under test
        train(','.join(filter(None,(f,TWIN.get(f),'mixed'))),W+'/without_%s'%f)
        with ProcessPoolExecutor(int(w)) as ex: R=list(ex.map(run,[(s,kit,m,[None],tuple(filter(None,(f,TWIN.get(f))))) for m in (W+'/all/model.json',W+'/without_%s/model.json'%f) for s in range(5000,5010)]))
        a,b=[r[0] for r in R[:10]],[r[0] for r in R[10:]]; k='recall_at_2pct_fpr'; q=dict(family=f,trained=st.mean(x[0] for x in a),held_out=st.mean(x[0] for x in b),recall=st.mean(x[1][k] for x in b),ring_precision=st.mean(x[1]['ring_precision'] for x in b),ring_recall=st.mean(x[1]['ring_recall'] for x in b)); out.append(q)
        print('%-18s in training %5.1f   held out %5.1f   recall %.2f  ring precision %.2f  ring recall %.2f'%tuple(q.values()),flush=True); json.dump(out,open(W+'/heldout.json','w'),indent=1)
    print('average            in training %5.1f   held out %5.1f'%(st.mean(q['trained'] for q in out),st.mean(q['held_out'] for q in out)))
