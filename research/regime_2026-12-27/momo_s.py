"""Momentum of 1 day to a month on every NSE share (dead ones too): plain, and with the regime rule."""
import numpy as np,pickle,sys
from multiprocessing import Pool
sys.path[:0]=['/home/claude/cir'];import regime as G,quant as Q
from momo_t import run,st
K=pickle.load(open('mkt.pkl','rb'));z=np.load('panel.npz');nm=list(map(str,z['n']));X=z['x'];D=[str(d) for d in z['d']];Y=np.array([int(d[:4]) for d in D]);IX={s:i for i,s in enumerate(nm)};c,e20,e50,e200=K['e'];NU=(c>e200)
def one(s):
    x=X[:,IX[s]];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<320:return []
    o,h,l,c=[x[q,ix].astype(float) for q in range(4)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));to=x[5,ix].astype(float);g=G.series(h,l,c);liq=np.array([np.median(to[max(0,i-59):i+1])>5e7 for i in range(len(c))])&(c>20);liq[:260]=False;e2=Q.ema(c,200);up=(c>e2)&NU[ix];a=liq&up&(g['ts']>=75)&(g['pc']<=.85);b=liq&up&(g['st']>=0)&(g['pc']<=.85);out=[]
    for k in(1,2,5,10,21):
        for zt in(2.,3.):
            for w,f in(('plain',liq),('market+200',liq&up),('B',b),('A',a)):
                R,P,I,S,L=run(o,h,l,c,ix,k=k,z=zt,day=0,cost=.0036,f=f);out+=[(k,zt,w,int(q),float(r),float(p),int(ix[i]),int(n)) for r,p,i,q,n in zip(R,P,I,S,L)]
    return out
if __name__=='__main__':
    with Pool(2) as p:A=[r for q in p.imap_unordered(one,K['N'],8) for r in q]
    pickle.dump(A,open('momo_s.pkl','wb'));k=np.array([a[0] for a in A]);zt=np.array([a[1] for a in A]);w=np.array([a[2] for a in A]);s=np.array([a[3] for a in A]);R=np.clip([a[4] for a in A],-3,12);P=np.array([a[5] for a in A]);y=Y[[a[6] for a in A]];n=np.array([a[7] for a in A])
    for kk in(1,2,5,10,21):
        for z0 in(2.,3.):
            for ww in('plain','market+200','B','A'):
                for sg in((1,-1) if ww=='plain' else (1,)):
                    q=(k==kk)&(zt==z0)&(w==ww)&(s==sg);print(f'{kk:2d}d z{z0:.0f} {ww} {"up" if sg>0 else "down"}'.ljust(26),st(R[q&(y<2022)],P[q&(y<2022)]),'|',st(R[q&(y>=2022)],P[q&(y>=2022)]),'hold',np.median(n[q]) if q.any() else 0)
