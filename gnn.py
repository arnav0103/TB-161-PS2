"""The link model: a small graph neural network, run with numpy only. Trained by tools/train.py.

Each application is a node and each plausible pair is a link with 53 facts. In three rounds, every application
hears from its neighbours through a gate that depends on the link, then every link is updated from its two ends,
and then from every triangle it is part of: if A-B and B-C are real, A-C should be too. The triangle step is our version, for
sparse graphs, of the triangle messages of Irmai, Naumann and Andres (2026, arXiv 2605.13673).
So a link is judged by its surroundings as well as by its own facts."""
import numpy as np
from concurrent.futures import ThreadPoolExecutor
def silu(x): return x/(1+np.exp(-np.clip(x,-40,40)))
def sigmoid(x): return 1/(1+np.exp(-np.clip(x,-40,40)))
def triangles(E,n):
    """Every three applications whose three links all exist, as three link numbers."""
    a=np.minimum(E[:,0],E[:,1]).astype(np.int64); b=np.maximum(E[:,0],E[:,1]).astype(np.int64); o=np.argsort(a*n+b,kind='stable'); a,b=a[o],b[o]
    if not len(a): return np.zeros((0,3),dtype=np.int64)
    key=a*n+b; st=np.searchsorted(a,np.arange(n+1)); c=st[b+1]-st[b]; p=np.repeat(np.arange(len(a)),c); q=np.arange(len(p))-np.repeat(np.cumsum(c)-c,c)+st[b[p]]
    k=a[p]*n+b[q]; r=np.minimum(np.searchsorted(key,k),len(key)-1); ok=key[r]==k; return np.stack([o[p[ok]],o[q[ok]],o[r[ok]]],1)
def corners(T,most=1000000):
    """Each triangle seen from each of its links: (that link, the two others), sorted by that link.
    A file with more than a million triangles (none of our normal files) uses an even sample, scaled back up."""
    k=-(-len(T)//most) or 1; T=T[::k]; C=np.concatenate([T[:,[0,1,2]],T[:,[1,0,2]],T[:,[2,0,1]]]); return C[np.argsort(C[:,0],kind='stable')],k
class Net:
    def __init__(s,w): s.w=w; s.rounds=sum(k.startswith('msg.') and k.endswith('.0.weight') for k in w)
    def lin(s,k,x): return x@s.w[k+'.weight'].T+s.w[k+'.bias']
    def mlp(s,k,x): return s.lin(k+'.2',silu(s.lin(k+'.0',x)))
    def norm(s,k,x):
        m=x.mean(1,keepdims=True); return (x-m)/np.sqrt(((x-m)**2).mean(1,keepdims=True)+1e-5)*s.w[k+'.weight']+s.w[k+'.bias']
    def tri(s,k,e,C,step=150000):
        C,scale=C
        z=s.lin('tp.%d'%k,e); a=np.zeros((len(e),32),dtype=np.float32); t=np.zeros_like(a)
        for m in range(0,len(C),step):
            c=C[m:m+step]; u,w=z[c[:,1]],z[c[:,2]]; g,x=np.split(s.mlp('tm.%d'%k,np.concatenate([z[c[:,0]],u+w,np.abs(u-w)],1)),2,axis=1); g=sigmoid(g)
            at=np.flatnonzero(np.r_[True,np.diff(c[:,0])>0]); a[c[at,0]]+=np.add.reduceat(g*x,at,axis=0); t[c[at,0]]+=np.add.reduceat(g,at,axis=0)
        a*=scale; t*=scale
        return s.norm('lt.%d'%k,e+s.mlp('tu.%d'%k,np.concatenate([e,a/(t+1e-2),np.log1p(t.mean(1,keepdims=True))],1)))
    def logit(s,X,E,n,C=None):
        i,j=E[:,0],E[:,1]; e=s.norm('e0.1',s.mlp('e0.0',X)); to=np.concatenate([j,i]); o=np.argsort(to,kind='stable'); at=np.flatnonzero(np.r_[True,np.diff(to[o])>0]); who=to[o][at]
        def collect(a,b): r=np.zeros((n,a.shape[1]),dtype=np.float32); r[who]=np.add.reduceat(np.concatenate([a,b])[o],at,axis=0); return r
        v=s.lin('n0',np.log1p(np.bincount(to,minlength=n)).astype(np.float32)[:,None])
        for k in range(s.rounds):
            M=[]
            for p in (i,j):
                g,x=np.split(s.mlp('msg.%d'%k,np.concatenate([v[p],e],1)),2,axis=1); g=sigmoid(g); M.append((x*g,g))
            a=collect(M[0][0],M[1][0]); t=collect(M[0][1],M[1][1])
            v=s.norm('ln.%d'%k,v+s.mlp('upd.%d'%k,np.concatenate([v,a/(t+1e-2),np.log1p(t)],1)))
            e=s.norm('le.%d'%k,e+s.mlp('ed.%d'%k,np.concatenate([e,v[i]+v[j],np.abs(v[i]-v[j])],1)))
            if 'tp.%d.weight'%k in s.w: e=s.tri(k,e,C)
        return s.mlp('oe.1',np.concatenate([e,X],1))[:,0]
class Links:
    """Average of several networks trained from different random starts."""
    def __init__(s,path):
        z=np.load(path); s.mu,s.sd=z['mu'],z['sd']; s.nets=[Net({k.split('/',1)[1]:z[k].astype(np.float32) for k in z.files if k.startswith('%d/'%q)}) for q in range(int(z['count']))]
    def prob(s,X,E,n):
        X=np.asarray(X,dtype=np.float32); X=np.sign(X)*np.log1p(np.abs(np.nan_to_num(X,nan=0,posinf=1e4,neginf=-1e4))); X=np.clip((X-s.mu)/s.sd,-8,8).astype(np.float32); E=np.asarray(E).reshape(-1,2); C=corners(triangles(E,n))
        with ThreadPoolExecutor(2) as pool: out=list(pool.map(lambda q:q.logit(X,E,n,C),s.nets))     # two at a time, only to save time
        return sigmoid(np.mean(out,0).astype(np.float64))
