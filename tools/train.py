"""Train the whole detector.   python tools/train.py <folder with one folder of datasets per author> <output folder> [authors to leave out]

Step 1  links: a graph neural network (PyTorch, needs an NVIDIA graphics card), saved as plain numbers in links.npz
Step 2  groups: boosted trees (scikit-learn) that see groups built from the network's links, saved in model.json
At run time neither library is needed: gnn.py and detector.py use numpy only.

Our own generator counts as one author ('own'). Settings come from the environment: OWN datasets of our own, CAP datasets per
author, NETS networks to average, EPOCHS, HIDE share of clues hidden. FAMILY=a,b leaves attack families out of our generator (used by
heldout.py). The submitted model used OWN=300 CAP=20 NETS=4 and 42 folders of datasets written by AI agents, which are not in this
repository. With an empty first folder this script trains on our own generator only."""
import sys
if __name__=='__main__' and len(sys.argv)<3: sys.exit(__doc__)
import csv, glob, json, math, os, random, time
import numpy as np
from concurrent.futures import ProcessPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,os.path.dirname(H)]
import generator as gen, detector as det, gnn
env=lambda k,v:type(v)(os.environ.get(k,v))
def load(src):
    if isinstance(src,int): rows,lab=gen.make(src,skip=tuple(filter(None,env('FAMILY','').split(',')))); return rows,dict(lab)
    return list(csv.DictReader(open(src+'/applications.csv',encoding='utf8',newline=''))),{r['application_id']:r['ring_id'] for r in csv.DictReader(open(src+'/labels.csv',encoding='utf8'))}
def sources(corpus,skip,own,cap):
    """(dataset, weight) twice: the first half of every author's datasets teaches links, the second half teaches groups"""
    S={'own':[10000+i for i in range(own)]}; A=[]; B=[]
    for d in sorted(glob.glob(corpus+'/*')): S[os.path.basename(d)]=sorted(glob.glob(d+'/*'))
    for a,v in S.items():
        if a in skip: continue
        random.Random(5).shuffle(v); v=v if a=='own' else v[:cap]; w=(6. if a=='own' else 1.5 if a[0]=='q' else 1.)/max(1,len(v)); A+=[(x,w) for x in v[::2]]; B+=[(x,w) for x in v[1::2]]
    return A,B
def graph(src):
    """one dataset as a graph: facts of every link, its two ends, is it real, is each application in a ring, triangles"""
    rows,L=load(src); r=[L.get(x['application_id']) for x in rows]; d=det.Data(rows); E=np.array(d.pairs(),dtype=np.int32).reshape(-1,2); T=gnn.triangles(E,d.n); T=T[::-(-len(T)//1000000) or 1]
    return det.facts(d,E).astype(np.float32),E,np.array([r[i] is not None and r[i]==r[j] for i,j in E],dtype=np.float32),d.n,np.array([x is not None for x in r],dtype=np.float32),T.astype(np.int32)
def groups(a):
    """facts of every candidate group, and how well its best matching real ring overlaps it"""
    src,links=a; rows,L=load(src); rg={}
    for i,x in enumerate(rows):
        if x['application_id'] in L: rg.setdefault(L[x['application_id']],set()).add(i)
    d=det.Data(rows); E=d.pairs(); p=gnn.Links(links).prob(det.facts(d,E),E,d.n); C=det.candidates(d,E,p)
    return det.gfeat(d,C,E,p),np.array([max((len(g&set(c))/len(g|set(c)) for g in rg.values()),default=0) for c in C])
def train_net(T,seed,epochs,hide,rounds=3,h=96):
    """T: list of (weight, graph) with facts already scaled. Returns the weights as numpy arrays, with the names gnn.py expects."""
    import torch, torch.nn as nn, torch.nn.functional as F
    from torch.utils.checkpoint import checkpoint
    torch.manual_seed(seed); np.random.seed(seed); D='cuda'; f=T[0][1][0].shape[1]; m=lambda a,b:nn.Sequential(nn.Linear(a,h),nn.SiLU(),nn.Linear(h,b)); many=lambda g:nn.ModuleList(g() for _ in range(rounds))
    add=lambda n,at,x:torch.zeros(n,x.shape[1],device=D).index_add_(0,at,x)
    class Net(nn.Module):
        def __init__(s):
            super().__init__(); s.e0=nn.Sequential(m(f,h),nn.LayerNorm(h)); s.n0=nn.Linear(1,h); s.msg=many(lambda:m(2*h,2*h)); s.upd=many(lambda:m(3*h,h)); s.ed=many(lambda:m(3*h,h)); s.ln=many(lambda:nn.LayerNorm(h)); s.le=many(lambda:nn.LayerNorm(h))
            s.tp=many(lambda:nn.Linear(h,32)); s.tm=many(lambda:m(96,64)); s.tu=many(lambda:m(h+33,h)); s.lt=many(lambda:nn.LayerNorm(h)); s.oe=nn.Sequential(nn.Dropout(.1),m(h+f,1)); s.on=m(h,1)
        def tri(s,k,e,t):                                       # each link hears from the other two links of every triangle it is in
            z=s.tp[k](e); a=g=0
            for x,y,w in ((0,1,2),(1,0,2),(2,0,1)):
                q,b,c=z[t[:,x]],z[t[:,y]],z[t[:,w]]; u,v=s.tm[k](torch.cat([q,b+c,(b-c).abs()],1)).float().chunk(2,1); u=torch.sigmoid(u); a=a+add(len(e),t[:,x],u*v); g=g+add(len(e),t[:,x],u)
            return s.lt[k](e+s.tu[k](torch.cat([e,a/(g+1e-2),torch.log1p(g.mean(1,keepdim=True))],1)))
        def forward(s,X,E,n,t):
            e=s.e0(X); i,j=E[:,0],E[:,1]; v=s.n0(torch.log1p(torch.bincount(E.reshape(-1),minlength=n).float())[:,None])
            for k in range(rounds):
                a=b=0
                for p,q in ((i,j),(j,i)):                       # each application hears from its neighbours, gated by the link
                    g,x=s.msg[k](torch.cat([v[p],e],1)).chunk(2,1); g=torch.sigmoid(g); a=a+add(n,q,(x*g).float()); b=b+add(n,q,g.float())
                v=s.ln[k](v+s.upd[k](torch.cat([v,a/(b+1e-2),torch.log1p(b)],1))); e=s.le[k](e+s.ed[k](torch.cat([e,v[i]+v[j],(v[i]-v[j]).abs()],1))); e=checkpoint(s.tri,k,e,t,use_reentrant=False)
            return s.oe(torch.cat([e,X],1))[:,0],s.on(v)[:,0]
    net=Net().to(D); size=4; opt=torch.optim.AdamW(net.parameters(),lr=2e-3,weight_decay=1e-2); plan=torch.optim.lr_scheduler.OneCycleLR(opt,2e-3,total_steps=epochs*math.ceil(len(T)/size),pct_start=.1)
    mean=sum(w*len(g[2]) for w,g in T)/sum(len(g[2]) for _,g in T); loss=lambda a,y:F.binary_cross_entropy_with_logits(a.float(),y,reduction='sum')
    for ep in range(epochs):
        o=np.random.permutation(len(T)); total=0.
        for b in range(0,len(o),size):
            opt.zero_grad(); c=o[b:b+size]; count=sum(len(T[k][1][2]) for k in c)
            for k in c:
                w,(X,E,y,n,node,t)=T[k]; X,E,y,node,t=(torch.from_numpy(x).to(D) for x in (X,E.astype(np.int64),y,node,t.astype(np.int64)))
                if np.random.rand()<.5: X=X*(torch.rand(1,X.shape[1],device=D)>=hide)      # clue hiding: whole columns disappear for this dataset
                with torch.autocast('cuda',dtype=torch.bfloat16): a,v=net(X,E,n,t)
                q=w/mean*(loss(a,y)/count+.3*loss(v,node)/n/len(c)); q.backward(); total+=q.item()
            nn.utils.clip_grad_norm_(net.parameters(),1.); opt.step(); plan.step()
        if (ep+1)%5==0: print('network',seed,'pass',ep+1,'loss %.4f'%(total/len(o)*size),flush=True)
    return {k:v.cpu().numpy().astype(np.float32) for k,v in net.state_dict().items()}
def plain(m):
    T=[]
    for (q,) in m._predictors:
        n=q.nodes; leaf=n['is_leaf'].astype(bool); T.append([n['feature_idx'].tolist(),[float(x) if np.isfinite(x) else 0. for x in n['num_threshold']],np.where(leaf,0,n['left']).tolist(),np.where(leaf,0,n['right']).tolist(),np.where(leaf,n['value'],0).tolist()])
    return dict(base=float(np.ravel(m._baseline_prediction)[0]),trees=T)
if __name__=='__main__':
    from sklearn.ensemble import HistGradientBoostingClassifier as G
    corpus,out=sys.argv[1:3]; skip=sys.argv[3].split(',') if len(sys.argv)>3 else []; os.makedirs(out,exist_ok=True); links=out+'/links.npz'; t0=time.time(); A,B=sources(corpus,skip,env('OWN',120),env('CAP',20))
    with ProcessPoolExecutor(env('WORKERS',8)) as ex:
        R=list(ex.map(graph,[x for x,_ in A])); sq=lambda X:np.sign(X)*np.log1p(np.abs(np.nan_to_num(X,nan=0,posinf=1e4,neginf=-1e4)))
        s=np.vstack([sq(r[0][::25]) for r in R]); mu,sd=s.mean(0),s.std(0)+1e-3; T=[(w,(np.clip((sq(r[0])-mu)/sd,-8,8).astype(np.float32),)+r[1:]) for r,(_,w) in zip(R,A) if len(r[1])]; del R
        nets=[train_net(T,k,env('EPOCHS',20),env('HIDE',.2)) for k in range(env('NETS',4))]; del T
        np.savez_compressed(links,count=len(nets),mu=mu.astype(np.float32),sd=sd.astype(np.float32),**{'%d/%s'%(q,k):v for q,n in enumerate(nets) for k,v in n.items()})
        Q=list(ex.map(groups,[(x,links) for x,_ in B]))
    X=np.vstack([q[0] for q in Q]); y=np.hstack([q[1] for q in Q]); w=np.hstack([np.full(len(q[1]),k) for q,(_,k) in zip(Q,B)]); w=w/w.mean()*np.where((y>.35)&(y<.65),.4,1.)
    P=[plain(G(max_iter=450,learning_rate=.05,max_leaf_nodes=16,min_samples_leaf=40,l2_regularization=2,max_features=.4,random_state=s,early_stopping=False).fit(X,y>=.55,sample_weight=w)) for s in range(4)]
    group=dict(base=sum(q['base'] for q in P)/4,trees=[t[:4]+[[x/4 for x in t[4]]] for q in P for t in q['trees']])
    json.dump(dict(group=group,cut=.6),open(out+'/model.json','w'),separators=(',',':')); print('datasets',len(A)+len(B),'seconds',round(time.time()-t0))
