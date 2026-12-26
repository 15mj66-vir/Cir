"""His compression on daily candles of every NSE share, dead ones too; beside it the same breakout without compression, so the spring itself can be seen."""
import numpy as np,pickle,sys
from multiprocessing import Pool
sys.path[:0]=['/home/claude/cir'];import regime as G,quant as Q
from comp_t import run,st
K=pickle.load(open('mkt.pkl','rb'));z=np.load('panel.npz');nm=list(map(str,z['n']));X=z['x'];D=[str(d) for d in z['d']];Y=np.array([int(d[:4]) for d in D]);IX={s:i for i,s in enumerate(nm)};nc,_,_,e2=K['e'];NU=nc>e2
CF=dict(time=dict(q5=0),time30=dict(q5=0,nmin=30,w=4.),time60=dict(q5=0,nmin=60,w=5.),size=dict(nmin=0),wide=dict(q5=0,nmin=12,w=8.))
def one(s):
    x=X[:,IX[s]];ix=np.where(~np.isnan(x[3]))[0]
    if len(ix)<320:return []
    o,h,l,c,v=[x[q,ix].astype(float) for q in range(5)];h=np.maximum(h,np.maximum(o,c));l=np.minimum(l,np.minimum(o,c));to=x[5,ix].astype(float);g=G.series(h,l,c);e200=Q.ema(c,200);v20=np.convolve(v,np.ones(20)/20)[:len(v)];O=[]
    for nm_,k in CF.items():
        for ex in(0,1):
            R,P,I,S,L,B,V,F=run(o,h,l,c,ix,day=0,cost=.0036,ex=ex,**k)
            for r,p,i,q,n,b,f in zip(R,P,I,S,L,B,F):
                if i<260 or np.median(to[i-59:i+1])<5e7 or c[i]<20:continue
                pos=(c[i]-l[i])/max(h[i]-l[i],1e-9);O.append((nm_,ex,int(q),float(r),float(p),int(ix[i]),int(n),int(b),float(f),bool(c[i]>e200[i]),bool(NU[ix[i]]),float(v[i]/max(v20[i-1],1)),float(pos),int(g['st'][i]),float(g['pc'][i]),float(g['ts'][i]),s))
    return O
if __name__=='__main__':
    with Pool(2) as p:A=[r for q in p.imap_unordered(one,K['N'],8) for r in q]
    pickle.dump(A,open('comp_s.pkl','wb'));A=[a[:16] for a in A];Z=np.array([[list(CF).index(a[0]),*a[1:]] for a in A],float);k,ex,s,R,P,T,n,b,F,up,nu,vr,pos,sts,pc,ts=Z.T;y=Y[T.astype(int)];t=y<2022
    for ki,nm_ in enumerate(CF):
        for e in(0,1):
            for sg in(1,-1):
                q0=(k==ki)&(ex==e)&(s==sg);good=(vr>1.5)&((pos>.7) if sg>0 else (pos<.3));tr=(up>0)&(nu>0) if sg>0 else (up<1)&(nu<1)
                for lab,q in(('all',q0),('+vol',q0&good),('+trend',q0&tr),('+vol+trend',q0&good&tr),('+trend,pc<.5',q0&tr&(pc<.5)),('+v+t,pc<.85',q0&good&tr&(pc<=.85))):print(f'{nm_} ex{e} {"UP" if sg>0 else "DN"} {lab}'.ljust(32),st(R[q&t],P[q&t]),'|',st(R[q&~t],P[q&~t]),f'best10 {F[q].mean():.2f}atr big>3atr {100*(F[q]>3).mean():.0f}%',f'hold {np.median(n[q]) if q.any() else 0:.0f}')
