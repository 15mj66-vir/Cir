"""The regime of the share and of NIFTY on the signal day, beside each of the retest's trades (sig2.pkl of run.py)."""
import sys,pickle,time,numpy as np
from multiprocessing import Pool
R='/home/claude/15mj66-vir/cir';sys.path[:0]=[R]
import regime as G
L,N,D=pickle.load(open('sig2.pkl','rb'));z=np.load('panel.npz');nm=list(map(str,z['n']));X=z['x'];IX={s:i for i,s in enumerate(nm)};W={}
for x in L:W.setdefault(x[1],set()).add(x[2])
def one(j):
    x=X[:,IX[N[j]]];ix=np.where(~np.isnan(x[3]))[0];o,h,l,c=[x[q,ix].astype(float) for q in range(4)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));p={int(t):i for i,t in enumerate(ix)};r={}
    for t in W[j]:
        i=p[t];a=max(0,i-429);r[j,t]=G.look(h[a:i+1],l[a:i+1],c[a:i+1])
    return r
if __name__=='__main__':
    t=time.time();O={}
    with Pool(2) as p:
        for r in p.imap_unordered(one,list(W),8):O.update(r)
    pickle.dump(O,open('reg.pkl','wb'));print(len(O),round(time.time()-t))
